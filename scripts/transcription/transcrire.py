#!/usr/bin/env python3
"""
Transcription automatique d'un manuel PDF (REB) en Markdown, avec les images.

Pour chaque page :
  1. les figures (photos et dessins vectoriels) sont recadrées et enregistrées
     en image, puis insérées dans le texte à l'endroit où elles apparaissent ;
  2. les formules (polices MathType : Symbol, Times, Euclid, MT Extra...) sont
     regroupées en blocs et converties en LaTeX ($...$ ou $$...$$) ;
  3. le texte dont l'encodage est cassé dans le PDF est relu par OCR (Tesseract) ;
  4. les tableaux sont convertis en tableaux Markdown ;
  5. en-têtes et pieds de page répétés sont retirés, les paragraphes recollés,
     les titres (1.2, 1.2.3...) et les listes reconnus.

Sortie : un dossier par manuel, avec un fichier .md par unité, un fichier
complet, et le dossier images/. Chaque page commence par <!-- pdf-page: N -->,
le même repère que celui lu par rag/ingest.py.

Usage :
    python transcrire.py MANUEL.pdf [--out sortie] [--pages 40-60] [--sans-latex]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).parent))
from formules import FormuleOCR, detecter_decalage_symbol, linearise_spans  # noqa: E402
from decodage import Decodeur  # noqa: E402
from ocr_texte import ocr_zone, texte_casse  # noqa: E402

# Polices utilisées par MathType dans les manuels REB
CAR_DOUTEUX = re.compile(r"[\x00-\x08\x0b-\x1f\x80-\x9f\u0180-\u024f\u02b0-\u02ff\u0370-\u0385\u03d0-\u03ff]")
POLICES_MATH = ("SymbolMT", "Symbol", "TimesNewRoman", "TimesNewRomanPS", "EuclidSymbol",
                "EuclidExtra", "EuclidMathOne", "MT-Extra", "MTExtra", "CambriaMath")
MOT = re.compile(r"[A-Za-z]{4,}")


# ---------------------------------------------------------------- éléments
@dataclass
class Element:
    """Un morceau de page placé dans l'ordre de lecture."""
    kind: str                 # text | math | figure | table
    bbox: pymupdf.Rect
    text: str = ""
    size: float = 0.0
    bold: bool = False
    italic: bool = False
    display: bool = False     # formule centrée sur sa propre ligne
    spans: list = field(default_factory=list)

    @property
    def cy(self) -> float:
        return (self.bbox.y0 + self.bbox.y1) / 2


def est_police_math(span: dict) -> bool:
    f = span["font"].replace(" ", "")
    if not f.startswith(POLICES_MATH):
        return False
    # Times sert aussi au texte courant dans certains guides : un vrai mot = du texte
    if f.startswith("TimesNewRoman") and len(MOT.findall(span["text"])) >= 2:
        return False
    return True


def rect_span(s: dict) -> pymupdf.Rect:
    """Boîte fiable d'un span : certaines lignes du PDF ont des boîtes trop hautes."""
    x0, _, x1, _ = s["bbox"]
    base = s["origin"][1]
    return pymupdf.Rect(x0, base - s["size"] * 0.8, x1, base + s["size"] * 0.22)


# ---------------------------------------------------------------- figures
def zones_figures(page: pymupdf.Page, clip: pymupdf.Rect, spans_texte: list) -> list[pymupdf.Rect]:
    """Rectangles des figures : images matricielles et groupes de dessins vectoriels."""
    aire_page = clip.width * clip.height
    rects = []
    for info in page.get_image_info():
        r = pymupdf.Rect(info["bbox"]) & clip
        if r.is_empty or r.width < 25 or r.height < 25:
            continue
        if r.width * r.height > 0.6 * aire_page:      # fond de page décoratif
            continue
        rects.append(r)

    traits = []
    for d in page.get_drawings():
        r = pymupdf.Rect(d["rect"]) & clip
        if r.is_empty:
            continue
        if r.width > 0.85 * clip.width or r.height > 0.85 * clip.height:   # cadres de page
            continue
        if r.height < 2.5 and r.width < 120:            # barres de fraction
            continue
        traits.append(r)
    for groupe in fusionner(traits, marge=6):
        if groupe.width < 40 or groupe.height < 30:
            continue
        # un encadré coloré autour d'un paragraphe n'est pas une figure
        car = sum(len(s["text"].strip()) for s in spans_texte if rect_span(s) in groupe)
        if car / (groupe.width * groupe.height) > 0.002:
            continue
        rects.append(groupe)
    return [r for r in fusionner(rects, marge=4) if r.width * r.height < 0.9 * aire_page]


