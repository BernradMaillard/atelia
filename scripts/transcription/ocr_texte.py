"""Texte dont l'encodage est cassé dans le PDF : on le relit par OCR (Tesseract)."""
from __future__ import annotations

import io
import re

import pymupdf

# caractères de contrôle, ou glyphes « grecs/latins étendus » qui remplacent des lettres
_CASSE = re.compile(r"[\x00-\x08\x0b-\x1f\x80-\x9f]|[ƀ-ɏʰ-˿Ͱ-Ϗϐ-Ͽ]")
_GREC_LEGIT = set("αβγδεθλμνπρστφχψωΔΘΛΣΦΨΩ")


def texte_casse(t: str) -> bool:
    mauvais = [c for c in _CASSE.findall(t) if c not in _GREC_LEGIT]
    return len(mauvais) >= 2 or any(ord(c) < 0x20 for c in mauvais)


def ocr_zone(page: pymupdf.Page, rect: pymupdf.Rect) -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError:
        return ""
    r = pymupdf.Rect(rect.x0 - 2, rect.y0 - 2, rect.x1 + 2, rect.y1 + 2)
    pix = page.get_pixmap(dpi=300, clip=r)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    txt = pytesseract.image_to_string(img, lang="eng", config="--psm 7")
    txt = re.sub(r"\s[|¦]\s", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()
