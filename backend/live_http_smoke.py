"""
Live HTTP smoke test — drives the real uvicorn server over the network.

Unlike the in-process acceptance suite (which uses FastAPI's TestClient), this
exercises actual sockets, middleware ordering, background tasks, and binary
export streaming, using the supplied doc/ template and project report.

Usage:
    python backend/live_http_smoke.py [base_url]
"""
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8011").rstrip("/")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCX = os.path.join(ROOT, "doc", "majorproject(aurelia).docx")
TEMPLATE = os.path.join(ROOT, "doc", "sample template.pdf")
SAMPLE = os.path.join(ROOT, "sample_documents", "sample_paper.docx")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.core.sanitizer import sanitize_filename  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), str(detail)[:300]))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  -- {str(detail)[:200]}" if not ok and detail else ""))
    return ok


def _headers(resp_headers):
    """Case-insensitive header lookup (urllib/socket header casing varies)."""
    lower = {k.lower(): v for k, v in resp_headers.items()}

    class _H(dict):
        def get(self, key, default=None):
            return lower.get(key.lower(), default)

    return _H(lower)


def request(method, path, token=None, body=None, raw=False, timeout=180):
    url = f"{BASE}{path}"
    headers = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = resp.read()
            if raw:
                return resp.status, payload, _headers(dict(resp.headers))
            try:
                return resp.status, json.loads(payload), _headers(dict(resp.headers))
            except json.JSONDecodeError:
                return resp.status, payload, _headers(dict(resp.headers))
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        try:
            return exc.code, json.loads(payload), _headers(dict(exc.headers))
        except json.JSONDecodeError:
            return exc.code, payload, _headers(dict(exc.headers))


