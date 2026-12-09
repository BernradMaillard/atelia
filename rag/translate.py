"""Traduction « en sandwich » : le tuteur répond dans la langue du manuel (l'anglais), puis la réponse est
traduite dans la langue de l'élève (le kinyarwanda). La question de l'élève est traduite dans l'autre sens.

Réglage TRANSLATOR :
    none   le modèle répond directement dans la langue de l'élève (pas de sandwich)
    google Google Cloud Translation (clé GOOGLE_TRANSLATE_API_KEY) ; 500 000 caractères gratuits par mois
    llm    un modèle de langage, éventuellement plus fort que celui du tuteur (TRANSLATE_LLM_*)
    nllb   modèle NLLB affiné pour l'éducation par Digital Umuganda, exécuté sur la machine
           (pip install transformers sentencepiece torch ; licence non commerciale du modèle NLLB d'origine)
    mock   traduction simulée, pour les tests

Ce qui n'est jamais traduit : les formules ($...$, $$...$$), les références [1], le code, et les termes du
glossaire (glossaire.csv), remplacés par la forme choisie par vos relecteurs.
"""
from __future__ import annotations

import csv
import html
import re
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import httpx

from . import llm
from .config import Settings

CODES = {
    "en": {"google": "en", "nllb": "eng_Latn", "nom": "anglais"},
    "rw": {"google": "rw", "nllb": "kin_Latn", "nom": "kinyarwanda"},
    "fr": {"google": "fr", "nllb": "fra_Latn", "nom": "français"},
}
KEEP = re.compile(r"\$\$.+?\$\$|\$[^\s$](?:[^$\n]*?[^\s$])?\$|\\\(.+?\\\)|\[\d{1,2}(?:\s*,\s*\d{1,2})*\]|`[^`\n]+`")
PREFIX = re.compile(r"^(\s*(?:#{1,6}\s+|[-*+]\s+|\d{1,2}[.)]\s+|>\s+)?)")
WORDS = re.compile(r"[^\W\d_]{2,}")


class TranslationError(Exception):
    """La traduction a échoué : l'API renvoie alors la réponse dans la langue du manuel."""


# ---------- glossaire ----------

@lru_cache(maxsize=4)
def _read_glossary(path: str, mtime: float) -> tuple[tuple[str, str], ...]:
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as handle:
        lines = [line for line in handle if line.strip() and not line.lstrip().startswith("#")]
    for row in csv.DictReader(lines):
        en = (row.get("en") or "").strip()
        rw = (row.get("rw") or "").strip()
        if en:
            rows.append((en, rw))
    return tuple(rows)


def load_glossary(path: Path) -> list[tuple[str, str]]:
    """glossaire.csv, colonnes « en » et « rw ». rw vide : le terme anglais est gardé tel quel."""
    if not path.exists():
        return []
    return list(_read_glossary(str(path), path.stat().st_mtime))


def glossary_pairs(glossary: list[tuple[str, str]], source: str, target: str) -> dict[str, str]:
    """Terme à protéger (en minuscules) -> forme à écrire dans la traduction."""
    pairs: dict[str, str] = {}
    for en, rw in glossary:
        if source == "en":
            pairs[en.lower()] = rw if (target == "rw" and rw) else en
        elif source == "rw" and target == "en" and rw:
            pairs[rw.lower()] = en
    return pairs


def _glossary_regex(pairs: dict[str, str]) -> re.Pattern | None:
    if not pairs:
        return None
    terms = sorted(pairs, key=len, reverse=True)
    return re.compile(r"(?<![^\W\d_])(" + "|".join(re.escape(t) for t in terms) + r")(?![^\W\d_])", re.IGNORECASE)


# ---------- découpage du texte : ce qui se traduit, ce qui se garde ----------

