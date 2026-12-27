"""
Labelled Evaluation Corpus (R7 / Phase P0)
===========================================
Defines evaluation datasets with planted defects across all finding categories.
Each planted defect records:
  - finding_type / category
  - expected_severity
  - expected_authority
  - expected_status
  - ground_truth_text / claim
"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Any, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent


@dataclass
class PlantedDefect:
    defect_id: str
    category: str
    expected_severity: str
    expected_authority: str
    expected_status: str
    description: str
    page: Optional[int] = None
    section: Optional[str] = None


@dataclass
class CorpusDocument:
    id: str
    path: Path
    title: str
    is_clean_control: bool
    planted_defects: List[PlantedDefect] = field(default_factory=list)


def get_evaluation_corpus() -> List[CorpusDocument]:
    """Returns the benchmark corpus combining repository documents and labelled controls."""
    doc_dir = ROOT_DIR / "doc"
    sample_dir = ROOT_DIR / "sample_documents"

    corpus: List[CorpusDocument] = []

    # 1. Main Project Document (Real DOCX with structural elements, figures, references)
    docx_path = doc_dir / "majorproject(aurelia).docx"
    if docx_path.exists():
        corpus.append(CorpusDocument(
            id="DOC-AURELIA-DOCX",
            path=docx_path,
            title="AURELIA Major Project Report (DOCX)",
            is_clean_control=False,
            planted_defects=[
                PlantedDefect(
                    defect_id="D-FMT-01",
                    category="FORMATTING",
                    expected_severity="MINOR",
                    expected_authority="AUTOMATIC",
                    expected_status="VERIFIED",
                    description="Body text font variance",
                ),
                PlantedDefect(
                    defect_id="D-REF-01",
                    category="REFERENCE_COMPLIANCE",
                    expected_severity="MAJOR",
                    expected_authority="AUTOMATIC",
                    expected_status="VERIFIED",
                    description="Reference format completeness check",
                ),
                PlantedDefect(
                    defect_id="D-FIG-01",
                    category="FIGURE_COMPLIANCE",
                    expected_severity="MINOR",
                    expected_authority="AUTOMATIC",
                    expected_status="VERIFIED",
                    description="Figure caption positioning and numbering",
                ),
            ]
        ))

    # 2. Sample Template (Real 82-page PDF reference document)
    pdf_path = doc_dir / "sample template.pdf"
    if pdf_path.exists():
        corpus.append(CorpusDocument(
            id="DOC-TEMPLATE-PDF",
            path=pdf_path,
            title="Standard Academic Template (82-page PDF)",
            is_clean_control=True,
            planted_defects=[]
        ))

    # 3. Clean Control Document (Generated DOCX)
    clean_control_path = ROOT_DIR / "sample_doc" / "sample_template.docx"
    if clean_control_path.exists():
        corpus.append(CorpusDocument(
            id="DOC-CLEAN-CONTROL",
            path=clean_control_path,
            title="Standard Format Verification Control",
            is_clean_control=True,
            planted_defects=[]
        ))

    # 4. Planted Defect Synthetic Control Document
    defect_control_path = ROOT_DIR / "sample_doc" / "testing_doc.docx"
    if defect_control_path.exists():
        corpus.append(CorpusDocument(
            id="DOC-TESTING-DEFECTS",
            path=defect_control_path,
            title="Deliberate Defect Test Harness Document",
            is_clean_control=False,
            planted_defects=[
                PlantedDefect(
                    defect_id="D-STR-01",
                    category="STRUCTURAL",
                    expected_severity="CRITICAL",
                    expected_authority="AUTOMATIC",
                    expected_status="VERIFIED",
                    description="Missing required methodology section",
                ),
                PlantedDefect(
                    defect_id="D-REF-02",
                    category="REFERENCE_COMPLIANCE",
                    expected_severity="MAJOR",
                    expected_authority="AUTOMATIC",
                    expected_status="VERIFIED",
                    description="Missing references section",
                ),
            ]
        ))

    return corpus
