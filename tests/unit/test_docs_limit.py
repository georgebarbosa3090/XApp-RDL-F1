"""docs/ tem no máximo 10 documentos numerados: assunto novo entra como seção ou parte de um deles (docs/README.md)."""
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "docs"


def test_docs_has_at_most_ten_numbered_documents():
    names = sorted(p.name for p in DOCS.glob("*.md"))
    assert "README.md" in names
    numbered = [n for n in names if n != "README.md"]
    assert len(numbered) <= 10 and all(n[:2].isdigit() for n in numbered), numbered
