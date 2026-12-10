"""Tests de configuration EN/RW/S6 et d'ingestion PDF (tableaux, sections, filtrage du bruit)."""
from __future__ import annotations

import json
from pathlib import Path

from rag.config import get_settings
from rag.ingest import (
    build_index,
    chunk_text,
    clean_text,
    detect_section,
    extract_tables_markdown,
    format_table_markdown,
    is_noise_chunk,
    read_pdf,
)
from rag.units import detect_units


def _make_sample_pdf(path: Path) -> None:
    """Construit un PDF minimal de 2 pages : page 1 avec tableau + section, page 2 uniquement du bruit."""
    stream_1 = (
        "q 1 w\n"
        "50 700 200 40 re S\n"
        "50 720 m 250 720 l S\n"
        "150 700 m 150 740 l S\n"
        "Q\n"
        "BT /F1 10 Tf 55 726 Td (Isotope) Tj 100 0 Td (Half-life) Tj ET\n"
        "BT /F1 10 Tf 55 706 Td (C-14) Tj 100 0 Td (5730 y) Tj ET\n"
        "BT /F1 10 Tf 50 660 Td (5.2 Radioactive decay) Tj ET\n"
        "BT /F1 10 Tf 50 640 Td (Carbon-14 decays slowly with a constant half-life of 5730 years in nature.) Tj ET\n"
    )
    dots = "." * 120
    stream_2 = (
        f"BT /F1 10 Tf 50 700 Td (2024-2025-NESA 031-Page 2 of 8) Tj 0 -20 Td ({dots}) Tj ET"
    )
    objs = [
        "1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj",
        "2 0 obj << /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >> endobj",
        "3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 6 0 R >> endobj",
        "4 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 7 0 R >> endobj",
        "5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj",
        f"6 0 obj << /Length {len(stream_1)} >> stream\n{stream_1}\nendstream endobj",
        f"7 0 obj << /Length {len(stream_2)} >> stream\n{stream_2}\nendstream endobj",
    ]
    pdf_bytes = "%PDF-1.4\n"
    offsets = []
    for obj in objs:
        offsets.append(len(pdf_bytes))
        pdf_bytes += obj + "\n"
    xref_pos = len(pdf_bytes)
    pdf_bytes += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n"
    for offset in offsets:
        pdf_bytes += f"{offset:010d} 00000 n \n"
    pdf_bytes += f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    path.write_bytes(pdf_bytes.encode("latin1"))


def test_default_settings_match_competition_en_rw(monkeypatch):
    monkeypatch.setattr("rag.config._load_dotenv", lambda: None)
    for key in (
        "MATIERE",
        "NIVEAU",
        "LANGUE",
        "LANGUE_DOCUMENTS",
        "REWRITE_QUERY",
        "TRANSLATOR",
        "JWT_EXPIRES_HOURS",
        "AUTH_REQUIRED",
        "ALLOW_SELF_REGISTER",
        "OFFLINE_CHAPTER_COUNT",
        "APP_NAME",
        "DB_PATH",
        "DATABASE_URL",
        "JWT_SECRET",
        "CHAPTERS_PATH",
        "OFFLINE_PACK_PATH",
    ):
        monkeypatch.delenv(key, raising=False)

    s = get_settings()
    assert s.matiere == "Physics"
    assert s.niveau == "S6"
    assert s.langue == "anglais"
    assert s.langue_documents == "anglais"
    assert s.rewrite_query is True
    assert s.translator == "llm"
    assert s.jwt_expires_hours == 12
    assert s.auth_required is True
    assert s.allow_self_register is True
    assert s.offline_chapter_count == 8
    assert s.offline_chapter_count < 10
    assert s.app_name == "Atelia"
    assert s.db_path.name == "atelia.db"
    assert s.database_url is None
    assert isinstance(s.jwt_secret, str) and len(s.jwt_secret) > 0
    assert s.chapters_path == s.index_path.parent / "chapters.json"
    assert s.offline_pack_path == s.index_path.parent / "offline_pack.json"


