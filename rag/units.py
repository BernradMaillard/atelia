"""Repère les chapitres d'un manuel (« UNIT 5: ATOMIC NUCLEI ... ») pour donner un thème à chaque page.

Méthode :
1. Le sommaire donne, pour chaque unité, son titre et sa page imprimée.
2. Les numéros imprimés en haut ou en bas des pages donnent la correspondance entre page imprimée et
   page du PDF (décalage simple, ou deux pages imprimées par page de PDF pour les livres en double page).
3. Chaque page du PDF reçoit l'unité qui commence le plus près avant elle.
Sans sommaire exploitable, on suit les titres d'unité dans l'ordre du livre.
"""
from __future__ import annotations

import re
from collections import Counter

HEADING = re.compile(r"^[^\S\n]*UNIT\s{0,3}(\d{1,2})\b[^\S\n]*[:.\-–]?[^\S\n]*([^\n]*)", re.IGNORECASE | re.MULTILINE)
ENDS_WITH_PAGE = re.compile(r"^(.*?)(?:[^\S\n]*(?:\.[^\S\n]*){2,}|[^\S\n]+)(\d{1,4})[^\S\n]*$")
SUB_ENTRY = re.compile(r"^\s*\d+\s*\.\s*\d")          # « 1.1 Introduction ... »
EDGE_NUMBER = re.compile(r"(?<![\d.,])(\d{1,3})(?![\d.,])")
STRAY = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def nice_title(raw: str) -> str:
    """« SOUND WAVES . . . » -> « Sound waves »."""
    text = re.sub(r"\(cid:\d+\)", " ", raw)
    text = re.sub(r"(?:\.[^\S\n]*){2,}.*$", "", text)
    text = re.sub(r"\s+", " ", text).strip(" .:-–")
    if text and text.upper() == text:
        text = text.capitalize()
    return text


def _heading_title(text: str, match: re.Match) -> str:
    """Extrait le titre d'une unité, y compris si le titre est placé sur la ligne suivante."""
    inline = nice_title(match.group(2))
    if inline:
        return inline
    for line in text[match.end():].splitlines()[:3]:
        candidate = line.strip()
        if not candidate:
            continue
        if SUB_ENTRY.match(candidate) or HEADING.match(candidate):
            return ""
        lower = candidate.lower()
        if lower.startswith("key unit competence") or len(candidate) > 120 or candidate.endswith("?"):
            return ""
        title = nice_title(candidate)
        if title and not title.isdigit():
            return title
        return ""
    return ""


def read_toc(pages: list[tuple[int, str]]) -> dict[int, tuple[str, int]]:
    """Unités du sommaire : {numéro: (titre, page imprimée)}."""
    toc: dict[int, tuple[str, int]] = {}
    for _, text in pages[:40]:  # le sommaire est au début du livre
        heads = list(HEADING.finditer(text))
        toc_page = len(heads) >= 2 or "content" in text.lower()
        for i, m in enumerate(heads):
            number = int(m.group(1))
            end = heads[i + 1].start() if i + 1 < len(heads) else min(len(text), m.end() + 400)
            lines = text[m.start(2):end].split("\n")[:2]
            title_parts, printed = [], None
            for j, line in enumerate(lines):
                if j > 0 and SUB_ENTRY.match(line):
                    break
                found = ENDS_WITH_PAGE.match(line.strip())
                if found:
                    title_parts.append(found.group(1))
                    printed = int(found.group(2))
                    break
                title_parts.append(line)
            title = nice_title(" ".join(title_parts))
            dotted = re.search(r"(?:\.[^\S\n]*){4,}", text[m.start(2):end].split("\n\n")[0][:300])
            if not toc_page and not dotted:
                continue  # titre d'unité dans le corps du livre, pas une ligne de sommaire
            if printed is not None and title and number not in toc:
                toc[number] = (title, printed)
    return toc


def page_model(pages: list[tuple[int, str]]):
    """Fonction page imprimée -> page du PDF, déduite des numéros en haut et en bas des pages."""
    simple, spread = Counter(), Counter()
    for page, text in pages:
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        for line in lines[:2] + lines[-2:]:
            if len(line) > 60 and not re.match(r"^\d{1,3}\b", line) and not re.search(r"\b\d{1,3}$", line):
                continue
            for m in EDGE_NUMBER.finditer(line):
                n = int(m.group(1))
                if 0 < n < 1000:
                    simple[page - n] += 1
                    spread[2 * page - n] += 1
    if not simple:
        return None
    (offset, votes_simple), = simple.most_common(1)
    (shift, votes_spread), = spread.most_common(1)
    if max(votes_simple, votes_spread) < max(5, len(pages) // 5):
        return None  # pas assez de numéros de page lisibles
    if votes_spread > votes_simple:
        return lambda printed: (printed + shift) // 2   # deux pages imprimées par page de PDF
    return lambda printed: printed + offset


def detect_units(pages: list[tuple[int | None, str]]) -> dict[int, tuple[int, str]]:
    """{page du PDF: (numéro d'unité, « Unit n: Titre »)} pour les pages qui appartiennent à une unité."""
    numbered = [(p, STRAY.sub(" ", t)) for p, t in pages if p is not None]
    if not numbered:
        return {}
    last_page = numbered[-1][0]
    toc = read_toc(numbered)
    result: dict[int, tuple[int, str]] = {}

    to_pdf = page_model(numbered) if len(toc) >= 2 else None
    if to_pdf:
        starts = []
        for n, (title, printed) in sorted(toc.items()):
            start = to_pdf(printed)
            if 1 <= start <= last_page and (not starts or start > starts[-1][0]):
                starts.append((start, n, title))
        # Une unité absente du sommaire peut être retrouvée par son titre dans le corps du livre.
        known = {n for _, n, _ in starts}
        for page, text in numbered:
            heads = list(HEADING.finditer(text))
            if len({int(m.group(1)) for m in heads}) >= 2:
                continue
            for m in heads:
                n = int(m.group(1))
                before = [st for st in starts if st[1] < n]
                after = [st for st in starts if st[1] > n]
                fits = (not before or before[-1][0] < page) and (not after or page < after[0][0])
                title = _heading_title(text, m)
                if n not in known and fits and title:
                    starts.append((page, n, title))
                    starts.sort()
                    known.add(n)
        if len(starts) >= 2:
            for page, _ in numbered:
                current = None
                for start, n, title in starts:
                    if start <= page:
                        current = (n, f"Unit {n}: {title}")
                    else:
                        break
                if current:
                    result[page] = current
            return result

    # Sans sommaire exploitable : on suit les titres d'unité dans l'ordre (une unité ne recule pas),
    # en ignorant les pages de sommaire (plusieurs unités sur la même page).
    current: tuple[int, str] | None = None
    for page, text in numbered:
        heads = list(HEADING.finditer(text))
        if len({int(m.group(1)) for m in heads}) >= 2 or "content" in text.lower()[:400]:
            continue
        for m in heads:
            n = int(m.group(1))
            if current is None or current[0] < n <= current[0] + 2:
                title = toc[n][0] if n in toc else _heading_title(text, m)
                current = (n, f"Unit {n}: {title}" if title else f"Unit {n}")
        if current:
            result[page] = current
    return result