def split_line(line: str) -> tuple[str, list[tuple[str, str]]]:
    """« - The **half-life** $T$ [1] » -> préfixe « - » et morceaux [("text", ...), ("keep", "$T$"), ...]."""
    prefix = PREFIX.match(line).group(1)
    body = line[len(prefix):]
    parts, last = [], 0
    for m in KEEP.finditer(body):
        if m.start() > last:
            parts.append(("text", body[last:m.start()]))
        parts.append(("keep", m.group(0)))
        last = m.end()
    if last < len(body):
        parts.append(("text", body[last:]))
    return prefix, parts


def translatable_lines(text: str) -> tuple[list[str], list[tuple[int, str, list]]]:
    """Lignes du texte, et pour celles à traduire : (numéro, préfixe Markdown, morceaux)."""
    lines = text.split("\n")
    plan, in_math, in_code = [], False, False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        odd = stripped.count("$$") % 2 == 1  # une formule $$ ... $$ s'ouvre ou se ferme sur cette ligne
        if in_math:
            in_math = not odd
            continue
        if odd:
            in_math = True
            continue
        if re.fullmatch(r"\s*(\$\$.*\$\$|\\\[.*\\\])?\s*", line):
            continue
        prefix, parts = split_line(line)
        if any(kind == "text" and WORDS.search(s) for kind, s in parts):
            plan.append((i, prefix, parts))
    return lines, plan


# ---------- format HTML pour Google : les morceaux protégés ne sont pas traduits ----------

def to_html(parts: list[tuple[str, str]], pairs: dict[str, str]) -> str:
    pattern = _glossary_regex(pairs)
    out = []
    for kind, s in parts:
        if kind == "keep":
            out.append('<span translate="no">' + html.escape(s) + "</span>")
            continue
        piece = html.escape(s, quote=False)
        piece = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", piece)
        if pattern:
            piece = pattern.sub(lambda m: '<span translate="no">' + html.escape(pairs[m.group(1).lower()]) + "</span>", piece)
        out.append(piece)
    return "".join(out)


