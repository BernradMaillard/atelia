"""Tests for structured chapters, <10-chapter offline pack, teacher-guide exclusion, and pre-translation."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import rag.translate as rag_translate
from rag.config import ROOT
from rag.ingest import build_chapters_and_offline_pack, build_index
from rag.retriever import Retriever


def _make_unit_pdf(path: Path, unit_specs: list[tuple[int, str, str]]) -> None:
    """Create a minimal PDF with UNIT banners and section text for build_index integration tests."""
    objs = [
        "1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj",
    ]
    kids = []
    page_objs = []
    content_objs = []
    next_obj_id = 4
    font_obj_id = 3

    for unit_num, unit_title, body_lines in unit_specs:
        page_id = next_obj_id
        content_id = next_obj_id + 1
        next_obj_id += 2
        kids.append(f"{page_id} 0 R")
        escaped_lines = [line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for line in body_lines]
        stream_parts = [
            f"BT /F1 10 Tf 50 740 Td (UNIT {unit_num}: {unit_title}) Tj ET",
        ]
        y = 700
        for line in escaped_lines:
            stream_parts.append(f"BT /F1 10 Tf 50 {y} Td ({line}) Tj ET")
            y -= 20
        stream = "\n".join(stream_parts)
        page_objs.append(
            f"{page_id} 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_obj_id} 0 R >> >> /Contents {content_id} 0 R >> endobj"
        )
        content_objs.append(
            f"{content_id} 0 obj << /Length {len(stream)} >> stream\n{stream}\nendstream endobj"
        )

    objs.append(f"2 0 obj << /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >> endobj")
    objs.append("3 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj")
    for p_obj, c_obj in zip(page_objs, content_objs):
        objs.append(p_obj)
        objs.append(c_obj)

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


def _sample_chunks(total_units: int = 12) -> list[dict]:
    chunks = []
    cid = 0
    for u in range(1, total_units + 1):
        chunks.append({
            "id": cid,
            "source": "cours/REB_Physics_S6_Student_Book.pdf",
            "type": "cours",
            "matiere": "Physics",
            "unite": u,
            "theme": f"Unit {u}: Topic {u}",
            "section": f"{u}.1 Basics",
            "page": u * 10,
            "has_table": False,
            "text": f"{u}.1 Basics\nPhysics explanation for unit {u} with clear content and half-life concepts.",
        })
        cid += 1
        chunks.append({
            "id": cid,
            "source": "cours/REB_Physics_S6_Experiments_Guide.pdf",
            "type": "cours",
            "matiere": "Physics",
            "unite": u,
            "theme": f"Unit {u}: Topic {u}",
            "section": f"{u}.2 Experiment",
            "page": u * 2,
            "has_table": True,
            "text": f"{u}.2 Experiment\n| Trial | Value |\n| --- | --- |\n| 1 | {u * 3} |",
        })
        cid += 1
        chunks.append({
            "id": cid,
            "source": "cours/REB_Physics_S6_Teacher_Guide.pdf",
            "type": "cours",
            "matiere": "Physics",
            "unite": u,
            "theme": f"Unit {u}: Topic {u}",
            "section": None,
            "page": u * 5,
            "has_table": False,
            "text": f"ANSWER KEY: solution for unit {u} is 42.",
        })
        cid += 1
    chunks.append({
        "id": cid,
        "source": "sujets/NESA_S6_2025_Physics_II.pdf",
        "type": "sujets",
        "matiere": "Physics",
        "unite": None,
        "theme": None,
        "section": None,
        "page": 1,
        "has_table": False,
        "text": "Explain radioactive decay and define half-life.",
    })
    return chunks


def test_chapters_and_offline_pack_exclude_teacher_guide(tmp_path):
    chunks = _sample_chunks(12)
    chapters_p = tmp_path / "chapters.json"
    offline_p = tmp_path / "offline_pack.json"
    glossary_p = tmp_path / "glossaire.csv"
    glossary_p.write_text("en,rw,note\nhalf-life,igihe cyo kwigabanyamo kabiri,\n", encoding="utf-8")

    n_chap, n_off = build_chapters_and_offline_pack(chunks, chapters_p, offline_p, glossary_p, max_offline_chapters=8)
    assert n_chap == 12 and n_off == 8

    chap_data = json.loads(chapters_p.read_text(encoding="utf-8"))
    off_data = json.loads(offline_p.read_text(encoding="utf-8"))
    assert len(chap_data["chapters"]) == 12
    assert len(off_data["chapters"]) == 8
    assert len(off_data["chapters"]) < 10

    serialized = json.dumps(chap_data) + json.dumps(off_data)
    assert "ANSWER KEY" not in serialized and "Teacher_Guide" not in serialized

    first = chap_data["chapters"][0]
    assert set(first.keys()) >= {"unite", "theme", "source", "sections", "summary_en", "summary_rw", "flashcards"}
    assert first["unite"] == 1
    assert first["source"] == "cours/REB_Physics_S6_Student_Book.pdf"
    assert len(first["sections"]) == 2
    sec0, sec1 = first["sections"]
    assert set(sec0.keys()) >= {"id", "title", "page_start", "page_end", "content_en", "content_rw", "has_table"}
    assert sec0["has_table"] is False and sec1["has_table"] is True
    assert sec0["page_start"] == 10 and sec0["page_end"] == 10
    assert sec1["page_start"] == 2 and sec1["page_end"] == 2
    assert first["flashcards"]
    assert set(first["flashcards"][0].keys()) >= {"q_en", "a_en", "q_rw", "a_rw", "page"}

    assert set(off_data.keys()) >= {"chapters", "glossary", "offline_chunks", "needs_native_review"}
    assert off_data["glossary"] == [{"en": "half-life", "rw": "igihe cyo kwigabanyamo kabiri", "note": ""}]
    assert off_data["needs_native_review"] is True
    assert off_data["offline_chunks"]
    expected_chunk_keys = {"id", "source", "unite", "theme", "section", "page", "has_table", "text"}
    for c in off_data["offline_chunks"]:
        assert set(c.keys()) == expected_chunk_keys
        assert c["unite"] <= 8
        assert "teacher_guide" not in c["source"].lower()


def test_offline_pack_strictly_clamped_below_ten(tmp_path):
    chunks = _sample_chunks(12)
    glossary_p = tmp_path / "glossaire.csv"
    glossary_p.write_text("en,rw,note\nphoton,,\n", encoding="utf-8")

    n_chap, n_off = build_chapters_and_offline_pack(
        chunks,
        tmp_path / "chapters_hi.json",
        tmp_path / "offline_hi.json",
        glossary_p,
        max_offline_chapters=15,
    )
    assert n_chap == 12
    assert n_off == 9
    off_hi = json.loads((tmp_path / "offline_hi.json").read_text(encoding="utf-8"))
    assert len(off_hi["chapters"]) == 9 and len(off_hi["chapters"]) < 10

    _, n_off_lo = build_chapters_and_offline_pack(
        chunks,
        tmp_path / "chapters_lo.json",
        tmp_path / "offline_lo.json",
        glossary_p,
        max_offline_chapters=0,
    )
    assert n_off_lo == 1


def test_build_index_emits_chapters_and_offline_pack_with_translations(tmp_path):
    data_dir = tmp_path / "data"
    cours_dir = data_dir / "cours"
    translations_dir = data_dir / "translations"
    cours_dir.mkdir(parents=True)
    translations_dir.mkdir(parents=True)

    _make_unit_pdf(
        cours_dir / "REB_Physics_S6_Student_Book.pdf",
        [
            (1, "SOUND WAVES", ["1.1 Sound waves", "Sound waves travel through elastic media at measurable speed."]),
            (2, "LASERS", ["2.1 Stimulated emission", "A laser emits coherent monochromatic light via stimulated emission."]),
        ],
    )
    _make_unit_pdf(
        cours_dir / "REB_Physics_S6_Teacher_Guide.pdf",
        [
            (1, "SOUND WAVES", ["ANSWER KEY: teacher answer for sound waves speed question is 340 m/s."]),
            (2, "LASERS", ["ANSWER KEY: teacher answer for laser coherence question."]),
        ],
    )

    glossary_p = tmp_path / "glossaire.csv"
    glossary_p.write_text("en,rw,note\nlaser,,\n", encoding="utf-8")
    index_path = tmp_path / "index" / "chunks.json"

    # First build to generate chapters.json, then supply translations and rebuild
    build_index(data_dir, index_path, "Physics", glossary_path=glossary_p, max_offline_chapters=8)
    chap_path = index_path.parent / "chapters.json"
    off_path = index_path.parent / "offline_pack.json"
    assert chap_path.exists() and off_path.exists()

    chap_initial = json.loads(chap_path.read_text(encoding="utf-8"))
    assert len(chap_initial["chapters"]) == 2
    first_sec = chap_initial["chapters"][0]["sections"][0]

    (translations_dir / "offline_rw.json").write_text(
        json.dumps({
            "needs_native_review": True,
            "chapters": {
                "1": {
                    "summary_rw": "Incamake y'umutwe wa 1.",
                    "sections": {first_sec["id"]: {"content_rw": "Imiraba y'amajwi igenda mu bintu."}},
                    "flashcards": [{"q_rw": "Ikibazo 1?", "a_rw": "Igisubizo 1."}],
                }
            },
        }),
        encoding="utf-8",
    )

    count = build_index(data_dir, index_path, "Physics", glossary_path=glossary_p, max_offline_chapters=8)
    assert count >= 2
    full_chunks = json.loads(index_path.read_text(encoding="utf-8"))["chunks"]
    assert any("Teacher_Guide" in c["source"] for c in full_chunks)

    chap_updated = json.loads(chap_path.read_text(encoding="utf-8"))
    off_updated = json.loads(off_path.read_text(encoding="utf-8"))
    assert "ANSWER KEY" not in json.dumps(chap_updated)
    assert chap_updated["chapters"][0]["summary_rw"] == "Incamake y'umutwe wa 1."
    assert chap_updated["chapters"][0]["sections"][0]["content_rw"] == "Imiraba y'amajwi igenda mu bintu."
    assert chap_updated["chapters"][0]["flashcards"][0]["q_rw"] == "Ikibazo 1?"
    assert off_updated["chapters"][0]["summary_rw"] == "Incamake y'umutwe wa 1."
    assert off_updated["needs_native_review"] is True


def test_retriever_chapters_and_chapter_detail_teacher_gating(tmp_path):
    chunks = _sample_chunks(4)
    index_path = tmp_path / "chunks.json"
    index_path.write_text(json.dumps({"chunks": chunks}), encoding="utf-8")

    # 1. Fallback when chapters.json does not exist
    retriever_fallback = Retriever(index_path)
    student_chapters = retriever_fallback.chapters(include_teacher=False)
    assert len(student_chapters) == 4
    assert "ANSWER KEY" not in json.dumps(student_chapters)
    assert all("teacher_excerpts" not in ch for ch in student_chapters)

    detail_student = retriever_fallback.chapter_detail(2, include_teacher=False)
    assert detail_student is not None and detail_student["unite"] == 2
    assert "teacher_excerpts" not in detail_student
    assert retriever_fallback.chapter_detail(99) is None

    teacher_chapters = retriever_fallback.chapters(include_teacher=True)
    assert len(teacher_chapters) == 4
    assert all("teacher_excerpts" in ch and len(ch["teacher_excerpts"]) == 1 for ch in teacher_chapters)
    detail_teacher = retriever_fallback.chapter_detail(2, include_teacher=True)
    assert detail_teacher is not None
    assert "ANSWER KEY: solution for unit 2" in detail_teacher["teacher_excerpts"][0]["text"]

    # Ensure previous include_teacher=True did not mutate student view
    assert "teacher_excerpts" not in retriever_fallback.chapter_detail(2, include_teacher=False)

    # 2. Reading from generated chapters.json
    chapters_p = tmp_path / "chapters.json"
    offline_p = tmp_path / "offline_pack.json"
    glossary_p = tmp_path / "glossaire.csv"
    glossary_p.write_text("en,rw,note\n", encoding="utf-8")
    build_chapters_and_offline_pack(chunks, chapters_p, offline_p, glossary_p, max_offline_chapters=3)

    retriever_file = Retriever(index_path, chapters_path=chapters_p)
    assert len(retriever_file.chapters(include_teacher=False)) == 4
    assert "ANSWER KEY" not in json.dumps(retriever_file.chapters(include_teacher=False))
    t_detail = retriever_file.chapter_detail(3, include_teacher=True)
    assert t_detail is not None and len(t_detail["teacher_excerpts"]) == 1
    assert "solution for unit 3" in t_detail["teacher_excerpts"][0]["text"]


def test_pretranslate_offline_mock_resumable_and_clamped(tmp_path, monkeypatch):
    from scripts.pretranslate_offline import main as pretranslate_main

    chunks = _sample_chunks(11)
    chapters_p = tmp_path / "chapters.json"
    offline_p = tmp_path / "offline_pack.json"
    glossary_p = tmp_path / "glossaire.csv"
    glossary_p.write_text(
        "en,rw,note\nhalf-life,,keep english\nwavelength,uburebure bw'umuraba,\n",
        encoding="utf-8",
    )
    build_chapters_and_offline_pack(chunks, chapters_p, offline_p, glossary_p, max_offline_chapters=8)

    out_rw = tmp_path / "offline_rw.json"
    calls = {"count": 0}
    real_translate = rag_translate.translate

    def spy_translate(*args, **kwargs):
        calls["count"] += 1
        return real_translate(*args, **kwargs)

    monkeypatch.setattr("scripts.pretranslate_offline.translate.translate", spy_translate)

    rc = pretranslate_main([
        "--input", str(chapters_p),
        "--output", str(out_rw),
        "--glossary", str(glossary_p),
        "--max-chapters", "12",
        "--provider", "mock",
    ])
    assert rc == 0
    assert out_rw.exists()
    first_calls = calls["count"]
    assert first_calls > 0

    tr_data = json.loads(out_rw.read_text(encoding="utf-8"))
    assert tr_data["needs_native_review"] is True
    assert len(tr_data["chapters"]) == 9  # clamped < 10
    first_ch = tr_data["chapters"]["1"]
    sec_vals = list(first_ch["sections"].values())
    assert "half-life" in sec_vals[0]["content_rw"]  # protected blank-rw term kept lowercase

    # Second run without changes should reuse all entries and make 0 calls
    calls["count"] = 0
    rc2 = pretranslate_main([
        "--input", str(chapters_p),
        "--output", str(out_rw),
        "--glossary", str(glossary_p),
        "--max-chapters", "12",
        "--provider", "mock",
    ])
    assert rc2 == 0
    assert calls["count"] == 0

    # Rebuilding chapters + offline pack integrates all matching pre-translated RW fields
    build_chapters_and_offline_pack(
        chunks, chapters_p, offline_p, glossary_p, max_offline_chapters=8, translations_path=out_rw
    )
    off_matched = json.loads(offline_p.read_text(encoding="utf-8"))
    assert off_matched["needs_native_review"] is True
    assert off_matched["chapters"][0]["summary_rw"] is not None
    assert off_matched["chapters"][0]["sections"][0]["content_rw"] is not None
    assert off_matched["chapters"][0]["flashcards"][0]["q_rw"] is not None

    # Edit 1 section in chapters.json -> only that section is re-translated
    chap_json = json.loads(chapters_p.read_text(encoding="utf-8"))
    chap_json["chapters"][0]["sections"][0]["content_en"] = "Updated wavelength explanation for unit 1."
    chapters_p.write_text(json.dumps(chap_json), encoding="utf-8")

    calls["count"] = 0
    rc3 = pretranslate_main([
        "--input", str(chapters_p),
        "--output", str(out_rw),
        "--glossary", str(glossary_p),
        "--max-chapters", "12",
        "--provider", "mock",
    ])
    assert rc3 == 0
    assert calls["count"] == 1
    tr_updated = json.loads(out_rw.read_text(encoding="utf-8"))
    sec0_id = chap_json["chapters"][0]["sections"][0]["id"]
    assert "uburebure bw'umuraba" in tr_updated["chapters"]["1"]["sections"][sec0_id]["content_rw"]

    # Rebuilding with unedited chunks rejects stale hash on edited section, keeps matching ones
    build_chapters_and_offline_pack(
        chunks, chapters_p, offline_p, glossary_p, max_offline_chapters=8, translations_path=out_rw
    )
    off_stale = json.loads(offline_p.read_text(encoding="utf-8"))
    assert off_stale["chapters"][0]["sections"][0]["content_rw"] is None
    assert off_stale["chapters"][0]["sections"][1]["content_rw"] is not None

    # Force mode re-translates everything
    calls["count"] = 0
    rc4 = pretranslate_main([
        "--input", str(chapters_p),
        "--output", str(out_rw),
        "--glossary", str(glossary_p),
        "--max-chapters", "12",
        "--provider", "mock",
        "--force",
    ])
    assert rc4 == 0
    assert calls["count"] == first_calls


def test_pretranslate_offline_rejects_missing_or_invalid_input_without_wiping_output(tmp_path):
    from scripts.pretranslate_offline import main as pretranslate_main

    glossary_p = tmp_path / "glossaire.csv"
    glossary_p.write_text("en,rw,note\n", encoding="utf-8")
    out_rw = tmp_path / "offline_rw.json"
    sentinel = json.dumps({"needs_native_review": True, "chapters": {"1": {"summary_rw": "Keep me"}}})
    out_rw.write_text(sentinel, encoding="utf-8")

    missing_input = tmp_path / "does_not_exist.json"
    rc_missing = pretranslate_main([
        "--input", str(missing_input),
        "--output", str(out_rw),
        "--glossary", str(glossary_p),
        "--provider", "mock",
    ])
    assert rc_missing != 0
    assert out_rw.read_text(encoding="utf-8") == sentinel

    bad_json_input = tmp_path / "bad.json"
    bad_json_input.write_text("{not valid json", encoding="utf-8")
    rc_bad_json = pretranslate_main([
        "--input", str(bad_json_input),
        "--output", str(out_rw),
        "--glossary", str(glossary_p),
        "--provider", "mock",
    ])
    assert rc_bad_json != 0
    assert out_rw.read_text(encoding="utf-8") == sentinel

    bad_schema_input = tmp_path / "wrong_schema.json"
    bad_schema_input.write_text(json.dumps({"chapters": "not-a-list"}), encoding="utf-8")
    rc_bad_schema = pretranslate_main([
        "--input", str(bad_schema_input),
        "--output", str(out_rw),
        "--glossary", str(glossary_p),
        "--provider", "mock",
    ])
    assert rc_bad_schema != 0
    assert out_rw.read_text(encoding="utf-8") == sentinel


def test_pretranslate_block_splits_oversize_single_paragraph_within_limit(tmp_path, monkeypatch):
    from rag.config import Settings, get_settings
    from scripts.pretranslate_offline import MAX_BLOCK_CHARS, _translate_block

    seen_batches: list[str] = []

    def fake_translate(text: str, source: str, target: str, settings: Settings) -> str:
        seen_batches.append(text)
        return text.upper()

    monkeypatch.setattr("scripts.pretranslate_offline.translate.translate", fake_translate)
    base = get_settings()
    llm_settings = Settings(**{**base.__dict__, "translator": "llm"})

    # 1. Single paragraph with single '\n' newlines (no '\n\n') exceeding MAX_BLOCK_CHARS
    newline_para = "\n".join(f"Line {i}: physics wave behavior in elastic medium." for i in range(120))
    assert "\n\n" not in newline_para and len(newline_para) > MAX_BLOCK_CHARS
    seen_batches.clear()
    out_lines = _translate_block(newline_para, llm_settings)
    assert len(seen_batches) >= 2
    assert all(len(b) <= MAX_BLOCK_CHARS for b in seen_batches)
    assert "\n" in out_lines

    # 2. Single line > MAX_BLOCK_CHARS with sentence punctuation (no '\n' at all)
    single_line_sentences = " ".join(
        f"Sentence {i} explains radioactive decay and constant half-life." for i in range(90)
    )
    assert "\n" not in single_line_sentences and len(single_line_sentences) > MAX_BLOCK_CHARS
    seen_batches.clear()
    _translate_block(single_line_sentences, llm_settings)
    assert len(seen_batches) >= 2
    assert all(len(b) <= MAX_BLOCK_CHARS for b in seen_batches)

    # 3. Single unbroken string without spaces or punctuation > MAX_BLOCK_CHARS
    unbroken = "x" * (MAX_BLOCK_CHARS * 2 + 123)
    seen_batches.clear()
    out_unbroken = _translate_block(unbroken, llm_settings)
    assert len(seen_batches) == 3
    assert all(len(b) <= MAX_BLOCK_CHARS for b in seen_batches)
    assert len(out_unbroken) == len(unbroken)


def test_pretranslate_block_splits_mixed_oversize_token_without_recursion_error(monkeypatch):
    from rag.config import Settings, get_settings
    from scripts.pretranslate_offline import MAX_BLOCK_CHARS, _translate_block

    seen_batches: list[str] = []

    def fake_translate(text: str, source: str, target: str, settings: Settings) -> str:
        seen_batches.append(text)
        return text.upper()

    monkeypatch.setattr("scripts.pretranslate_offline.translate.translate", fake_translate)
    base = get_settings()
    llm_settings = Settings(**{**base.__dict__, "translator": "llm"})

    mixed = "prefix " + ("x" * (MAX_BLOCK_CHARS + 100)) + " suffix"
    out = _translate_block(mixed, llm_settings)
    assert len(seen_batches) >= 2
    assert all(len(b) <= MAX_BLOCK_CHARS for b in seen_batches)
    assert out == mixed.upper()


def test_glossaire_csv_schema_and_validation_notes():
    glossary_path = ROOT / "glossaire.csv"
    lines = [
        line for line in glossary_path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    rows = list(csv.DictReader(lines))
    assert rows
    by_en = {row["en"].strip().lower(): row for row in rows if row.get("en")}
    for protected_term in ("half-life", "decay constant", "isotope", "quark", "photon"):
        assert protected_term in by_en
        assert (by_en[protected_term]["rw"] or "").strip() == ""

    rw_entries = [row for row in rows if (row.get("rw") or "").strip()]
    assert len(rw_entries) >= 10
    assert all("à valider par enseignant natif" in (row.get("note") or "") for row in rw_entries)
