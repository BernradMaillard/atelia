"""Manuels transcrits en Markdown : lecture, choix des fichiers indexés, figures servies."""
from pathlib import Path

from rag.ingest import book_source, detect_md_section, files_to_index, read_markdown_pages

UNIT_MD = """# Unit 1: Sound Waves

<!-- pdf-page: 45 -->

## 1.4 Applications of sound waves

![Figure, page 45](images/REB_Physics_S6_Student_Book_p045_fig1.png)

$$f_{r}=f_{s}\\frac{v}{v-v_{s}}$$ (1.27)

<!-- pdf-page: 46 -->

### 1.4.1 The Doppler Effect

Text of page 46.
"""


def _book(tmp_path: Path) -> Path:
    cours = tmp_path / "cours"
    (cours / "Student_Book" / "images").mkdir(parents=True)
    (cours / "Student_Book" / "Unit-01_Sound-Waves.md").write_text(UNIT_MD, encoding="utf-8")
    (cours / "REB_Physics_S6_Student_Book.pdf").write_bytes(b"%PDF-1.4")
    (cours / "REB_Physics_S6_Teacher_Guide.pdf").write_bytes(b"%PDF-1.4")
    return cours


def test_read_markdown_pages_keeps_pdf_pages_unit_and_figure_links(tmp_path):
    cours = _book(tmp_path)
    pages, unit = read_markdown_pages(cours / "Student_Book" / "Unit-01_Sound-Waves.md")
    assert unit == {"unite": 1, "theme": "Unit 1: Sound Waves"}
    assert [p for p, _ in pages] == [45, 46]
    assert "](/media/Student_Book/REB_Physics_S6_Student_Book_p045_fig1.png)" in pages[0][1]
    assert "\\frac{v}{v-v_{s}}" in pages[0][1]


def test_transcribed_book_replaces_its_pdf_but_not_other_pdfs(tmp_path):
    cours = _book(tmp_path)
    names = [p.name for p in files_to_index(tmp_path)]
    assert "Unit-01_Sound-Waves.md" in names
    assert "REB_Physics_S6_Student_Book.pdf" not in names
    assert "REB_Physics_S6_Teacher_Guide.pdf" in names


def test_markdown_units_are_cited_under_the_original_pdf_name(tmp_path):
    cours = _book(tmp_path)
    assert book_source(cours / "Student_Book" / "Unit-01_Sound-Waves.md", tmp_path) == "cours/REB_Physics_S6_Student_Book.pdf"


def test_numbered_headings_of_the_unit_become_sections():
    assert detect_md_section("### 1.4.1 The Doppler Effect\nText", 1) == "1.4.1 The Doppler Effect"
    assert detect_md_section("### 2.1 Other unit", 1) is None


def test_media_route_serves_only_manual_figures(tmp_path):
    from fastapi.testclient import TestClient

    from app import create_app
    from rag.config import get_settings

    cours = _book(tmp_path)
    png = cours / "Student_Book" / "images" / "fig.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "secret.png").write_bytes(b"x")
    settings = get_settings().__class__(**{**get_settings().__dict__, "data_dir": tmp_path})
    client = TestClient(create_app(settings))
    assert client.get("/media/Student_Book/fig.png").status_code == 200
    assert client.get("/media/Student_Book/missing.png").status_code == 404
    assert client.get("/media/Student_Book/Unit-01_Sound-Waves.md").status_code == 404
    assert client.get("/media/other/fig.png").status_code == 404
    assert client.get("/media/Student_Book/..%2F..%2Fsecret.png").status_code == 404