def from_html(text: str) -> str:
    text = re.sub(r"<b>\s*", "**", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*</b>", "**", text, flags=re.IGNORECASE)
    text = re.sub(r"</?span[^>]*>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text)


def _google(segments: list[str], source: str | None, target: str, key: str | None) -> list[str]:
    if not key:
        raise TranslationError("GOOGLE_TRANSLATE_API_KEY manquante.")
    results: list[str] = []
    for start in range(0, len(segments), 100):  # l'API accepte 128 segments par requête
        payload = {"q": segments[start:start + 100], "target": target, "format": "html"}
        if source:
            payload["source"] = source
        try:
            response = httpx.post("https://translation.googleapis.com/language/translate/v2",
                                  params={"key": key}, json=payload, timeout=30)
        except httpx.HTTPError as exc:
            raise TranslationError(f"Google Translation injoignable : {exc}") from exc
        if response.status_code >= 400:
            raise TranslationError(f"Erreur {response.status_code} de Google Translation : {response.text[:200]}")
        try:
            results += [t["translatedText"] for t in response.json()["data"]["translations"]]
        except (KeyError, TypeError, ValueError) as exc:
            raise TranslationError("Réponse inattendue de Google Translation.") from exc
    return results


def _mock(segment: str) -> str:
    """Traduction simulée : met en majuscules ce qui serait traduit, laisse intact ce qui est protégé."""
    pieces = re.split(r'(<span translate="no">.*?</span>|<[^>]+>)', segment)
    return "".join(p if p.startswith("<") else p.upper() for p in pieces)


# ---------- NLLB sur la machine ----------

@lru_cache(maxsize=1)
def _nllb(model_name: str):
    try:
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    except ImportError as exc:
        raise TranslationError("TRANSLATOR=nllb : installez d'abord transformers, sentencepiece et torch.") from exc
    return AutoTokenizer.from_pretrained(model_name), AutoModelForSeq2SeqLM.from_pretrained(model_name)


def _nllb_parts(parts: list[tuple[str, str]], pairs: dict[str, str], source: str, target: str, model_name: str) -> str:
    """NLLB ne sait pas protéger un morceau : on traduit séparément chaque morceau de texte libre."""
    tokenizer, model = _nllb(model_name)
    tokenizer.src_lang = CODES[source]["nllb"]
    pattern = _glossary_regex(pairs)
    pieces: list[tuple[str, str]] = []
    for kind, s in parts:
        if kind == "keep":
            pieces.append(("keep", s))
            continue
        for chunk in re.split(r"(\*\*)", s):
            if chunk == "**":
                pieces.append(("keep", chunk))
                continue
            last = 0
            for m in (pattern.finditer(chunk) if pattern else []):
                pieces.append(("text", chunk[last:m.start()]))
                pieces.append(("keep", pairs[m.group(1).lower()]))
                last = m.end()
            pieces.append(("text", chunk[last:]))
    out = []
    for kind, s in pieces:
        if kind == "keep" or not WORDS.search(s):
            out.append(s)
            continue
        encoded = tokenizer(s.strip(), return_tensors="pt", truncation=True, max_length=400)
        generated = model.generate(**encoded, max_length=512,
                                   forced_bos_token_id=tokenizer.convert_tokens_to_ids(CODES[target]["nllb"]))
        lead = " " if s[:1].isspace() else ""
        trail = " " if s[-1:].isspace() else ""
        out.append(lead + tokenizer.batch_decode(generated, skip_special_tokens=True)[0] + trail)
    return "".join(out)


# ---------- modèle de langage ----------

LLM_PROMPT = """Traduis le texte ci-dessous du {source} vers le {cible}, pour un élève du secondaire.
Règles :
- garde exactement tel quel tout ce qui est entre $...$ ou $$...$$, les références comme [1], et la mise en forme Markdown ;
- garde les termes scientifiques du manuel, et utilise ces équivalences quand elles apparaissent : {glossaire} ;
- écris une langue naturelle et correcte, sans rien ajouter ni retirer ;
- réponds uniquement par la traduction.

Texte :
{texte}"""


def _llm(text: str, source: str, target: str, pairs: dict[str, str], settings: Settings) -> str:
    used = [f"{k} -> {v}" for k, v in pairs.items() if k in text.lower()]
    prompt = LLM_PROMPT.format(source=CODES[source]["nom"], cible=CODES[target]["nom"],
                               glossaire="; ".join(used) or "aucune", texte=text)
    translator_settings = replace(settings, llm_base_url=settings.translate_llm_base_url,
                                  llm_model=settings.translate_llm_model, llm_api_key=settings.translate_llm_api_key,
                                  temperature=0.1, max_tokens=max(settings.max_tokens, 1500))
    try:
        return llm.chat([{"role": "user", "content": prompt}], translator_settings)
    except llm.LLMError as exc:
        raise TranslationError(str(exc)) from exc


# ---------- point d'entrée ----------

def translate(text: str, source: str, target: str, settings: Settings, detect_source: bool = False) -> str:
    """Traduit text de source vers target (codes en, rw, fr), sans toucher aux formules ni aux références.
    detect_source=True : laisse le traducteur reconnaître la langue (utile pour les questions des élèves)."""
    mode = settings.translator
    if mode == "none" or source == target or not text.strip():
        return text
    pairs = glossary_pairs(load_glossary(settings.glossary_path), source, target)
    if mode == "llm":
        return _llm(text, source, target, pairs, settings)

    lines, plan = translatable_lines(text)
    if not plan:
        return text
    if mode in ("google", "mock"):
        segments = [to_html(parts, pairs) for _, _, parts in plan]
        if mode == "google":
            outputs = _google(segments, None if detect_source else CODES[source]["google"],
                              CODES[target]["google"], settings.google_translate_key)
        else:
            outputs = [_mock(s) for s in segments]
        for (i, prefix, _), out in zip(plan, outputs):
            lines[i] = prefix + from_html(out)
    elif mode == "nllb":
        for i, prefix, parts in plan:
            lines[i] = prefix + _nllb_parts(parts, pairs, source, target, settings.nllb_model)
    else:
        raise TranslationError(f"TRANSLATOR inconnu : {mode} (choix : none, google, llm, nllb).")
    return "\n".join(lines)
