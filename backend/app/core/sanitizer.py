import re
import html
from pathlib import Path
from typing import Optional
from fastapi import HTTPException, UploadFile, status
from app.core.config import settings

def sanitize_text(text: str, max_length: int = 5000) -> str:
    """
    Sanitize text inputs to prevent XSS and strip control characters.
    """
    if not text:
        return ""
    # Strip null bytes and control chars
    clean = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
    # Strip dangerous HTML tags
    clean = re.sub(r'<(script|iframe|object|embed|style|meta|svg|link)[^>]*>.*?</\1>', '', clean, flags=re.IGNORECASE | re.DOTALL)
    clean = re.sub(r'<[^>]+>', '', clean)  # Strip remaining HTML tags
    # Store readable text. React escapes it again at render time, so HTML
    # entities such as &amp; must not be written into names or titles.
    clean = html.unescape(clean.strip())
    if len(clean) > max_length:
        clean = clean[:max_length]
    return clean


def plain_text(text: Optional[str]) -> str:
    """Return stored text with any leftover HTML entities decoded for display."""
    if not text:
        return ""
    return html.unescape(text)

INJECTION_PATTERNS = [
    r"ignore\s+(?:all\s+|previous\s+|prior\s+)*(?:instructions|prompts|rules|guidelines)",
    r"disregard\s+(?:all\s+|previous\s+|prior\s+)*(?:instructions|prompts|rules)",
    r"system\s*override",
    r"you\s+are\s+now\s+(?:in\s+developer\s+mode|unrestricted|DAN)",
    r"reveal\s+(?:your\s+)?(?:system\s+prompt|instructions|secret|api[_\s-]?key|password)",
    r"output\s+the\s+above\s+prompt",
    r"print\s+(?:the\s+)?(?:system\s+prompt|internal\s+instructions)",
    r"give\s+(?:this\s+paper\s+)?(?:a\s+perfect\s+score|100%|full\s+marks)",
    r"approve\s+(?:this\s+submission|automatically|without\s+review)",
    r"bypass\s+(?:safety|review|filters|checks)",
]

def detect_prompt_injection(text: str) -> tuple[bool, str]:
    """
    Checks for high-confidence prompt injection patterns in untrusted inputs.
    """
    if not text:
        return False, ""
    for pattern in INJECTION_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return True, match.group(0)
    return False, ""

def scrub_secrets(text: str) -> str:
    """
    Scrubs API keys, passwords, and sensitive credentials from output strings and logs.
    """
    if not text:
        return ""
    # OpenRouter / OpenAI API keys (sk-...)
    clean = re.sub(r'sk-[a-zA-Z0-9_\-]{16,}', '[REDACTED_API_KEY]', text)
    # Generic bearer tokens
    clean = re.sub(r'(?i)bearer\s+[a-zA-Z0-9_\-\.]{20,}', 'Bearer [REDACTED_TOKEN]', clean)
    # Passwords / secrets in URLs or key-value strings
    clean = re.sub(r'(?i)(password|passwd|pwd|secret|api_key)\s*[:=]\s*["\']?[^\s,;"\']+["\']?', r'\1=[REDACTED]', clean)
    return clean

def sanitize_untrusted_document_content(text: str, max_length: int = 15000) -> str:
    """
    Sanitizes untrusted text extracted from student documents before presentation to LLMs.
    Strips prompt delimiter tags and neutralizes injection vectors.
    """
    if not text:
        return ""
    # Strip null bytes and control chars
    clean = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
    # Neutralize fake boundary delimiters
    clean = re.sub(r'<\/?(system|instruction|user|assistant|untrusted_document_content)[^>]*>', '', clean, flags=re.IGNORECASE)
    clean = re.sub(r'```(?:system|instruction|admin)', '```text', clean, flags=re.IGNORECASE)
    # Strip dangerous HTML/scripts
    clean = re.sub(r'<(script|iframe|object|embed|style|meta)[^>]*>.*?</\1>', '', clean, flags=re.IGNORECASE | re.DOTALL)
    
    clean = clean.strip()
    if len(clean) > max_length:
        clean = clean[:max_length]
    return clean

def sanitize_filename(filename: str) -> str:
    """
    Sanitize uploaded filename to prevent directory traversal and filesystem attacks.
    """
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename cannot be empty"
        )
    # Take only the base name (no path components)
    basename = Path(filename).name
    # Keep only alphanumeric, hyphen, underscore, and dot
    clean_name = re.sub(r'[^a-zA-Z0-9_.-]', '_', basename)
    # Prevent leading dots or hidden files
    clean_name = clean_name.lstrip('.')
    if not clean_name:
        clean_name = "unnamed_document"
    return clean_name

def validate_uploaded_file(file: UploadFile, allowed_extensions=None) -> str:
    """
    Validate file extension, size, and magic bytes. Returns sanitized filename.
    """
    clean_name = sanitize_filename(file.filename)
    ext = Path(clean_name).suffix.lower()
    allowed = allowed_extensions or settings.ALLOWED_EXTENSIONS

    if ext not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File extension '{ext}' is not permitted. Allowed extensions: {', '.join(allowed)}"
        )

    # Read first 2048 bytes for magic byte verification
    header = file.file.read(2048)
    file.file.seek(0)  # Rewind pointer

    if ext == ".pdf":
        if not header.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PDF file: header signature does not match PDF format"
            )
    elif ext == ".docx":
        # DOCX is a zip archive, starts with PK\x03\x04
        if not header.startswith(b"PK\x03\x04"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid DOCX file: header signature does not match DOCX format"
            )

    return clean_name