def test_settings_clamp_jwt_and_offline_chapter_count(monkeypatch):
    monkeypatch.setattr("rag.config._load_dotenv", lambda: None)
    monkeypatch.setenv("JWT_EXPIRES_HOURS", "24")
    monkeypatch.setenv("OFFLINE_CHAPTER_COUNT", "15")
    s = get_settings()
    assert s.jwt_expires_hours == 12
    assert s.offline_chapter_count < 10


def test_ingest_ignores_dot_leaders_and_extracts_markdown_tables():
    noise = "2024-2025-NESA 031-Page 5 of 8\n" + ("…." * 80)
    assert is_noise_chunk(noise) is True
    assert is_noise_chunk("____ ____ ____ ____ ____ ____ ____ ____") is True
    assert is_noise_chunk("2024-2025-NESA (National Examination and School Inspection Authority) 030-Page 2 of 24") is True
    assert is_noise_chunk("The half-life of Carbon-14 is 5730 years.") is False
    assert detect_section("5.2 Radioactive decay\nThe rate of decay...") == "5.2 Radioactive decay"
    assert detect_section("It fell 3.5 m in 2 seconds with zero friction.") is None
    assert "(cid:" not in clean_text("Pressure 10(cid:16)7 atm and ﬁlter ﬂow.")
    md = format_table_markdown([["Isotope", "Half-life"], ["C-14", "5730 y"]])
    assert "| Isotope | Half-life |" in md and "| --- | --- |" in md and "| C-14 | 5730 y |" in md
    assert format_table_markdown([["", ""], [None, ""]]) == ""


def test_build_index_pdf_table_section_noise_and_schema(tmp_path):
    data_dir = tmp_path / "data"
    cours_dir = data_dir / "cours"
    sujets_dir = data_dir / "sujets"
    cours_dir.mkdir(parents=True)
    sujets_dir.mkdir(parents=True)

    pdf_path = cours_dir / "sample_unit5.pdf"
    _make_sample_pdf(pdf_path)

    tables_p1 = extract_tables_markdown(pdf_path, 1)
    assert len(tables_p1) == 1
    assert "| Isotope | Half-life |" in tables_p1[0]
    assert "| C-14 | 5730 y |" in tables_p1[0]
    assert extract_tables_markdown(pdf_path, 2) == []

    (sujets_dir / "noise_only.txt").write_text("." * 150, encoding="utf-8")

    index_path = tmp_path / "index" / "chunks.json"
    count = build_index(data_dir, index_path, "Physics")
    assert count >= 1

    payload = json.loads(index_path.read_text(encoding="utf-8"))
    chunks = payload["chunks"]
    assert len(chunks) == count

    expected_keys = {
        "id",
        "source",
        "type",
        "matiere",
        "unite",
        "theme",
        "section",
        "page",
        "has_table",
        "text",
    }
    for chunk in chunks:
        assert expected_keys.issubset(chunk.keys())
        assert "noise_only.txt" not in chunk["source"]
        assert chunk["page"] != 2

    pdf_chunks = [c for c in chunks if c["source"] == "cours/sample_unit5.pdf"]
    assert len(pdf_chunks) == 1
    assert pdf_chunks[0]["has_table"] is True
    assert pdf_chunks[0]["section"] == "5.2 Radioactive decay"
    assert "| Isotope | Half-life |" in pdf_chunks[0]["text"]


def test_detect_units_handles_multiline_unit_banner():
    toc = (
        "Table of contents\n"
        "UNIT 9: PROPERTIES OF QUARKS ........ 234\n"
        "UNIT 11: EFFECT OF LASER ........ 276\n"
    )
    pages = [(1, "Cover"), (2, toc)]
    for pdf_page in range(3, 300):
        printed = pdf_page - 2
        if printed == 256:
            pages.append((pdf_page, f"{printed}\nUNIT\n10\nEFFECT OF X-RAYS\nKey unit competence: Analyze X-rays."))
        else:
            pages.append((pdf_page, f"{printed}\nPhysics content on printed page {printed}."))

    units = detect_units(pages)
    assert units[258] == (10, "Unit 10: Effect of x-rays")


