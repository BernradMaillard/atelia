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


def read_pdf(path: Path) -> list[tuple[int | None, str]]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = []
    for number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        pages.append((number, text))
    return pages


def read_docx(path: Path) -> list[tuple[int | None, str]]:
    import docx  # python-docx

    document = docx.Document(str(path))
    text = "\n\n".join(p.text for p in document.paragraphs if p.text.strip())
    return [(None, text)]


def read_text(path: Path) -> list[tuple[int | None, str]]:
    return [(None, path.read_text(encoding="utf-8", errors="ignore"))]


def read_file(path: Path) -> list[tuple[int | None, str]]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return read_pdf(path)
    if suffix == ".docx":
        return read_docx(path)
    return read_text(path)


def clean_text(text: str) -> str:
    """Retire les caractères parasites laissés par les formules des PDF (codes de contrôle, symboles privés)."""
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ue000-\uf8ff\ufffd]", " ", text)
    return text.replace("ﬁ", "fi").replace("ﬂ", "fl")


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Découpe par paragraphes, en regroupant jusqu'à `size` caractères."""
    text = re.sub(r"[ \t]+", " ", clean_text(text))
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(paragraph) > size:
            # paragraphe trop long : on le coupe par phrases
            sentences = re.split(r"(?<=[.!?])\s+", paragraph)
            for sentence in sentences:
                if len(current) + len(sentence) + 1 > size and current:
                    chunks.append(current.strip())
                    current = current[-overlap:]
                current += " " + sentence
            continue
        if len(current) + len(paragraph) + 2 > size and current:
            chunks.append(current.strip())
            current = current[-overlap:]
        current += "\n\n" + paragraph
    if current.strip():
        chunks.append(current.strip())
    return [c for c in chunks if len(c) > 40]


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


def build_index(data_dir: Path, index_path: Path, matiere: str | None = None) -> int:
    """Découpe chaque document en passages, avec leurs métadonnées : matière, thème (unité du manuel) et page."""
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
        for page, text in pages:
            unit = units.get(page) if page is not None else None
            for piece in chunk_text(text):
                empty = False
                chunks.append({
                    "id": len(chunks),
                    "source": source,
                    "type": kind,
                    "matiere": matiere,
                    "unite": unit[0] if unit else None,
                    "theme": unit[1] if unit else None,
                    "page": page,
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
    count = build_index(settings.data_dir, settings.index_path, settings.matiere)
    print(f"Index écrit : {settings.index_path} ({count} passages)")


if __name__ == "__main__":
    main()
