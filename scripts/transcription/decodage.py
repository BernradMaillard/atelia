"""Texte à l'encodage cassé : décodage par les tables ToUnicode du PDF.

Dans ces manuels, certaines copies d'une même police (Cambria...) n'ont pas de
table ToUnicode : le PDF donne alors les numéros de glyphes au lieu des lettres
(« \\x10\\x83\\x90\\x9b » au lieu de « Many »). Les autres copies de la même police
ont, elles, une table complète. On réunit toutes ces tables par nom de police et
on s'en sert pour retrouver le vrai texte, sans OCR.
"""
from __future__ import annotations

import re

import pymupdf

_CHAR = re.compile(rb"beginbfchar(.*?)endbfchar", re.S)
_RANGE = re.compile(rb"beginbfrange(.*?)endbfrange", re.S)
_HEX2 = re.compile(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>")
_HEX3 = re.compile(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>")


def _hex_texte(h: bytes) -> str:
    return bytes.fromhex(h.decode()).decode("utf-16-be", "replace")


def _lire_cmap(flux: bytes) -> dict[int, str]:
    table: dict[int, str] = {}
    for bloc in _CHAR.findall(flux):
        for a, b in _HEX2.findall(bloc):
            table[int(a, 16)] = _hex_texte(b)
    for bloc in _RANGE.findall(flux):
        for a, b, c in _HEX3.findall(bloc):
            debut, fin, cible = int(a, 16), int(b, 16), _hex_texte(c)
            if not cible or fin - debut > 5000:
                continue
            for i in range(fin - debut + 1):
                table[debut + i] = cible[:-1] + chr(ord(cible[-1]) + i)
    return table


class Decodeur:
    def __init__(self, doc: pymupdf.Document):
        self.tables: dict[str, dict[int, str]] = {}
        vus = set()
        for pno in range(doc.page_count):
            for xref, _, typ, nom, _, enc, *_ in doc.get_page_fonts(pno):
                if xref in vus or enc != "Identity-H":
                    continue
                vus.add(xref)
                obj = doc.xref_object(xref)
                m = re.search(r"/ToUnicode (\d+) 0 R", obj)
                if not m:
                    continue
                try:
                    table = _lire_cmap(doc.xref_stream(int(m.group(1))))
                except Exception:
                    continue
                base = nom.split("+", 1)[-1]
                self.tables.setdefault(base, {}).update(table)
        # les styles d'une même famille (Cambria, Cambria-Italic...) partagent la
        # même disposition des glyphes : on complète chaque style par les autres
        familles: dict[str, dict[int, str]] = {}
        for base, t in self.tables.items():
            familles.setdefault(base.split("-")[0], {}).update(t)
        self.familles = familles
        self.appris: dict[str, dict[int, str]] = {}

    def table(self, police: str) -> dict[int, str]:
        """Tables ToUnicode de la famille (lettres communes à tous les styles), puis
        celle du style, puis les glyphes appris pour CE style (les chiffres et
        symboles n'ont pas la même place d'un style à l'autre)."""
        t = dict(self.table_lettres(police))
        t.update(self.tables.get(police, {}))
        t.update(self.appris.get(police, {}))
        return t

    def preparer(self, doc: pymupdf.Document, est_casse) -> None:
        """Repère les glyphes inconnus des passages cassés et tente de les lire."""
        codes: dict[str, set[int]] = {}
        for p in doc:
            for b in p.get_text("dict")["blocks"]:
                for l in b.get("lines", []):
                    for s in l["spans"]:
                        if est_casse(s["text"]) or any(0x180 <= ord(c) < 0x400 for c in s["text"]):
                            propre = dict(self.tables.get(s["font"], {}))
                            # chiffres, ponctuation, grec : à apprendre pour ce style précis
                            manque = {ord(c) for c in s["text"]
                                      if ord(c) not in propre and (ord(c) >= 0x180 or ord(c) < 0x20 or 0x80 <= ord(c) < 0xA0)
                                      and ord(c) not in self.table_lettres(s["font"])}
                            if manque:
                                codes.setdefault(s["font"], set()).update(manque)
        completer_par_rendu(self, doc, codes)

    def table_lettres(self, police: str) -> dict[int, str]:
        """Entrées ToUnicode de la famille qui sont des lettres (même place dans tous les styles)."""
        famille = police.split("-")[0]
        t = {}
        for nom, tb in self.tables.items():
            if nom.split("-")[0] == famille:
                t.update({k: v for k, v in tb.items() if v.isalpha() and v.isascii()})
        return t

    def decoder(self, texte: str, police: str) -> str | None:
        """Texte réel, ou None si des glyphes restent inconnus.

        Deux cas : tout le passage est en numéros de glyphes (présence de
        caractères de contrôle), ou seuls quelques glyphes (ligatures fi, fl...)
        sont mal codés au milieu d'un texte correct."""
        table = self.table(police)
        if not table:
            return None
        bizarre = lambda c: (ord(c) < 0x20 and c not in "\t\n\r") or 0x80 <= ord(c) < 0xA0
        tout_glyphes = any(bizarre(c) for c in texte)
        code = lambda c: bizarre(c) or 0x180 <= ord(c) < 0x400
        mots = [m for m in re.split(r"[ \t\n]+", texte) if m]      # pas str.split : \x85 est un « espace »
        propres = [m for m in mots if re.search(r"[A-Za-z]{2}", m) and not any(code(c) for c in m)]
        if tout_glyphes and propres and len(mots) > 1:
            # texte mélangé (cellule de tableau) : on ne décode que les mots codés en glyphes
            morceaux = re.split(r"([ \t\n]+)", texte)
            res = []
            for m in morceaux:
                if m.strip() and any(code(c) for c in m):
                    d = self.decoder(m + "\x01", police)
                    if d is None:
                        return None
                    res.append(d[:-1])
                else:
                    res.append(m)
            return "".join(res)
        out = []
        inconnus = 0
        for c in texte:
            if (not tout_glyphes and ord(c) < 0x80) or c in "\n\r":
                out.append(c)
                continue
            r = table.get(ord(c))
            if c == "\x01":
                r = "?"
            if r is None:
                if c == " ":
                    r = " "
                else:
                    inconnus += 1
                    r = "?"
            out.append(r)
        if inconnus > max(0, len(texte) // 25):
            return None
        return "".join(out)


# ------------------------------------------------------------------ glyphes inconnus
def completer_par_rendu(dec: "Decodeur", doc: pymupdf.Document, codes: dict[str, set[int]]) -> int:
    """Glyphes absents de toute table : on dessine le glyphe à partir de la police
    intégrée au PDF, entre deux lettres connues (« n?n »), et on le lit par OCR."""
    try:
        import freetype
        import numpy as np
        import pytesseract
        from PIL import Image
    except ImportError:
        return 0
    import os
    import tempfile

    trouves = 0
    tampons: dict[str, list[bytes]] = {}
    vus = set()
    for pno in range(doc.page_count):
        for xref, _, _, nom, _, enc, *_ in doc.get_page_fonts(pno):
            if xref in vus or enc != "Identity-H":
                continue
            vus.add(xref)
            try:
                buf = doc.extract_font(xref)[3]
            except Exception:
                continue
            if buf:
                tampons.setdefault(nom.split("+", 1)[-1], []).append(buf)

    for police, gids in codes.items():
        # chaque copie de la police ne contient que les glyphes qu'elle utilise
        bufs = tampons.get(police, []) + [b for p, l in tampons.items()
                                          if p.split("-")[0] == police.split("-")[0] and p != police for b in l]
        if not bufs:
            continue
        table = dec.appris.setdefault(police, {})
        connus = dec.table(police)
        inverse = {v: k for k, v in connus.items()}
        gid_n = inverse.get("n", ord("n") + 0x22)
        faces = []
        for buf in bufs[:40]:
            f = tempfile.NamedTemporaryFile(suffix=".ttf", delete=False)
            f.write(buf)
            f.close()
            try:
                face = freetype.Face(f.name)
                face.set_pixel_sizes(0, 72)
                faces.append(face)
            except Exception:
                pass
            finally:
                os.unlink(f.name)

        def dessine(face, g):
            face.load_glyph(g, freetype.FT_LOAD_RENDER)
            bm = face.glyph.bitmap
            if not (bm.rows and bm.width):
                return None
            return (np.array(bm.buffer, dtype=np.uint8).reshape(bm.rows, bm.width),
                    face.glyph.bitmap_left, face.glyph.bitmap_top, face.glyph.advance.x >> 6)

        for g in sorted(gids):
            if g in table:
                continue
            for face in faces:
                try:
                    cible, n = dessine(face, g), dessine(face, gid_n)
                except Exception:
                    continue
                if cible is None or n is None:
                    continue
                img = Image.new("L", (3 * 90 + 80, 170), 255)
                x = 30
                for a, left, top, adv in (n, cible, n):
                    img.paste(Image.fromarray(255 - a), (x + left, 120 - top))
                    x += max(adv, a.shape[1] + left) + 4
                lu = pytesseract.image_to_string(img, config="--psm 7").strip()
                ocr = lu[1:-1] if (len(lu) >= 3 and lu[0] in "nr" and lu[-1] in "nr") else ""
                # 1 et 6 sont souvent lus i et o entre deux n : on relit le glyphe seul
                seul = Image.new("L", (cible[0].shape[1] + 80, 170), 255)
                seul.paste(Image.fromarray(255 - cible[0]), (40 + cible[1], 120 - cible[2]))
                lu_seul = pytesseract.image_to_string(seul, config="--psm 10").strip()
                if len(lu_seul) == 1 and lu_seul.isdigit() and (not ocr or len(ocr) > 1 or ocr in "ilIoOsSzZbgq|&B"):
                    ocr = lu_seul
                # une lettre latine a déjà son propre glyphe : si l'OCR la propose pour
                # un autre glyphe, c'est une lettre grecque ou un symbole qui lui ressemble
                deja = ocr.isalpha() and ocr in dec.table_lettres(police).values()
                choix = forme_la_plus_proche(cible[0], ocr, "Italic" in police, force=deja)
                if choix:
                    table[g] = choix
                    trouves += 1
                break
    return trouves


# ------------------------------------------------------------------ comparaison de formes
GRECS = "αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΦΨΩ"
# lettres grecques que l'OCR anglais lit comme une lettre latine
SOSIES = {"u": "μ", "v": "ν", "y": "γ", "p": "ρ", "a": "α", "B": "β", "e": "ε", "t": "τ",
          "w": "ω", "n": "η", "x": "χ", "k": "κ", "A": "λ"}
SYMBOLES = "°×±→≈≤≥µ∞√∆Ω′″"
_REF: dict[tuple[str, bool], object] = {}


def _norme(a):
    import numpy as np
    from PIL import Image
    ys, xs = np.nonzero(a > 100)
    if len(xs) == 0:
        return None
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = a.shape
    cote = max(h, w)
    carre = np.zeros((cote, cote), np.uint8)
    carre[(cote - h) // 2:(cote - h) // 2 + h, (cote - w) // 2:(cote - w) // 2 + w] = a
    return (np.array(Image.fromarray(carre).resize((28, 28))) > 100), w / max(h, 1)


def _rendu_ref(c: str, italique: bool):
    import freetype
    import numpy as np
    cle = (c, italique)
    if cle not in _REF:
        chemin = "/usr/share/fonts/truetype/dejavu/DejaVuSerif" + ("-Italic" if italique else "") + ".ttf"
        try:
            face = freetype.Face(chemin)
            face.set_pixel_sizes(0, 72)
            face.load_char(c, freetype.FT_LOAD_RENDER)
            bm = face.glyph.bitmap
            a = np.array(bm.buffer, dtype=np.uint8).reshape(bm.rows, bm.width) if bm.rows else None
            _REF[cle] = _norme(a) if a is not None else None
        except Exception:
            _REF[cle] = None
    return _REF[cle]


def _score(x, y) -> float:
    (a, ra), (b, rb) = x, y
    inter = (a & b).sum()
    union = (a | b).sum() or 1
    return inter / union - 0.15 * abs(ra - rb)


def forme_la_plus_proche(bitmap, ocr: str, italique: bool, force: bool = False) -> str:
    """Choisit entre la lecture OCR et une lettre grecque / un symbole, d'après la forme.

    - chiffres, ponctuation, ligatures (fi, fl) et « f » : l'OCR est fiable, on le garde ;
    - lettre latine déjà présente ailleurs dans la police (force) : c'est un sosie grec
      (u → μ, v → ν, y → γ...) ;
    - sinon on ne remplace l'OCR que si la forme grecque est nettement meilleure."""
    if (len(ocr) == 1 and (ocr.isdigit() or ocr in ".,;:!?()[]-–—+=/%&'\"‘’“”*#<>")) or ocr in ("f", "fi", "fl", "ff"):
        return ocr
    cible = _norme(bitmap)
    if cible is None:
        return ocr
    s_ocr = -1.0
    if len(ocr) == 1:
        ref = _rendu_ref(ocr, italique)
        s_ocr = _score(cible, ref) if ref else -1.0
    meilleur, s_best = "", -1.0
    for c in GRECS + SYMBOLES:
        ref = _rendu_ref(c, italique)
        if ref is None:
            continue
        sc = _score(cible, ref)
        if sc > s_best:
            meilleur, s_best = c, sc
    if force and ocr in SOSIES:
        ref = _rendu_ref(SOSIES[ocr], italique)
        if ref is not None and _score(cible, ref) >= s_best - 0.08:
            return SOSIES[ocr]
        return meilleur if s_best >= 0.45 else ocr
    if s_best >= 0.6 and s_best > s_ocr + 0.15:
        return meilleur
    return ocr