def fusionner(rects: list[pymupdf.Rect], marge: float) -> list[pymupdf.Rect]:
    """Regroupe les rectangles qui se touchent (à une marge près)."""
    groupes = [pymupdf.Rect(r) for r in rects]
    change = True
    while change:
        change = False
        out: list[pymupdf.Rect] = []
        for r in groupes:
            g = pymupdf.Rect(r.x0 - marge, r.y0 - marge, r.x1 + marge, r.y1 + marge)
            for o in out:
                if g.intersects(o):
                    o |= r
                    change = True
                    break
            else:
                out.append(pymupdf.Rect(r))
        groupes = out
    return groupes


# ---------------------------------------------------------------- formules
def zones_formules(spans_math: list[dict], barres: list[pymupdf.Rect]) -> list[list[dict]]:
    """Regroupe les morceaux d'une même formule (membres, indices, numérateur et
    dénominateur reliés par leur barre de fraction)."""
    items = [(rect_span(s), s) for s in spans_math] + [(r, None) for r in barres]
    n = len(items)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        ri, si = items[i]
        for j in range(i + 1, n):
            rj, sj = items[j]
            if si is not None and sj is not None:
                meme_ligne = abs(si["origin"][1] - sj["origin"][1]) < 0.4 * max(si["size"], sj["size"])
                dx, dy = (9, 1) if meme_ligne else (3, 2)
            else:                       # une barre de fraction touche ses deux membres
                dx, dy = 8, 4
            if pymupdf.Rect(ri.x0 - dx, ri.y0 - dy, ri.x1 + dx, ri.y1 + dy).intersects(rj):
                parent[find(i)] = find(j)
    groupes: dict[int, list[dict]] = {}
    for i, (_, s) in enumerate(items):
        if s is not None:
            groupes.setdefault(find(i), []).append(s)
    return list(groupes.values())


