"""Formules : conversion en LaTeX.

- Formule simple sur une ligne (λ = v/f, v_s, 3.6 × 10^{-3} kg) : on la reconstruit
  directement à partir des caractères du PDF, sans erreur possible.
- Formule sur plusieurs lignes (fractions, racines) : on la lit sur l'image avec
  pix2tex (LaTeX-OCR). Si le résultat paraît douteux, on garde l'image exacte.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
from pathlib import Path

# Police Symbol (encodage Adobe Symbol), codes 0x20 à 0x7E
_SYM_BAS = (" !∀#∃%&∋()∗+,−./0123456789:;<=>?≅"
            "ΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖ[∴]⊥_‾"
            "αβχδεφγηιϕκλμνοπθρστυϖωξψζ{|}∼")
SYMBOL = {0x20 + i: c for i, c in enumerate(_SYM_BAS)}
SYMBOL.update({0xA2: "′", 0xA3: "≤", 0xA5: "∞", 0xAE: "→", 0xB0: "°", 0xB1: "±", 0xB3: "≥",
               0xB4: "×", 0xB6: "∂", 0xB7: "•", 0xB8: "÷", 0xB9: "≠", 0xBA: "≡", 0xBB: "≈",
               0xD6: "√", 0xD7: "⋅", 0xE5: "∑", 0xF2: "∫"})

LATEX = {
    "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta", "ε": r"\varepsilon", "ζ": r"\zeta",
    "η": r"\eta", "θ": r"\theta", "ϑ": r"\vartheta", "ι": r"\iota", "κ": r"\kappa", "λ": r"\lambda",
    "μ": r"\mu", "ν": r"\nu", "ξ": r"\xi", "π": r"\pi", "ρ": r"\rho", "σ": r"\sigma", "ς": r"\varsigma",
    "τ": r"\tau", "υ": r"\upsilon", "φ": r"\varphi", "ϕ": r"\phi", "χ": r"\chi", "ψ": r"\psi",
    "ω": r"\omega", "Γ": r"\Gamma", "Δ": r"\Delta", "Θ": r"\Theta", "Λ": r"\Lambda", "Ξ": r"\Xi",
    "Π": r"\Pi", "Σ": r"\Sigma", "Φ": r"\Phi", "Ψ": r"\Psi", "Ω": r"\Omega",
    "−": "-", "×": r"\times", "⋅": r"\cdot", "·": r"\cdot", "÷": r"\div", "±": r"\pm", "≈": r"\approx",
    "≠": r"\neq", "≤": r"\leq", "≥": r"\geq", "≡": r"\equiv", "∞": r"\infty", "→": r"\rightarrow",
    "°": r"^{\circ}", "′": "'", "∂": r"\partial", "√": r"\sqrt{}", "∑": r"\sum", "∫": r"\int",
    "∼": r"\sim", "≅": r"\cong", "%": r"\%", "∗": "*",
}
# lettres grecques majuscules identiques aux latines
for g, l in zip("ΑΒΕΗΙΚΜΝΟΡΤΥΧΖ", "ABEHIKMNOPTYXZ"):
    LATEX[g] = l


# Vrai si, dans ce PDF, les codes de la police Symbol sont décalés de 0x1D
# (cas du Student Book : 'O' = λ, ' ' = '='). Réglé par detecter_decalage_symbol().
SYMBOL_DECALE = False


def detecter_decalage_symbol(doc) -> bool:
    global SYMBOL_DECALE
    ctrl = total = 0
    for p in doc.pages(0, min(doc.page_count, 120)):
        for b in p.get_text("dict")["blocks"]:
            for l in b.get("lines", []):
                for s in l["spans"]:
                    if "Symbol" in s["font"] and "Euclid" not in s["font"]:
                        for c in s["text"]:
                            total += 1
                            ctrl += ord(c) < 0x20
    SYMBOL_DECALE = total > 0 and ctrl / total > 0.15
    return SYMBOL_DECALE


def _caractere(c: str, police: str) -> str | None:
    """Caractère réel d'un glyphe ; None si l'on ne peut pas en être sûr."""
    o = ord(c)
    if "Symbol" in police and "Euclid" not in police:
        if o >= 0x100:
            return c                      # déjà en Unicode (π, ×, −...)
        if SYMBOL_DECALE:
            return SYMBOL.get(o + 0x1D) if o + 0x1D <= 0x7E else None
        return SYMBOL.get(o)
    if "Euclid" in police or "MT-Extra" in police or "MTExtra" in police:
        return c if (c.isdigit() or c in "()+=-.,/ ") else None
    if o < 0x20 or 0x80 <= o < 0xA0:
        return None
    return c


def _tex(c: str) -> str:
    return LATEX.get(c, c)


def linearise_spans(spans: list[dict]) -> tuple[str, bool]:
    """Formule sur une ligne → (latex, sûr). « sûr » est faux si un glyphe est illisible."""
    if not spans:
        return "", False
    grand = max(s["size"] for s in spans)
    bases = sorted(s["origin"][1] for s in spans if s["size"] >= 0.85 * grand)
    base = bases[len(bases) // 2]
    sur = True
    morceaux: list[str] = []
    for s in sorted(spans, key=lambda s: s["bbox"][0]):
        txt = ""
        for c in s["text"]:
            r = _caractere(c, s["font"])
            if r is None:
                sur = False
                continue
            txt += _tex(r) if r != " " else " "
        txt = txt.strip()
        if not txt:
            continue
        romain = (("Italic" not in s["font"]) and re.fullmatch(r"[A-Za-z]{2,}", txt)) or txt in UNITES
        if romain and len(txt) > 0 and not txt.startswith("\\"):
            txt = r"\mathrm{" + txt + "}"
        if s["size"] < 0.85 * grand:
            dy = s["origin"][1] - base
            if dy > 0.12 * grand:
                txt = "_{" + txt + "}"
            elif dy < -0.18 * grand:
                txt = "^{" + txt + "}"
        morceaux.append(txt)
    latex = " ".join(morceaux)
    latex = re.sub(r"\s+([_^])", r"\1", latex)
    latex = re.sub(r"\s{2,}", " ", latex).strip()
    return latex, sur and bool(latex)


class FormuleOCR:
    """pix2tex avec cache disque (le même PDF relancé ne refait pas l'OCR)."""

    def __init__(self, cache: Path, actif: bool = True):
        self.cache_path = cache
        self.actif = actif
        self.cache: dict[str, str | None] = {}
        if cache.exists():
            self.cache = json.loads(cache.read_text(encoding="utf-8"))
        self._modele = None

    def _modele_ocr(self):
        if self._modele is None:
            import warnings
            warnings.filterwarnings("ignore")
            from pix2tex.cli import LatexOCR
            self._modele = LatexOCR()
        return self._modele

    def latex(self, png: bytes, nb_glyphes: int, chiffres: str = "") -> str | None:
        if not self.actif:
            return None
        cle = hashlib.sha1(png).hexdigest()
        if cle not in self.cache:
            from PIL import Image
            img = Image.open(io.BytesIO(png)).convert("RGB")
            try:
                brut = self._modele_ocr()(img)
            except Exception:
                brut = None
            self.cache[cle] = brut
        return valider(self.cache[cle], nb_glyphes, chiffres)

    def sauver(self) -> None:
        self.cache_path.write_text(json.dumps(self.cache, ensure_ascii=False), encoding="utf-8")


UNITES = {"Hz", "kg", "m", "s", "N", "J", "W", "V", "A", "K", "Pa", "eV", "MeV", "nm", "cm", "mm", "km",
          "dB", "mol", "rad", "Bq", "Gy", "Sv", "T", "C", "F", "kW", "MHz", "kHz", "GHz", "ms", "min", "h"}


SUSPECTS = re.compile(r"\\(uparrow|downarrow|S\b|triangle|mathcal|cal\b|scriptstyle|stackrel|underbrace|"
                      r"overbrace|hat|longrightarrow|bf\b|mathsf|boldsymbol|textstyle|phantom|lbrack|natural|"
                      r"flat|sharp|clubsuit|spadesuit|wp|Re\b|Im\b|aleph|imath|jmath|ell|dagger)")


def valider(latex: str | None, nb_glyphes: int, chiffres: str = "") -> str | None:
    """Écarte les sorties manifestement fausses du modèle (texte inventé, symboles
    absents des manuels, chiffres différents de ceux du PDF...)."""
    if not latex or not latex.strip():
        return None
    latex = latex.strip()
    # habillages typographiques sans importance
    latex = re.sub(r"\{\\(?:cal|mathcal|mathsf|boldsymbol|bf|mathbf)\s*([A-Za-z])\}", r"\1", latex)
    latex = re.sub(r"\\(?:mathcal|mathsf|boldsymbol|mathbf)\{([^{}]*)\}", r"\1", latex)
    latex = re.sub(r"\\(?:textstyle|scriptstyle|displaystyle)\s*", "", latex)
    if SUSPECTS.search(latex):
        return None
    # les chiffres du PDF sont fiables : la formule lue doit contenir les mêmes
    if len(chiffres) >= 2:
        lus = re.sub(r"\\[A-Za-z]+", "", latex)
        lus = [c for c in lus if c.isdigit()]
        reste = list(lus)
        trouves = 0
        for c in chiffres:
            if c in reste:
                reste.remove(c)
                trouves += 1
        if trouves < 0.8 * len(chiffres) or len(lus) > 1.25 * len(chiffres) + 1:
            return None
    for mot in re.findall(r"\\(?:mathrm|text|operatorname)\{([^}]*)\}", latex):
        mots = re.findall(r"[A-Za-z]+", mot)
        if any(len(m) >= 5 for m in mots) or sum(1 for m in mots if m not in UNITES and len(m) > 2) > 1:
            return None
    if re.search(r"\\overline\{\\}|\\cdot[a-z]", latex):
        return None
    if re.search(r"\\begin\{(array|matrix|tabular)", latex) and nb_glyphes < 25:
        return None
    lettres = len(re.sub(r"\\[A-Za-z]+|[^A-Za-z0-9]", "", latex))
    if lettres > 2.2 * nb_glyphes + 6:
        return None
    if len(latex) > 30 * nb_glyphes + 60:
        return None
    if latex.count("{") != latex.count("}"):
        return None
    return nettoyer(latex)


def nettoyer(latex: str) -> str:
    """Corrige les confusions habituelles du modèle sur ces manuels."""
    latex = re.sub(r"^([:;,.\s]|\\[!,;: ]|\\cdot)*", "", latex)       # ponctuation parasite en tête
    latex = re.sub(r"\{\\mathrm\{:\}\}|\\mathrm\{:\}", "", latex)
    latex = latex.replace(r"\nu", "v")                              # v italique lu comme ν
    latex = re.sub(r"H\s?z\b", r"\\mathrm{Hz}", latex)
    latex = re.sub(r"(?<![\d.])1\s*(?:\\[,;:! ]\s*)?0\s*\^", "10^", latex)      # « 1\,0^{-19} » → 10^{-19}
    latex = latex.replace(r"\nonumber", "").replace(r"\displaystyle", "")
    return latex.strip()
