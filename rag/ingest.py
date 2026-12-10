"""Lit les cours et anciens sujets, les découpe en passages et écrit l'index.

Usage : python -m rag.ingest

Rangez vos fichiers ainsi :
    data/cours/   -> supports de cours, manuels, fiches
    data/sujets/  -> anciens sujets d'examen et corrigés
Formats lus : .pdf (avec texte), .docx, .txt, .md
"""
from __future__ import annotations

import csv
import gc
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .config import ROOT, get_settings
from .pdf_fonts import extract_pdf_font_cmaps, repair_pdfplumber_page_chars
from .units import detect_units

SUPPORTED = {".pdf", ".docx", ".txt", ".md"}
CHUNK_SIZE = 900      # caractères par passage, environ 200 à 250 tokens
CHUNK_OVERLAP = 150   # chevauchement pour ne pas couper une idée en deux

_MD_TABLE_RE = re.compile(r"^\s*\|.+\|\s*\n\s*\|\s*---", re.MULTILINE)
_NESA_FOOTER_LINE_RE = re.compile(
    r"^(?:\d{4}\s*-\s*\d{4}\s*-\s*)?nesa\b.*page\s+\d+\s+of\s+\d+.*$|^page\s+\d+(?:\s+of\s+\d+)?$",
    re.IGNORECASE,
)
_SECTION_NUM_RE = re.compile(
    r"^(?:#{1,6}\s+)?(\d{1,2}\.\d{1,2}(?:\.\d{1,2})?\.?\s+([A-Z][A-Za-z0-9\-]*)\b[^\n]{0,100})$"
)
_SECTION_MD_RE = re.compile(r"^#{1,4}\s+([^\n]{3,100})$")
_TOC_DOTS_RE = re.compile(r"(?:\.{3,}|…{2,})\s*\d+\s*$")
_UNIT_TOKENS = {"V", "A", "W", "J", "N", "C", "T", "F", "H", "K", "S", "Hz", "Pa", "Wb", "Bq", "Gy", "Sv", "eV", "keV", "MeV", "GeV"}


def clean_text(text: str) -> str:
    """Retire les caractères parasites laissés par les formules des PDF (codes de contrôle, symboles privés, CID)."""
    text = re.sub(r"\(cid:\d+\)", " ", text)
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ue000-\uf8ff\ufffd]", " ", text)
    return text.replace("\u00a0", " ").replace("ﬁ", "fi").replace("ﬂ", "fl")


