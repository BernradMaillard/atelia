"""Lit les cours et anciens sujets, les découpe en passages et écrit l'index.

Usage : python -m rag.ingest

Rangez vos fichiers ainsi :
    data/cours/   -> supports de cours, manuels, fiches
    data/sujets/  -> anciens sujets d'examen et corrigés
Formats lus : .pdf (avec texte), .docx, .txt, .md
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from .config import get_settings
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
    return text.replace("ﬁ", "fi").replace("ﬂ", "fl")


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
        with pdfplumber.open(str(pdf_path)) as pdf:
            if page_number > len(pdf.pages):
                return []
            return _extract_tables_from_page(pdf.pages[page_number - 1])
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
    """Lit un PDF page par page via pdfplumber (tableaux + texte) avec repli PyMuPDF/pypdf."""
    fallback_state: dict = {}
    try:
        import pdfplumber
        plumber_pages: list[tuple[int | None, str]] = []
        with pdfplumber.open(str(path)) as pdf:
            for number, page in enumerate(pdf.pages, start=1):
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


def read_file(path: Path) -> list[tuple[int | None, str]]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return read_pdf(path)
    if suffix == ".docx":
        return read_docx(path)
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
    files = sorted(p for p in data_dir.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED)
    chunks = []
    for path in files:
        try:
            pages = read_file(path)
        except Exception as exc:  # un fichier illisible ne bloque pas les autres
            print(f"[ignoré] {path.name} : {exc}", file=sys.stderr)
            continue
        source = str(path.relative_to(data_dir)).replace("\\", "/")
        kind = doc_type(path, data_dir)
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
            for piece in chunk_text(text):
                empty = False
                found_section = detect_section(piece)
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
    return len(chunks)


def main() -> None:
    settings = get_settings()
    count = build_index(
        settings.data_dir,
        settings.index_path,
        settings.matiere,
        chapters_path=settings.chapters_path,
        offline_pack_path=settings.offline_pack_path,
        glossary_path=settings.glossary_path,
        max_offline_chapters=settings.offline_chapter_count,
    )
    print(f"Index écrit : {settings.index_path} ({count} passages)")


if __name__ == "__main__":
    main()