# ---------------------------------------------------------------- page
class Transcripteur:
    def __init__(self, pdf: Path, out: Path, latex: bool = True):
        self.doc = pymupdf.open(pdf)
        self.nom = pdf.stem
        self.out = out
        self.img_dir = out / "images"
        self.img_dir.mkdir(parents=True, exist_ok=True)
        self.formules = FormuleOCR(cache=out / ".cache_formules.json", actif=latex)
        self.stats = {"pages": 0, "figures": 0, "formules": 0, "formules_image": 0,
                      "ocr_texte": 0, "tableaux": 0}
        self.corps = self._taille_corps()
        detecter_decalage_symbol(self.doc)
        self.police_corps = self._police_corps()
        self.decodeur = Decodeur(self.doc)
        self.decodeur.preparer(self.doc, texte_casse)

    def _taille_corps(self) -> float:
        tailles: dict[float, int] = {}
        for p in self.doc.pages(0, min(self.doc.page_count, 60)):
            for b in p.get_text("dict")["blocks"]:
                for l in b.get("lines", []):
                    for s in l["spans"]:
                        k = round(s["size"])
                        tailles[k] = tailles.get(k, 0) + len(s["text"])
        return float(max(tailles, key=tailles.get)) if tailles else 11.0

    def _police_corps(self) -> str:
        polices: dict[str, int] = {}
        for p in self.doc.pages(0, min(self.doc.page_count, 60)):
            for b in p.get_text("dict")["blocks"]:
                for l in b.get("lines", []):
                    for s in l["spans"]:
                        polices[s["font"]] = polices.get(s["font"], 0) + len(s["text"])
        return max(polices, key=polices.get) if polices else ""

    # Une page PDF peut contenir deux pages imprimées côte à côte (guide de l'enseignant)
    def demi_pages(self, page: pymupdf.Page) -> list[pymupdf.Rect]:
        r = page.rect
        if r.width > 1.3 * r.height:
            mid = r.x0 + r.width / 2
            return [pymupdf.Rect(r.x0, r.y0, mid, r.y1), pymupdf.Rect(mid, r.y0, r.x1, r.y1)]
        return [r]

    def page(self, pno: int, clip: pymupdf.Rect, suffixe: str = "") -> tuple[list[Element], dict]:
        page = self.doc[pno]
        data = page.get_text("dict", clip=clip)
        spans = []
        for b in data["blocks"]:
            for l in b.get("lines", []):
                for s in l["spans"]:
                    if not est_police_math(s) and CAR_DOUTEUX.search(s["text"]):
                        vrai = self.decodeur.decoder(s["text"], s["font"])
                        if vrai is not None:
                            s["text"] = vrai
                            self.stats["decode"] = self.stats.get("decode", 0) + 1
                    garde = s["text"].strip() or (est_police_math(s) and "Symbol" in s["font"])
                    if garde and rect_span(s).intersects(clip):
                        spans.append(s)

        # 1. tableaux
        elements: list[Element] = []
        pris: list[pymupdf.Rect] = []
        try:
            tables = page.find_tables(clip=clip).tables
        except Exception:
            tables = []
        for t in tables:
            rows = self.cellules(t, spans)
            if len(rows) < 2 or max(len(r) for r in rows) < 2:
                continue
            md = tableau_md(rows)
            if md:
                tb = pymupdf.Rect(t.bbox)
                elements.append(Element("table", tb, md))
                pris.append(tb)
                self.stats["tableaux"] += 1

        # 2. figures
        libres = [s for s in spans if not any(rect_span(s) in r for r in pris)]
        for i, fr in enumerate(zones_figures(page, clip, libres)):
            if any(fr.intersects(t) and (fr & t).get_area() > 0.5 * fr.get_area() for t in pris):
                continue
            fichier = f"{self.nom}_p{pno + 1:03d}{suffixe}_fig{i + 1}.png"
            pix = page.get_pixmap(dpi=150, clip=fr)
            pix.save(self.img_dir / fichier)
            elements.append(Element("figure", fr, f"![Figure, page {pno + 1}](images/{fichier})"))
            pris.append(fr)
            self.stats["figures"] += 1

        # Les étiquettes à l'intérieur d'une figure font partie de l'image
        libres = [s for s in spans if not any(rect_span(s).intersects(r) and
                                              (rect_span(s) & r).get_area() > 0.6 * rect_span(s).get_area()
                                              for r in pris)]

        # 3. formules
        math = [s for s in libres if est_police_math(s)]
        texte = [s for s in libres if not est_police_math(s) and s["text"].strip()]
        barres = []
        for d in page.get_drawings():
            r = pymupdf.Rect(d["rect"])
            r = pymupdf.Rect(r.x0, r.y0 - 0.6, r.x1, r.y1 + 0.6)     # barre d'épaisseur nulle
            # barres de fraction et signes racine (dessinés en traits, pas en texte)
            if r.height < 45 and r.width < 200 and (r.width > 2 or r.height > 3) and r.intersects(clip) \
                    and not any(r.intersects(p) for p in pris):
                barres.append(r)
        lignes_brutes = lignes_de(texte, self.corps)
        pseudo = []
        for k, membres in enumerate(zones_formules(math, barres)):
            if not any(m["text"].strip() for m in membres):
                continue
            bb = pymupdf.Rect(rect_span(membres[0]))
            for m in membres[1:]:
                bb |= rect_span(m)
            grand = max(m["size"] for m in membres)
            bases = sorted(m["origin"][1] for m in membres if m["size"] >= 0.85 * grand)
            base = bases[len(bases) // 2]
            ligne_formule = base
            seule = not any(abs(l.cy - ligne_formule) < self.corps * 0.9 and l.text.strip()
                            and not NUM_EQ.fullmatch(l.text.strip())
                            for l in lignes_brutes)
            el = Element("math", bb, spans=membres,
                         display=seule and (bb.height > self.corps * 1.6 or bb.width > 70))
            el.text = self.convertir_formule(page, el, f"{self.nom}_p{pno + 1:03d}{suffixe}_eq{k + 1}.png")
            self.stats["formules"] += 1
            if el.display:
                elements.append(el)
            else:
                pseudo.append({"text": el.text, "font": "MATH", "size": grand, "flags": 0,
                               "origin": (bb.x0, base), "bbox": tuple(bb)})

        # 4. texte (avec OCR des passages dont l'encodage est cassé)
        for l in lignes_de(texte + pseudo, self.corps):
            if texte_casse(l.text):
                l.text = ocr_zone(page, l.bbox) or l.text
                self.stats["ocr_texte"] += 1
            elements.append(l)

        return elements, {"pno": pno, "clip": clip}

    def cellules(self, table, spans: list[dict]) -> list[list[str]]:
        """Texte des cellules reconstruit à partir des spans déjà décodés
        (l'extraction directe du tableau perd certains glyphes)."""
        lignes = []
        for row in table.rows:
            cells = []
            for cb in row.cells:
                if cb is None:
                    cells.append("")
                    continue
                r = pymupdf.Rect(cb)
                dedans = [s for s in spans if r.contains(pymupdf.Point(
                    (s["bbox"][0] + s["bbox"][2]) / 2, s["origin"][1] - s["size"] * 0.3))]
                texte = " ".join(l.text for l in lignes_de(dedans, self.corps)) if dedans else ""
                cells.append(texte)
            lignes.append(cells)
        return lignes

    def decoder_cellule(self, c):
        if c and CAR_DOUTEUX.search(c):
            for police in (self.police_corps, self.police_corps + "-Bold"):
                vrai = self.decodeur.decoder(c, police)
                if vrai is not None:
                    return vrai
        return c

    def convertir_formule(self, page, el: Element, nom_image: str) -> str:
        lin, sur = linearise_spans(el.spans)
        rangs = {round(s["origin"][1] / 3) for s in el.spans}
        simple = sur and len(rangs) <= 2 and el.bbox.height < self.corps * 1.5
        if simple:
            latex = lin
        else:
            pad = 3
            r = pymupdf.Rect(el.bbox.x0 - pad, el.bbox.y0 - pad, el.bbox.x1 + pad, el.bbox.y1 + pad)
            pix = page.get_pixmap(dpi=220, clip=r)
            chiffres = "".join(c for s in el.spans if "Symbol" not in s["font"] for c in s["text"] if c.isdigit())
            latex = self.formules.latex(pix.tobytes("png"), nb_glyphes=sum(len(s["text"]) for s in el.spans),
                                        chiffres=chiffres)
            if latex is None:          # OCR peu fiable : on garde l'image exacte
                pix.save(self.img_dir / nom_image)
                self.stats["formules_image"] += 1
                return f"![Formule : {lin}](images/{nom_image})"
        return f"$${latex}$$" if el.display else f"${latex}$"


SUB = str.maketrans("0123456789+-=()aeoxhklmnpstijruv", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜᵢⱼᵣᵤᵥ")
SUP = str.maketrans("0123456789+-=()n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ")
NUM_EQ = re.compile(r"\(?\s*\d+\s*\.\s*\d(\s*\d)*\s*\)?")


def _indice(t: str, table, signe: str) -> str:
    t = t.strip()
    conv = t.translate(table)
    if all(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+-=()" for c in conv):
        return conv
    return f"{signe}({t})" if len(t) > 1 else f"{signe}{t}"


def lignes_de(spans: list[dict], corps: float) -> list[Element]:
    """Regroupe les spans en lignes. Les petits caractères (indices, exposants) sont
    rattachés à la ligne qui les contient verticalement."""
    grands = [s for s in spans if s["size"] >= 0.8 * corps or s["font"] == "MATH"]
    petits = [s for s in spans if s not in grands]
    lignes: list[list[dict]] = []
    for s in sorted(grands, key=lambda s: (s["origin"][1], s["bbox"][0])):
        for l in lignes:
            tol = 0.65 if (s["font"] == "MATH" or l[0]["font"] == "MATH") else 0.35
            if abs(l[0]["origin"][1] - s["origin"][1]) < max(2.5, tol * l[0]["size"]):
                l.append(s)
                break
        else:
            lignes.append([s])
    for s in petits:
        cy = (s["bbox"][1] + s["bbox"][3]) / 2
        cible = None
        for l in lignes:
            b = l[0]["origin"][1]
            h = l[0]["size"]
            if b - h * 1.05 <= cy <= b + h * 0.35 and any(
                    x["bbox"][0] - 40 <= s["bbox"][0] <= x["bbox"][2] + 40 for x in l):
                cible = l
                break
        if cible is None:
            lignes.append([s])
        else:
            cible.append(s)

    out = []
    for l in lignes:
        l.sort(key=lambda s: s["bbox"][0])
        base = sorted(x["origin"][1] for x in l if x["size"] >= 0.8 * corps or x["font"] == "MATH")
        base = base[len(base) // 2] if base else l[0]["origin"][1]
        ref = max(x["size"] for x in l)
        txt = ""
        prev = None
        for s in l:
            t = s["text"].replace("\t", " ")
            if s["font"] != "MATH" and s["size"] < 0.8 * ref and t.strip():
                dy = s["origin"][1] - base
                if dy < -0.2 * ref:
                    t = _indice(t, SUP, "^")
                elif dy > 0.1 * ref:
                    t = _indice(t, SUB, "_")
            if prev is not None:
                gap = s["bbox"][0] - prev["bbox"][2]
                if (gap > 0.18 * s["size"] or s["font"] == "MATH" or prev["font"] == "MATH") \
                        and not txt.endswith(" ") and not t.startswith(" "):
                    txt += " "
            txt += t
            prev = s
        boite = lambda x: pymupdf.Rect(x["bbox"]) if x["font"] == "MATH" else rect_span(x)
        bb = boite(l[0])
        for s in l[1:]:
            bb |= boite(s)
        vrais = [x for x in l if x["font"] != "MATH" and x["text"].strip()]
        principal = max(vrais or l, key=lambda s: len(s["text"]))
        gras = bool(vrais) and all(("Bold" in x["font"] or x["flags"] & 16) for x in vrais)
        ital = bool(vrais) and all(("Italic" in x["font"] or "-It" in x["font"] or x["flags"] & 2) for x in vrais)
        out.append(Element("text", bb, re.sub(r"\s+", " ", txt).strip(), principal["size"], gras, ital))
    return out


def tableau_md(rows: list[list]) -> str:
    rows = [[re.sub(r"\s+", " ", (c or "")).strip().replace("|", "\\|") for c in r] for r in rows]
    rows = [r for r in rows if any(r)]
    if len(rows) < 2:
        return ""
    n = max(len(r) for r in rows)
    rows = [r + [""] * (n - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * n]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


# ---------------------------------------------------------------- mise en forme
TITRE_3 = re.compile(r"^\d{1,2}\.\d{1,2}\.\d{1,2}\.?\s+\S")
TITRE_2 = re.compile(r"^\d{1,2}\.\d{1,2}\.?\s+[A-Za-z]")
PUCE = re.compile(r"^([•▪●■◦\-–]\s*)+")
NUMERO = re.compile(r"^(\(?[a-z0-9]{1,2}[\).]|\d{1,2}\.)\s+")


def ordonner(elements: list[Element], corps: float) -> list[list[Element]]:
    """Range les éléments en rangées (haut → bas), puis de gauche à droite."""
    rangs: list[list[Element]] = []
    for e in sorted(elements, key=lambda e: (e.bbox.y0, e.bbox.x0)):
        if e.kind in ("figure", "table") or e.display:
            rangs.append([e])
            continue
        for r in reversed(rangs[-3:]):
            if r[0].kind in ("figure", "table") or r[0].display:
                continue
            ref_cy = sum(x.cy for x in r) / len(r)
            if abs(ref_cy - e.cy) < 0.55 * corps:
                r.append(e)
                break
        else:
            rangs.append([e])
    for r in rangs:
        r.sort(key=lambda e: e.bbox.x0)
    rangs.sort(key=lambda r: min(e.bbox.y0 for e in r))
    return rangs


def rendre_page(rangs: list[list[Element]], corps: float, a_retirer: set[str]) -> str:
    blocs: list[str] = []
    para = ""
    bas_prec = None
    ital_prec = False

    def fermer():
        nonlocal para
        if para.strip():
            blocs.append(para.strip())
        para = ""

    for r in rangs:
        if r[0].kind in ("figure", "table") or r[0].display:
            fermer()
            blocs.append(r[0].text)
            bas_prec = r[0].bbox.y1
            continue
        ligne = " ".join(e.text for e in r if e.text).strip()
        ligne = re.sub(r"\s+([,.;:)])", r"\1", ligne)
        ligne = re.sub(r"[\ufffd\x00-\x08]+", " ", ligne)            # points de conduite illisibles
        ligne = re.sub(r"(\s*\.){4,}\s*", " … ", ligne).strip()
        if not ligne or norm(ligne) in a_retirer:
            continue
        if NUM_EQ.fullmatch(ligne.strip("*")) and blocs and blocs[-1].startswith(("$$", "![Formule")) and not para:
            blocs[-1] += " " + ligne          # numéro de l'équation à côté de la formule
            continue
        haut = min(e.bbox.y0 for e in r)
        textes = [e for e in r if e.kind == "text"]
        gras = bool(textes) and all(e.bold for e in textes)
        grand = bool(textes) and max(e.size for e in textes) > corps * 1.12
        ecart = (haut - bas_prec) if bas_prec is not None else 99
        bas_prec = max(e.bbox.y1 for e in r)

        titre = None
        if (gras or grand) and len(ligne) < 110:
            if TITRE_3.match(ligne):
                titre = "### " + ligne
            elif TITRE_2.match(ligne):
                titre = "## " + ligne
            elif re.match(r"^(UNIT|Unit)\s*:?\s*\d+", ligne):
                titre = None
            else:
                titre = f"**{ligne.rstrip(':')}**" + (":" if ligne.endswith(":") else "")
        if titre:
            fermer()
            blocs.append(titre)
            continue
        if PUCE.match(ligne):
            fermer()
            para = "- " + PUCE.sub("", ligne)
            continue
        if NUMERO.match(ligne) and ecart > 0.15 * corps:
            fermer()
            para = ligne
            continue
        italique = bool(textes) and all(e.italic for e in textes)
        legende = re.match(r"^(Fig\.?|Figure|Table)\s*\d", ligne)
        if legende or ecart > 0.75 * corps or (italique != ital_prec and para):
            fermer()
        ital_prec = italique
        if legende or (italique and len(ligne) < 200):
            ligne_aff = ligne
        else:
            ligne_aff = ligne
        ligne = ligne_aff
        if para.endswith("-") and ligne[:1].islower():
            para = para[:-1] + ligne
        else:
            para = (para + " " + ligne) if para else ligne
    fermer()
    return "\n\n".join(blocs)


def norm(t: str) -> str:
    """Forme normalisée d'une ligne d'en-tête/pied de page (numéros de page ignorés)."""
    t = re.sub(r"\d+", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip(" -|·")


# ---------------------------------------------------------------- unités
def detecter_unite(page: pymupdf.Page, clip: pymupdf.Rect) -> tuple[int, str] | None:
    """Page d'ouverture d'unité : « UNIT n » en grand, suivi du titre de l'unité."""
    spans = [s for b in page.get_text("dict", clip=clip)["blocks"] for l in b.get("lines", [])
             for s in l["spans"] if s["text"].strip()]
    grands = [s for s in spans if s["size"] >= 15]
    txt = " ".join(s["text"].strip() for s in grands)
    m = re.search(r"\bUNIT\s*:?\s*(\d{1,2})\b", txt, re.I)
    if not m:
        num = [s for s in grands if re.fullmatch(r"\d{1,2}", s["text"].strip()) and s["size"] >= 35]
        if any(re.fullmatch(r"unit\s*:?", s["text"].strip(), re.I) for s in grands) and num:
            m = re.match(r"(\d+)", num[0]["text"].strip())
    if not m:
        return None
    morceaux = []
    titres_grands = [s for s in spans if 17 <= s["size"] < 35 and re.search(r"[A-Za-z]{3}", s["text"])
                     and not re.fullmatch(r"\s*UNIT\s*:?\s*\d*\s*", s["text"], re.I)]
    seuil = 17 if titres_grands else 13
    for s in spans:
        t = s["text"].strip()
        if not (seuil <= s["size"] < 35) or not re.search(r"[A-Za-z]{3}", t):
            continue
        t = re.sub(r"^\s*UNIT\s*:?\s*\d*\s*", "", t, flags=re.I).strip(" :.")
        if t and t.isupper() or (t and s["size"] >= 17):
            morceaux.append(t)
    titre = re.sub(r"\s+", " ", " ".join(morceaux)).strip(" .:")
    return int(m.group(1)), titre.title() if titre else ""


TITRES_CONNUS: dict[int, str] = {}


def slug(t: str) -> str:
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-")
    return t[:60]


# ---------------------------------------------------------------- programme
def transcrire(pdf: Path, out: Path, pages: range | None, latex: bool) -> dict:
    t = Transcripteur(pdf, out, latex)
    doc = t.doc
    pages = pages or range(doc.page_count)

    # en-têtes / pieds de page répétés (le numéro de page varie : on le neutralise)
    compte: dict[str, int] = {}
    for pno in pages:
        p = doc[pno]
        for clip in t.demi_pages(p):
            h = clip.height
            for b in p.get_text("dict", clip=clip)["blocks"]:
                for l in b.get("lines", []):
                    y = l["bbox"][1]
                    if y < clip.y0 + 0.08 * h or y > clip.y1 - 0.08 * h:
                        k = norm("".join(s["text"] for s in l["spans"]))
                        compte[k] = compte.get(k, 0) + 1
    a_retirer = {k for k, n in compte.items() if n >= 4 or re.fullmatch(r"[ivxlc ]{0,6}", k)}

    morceaux: list[tuple[int, str, tuple[int, str] | None]] = []
    for pno in pages:
        p = doc[pno]
        for i, clip in enumerate(t.demi_pages(p)):
            suffixe = "" if len(t.demi_pages(p)) == 1 else "ab"[i]
            elements, _ = t.page(pno, clip, suffixe)
            md = rendre_page(ordonner(elements, t.corps), t.corps, a_retirer)
            morceaux.append((pno + 1, md, detecter_unite(p, clip)))
            t.stats["pages"] += 1
        if (pno + 1) % 20 == 0:
            print(f"  {t.nom} : page {pno + 1}/{doc.page_count}", flush=True)
            t.formules.sauver()
    t.formules.sauver()

    # écriture : un fichier par unité + le manuel complet
    unites: list[tuple[str, list[str]]] = [("00-Introduction", ["# Introduction"])]
    complet = [f"# {t.nom.replace('_', ' ')}"]
    for num_page, md, unite in morceaux:
        if unite:
            n, titre = unite
            titre = titre or TITRES_CONNUS.get(n, "")      # titre lu dans un autre manuel
            if titre:
                TITRES_CONNUS.setdefault(n, titre)
            nom = f"Unit-{n:02d}" + (f"_{slug(titre)}" if titre else "")
            unites.append((nom, [f"# Unit {n}: {titre}" if titre else f"# Unit {n}"]))
        bloc = f"<!-- pdf-page: {num_page} -->\n\n{md}".rstrip()
        unites[-1][1].append(bloc)
        complet.append(bloc)
    for ancien in out.glob("*.md"):
        ancien.unlink()
    for nom, blocs in unites:
        (out / f"{nom}.md").write_text("\n\n".join(blocs) + "\n", encoding="utf-8")
    (out / f"{t.nom}.md").write_text("\n\n".join(complet) + "\n", encoding="utf-8")
    t.stats["unites"] = len(unites) - 1
    (out / "rapport.json").write_text(json.dumps(t.stats, indent=2, ensure_ascii=False), encoding="utf-8")
    return t.stats


def plage(txt: str | None) -> range | None:
    if not txt:
        return None
    a, _, b = txt.partition("-")
    return range(int(a) - 1, int(b or a))


def main() -> None:
    ap = argparse.ArgumentParser(description="PDF de manuel → Markdown + images")
    ap.add_argument("pdf", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=Path("sortie_markdown"))
    ap.add_argument("--pages", help="ex. 40-60 (numéros de page du PDF)")
    ap.add_argument("--sans-latex", action="store_true",
                    help="ne pas lancer l'OCR de formules : les formules complexes restent en image")
    a = ap.parse_args()
    for pdf in a.pdf:
        dest = a.out / pdf.stem.replace("REB_", "").replace("Physics_S6_", "")
        print(f"→ {pdf.name} → {dest}", flush=True)
        stats = transcrire(pdf, dest, plage(a.pages), latex=not a.sans_latex)
        print("  ", stats, flush=True)


if __name__ == "__main__":
    main()