def test_read_pdf_resets_pages_on_mid_doc_failure_and_recovers_per_page_extract_error(monkeypatch, tmp_path):
    import pdfplumber

    pdf_path = tmp_path / "two_pages.pdf"
    _make_sample_pdf(pdf_path)

    class _GoodPage1:
        def extract_text(self):
            return "Page 1 text before error."

        def extract_tables(self):
            return [[["Isotope", "Half-life"], ["C-14", "5730 y"]]]

    class _BadIterPages:
        def __iter__(self):
            yield _GoodPage1()
            raise RuntimeError("mid-document stream failure")

    class _MidFailPdf:
        pages = _BadIterPages()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(pdfplumber, "open", lambda *_a, **_kw: _MidFailPdf())
    mid_fail_pages = read_pdf(pdf_path)
    assert [p for p, _ in mid_fail_pages] == [1, 2]
    assert "Radioactive decay" in mid_fail_pages[0][1]

    class _BrokenExtractPage2:
        def extract_text(self):
            raise ValueError("malformed page font")

        def extract_tables(self):
            return []

    class _PerPagePdf:
        pages = [_GoodPage1(), _BrokenExtractPage2()]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(pdfplumber, "open", lambda *_a, **_kw: _PerPagePdf())
    per_page_pages = read_pdf(pdf_path)
    assert [p for p, _ in per_page_pages] == [1, 2]
    assert "| Isotope | Half-life |" in per_page_pages[0][1]
    assert "2024-2025-NESA 031-Page 2 of 8" in per_page_pages[1][1]


def test_chunk_text_does_not_slice_markdown_table_in_overlap():
    table = (
        "| Isotope | Half-life |\n"
        "| --- | --- |\n"
        "| C-14 | 5730 y |\n"
        "| U-238 | 4.5e9 y |\n"
        "| K-40 | 1.25e9 y |"
    )
    short_next = (
        "Radioactive decay is exponential and follows a constant decay rate "
        "measured in becquerels for physics experiments."
    )
    chunks = chunk_text(f"{table}\n\n{short_next}", size=140, overlap=40)
    assert len(chunks) == 2
    assert "| K-40 | 1.25e9 y |" in chunks[0]
    assert "|" not in chunks[1]
    assert chunks[1].startswith("Radioactive decay")

    long_next = (
        "Radioactive nuclei emit alpha, beta, or gamma radiation spontaneously over time. "
        "The activity of a sample decreases exponentially with time according to its decay constant. "
        "Geiger counters measure counts per second accurately in laboratory demonstrations."
    )
    chunks_long = chunk_text(f"{table}\n\n{long_next}", size=140, overlap=40)
    assert len(chunks_long) >= 2
    assert "| K-40 | 1.25e9 y |" in chunks_long[0]
    assert "|" not in chunks_long[1]
    assert chunks_long[1].startswith("Radioactive nuclei")


def test_read_pdf_releases_each_page_to_keep_memory_low(monkeypatch, tmp_path):
    """pdfplumber garde chaque page analysée en mémoire : sans page.close(), le manuel S6 monte à ≈ 1,5 Go
    (mesuré), ce qui fait tomber un serveur gratuit de 512 Mo pendant /admin/ingest."""
    import pdfplumber

    from rag.ingest import read_pdf

    closed = []

    class FakePage:
        def __init__(self, n):
            self.n = n

        def extract_text(self):
            return f"Page {self.n} explains the half-life of radioactive nuclei in detail."

        def extract_tables(self):
            return []

        def close(self):
            closed.append(self.n)

    class FakePdf:
        pages = [FakePage(1), FakePage(2), FakePage(3)]

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(pdfplumber, "open", lambda path: FakePdf())
    pdf_path = tmp_path / "book.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")
    pages = read_pdf(pdf_path)
    assert [n for n, _ in pages] == [1, 2, 3]
    assert closed == [1, 2, 3]