def _normalize_cell(cell: str | None) -> str:
    cleaned = clean_text(cell or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned.replace("|", "\\|")


def _clean_table_grid(rows: list[list[str | None]]) -> list[list[str]]:
    """Normalise les cellules et retire les lignes et colonnes entièrement vides."""
    if not rows:
        return []
    cleaned_rows = [[_normalize_cell(cell) for cell in row] for row in rows if row]
    cleaned_rows = [row for row in cleaned_rows if any(row)]
    if not cleaned_rows:
        return []
    width = max(len(row) for row in cleaned_rows)
    padded = [row + [""] * (width - len(row)) for row in cleaned_rows]
    non_empty_cols = [col for col in range(width) if any(row[col] for row in padded)]
    if not non_empty_cols:
        return []
    return [[row[col] for col in non_empty_cols] for row in padded]


def format_table_markdown(rows: list[list[str | None]]) -> str:
    """Convertit une grille extraite d'un PDF en tableau Markdown, ou '' si la grille est vide."""
    trimmed = _clean_table_grid(rows)
    if len(trimmed) < 2 or not trimmed[0]:
        return ""
    header = "| " + " | ".join(trimmed[0]) + " |"
    separator = "| " + " | ".join(["---"] * len(trimmed[0])) + " |"
    body = ["| " + " | ".join(row) + " |" for row in trimmed[1:]]
    return "\n".join([header, separator, *body])


def _is_meaningful_table(rows: list[list[str | None]]) -> bool:
    """Écarte les cadres décoratifs ou boîtes de mise en page détectés à tort comme tableaux."""
    trimmed = _clean_table_grid(rows)
    if len(trimmed) < 2 or len(trimmed[0]) < 2:
        return False
    multi_cell_rows = sum(1 for row in trimmed if sum(1 for cell in row if cell) >= 2)
    return multi_cell_rows >= 2


def _extract_tables_from_page(page) -> list[str]:
    try:
        raw_tables = page.extract_tables() or []
    except Exception:
        return []
    tables: list[str] = []
    for rows in raw_tables:
        if _is_meaningful_table(rows):
            md = format_table_markdown(rows)
            if md:
                tables.append(md)
    return tables


def extract_tables_markdown(pdf_path: Path, page_number: int) -> list[str]:
    """Extrait les tableaux d'une page PDF (1-indexée) au format Markdown."""
    if page_number < 1:
        return []
    try:
        import pdfplumber
    except ImportError:
        return []
    try:
        font_maps = extract_pdf_font_cmaps(pdf_path)
        with pdfplumber.open(str(pdf_path)) as pdf:
            if page_number > len(pdf.pages):
                return []
            page = pdf.pages[page_number - 1]
            repair_pdfplumber_page_chars(page, font_maps)
            return _extract_tables_from_page(page)
    except Exception:
        return []


def _extract_fallback_page_text(path: Path, page_index: int, state: dict) -> str:
    """Extrait le texte d'une page via PyMuPDF (optionnel) puis pypdf si pdfplumber est vide."""
    if "fitz_doc" not in state:
        try:
            import fitz  # type: ignore[import-not-found]
            state["fitz_doc"] = fitz.open(str(path))
        except Exception:
            state["fitz_doc"] = None
    fitz_doc = state["fitz_doc"]
    if fitz_doc is not None and page_index < len(fitz_doc):
        try:
            text = fitz_doc[page_index].get_text("text") or ""
            if clean_text(text).strip():
                return text
        except Exception:
            pass

    if "pypdf_reader" not in state:
        try:
            from pypdf import PdfReader
            state["pypdf_reader"] = PdfReader(str(path))
        except Exception:
            state["pypdf_reader"] = None
    reader = state["pypdf_reader"]
    if reader is not None and page_index < len(reader.pages):
        try:
            return reader.pages[page_index].extract_text() or ""
        except Exception:
            return ""
    return ""


def read_pdf(path: Path) -> list[tuple[int | None, str]]:
    """Lit un PDF page par page via pdfplumber (tableaux + texte) avec repli PyMuPDF/pypdf.

    Les objets de pdfminer forment des cycles de références : on les libère à la fin de chaque fichier, sinon
    l'indexation des 29 PDF monte à ≈ 536 Mo au lieu de ≈ 170 Mo (mesuré), trop pour un serveur de 512 Mo."""
    try:
        return _read_pdf_pages(path)
    finally:
        gc.collect()


def _read_pdf_pages(path: Path) -> list[tuple[int | None, str]]:
    """Lecture effective d'un PDF (voir read_pdf)."""
    fallback_state: dict = {}
    try:
        import pdfplumber
        font_maps = extract_pdf_font_cmaps(path)
        plumber_pages: list[tuple[int | None, str]] = []
        with pdfplumber.open(str(path)) as pdf:
            for number, page in enumerate(pdf.pages, start=1):
                try:
                    repair_pdfplumber_page_chars(page, font_maps)
                    try:
                        text = page.extract_text() or ""
                    except Exception:
                        text = ""
                    if not clean_text(text).strip():
                        text = _extract_fallback_page_text(path, number - 1, fallback_state)
                    tables = _extract_tables_from_page(page)
                    if tables:
                        table_block = "\n\n".join(tables)
                        text = f"{text.rstrip()}\n\n{table_block}" if text.strip() else table_block
                    plumber_pages.append((number, text))
                finally:
                    # pdfplumber garde chaque page analysée en cache : sans close(), le manuel S6 seul monte à ≈ 1,5 Go
                    # (mesuré) ; avec close(), ≈ 60 Mo. Indispensable pour /admin/ingest sur un serveur de 512 Mo.
                    close = getattr(page, "close", None)
                    if callable(close):
                        close()
        return plumber_pages
    except Exception:
        pass
    finally:
        fitz_doc = fallback_state.get("fitz_doc")
        if fitz_doc is not None:
            try:
                fitz_doc.close()
            except Exception:
                pass

    # Repli complet si pdfplumber est indisponible ou échoue en cours de lecture
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    fallback_pages: list[tuple[int | None, str]] = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        fallback_pages.append((number, text))
    return fallback_pages


def read_docx(path: Path) -> list[tuple[int | None, str]]:
    import docx  # python-docx

    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        rows = [[cell.text for cell in row.cells] for row in table.rows]
        if _is_meaningful_table(rows):
            md = format_table_markdown(rows)
            if md:
                parts.append(md)
    return [(None, "\n\n".join(parts))]


def read_text(path: Path) -> list[tuple[int | None, str]]:
    return [(None, path.read_text(encoding="utf-8", errors="ignore"))]


_PDF_PAGE_RE = re.compile(r"<!--\s*pdf-page:\s*(\d+)\s*-->")
_MD_UNIT_RE = re.compile(r"^#\s+Unit\s+(\d{1,2})\s*:?\s*(.*?)\s*$", re.IGNORECASE | re.MULTILINE)
_MD_IMAGE_RE = re.compile(r"\]\(images/([A-Za-z0-9_.-]+)\)")
# Manuels transcrits en Markdown (scripts/transcription) : un dossier par livre dans data/cours/
MD_BOOKS = ("Student_Book", "Teacher_Guide", "Experiments_Guide")


def read_markdown_pages(path: Path) -> tuple[list[tuple[int | None, str]], dict | None]:
    """Manuel transcrit en Markdown, un fichier par unité (« # Unit 1: Sound Waves »),
    avec un repère « <!-- pdf-page: N --> » au début de chaque page du PDF.

    Renvoie les pages (numéro de page du PDF, comme pour la lecture directe du PDF) et
    l'unité du fichier : {"unite": 1, "theme": "Unit 1: Sound Waves"}. Les images pointent
    vers /media/<livre>/<fichier>, servi par l'application."""
    raw = path.read_text(encoding="utf-8", errors="ignore")
    book = path.parent.name
    raw = _MD_IMAGE_RE.sub(lambda m: f"](/media/{book}/{m.group(1)})", raw)
    head = _MD_UNIT_RE.search(raw[:400])
    unit = None
    if head:
        n = int(head.group(1))
        titre = re.sub(r"(?<!^)\b(And|Of|In|The|On|To|For|A|An)\b", lambda m: m.group(1).lower(), head.group(2).strip())
        unit = {"unite": n, "theme": f"Unit {n}: {titre}" if titre else f"Unit {n}"}
    parts = _PDF_PAGE_RE.split(raw)
    if len(parts) < 3:
        return [(None, raw)], unit
    pages = []
    for i in range(1, len(parts) - 1, 2):
        body = parts[i + 1].strip()
        if body:
            pages.append((int(parts[i]), body))
    return pages, unit


_MD_SECTION_RE = re.compile(r"^(?:#{2,3}\s+)?(\d{1,2})((?:\.\d{1,2}){1,2})\.?\s*:?\s+([A-Za-z][^\n]{1,100})$")


def _nice_heading(title: str) -> str:
    title = re.sub(r"\s+", " ", title).strip(" .:-*")
    if title.upper() == title and any(c.isalpha() for c in title):
        title = title.capitalize()
    return title


def detect_md_section(text: str, unite: int | None) -> str | None:
    """Titre de section d'un manuel transcrit : « ## 1.4 Doppler effect » ou « ### 1.4.1 … ».
    Seuls les titres numérotés de l'unité du fichier comptent."""
    for line in (text or "").splitlines():
        m = _MD_SECTION_RE.match(line.strip())
        if m and (unite is None or int(m.group(1)) == unite) and not _TOC_DOTS_RE.search(line) and "…" not in line:
            return f"{m.group(1)}{m.group(2)} {_nice_heading(m.group(3))}"
    return None


def _md_pieces(text: str, unite: int | None) -> list[str]:
    """Découpe une page transcrite en commençant un nouveau passage à chaque titre de section,
    pour que chaque section (même courte) garde son titre."""
    blocks: list[list[str]] = [[]]
    for line in text.splitlines():
        m = _MD_SECTION_RE.match(line.strip())
        if m and (unite is None or int(m.group(1)) == unite) and any(x.strip() for x in blocks[-1]):
            blocks.append([])
        blocks[-1].append(line)
    pieces: list[str] = []
    for block in blocks:
        joined = "\n".join(block).strip()
        if joined:
            pieces.extend(chunk_text(joined))
    return pieces


def md_book_dir(path: Path) -> str | None:
    """Nom du livre si le fichier est une unité d'un manuel transcrit (data/cours/Student_Book/…)."""
    if path.suffix.lower() == ".md" and path.parent.name in MD_BOOKS:
        return path.parent.name
    return None


def book_source(path: Path, data_dir: Path) -> str:
    """Nom de la source citée. Les unités transcrites gardent le nom du PDF d'origine
    (cours/REB_Physics_S6_Student_Book.pdf) : mêmes citations, mêmes numéros de page."""
    book = md_book_dir(path)
    if book:
        settings = get_settings()
        folder = path.parent.parent.relative_to(data_dir).as_posix()
        return f"{folder}/REB_{settings.matiere}_{settings.niveau}_{book}.pdf"
    return str(path.relative_to(data_dir)).replace("\\", "/")


def files_to_index(data_dir: Path) -> list[Path]:
    """Fichiers à indexer. Quand un manuel existe en Markdown transcrit, son PDF est laissé de côté
    (le Markdown est plus propre : formules, symboles, figures)."""
    files = sorted(p for p in data_dir.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED)
    transcribed = {(p.parent.parent, p.parent.name) for p in files if md_book_dir(p)}
    keep = []
    for p in files:
        if p.suffix.lower() == ".pdf" and any(
            parent == p.parent and p.stem.endswith("_" + book) for parent, book in transcribed
        ):
            continue
        keep.append(p)
    return keep


def read_file(path: Path) -> list[tuple[int | None, str]]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return read_pdf(path)
    if suffix == ".docx":
        return read_docx(path)
    if suffix == ".md" and md_book_dir(path):
        return read_markdown_pages(path)[0]
    return read_text(path)


def has_markdown_table(text: str) -> bool:
    """Indique si le passage contient un tableau Markdown."""
    return bool(_MD_TABLE_RE.search(text or ""))


def is_noise_chunk(text: str) -> bool:
    """Rejette les passages faits de pointillés, tirets bas ou pieds de page sans contenu pédagogique."""
    stripped = clean_text(text or "").strip()
    if not stripped:
        return True
    meaningful_lines = [
        line.strip()
        for line in stripped.splitlines()
        if line.strip() and not _NESA_FOOTER_LINE_RE.match(line.strip())
    ]
    if not meaningful_lines:
        return True
    body = "\n".join(meaningful_lines)
    non_ws = re.sub(r"\s+", "", body)
    if not non_ws:
        return True
    words = re.findall(r"[^\W_]+", body, re.UNICODE)
    if has_markdown_table(body):
        cell_text = re.sub(r"[|\-]+", "", non_ws)
        if not cell_text or len(words) < 4:
            return True
        punct_ratio = sum(1 for ch in cell_text if not ch.isalnum()) / len(cell_text)
        return punct_ratio >= 0.60
    punct_ratio = sum(1 for ch in non_ws if not ch.isalnum()) / len(non_ws)
    return punct_ratio >= 0.60 or len(words) < 8


def detect_section(text: str) -> str | None:
    """Détecte un titre de section numéroté (« 5.2 Radioactive decay ») ou Markdown (« ## ... »)."""
    cleaned = clean_text(text or "")
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    for line in lines:
        if _TOC_DOTS_RE.search(line):
            continue
        match = _SECTION_NUM_RE.match(line)
        if match:
            first_word = match.group(2)
            if first_word in _UNIT_TOKENS:
                continue
            return re.sub(r"\s+", " ", match.group(1)).strip()
    for line in lines:
        if _TOC_DOTS_RE.search(line):
            continue
        match = _SECTION_MD_RE.match(line)
        if match:
            return re.sub(r"\s+", " ", match.group(1)).strip()
    return None


def _split_long_table(paragraph: str, size: int) -> list[str]:
    """Découpe un grand tableau Markdown par lignes en répétant l'en-tête sur chaque bloc."""
    lines = [line.strip() for line in paragraph.splitlines() if line.strip()]
    if len(lines) < 3 or not _MD_TABLE_RE.match("\n".join(lines[:2])):
        return [paragraph]
    header = "\n".join(lines[:2])
    blocks: list[str] = []
    current = header
    for row in lines[2:]:
        if len(current) + len(row) + 1 > size and current != header:
            blocks.append(current)
            current = f"{header}\n{row}"
        else:
            current += "\n" + row
    if current:
        blocks.append(current)
    return blocks


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Découpe par paragraphes, en regroupant jusqu'à `size` caractères et en filtrant le bruit."""
    text = re.sub(r"[ \t]+", " ", clean_text(text))
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(paragraph) > size:
            if has_markdown_table(paragraph):
                if current.strip():
                    chunks.append(current.strip())
                    current = ""
                chunks.extend(_split_long_table(paragraph, size))
                continue
            # paragraphe trop long : on le coupe par phrases
            sentences = re.split(r"(?<=[.!?])\s+", paragraph)
            for sentence in sentences:
                if len(current) + len(sentence) + 1 > size and current:
                    chunks.append(current.strip())
                    current = "" if has_markdown_table(current) else current[-overlap:]
                current += " " + sentence
            continue
        if len(current) + len(paragraph) + 2 > size and current:
            chunks.append(current.strip())
            current = "" if has_markdown_table(current) else current[-overlap:]
        current += "\n\n" + paragraph
    if current.strip():
        chunks.append(current.strip())

    kept: list[str] = []
    for piece in chunks:
        if len(piece) <= 40 or is_noise_chunk(piece):
            continue
        cleaned_piece = re.sub(r"[.…]{5,}", "...", piece)
        cleaned_piece = re.sub(r"_{5,}", "___", cleaned_piece)
        kept.append(cleaned_piece)
    return kept


def doc_type(path: Path, data_dir: Path) -> str:
    try:
        first = path.relative_to(data_dir).parts[0].lower()
    except (ValueError, IndexError):
        return "autre"
    if first.startswith("cours"):
        return "cours"
    if first.startswith("sujet"):
        return "sujets"
    return "autre"


_DEFINITION_TERM_RE = re.compile(
    r"^([A-Z][a-z]+(?:\s+[A-Za-z0-9\-]+){0,4})\s+(?:is defined as|refers to)\s+([^\n.]{10,200}\.)"
)
_IGNORED_DEF_TERMS = {"it", "this", "that", "there", "these", "those", "which", "what", "here"}
_COMPETENCE_RE = re.compile(
    r"key unit competence\s*:\s*([^\n]+(?:\n(?!(?:my goals\b|[A-Z][a-z]+:))[^\n]+)?)",
    re.IGNORECASE,
)


def is_teacher_source(source: str | None) -> bool:
    """Indique si la source correspond au guide de l'enseignant (exclu des vues élève/hors-ligne)."""
    return "teacher_guide" in (source or "").lower()


def text_sha256(text: str) -> str:
    """Empreinte SHA-256 stable utilisée pour invalider/réutiliser les pré-traductions."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def read_glossary_rows(glossary_path: Path) -> list[dict[str, str]]:
    """Lit glossaire.csv et renvoie [{"en": ..., "rw": ..., "note": ...}]."""
    path = Path(glossary_path)
    if not path.exists():
        return []
    lines = [
        line
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not lines:
        return []
    rows: list[dict[str, str]] = []
    for row in csv.DictReader(lines):
        en = (row.get("en") or "").strip()
        if en:
            rows.append({
                "en": en,
                "rw": (row.get("rw") or "").strip(),
                "note": (row.get("note") or "").strip(),
            })
    return rows


def _join_section_texts(texts: list[str]) -> str:
    """Fusionne les passages d'une section en supprimant un éventuel chevauchement exact."""
    acc = ""
    for raw in texts:
        piece = (raw or "").strip()
        if not piece:
            continue
        if not acc:
            acc = piece
            continue
        if not has_markdown_table(acc) and not has_markdown_table(piece):
            max_overlap = min(len(acc), len(piece), 220)
            merged = None
            for size in range(max_overlap, 24, -1):
                if acc.endswith(piece[:size]):
                    merged = acc + piece[size:]
                    break
            if merged is not None:
                acc = merged
                continue
        acc = f"{acc}\n\n{piece}"
    return acc


def _clean_sentences(text: str, section_title: str = "") -> list[str]:
    """Extrait les phrases lisibles d'un texte sans en-tête de section ni lignes de tableau."""
    lines = []
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("|") or line == section_title:
            continue
        lines.append(line)
    body = re.sub(r"\s+", " ", " ".join(lines)).strip()
    if not body:
        return []
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", body) if len(s.strip()) >= 15]


def _extract_summary_en(unit_chunks: list[dict], sections: list[dict]) -> str:
    """Construit un résumé court ancré dans les compétences et premiers passages de l'unité."""
    for chunk in unit_chunks:
        match = _COMPETENCE_RE.search(chunk.get("text") or "")
        if match:
            competence = re.sub(r"\s+", " ", match.group(1)).strip()
            competence = re.sub(r"\bmy goals\b.*$", "", competence, flags=re.IGNORECASE).strip()
            if competence:
                return competence[:450]
    collected: list[str] = []
    total = 0
    for sec in sections:
        for sentence in _clean_sentences(sec.get("content_en", ""), sec.get("title", "")):
            collected.append(sentence)
            total += len(sentence) + 1
            if len(collected) >= 3 or total >= 400:
                return " ".join(collected)[:450]
    if collected:
        return " ".join(collected)[:450]
    if sections:
        return re.sub(r"\s+", " ", sections[0].get("content_en", "")).strip()[:400]
    return ""


def _extract_flashcards(sections: list[dict], theme: str = "", max_cards: int = 5) -> list[dict]:
    """Génère des fiches Q&R ancrées dans les sections de l'unité (sans IA ni hallucination)."""
    cards: list[dict] = []
    for sec in sections:
        if len(cards) >= max_cards:
            break
        content = sec.get("content_en", "")
        title = sec.get("title", "this section")
        topic_label = f"{theme} ({title})" if theme and title in ("Overview", "Experiments & Activities") else title
        page = int(sec.get("page_start", 0) or 0)

        q_en: str | None = None
        a_en: str | None = None
        sentences = _clean_sentences(content, title)
        for sentence in sentences:
            def_match = _DEFINITION_TERM_RE.search(sentence)
            if def_match:
                term = def_match.group(1).strip(" :-")
                first_word = term.split()[0].lower() if term.split() else ""
                if 4 <= len(term) <= 45 and first_word not in _IGNORED_DEF_TERMS:
                    q_en = f"What is {term}?"
                    a_en = sentence[:320]
                    break
        if not q_en:
            if sentences:
                q_en = f"What are the key points of {topic_label}?"
                a_en = " ".join(sentences[:2])[:320]
            elif content.strip():
                q_en = f"What data or information is presented in {topic_label}?"
                a_en = re.sub(r"\s+", " ", content).strip()[:320]
        if q_en and a_en:
            cards.append({
                "q_en": q_en,
                "a_en": a_en,
                "q_rw": None,
                "a_rw": None,
                "page": page,
            })
    return cards


def _load_translations(translations_path: Path | None) -> dict:
    if not translations_path:
        return {}
    path = Path(translations_path)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _attach_translations(chapter: dict, tr_chapter: dict | None) -> None:
    """Attache les traductions RW pré-générées au chapitre si les empreintes concordent."""
    if not isinstance(tr_chapter, dict):
        return
    summary_rw = tr_chapter.get("summary_rw")
    if isinstance(summary_rw, str) and summary_rw.strip():
        expected = tr_chapter.get("summary_en_hash")
        if not expected or expected == text_sha256(chapter.get("summary_en", "")):
            chapter["summary_rw"] = summary_rw

    tr_sections = tr_chapter.get("sections") or {}
    if isinstance(tr_sections, dict):
        for sec in chapter.get("sections", []):
            entry = tr_sections.get(sec["id"])
            if isinstance(entry, str) and entry.strip():
                sec["content_rw"] = entry
            elif isinstance(entry, dict):
                content_rw = entry.get("content_rw")
                if isinstance(content_rw, str) and content_rw.strip():
                    expected = entry.get("content_en_hash")
                    if not expected or expected == text_sha256(sec.get("content_en", "")):
                        sec["content_rw"] = content_rw

    tr_cards = tr_chapter.get("flashcards") or []
    if isinstance(tr_cards, list):
        by_hash = {
            (card.get("q_en_hash"), card.get("a_en_hash")): card
            for card in tr_cards
            if isinstance(card, dict) and card.get("q_en_hash") and card.get("a_en_hash")
        }
        for idx, fc in enumerate(chapter.get("flashcards", [])):
            key = (text_sha256(fc.get("q_en", "")), text_sha256(fc.get("a_en", "")))
            match = by_hash.get(key)
            if match is None and idx < len(tr_cards) and isinstance(tr_cards[idx], dict):
                if "q_en_hash" not in tr_cards[idx]:
                    match = tr_cards[idx]
            if not match:
                continue
            if isinstance(match.get("q_rw"), str) and match["q_rw"].strip():
                fc["q_rw"] = match["q_rw"]
            if isinstance(match.get("a_rw"), str) and match["a_rw"].strip():
                fc["a_rw"] = match["a_rw"]


def _pick_primary(values: list[tuple[str, bool]], fallback: str) -> str:
    """Choisit la valeur la plus fréquente en priorisant Student_Book si disponible."""
    student_counts = Counter(val for val, is_student in values if is_student and val)
    if student_counts:
        return student_counts.most_common(1)[0][0]
    all_counts = Counter(val for val, _ in values if val)
    return all_counts.most_common(1)[0][0] if all_counts else fallback


def structure_chapters(chunks: list[dict], translations: dict | None = None) -> list[dict]:
    """Regroupe les passages de cours (hors Teacher_Guide) par unité et par section."""
    by_unit: dict[int, list[dict]] = {}
    for chunk in chunks:
        if chunk.get("type") != "cours" or is_teacher_source(chunk.get("source")):
            continue
        unite = chunk.get("unite")
        if unite is None:
            continue
        by_unit.setdefault(int(unite), []).append(chunk)

    tr_chapters = (translations or {}).get("chapters") or {}
    chapters: list[dict] = []
    for unite in sorted(by_unit):
        unit_chunks = sorted(
            by_unit[unite],
            key=lambda c: (
                0 if "student_book" in (c.get("source") or "").lower() else 1,
                c.get("source") or "",
                c.get("page") if c.get("page") is not None else 0,
                c.get("id") if c.get("id") is not None else 0,
            ),
        )
        theme = _pick_primary(
            [((c.get("theme") or "").strip(), "student_book" in (c.get("source") or "").lower()) for c in unit_chunks],
            f"Unit {unite}",
        )
        source = _pick_primary(
            [((c.get("source") or "").strip(), "student_book" in (c.get("source") or "").lower()) for c in unit_chunks],
            "",
        )

        grouped_sections: dict[tuple[str, str], list[dict]] = {}
        for chunk in unit_chunks:
            src = chunk.get("source") or ""
            sec_title = (chunk.get("section") or "").strip()
            if not sec_title:
                sec_title = detect_section(chunk.get("text", "")) or ""
            if not sec_title:
                sec_title = "Experiments & Activities" if "experiment" in src.lower() else "Overview"
            grouped_sections.setdefault((src, sec_title), []).append(chunk)

        sections: list[dict] = []
        for idx, ((_src, title), sec_chunks) in enumerate(grouped_sections.items(), start=1):
            pages = [int(c["page"]) for c in sec_chunks if c.get("page") is not None]
            sections.append({
                "id": f"u{unite}-s{idx}",
                "title": title,
                "page_start": min(pages) if pages else 0,
                "page_end": max(pages) if pages else 0,
                "content_en": _join_section_texts([c.get("text", "") for c in sec_chunks]),
                "content_rw": None,
                "has_table": any(
                    bool(c.get("has_table")) or has_markdown_table(c.get("text", ""))
                    for c in sec_chunks
                ),
            })

        chapter = {
            "unite": unite,
            "theme": theme,
            "source": source,
            "sections": sections,
            "summary_en": _extract_summary_en(unit_chunks, sections),
            "summary_rw": None,
            "flashcards": _extract_flashcards(sections, theme=theme),
        }
        tr_ch = tr_chapters.get(str(unite))
        if tr_ch is None:
            tr_ch = tr_chapters.get(unite)
        _attach_translations(chapter, tr_ch)
        chapters.append(chapter)
    return chapters


def build_chapters_and_offline_pack(
    chunks: list[dict],
    chapters_path: Path,
    offline_pack_path: Path,
    glossary_path: Path,
    max_offline_chapters: int = 8,
    translations_path: Path | None = None,
) -> tuple[int, int]:
    """Génère chapters.json et offline_pack.json (< 10 chapitres) en excluant Teacher_Guide."""
    clamped_max = min(max(1, int(max_offline_chapters)), 9)
    translations = _load_translations(translations_path)
    chapters = structure_chapters(chunks, translations=translations)

    chapters_out = Path(chapters_path)
    offline_out = Path(offline_pack_path)
    chapters_out.parent.mkdir(parents=True, exist_ok=True)
    offline_out.parent.mkdir(parents=True, exist_ok=True)

    chapters_out.write_text(
        json.dumps({"chapters": chapters}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )

    offline_chapters = chapters[:clamped_max]
    selected_unites = {ch["unite"] for ch in offline_chapters}
    offline_chunks = [
        {
            "id": c.get("id"),
            "source": c.get("source", ""),
            "unite": int(c["unite"]),
            "theme": c.get("theme"),
            "section": c.get("section"),
            "page": c.get("page"),
            "has_table": bool(c.get("has_table") or has_markdown_table(c.get("text", ""))),
            "text": c.get("text", ""),
        }
        for c in chunks
        if c.get("type") == "cours"
        and not is_teacher_source(c.get("source"))
        and c.get("unite") is not None
        and int(c["unite"]) in selected_unites
    ]
    glossary = read_glossary_rows(Path(glossary_path)) if glossary_path else []
    if translations:
        needs_native_review = bool(translations.get("needs_native_review", True))
    else:
        needs_native_review = any(bool(g.get("rw")) for g in glossary)

    offline_out.write_text(
        json.dumps(
            {
                "chapters": offline_chapters,
                "glossary": glossary,
                "offline_chunks": offline_chunks,
                "needs_native_review": needs_native_review,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    return len(chapters), len(offline_chapters)


def build_index(
    data_dir: Path,
    index_path: Path,
    matiere: str | None = None,
    *,
    chapters_path: Path | None = None,
    offline_pack_path: Path | None = None,
    glossary_path: Path | None = None,
    max_offline_chapters: int = 8,
    translations_path: Path | None = None,
) -> int:
    """Découpe chaque document en passages, avec leurs métadonnées : matière, thème, section, page et tableaux."""
    files = files_to_index(data_dir)
    chunks = []
    for path in files:
        try:
            pages = read_file(path)
        except Exception as exc:  # un fichier illisible ne bloque pas les autres
            print(f"[ignoré] {path.name} : {exc}", file=sys.stderr)
            continue
        source = book_source(path, data_dir)
        kind = doc_type(path, data_dir)
        md_unit = read_markdown_pages(path)[1] if md_book_dir(path) else None
        if md_unit:
            units = {page: (md_unit["unite"], md_unit["theme"]) for page, _ in pages if page is not None}
        else:
            units = detect_units(pages) if kind == "cours" else {}
        empty = True
        current_section: str | None = None
        last_unite: int | None = None
        for page, text in pages:
            unit = units.get(page) if page is not None else None
            unite = unit[0] if unit else None
            theme = unit[1] if unit else None
            if unite != last_unite:
                current_section = None
                last_unite = unite
            for piece in (_md_pieces(text, unite) if md_unit else chunk_text(text)):
                empty = False
                found_section = detect_md_section(piece, unite) if md_unit else detect_section(piece)
                if found_section:
                    current_section = found_section
                chunks.append({
                    "id": len(chunks),
                    "source": source,
                    "type": kind,
                    "matiere": matiere,
                    "unite": unite,
                    "theme": theme,
                    "section": current_section,
                    "page": page,
                    "has_table": has_markdown_table(piece),
                    "text": piece,
                })
        if empty:
            print(f"[vide] {source} : aucun texte extrait (PDF scanné ? passez-le d'abord à l'OCR)", file=sys.stderr)
    index_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "files": len(files),
        "chunks": chunks,
    }
    index_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    resolved_chapters = chapters_path or (index_path.parent / "chapters.json")
    resolved_offline = offline_pack_path or (index_path.parent / "offline_pack.json")
    resolved_glossary = glossary_path or (ROOT / "glossaire.csv")
    resolved_translations = translations_path or (data_dir / "translations" / "offline_rw.json")
    build_chapters_and_offline_pack(
        chunks,
        resolved_chapters,
        resolved_offline,
        resolved_glossary,
        max_offline_chapters=max_offline_chapters,
        translations_path=resolved_translations,
    )
    return len(chunks)


def main() -> None:
    settings = get_settings()
    translations_path = settings.data_dir / "translations" / "offline_rw.json"
    count = build_index(
        settings.data_dir,
        settings.index_path,
        settings.matiere,
        chapters_path=settings.chapters_path,
        offline_pack_path=settings.offline_pack_path,
        glossary_path=settings.glossary_path,
        max_offline_chapters=settings.offline_chapter_count,
        translations_path=translations_path,
    )
    print(
        f"Index écrit : {settings.index_path} ({count} passages) ; "
        f"chapitres : {settings.chapters_path} ; pack hors-ligne : {settings.offline_pack_path}"
    )


if __name__ == "__main__":
    main()