def multipart(path, token, file_path, field="file", extra=None):
    boundary = "----AureliaBoundary" + uuid.uuid4().hex
    filename = sanitize_filename(os.path.basename(file_path))
    with open(file_path, "rb") as fh:
        content = fh.read()
    parts = []
    for key, value in (extra or {}).items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode())
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
        f"Content-Type: application/octet-stream\r\n\r\n".encode() + content + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    payload = b"".join(parts)
    headers = {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Content-Length": str(len(payload)),
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{BASE}{path}", data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            return resp.status, json.loads(resp.read()), dict(resp.headers)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw), dict(exc.headers)
        except json.JSONDecodeError:
            return exc.code, {"detail": raw[:200].decode(errors="replace")}, dict(exc.headers)


def main():
    print(f"Base URL: {BASE}")
    print("\n=== Connectivity ===")
    status, body, _ = request("GET", "/api/health")
    check("health endpoint reachable", status == 200 and body.get("status") == "ok", body)

    status, body, headers = request("GET", "/api/does-not-exist")
    check("unknown API route returns JSON 404", status == 404 and "application/json" in headers.get("Content-Type", ""),
          f"{status} {headers.get('Content-Type')}")

    print("\n=== Authentication over HTTP ===")
    status, body, _ = request("POST", "/api/auth/login", body={
        "email": "dr.chen@cambridge.edu", "password": "academic123", "role": "lecturer",
    })
    check("seeded lecturer can log in", status == 200 and body.get("access_token"), body)
    lecturer = body.get("access_token") if status == 200 else None

    run_id = uuid.uuid4().hex[:6]
    student_email = f"smoke.{run_id}@aurelia-university.edu"
    status, body, _ = request("POST", "/api/auth/register", body={
        "username": f"smoke{run_id}", "email": student_email,
        "password": "Academic#2026", "role": "student", "full_name": "Smoke Student",
    })
    check("student registration over HTTP", status == 200 and body.get("access_token"), body)
    student = body.get("access_token") if status == 200 else None
    student_id = (body.get("user") or {}).get("id") if status == 200 else None

    print("\n=== Template inference (FR-07) ===")
    status, body, _ = multipart("/api/templates/upload", lecturer, TEMPLATE, extra={"name": "Approved Sample Template"})
    check("template upload from doc/", status == 200, body)
    check("template derived policies marked INFERRED", body.get("status") == "INFERRED" and body.get("inferred_policy_count", 0) > 0,
          json.dumps(body)[:250])

    print("\n=== Rules and policies (FR-04/FR-05/FR-06) ===")
    status, body, _ = multipart("/api/rules", lecturer, SAMPLE, extra={
        "title": "Major Project Report Standard", "description": "smoke test rubric",
        "raw_text": "Required Sections: Abstract, Introduction, Methodology, Results, Conclusion, References.",
    })
    check("rule upload", status == 200, body)
    rule_id = body.get("id") if status == 200 else None

    status, body, _ = request("POST", "/api/policies/parse", lecturer,
                              {"natural_rule": "Use recent references."})
    check("ambiguous rule asks for clarification", body.get("status") == "AMBIGUOUS" and body.get("ambiguous_terms"), body)

    status, body, _ = request("POST", "/api/policies/parse", lecturer,
                              {"natural_rule": "Use Times New Roman 12pt for body text."})
    check("font rule compiles", status == 200 and (body.get("constraints") or {}).get("font_name") == "Times New Roman", body)

    status, body, _ = request("POST", "/api/policies/parse", lecturer,
                              {"natural_rule": "The paragraph font must be Arial."})
    status, conflicts, _ = request("GET", "/api/policies/conflicts", lecturer)
    check("font conflict detected and resolved", status == 200 and conflicts.get("conflict_count", 0) >= 1
          and conflicts["conflicts"][0].get("effective_policy"), json.dumps(conflicts)[:250])

    print("\n=== Submission and analysis (FR-03, FR-09 … FR-16) ===")
    status, doc, _ = multipart(f"/api/students/{student_id}/submissions", student, DOCX,
                               extra={"title": "AI-Assisted Academic Project Review",
                                      "changelog": "Initial submission."})
    check("student resubmission endpoint over HTTP", status == 200, doc)
    document_id = doc.get("document_id")

    status, review, _ = request("POST", "/api/reviews", lecturer, {
        "document_id": document_id, "rule_id": rule_id,
        "title": "HTTP smoke review", "student_email": student_email, "run_llm": False,
    })
    check("review created over HTTP", status == 200, review)
    review_id = review.get("id") if status == 200 else None

    detail = {}
    for _ in range(180):
        status, detail, _ = request("GET", f"/api/reviews/{review_id}", lecturer)
        if status == 200 and detail.get("status") in ("COMPLETED", "FAILED", "LECTURER_REVIEW", "ANALYSIS_COMPLETE"):
            break
        time.sleep(0.5)

    check("analysis completes over HTTP", detail.get("status") in ("COMPLETED", "LECTURER_REVIEW"), detail.get("status"))
    findings = detail.get("findings", [])
    check("findings produced", len(findings) > 0, len(findings))
    check("analyzer status recorded", any(v == "ok" for v in (detail.get("analyzer_status") or {}).values()),
          detail.get("analyzer_status"))
    check("every finding has evidence", all(f.get("evidence_count", 0) > 0 for f in findings),
          [f["id"] for f in findings if not f.get("evidence_count")])
    check("severity vocabulary canonical",
          {f["severity"] for f in findings} <= {"CRITICAL", "MAJOR", "MINOR", "INFO"},
          {f["severity"] for f in findings})
    check("authority levels valid",
          {f["authority"] for f in findings} <= {"AUTOMATIC", "QUALIFIED_AI", "LECTURER"},
          {f["authority"] for f in findings})
    check("documented analysed document matches",
          (detail.get("document") or {}).get("filename") == sanitize_filename(os.path.basename(DOCX)),
          detail.get("document"))

    if findings:
        status, finding_detail, _ = request("GET", f"/api/findings/{findings[0]['id']}", lecturer)
        evidence = (finding_detail or {}).get("evidence") or []
        check("finding detail returns an evidence chain", status == 200 and len(evidence) > 0, finding_detail)
        check("evidence carries method/confidence/policy",
              bool(evidence) and all(k in evidence[0] for k in ("method", "confidence", "policy_id", "location")),
              evidence[0] if evidence else None)

    print("\n=== Lecturer decisions and publication (FR-18/FR-19) ===")
    # A large real report can yield dozens of findings; the in-process suite
    # exercises every one, so the HTTP smoke test samples a subset to stay
    # inside realistic request-rate budgets.
    sample = findings[:8]
    approved = 0
    for index, f in enumerate(sample):
        if index % 2 == 0:
            status, _, _ = request("POST", f"/api/findings/{f['id']}/approve", lecturer,
                                   {"action": "APPROVE", "comment": "Confirmed over HTTP."})
            if status == 200:
                approved += 1
        else:
            request("POST", f"/api/findings/{f['id']}/reject", lecturer,
                    {"action": "REJECT", "comment": "Not applicable."})
    check("findings approved over HTTP", approved > 0, approved)

    if sample:
        status, modified, _ = request("POST", f"/api/findings/{sample[-1]['id']}/modify", lecturer,
                                      {"severity": "major", "recommendation": "Reworded.", "comment": "edit"})
        check("finding modification normalises severity",
              status == 200 and modified.get("severity") == "MAJOR", modified)

    status, published, _ = request("POST", f"/api/reviews/{review_id}/publish", lecturer,
                                   {"lecturer_notes": "Please address the listed items."})
    check("feedback published over HTTP", status == 200 and published.get("is_published"),
          published)

    print("\n=== Student visibility (FR-19/FR-20) ===")
    status, student_feedback, _ = request("GET", f"/api/reports/{review_id}/student", student)
    items = (student_feedback or {}).get("items", []) if status == 200 else []
    check("student reads published feedback", status == 200 and len(items) > 0, student_feedback)
    check("no rejected finding reaches the student",
          all(item.get("status") != "REJECTED" for item in items), items[:1])
    check("lecturer report blocked for students",
          request("GET", f"/api/reports/{review_id}", student)[0] == 403, "")

    print("\n=== Reports and exports (FR-24) ===")
    status, report, _ = request("GET", f"/api/reports/{review_id}", lecturer)
    check("lecturer report over HTTP", status == 200 and "verified_findings" in report, sorted(report)[:8])

    for fmt, signature in (("json", b"{"), ("docx", b"PK\x03\x04"), ("pdf", b"%PDF-")):
        status, payload, headers = request(
            "GET", f"/api/reports/{review_id}/export?format={fmt}", lecturer, raw=True)
        ok = status == 200 and isinstance(payload, bytes) and payload.startswith(signature) and len(payload) > 400
        check(f"{fmt.upper()} export is a valid file over HTTP", ok,
              f"status={status} bytes={len(payload) if isinstance(payload, bytes) else 'n/a'} "
              f"ctype={headers.get('Content-Type')}")

    print("\n=== Version history (FR-21/FR-25) ===")
    status, versions, _ = request("GET", f"/api/reviews/{review_id}/versions", lecturer)
    check("version history over HTTP", status == 200 and len(versions.get("versions", [])) >= 1, versions)
    status, history, _ = request("GET", f"/api/reviews/{review_id}/history", lecturer)
    check("audit history over HTTP", status == 200 and any(e.get("type") == "PUBLISHED" for e in history.get("events", [])),
          history)

    print("\n=== Security (NFR-03) ===")
    check("unauthenticated review access rejected", request("GET", "/api/reviews")[0] == 401, "")
    status, payload, headers = request("GET", "/api/health")
    check("security headers present",
          headers.get("X-Content-Type-Options") == "nosniff" and headers.get("X-Frame-Options") == "DENY",
          {k: v for k, v in headers.items() if k.startswith("X-")})

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = [r for r in RESULTS if not r[1]]
    print(f"\n===== live HTTP smoke: {passed}/{len(RESULTS)} passed =====")
    for name, _, detail in failed:
        print(f"  FAILED: {name}  -- {detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
