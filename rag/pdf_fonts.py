"""Récupère les tables CID -> Unicode des polices PDF Type0 sans ToUnicode.

Certains manuels REB et sujets NESA embarquent des polices Identity-H (Cambria,
Cambria-Italic, SymbolMT, EuclidSymbol, MT-Extra, Calibri-Bold) sans flux
/ToUnicode : pdfplumber renvoie alors « (cid:NNN) » et clean_text() les
supprimait. Ce module extrait les ToUnicode des polices sœurs du même PDF et
fournit des tables vérifiées de repli par famille de polices.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

# Tables vérifiées par famille exacte (prioritaires sur la famille de base :
# ex. Cambria-Italic/BoldItalic décalent les chiffres 0-9 de +4 : CID 886..895).
FALLBACK_EXACT: dict[str, dict[int, str]] = {
    "Cambria-Italic": {
        **{886 + i: str(i) for i in range(10)},
        980: "f",
    },
    "Cambria-BoldItalic": {
        **{886 + i: str(i) for i in range(10)},
        980: "f",
    },
    "Calibri-Bold": {
        3: " ",
        18: "C",
        38: "F",
        100: "T",
        258: "a",
        272: "c",
        296: "f",
        374: "n",
        381: "o",
        400: "s",
        415: "ti",
        437: "u",
    },
    "SymbolMT": {
        11: "(",
        12: ")",
        13: "*",
        14: "+",
        16: "−",
        32: "=",
        39: "Δ",
        47: "Λ",
        54: "Σ",
        68: "α",
        69: "β",
        72: "ε",
        73: "φ",
        74: "γ",
        77: "φ",
        79: "λ",
        80: "μ",
        81: "ν",
        83: "π",
        84: "θ",
        85: "ρ",
        87: "τ",
        88: "ν",
        90: "ω",
        99: "′",
        108: "↔",
        111: "→",
        114: "±",
        116: "≥",
        117: "×",
        127: "",
        152: "·",
        156: "⇔",
        159: "⇒",
        167: "(",
        168: "",
        169: "",
        170: "[",
        171: "",
        172: "",
        183: ")",
        184: "",
        185: "",
        186: "]",
        187: "",
        188: "",
    },
    "EuclidSymbol": {
        9: "(",
        10: ")",
        12: "+",
        14: "−",
        30: "=",
        37: "Δ",
        108: "→",
        113: "×",
        148: "⇔",
        157: "(",
        158: "",
        159: "",
        172: ")",
        173: "",
        174: "",
        182: "→",
        186: "⇒",
    },
    "EuclidSymbol-Italic": {
        66: "α",
        72: "γ",
        77: "λ",
        79: "ν",
        84: "σ",
    },
    "MT-Extra": {
        21: "≫",
        59: ">",
        61: "ℏ",
        66: "∓",
        68: "°",
        105: "",
    },
    "SimSun-GBK-EUC-H": {
        3: " ",
    },
}

FALLBACK_BASE: dict[str, dict[int, str]] = {
    "Cambria": {
        3: " ",
        **{4 + i: chr(ord("A") + i) for i in range(26)},
        **{131 + i: chr(ord("a") + i) for i in range(26)},
        37: "Å",
        218: "ö",
        420: "fi",
        481: ",",
        482: ";",
        483: ":",
        484: ".",
        486: "-",
        487: "-",
        494: "‘",
        495: "’",
        523: "(",
        524: ")",
        525: "(",
        573: "α",
        574: "β",
        576: "γ",
        578: "ε",
        581: "θ",
        585: "λ",
        586: "μ",
        587: "ν",
        594: "τ",
        **{882 + i: str(i) for i in range(10)},
        922: "₀",
        939: "−",
        947: "≈",
        976: "f",
        980: "f",
    },
    "Calibri": {
        3: " ",
        18: "C",
        38: "F",
        100: "T",
        258: "a",
        272: "c",
        296: "f",
        374: "n",
        381: "o",
        400: "s",
        415: "ti",
        437: "u",
    },
}

_BFCHAR_RE = re.compile(r"beginbfchar\s*(.*?)\s*endbfchar", re.S)
_BFRANGE_RE = re.compile(r"beginbfrange\s*(.*?)\s*endbfrange", re.S)
_HEX_PAIR_RE = re.compile(r"<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>")
_RANGE_ARR_RE = re.compile(r"<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>\s*\[(.*?)\]", re.S)
_RANGE_INC_RE = re.compile(r"<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>")
_HEX_TOKEN_RE = re.compile(r"<([0-9a-fA-F]+)>")
_ITALIC_SHIFT_CIDS = frozenset(range(882, 900))


def _decode_utf16_hex(hex_str: str) -> str:
    padded = hex_str if len(hex_str) % 2 == 0 else "0" + hex_str
    if len(padded) == 2:
        padded = "00" + padded
    try:
        return bytes.fromhex(padded).decode("utf-16-be", errors="ignore")
    except ValueError:
        return ""


def parse_tounicode_cmap(data: bytes) -> dict[int, str]:
    """Parse un flux PDF ToUnicode CMap (bfchar et bfrange)."""
    text = data.decode("latin1", errors="replace")
    mapping: dict[int, str] = {}

    for block in _BFCHAR_RE.findall(text):
        for src_hex, dst_hex in _HEX_PAIR_RE.findall(block):
            decoded = _decode_utf16_hex(dst_hex)
            if decoded:
                mapping[int(src_hex, 16)] = decoded

    for block in _BFRANGE_RE.findall(text):
        for start_hex, end_hex, arr_body in _RANGE_ARR_RE.findall(block):
            start_cid = int(start_hex, 16)
            end_cid = int(end_hex, 16)
            dst_hexes = _HEX_TOKEN_RE.findall(arr_body)
            for idx, dst_hex in enumerate(dst_hexes):
                cid = start_cid + idx
                if cid > end_cid:
                    break
                decoded = _decode_utf16_hex(dst_hex)
                if decoded:
                    mapping[cid] = decoded

        cleaned_block = _RANGE_ARR_RE.sub("", block)
        for start_hex, end_hex, dst_hex in _RANGE_INC_RE.findall(cleaned_block):
            start_cid = int(start_hex, 16)
            end_cid = int(end_hex, 16)
            base_code = int(dst_hex, 16)
            for idx, cid in enumerate(range(start_cid, end_cid + 1)):
                try:
                    mapping[cid] = chr(base_code + idx)
                except ValueError:
                    break

    return mapping


def _font_family_names(fontname: str) -> tuple[str, str]:
    family = (fontname or "").split("+", 1)[-1].strip()
    base = family.split("-", 1)[0].strip() if family else ""
    return family, base


def extract_pdf_font_cmaps(pdf_path: Path) -> dict[str, dict[str, dict[int, str]]]:
    """Collecte les ToUnicode CMap par famille exacte et famille de base dans un PDF."""
    exact: dict[str, dict[int, str]] = {}
    base: dict[str, dict[int, str]] = {}
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_path))
    except Exception:
        return {"exact": exact, "base": base}

    seen_refs: set[tuple[int, int]] = set()
    try:
        for page in reader.pages:
            res = page.get("/Resources")
            if not res:
                continue
            fonts = res.get("/Font")
            if not fonts:
                continue
            for val in fonts.values():
                ref = getattr(val, "indirect_reference", None)
                if ref is not None:
                    key = (ref.idnum, ref.generation)
                    if key in seen_refs:
                        continue
                    seen_refs.add(key)
                try:
                    obj = val.get_object()
                    if obj.get("/Subtype") != "/Type0" or "/ToUnicode" not in obj:
                        continue
                    family, base_name = _font_family_names(str(obj.get("/BaseFont", "")))
                    if not family:
                        continue
                    cmap = parse_tounicode_cmap(obj["/ToUnicode"].get_object().get_data())
                except Exception:
                    continue
                if not cmap:
                    continue
                exact.setdefault(family, {}).update(cmap)
                if base_name == family:
                    base.setdefault(base_name, {}).update(cmap)
    except Exception:
        pass
    return {"exact": exact, "base": base}


def resolve_cid(fontname: str, cid: int, pdf_maps: dict[str, Any] | None = None) -> str | None:
    """Résout un CID non décodé via les ToUnicode sœurs du PDF puis les tables de repli."""
    family, base_name = _font_family_names(fontname)
    exact_maps = (pdf_maps or {}).get("exact") or {}
    base_maps = (pdf_maps or {}).get("base") or {}

    if family in exact_maps and cid in exact_maps[family]:
        return exact_maps[family][cid]
    if family in FALLBACK_EXACT and cid in FALLBACK_EXACT[family]:
        return FALLBACK_EXACT[family][cid]

    is_cambria_italic = family in ("Cambria-Italic", "Cambria-BoldItalic")
    if not (is_cambria_italic and cid in _ITALIC_SHIFT_CIDS):
        if base_name in base_maps and cid in base_maps[base_name]:
            return base_maps[base_name][cid]
        if base_name in exact_maps and cid in exact_maps[base_name]:
            return exact_maps[base_name][cid]

    if base_name in FALLBACK_BASE and cid in FALLBACK_BASE[base_name]:
        return FALLBACK_BASE[base_name][cid]
    if base_name in FALLBACK_EXACT and cid in FALLBACK_EXACT[base_name]:
        return FALLBACK_EXACT[base_name][cid]
    return None


def repair_pdfplumber_page_chars(page: Any, pdf_maps: dict[str, Any] | None = None) -> None:
    """Remplace les jetons « (cid:NNN) » de page.chars avant extract_text()/extract_tables()."""
    try:
        chars = page.chars
    except Exception:
        return
    if not isinstance(chars, list):
        return
    for ch in chars:
        if not isinstance(ch, dict):
            continue
        text = ch.get("text")
        if not isinstance(text, str) or not (text.startswith("(cid:") and text.endswith(")")):
            continue
        try:
            cid = int(text[5:-1])
        except ValueError:
            continue
        resolved = resolve_cid(str(ch.get("fontname") or ""), cid, pdf_maps)
        if resolved is not None:
            ch["text"] = resolved