def test_read_pdf_frees_pdfminer_cycles_after_each_file(monkeypatch, tmp_path):
    """Les objets pdfminer forment des cycles : sans ramasse-miettes après chaque PDF, l'indexation des 29 PDF
    monte à ≈ 536 Mo (mesuré) au lieu de ≈ 170 Mo, au-dessus des 512 Mo d'un serveur gratuit."""
    import gc

    import pdfplumber

    from rag.ingest import read_pdf

    calls = []
    monkeypatch.setattr(gc, "collect", lambda *a, **k: calls.append(1) or 0)

    class FakePdf:
        pages = []

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(pdfplumber, "open", lambda path: FakePdf())
    pdf_path = tmp_path / "empty.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")
    read_pdf(pdf_path)
    assert calls, "read_pdf doit libérer la mémoire à la fin de chaque fichier"


def test_read_pdf_recovers_identity_h_cids_without_tounicode():
    """Les polices Type0 sans ToUnicode (Cambria/Italic/SymbolMT) doivent être décodées au lieu d'être supprimées."""
    from pathlib import Path
    from rag.ingest import clean_text, read_pdf

    book = Path(__file__).resolve().parent.parent / "data" / "cours" / "REB_Physics_S6_Student_Book.pdf"
    if book.exists():
        pages = dict(read_pdf(book))
        assert all("(cid:" not in txt for txt in pages.values())
        p204 = clean_text(pages[204])
        assert "optical transmitters must be designed to be compact, efficient and reliable" in p204.lower()
        assert "Fig.6." in p204 and "Optical" in p204 and "Transmitter and receiver blocks" in p204
        # Italics digit offset check: PDF p.189 heading 6.1.1 (must be 6.1.1, not 2.5.5 or empty)
        assert "6.1.1" in clean_text(pages[189])
        # Calibri-Bold ligature title on p.323
        assert "Function of CT scan" in clean_text(pages[323])
        # SymbolMT equations & nuclear symbols
        assert "Δm" in clean_text(pages[156])
        assert "ℏ" in clean_text(pages[244])


def test_pdf_fonts_cmaps_handle_italic_digit_shift_and_mock_pages():
    """Vérifie parse_tounicode_cmap, le décalage Cambria-Italic et la réparation sûre sur page simulée."""
    from rag.pdf_fonts import parse_tounicode_cmap, repair_pdfplumber_page_chars, resolve_cid

    cmap_bytes = (
        b"1 begincodespacerange <0000> <ffff> endcodespacerange\n"
        b"2 beginbfchar <0003> <0020> <01e1> <002c> endbfchar\n"
        b"2 beginbfrange <0372> <037b> <0030> <0083> <0085> [<0061> <0062> <0063>] endbfrange\n"
    )
    parsed = parse_tounicode_cmap(cmap_bytes)
    assert parsed[3] == " "
    assert parsed[481] == ","
    assert parsed[882] == "0" and parsed[891] == "9"
    assert parsed[131] == "a" and parsed[133] == "c"

    pdf_maps = {"exact": {"Cambria": parsed}, "base": {"Cambria": parsed}}
    assert resolve_cid("HMEGOE+Cambria", 887, pdf_maps) == "5"
    assert resolve_cid("HMEONF+Cambria-Italic", 887, pdf_maps) == "1"
    assert resolve_cid("HMEONF+Cambria-Italic", 892, pdf_maps) == "6"
    assert resolve_cid("HMEONF+Cambria-Italic", 131, pdf_maps) == "a"
    assert resolve_cid("HMEKPF+SymbolMT", 39, pdf_maps) == "Δ"

    class _FakeCharPage:
        chars = [
            {"text": "(cid:145)", "fontname": "HMEGOE+Cambria"},
            {"text": "(cid:892)", "fontname": "HMEONF+Cambria-Italic"},
            {"text": "x", "fontname": "Cambria"},
        ]

    page = _FakeCharPage()
    repair_pdfplumber_page_chars(page, pdf_maps)
    assert [c["text"] for c in page.chars] == ["o", "6", "x"]
    repair_pdfplumber_page_chars(object(), pdf_maps)  # sans .chars : aucun crash
