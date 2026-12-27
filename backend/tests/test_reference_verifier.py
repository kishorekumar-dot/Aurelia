"""
Tests for Reference Verifier & Citation Consistency (R2 / Phase P2)
===================================================================
Verifies:
  - 10 reference fixture classification (clean, corrupted, fabricated, retracted, mismatched).
  - Abstention on unknown / ambiguous references rather than guessing.
  - Body citation vs bibliography cross-checking (cited-not-in-bib, bib-never-cited, duplicate detection).
"""
import pytest
from app.services.reference.verifier import (
    ReferenceVerifier,
    ReferenceVerdict,
    parse_reference_line,
)


def test_reference_verifier_corrupted_fixtures():
    verifier = ReferenceVerifier(offline_mode=True)

    # Register known authorities ground truth for the fixture
    verifier.register_ground_truth("10.1145/12345.67890", {
        "title": "Attention Is All You Need",
        "year": 2017,
        "authors": ["Vaswani, A.", "Shazeer, N."],
    })
    verifier.register_ground_truth("fabricated_paper_title", {
        "is_fabricated": True,
        "reason": "Planting defect: non-existent paper.",
    })

    fixtures = [
        # 1. Clean reference
        "[1] A. Vaswani et al., \"Attention Is All You Need\", NeurIPS 2017. doi:10.1145/12345.67890",
        # 2. Retracted paper
        "[2] J. Doe et al., \"Superconducting room temperature graph\", Nature 2020 (RETRACTED).",
        # 3. Impossible future year
        "[3] M. Smith, \"Deep Quantum Networks\", ICML 2099.",
        # 4. Swapped / mismatched year
        "[4] A. Vaswani et al., \"Attention Is All You Need\", NeurIPS 1999. doi:10.1145/12345.67890",
        # 5. Planted fabricated entry
        "[5] X. Faker, \"fabricated_paper_title\", Journal of Imaginary Science 2021.",
        # 6. Genuinely ambiguous / unverified entry (must ABSTAIN, never guess)
        "[6] K. Johnson, \"Heuristics in Compiler Construction\", Tech Report 2015.",
    ]

    results = [verifier.verify_single(parse_reference_line(f, idx + 1)) for idx, f in enumerate(fixtures)]

    # 1. Clean reference -> RESOLVED
    assert results[0].verdict == ReferenceVerdict.RESOLVED
    # 2. Retracted -> LIKELY_FABRICATED
    assert results[1].verdict == ReferenceVerdict.LIKELY_FABRICATED
    # 3. Future year -> LIKELY_FABRICATED
    assert results[2].verdict == ReferenceVerdict.LIKELY_FABRICATED
    # 4. Year mismatch -> METADATA_MISMATCH
    assert results[3].verdict == ReferenceVerdict.METADATA_MISMATCH
    # 5. Planted fabricated -> LIKELY_FABRICATED
    assert results[4].verdict == ReferenceVerdict.LIKELY_FABRICATED
    # 6. Ambiguous -> ABSTAINED (no false accusations)
    assert results[5].verdict == ReferenceVerdict.ABSTAINED


def test_citation_consistency_cross_check():
    verifier = ReferenceVerifier(offline_mode=True)
    body_text = """
    As shown in previous work [1] and verified in [2], deep learning models require attention [4].
    Further studies [99] suggested alternatives.
    """
    bib_entries = [
        "[1] A. Vaswani, 'Attention is All You Need', 2017.",
        "[2] J. Devlin, 'BERT: Pre-training', 2018.",
        "[3] C. Raffel, 'Exploring the Limits of Transfer Learning', 2020.",
        "[4] A. Vaswani, 'Attention is All You Need', 2017.",  # duplicate entry
    ]

    report = verifier.check_citation_consistency(body_text, bib_entries)

    # [99] was cited in body but is not in bibliography
    assert "[99]" in report.cited_but_not_in_bibliography
    # [3] is in bibliography but was never cited in body
    assert "[3]" in report.in_bibliography_but_never_cited
    # [4] duplicate entry detected
    assert len(report.duplicate_entries) > 0
