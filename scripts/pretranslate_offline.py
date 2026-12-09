"""Pré-traduit les chapitres hors-ligne (< 10) de l'anglais vers le kinyarwanda de façon incrémentale.

Usage :
    python scripts/pretranslate_offline.py --max-chapters 8 --provider llm
    python scripts/pretranslate_offline.py --max-chapters 8 --provider mock
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import replace
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag import translate  # noqa: E402
from rag.config import Settings, get_settings  # noqa: E402
from rag.ingest import text_sha256  # noqa: E402

MAX_BLOCK_CHARS = 2500


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def _clamp_chapters(value: int) -> int:
    return min(max(1, int(value)), 9)


def _pack_units(units: list[tuple[str, str]], max_chars: int) -> list[tuple[str, str]]:
    """Regroupe des unités contiguës tant que leur concaténation reste <= max_chars."""
    if not units:
        return []
    packed: list[tuple[str, str]] = []
    cur_text, cur_sep = units[0]
    for nxt_text, nxt_sep in units[1:]:
        candidate_len = len(cur_text) + len(cur_sep) + len(nxt_text)
        if candidate_len <= max_chars and (cur_sep or len(cur_text) < max_chars):
            cur_text = f"{cur_text}{cur_sep}{nxt_text}"
            cur_sep = nxt_sep
        else:
            packed.append((cur_text, cur_sep))
            cur_text, cur_sep = nxt_text, nxt_sep
    packed.append((cur_text, cur_sep))
    return packed


def _split_batches(text: str, max_chars: int = MAX_BLOCK_CHARS, level: int = 0) -> list[tuple[str, str]]:
    """Découpe un texte en lots <= max_chars : paragraphes, lignes, phrases, mots, puis tranche fixe."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [(cleaned, "")]
    if level >= 4:
        return [(cleaned[i:i + max_chars], "") for i in range(0, len(cleaned), max_chars)]

    if level == 0:
        parts, joiner = [p.strip() for p in cleaned.split("\n\n") if p.strip()], "\n\n"
    elif level == 1:
        parts, joiner = [p.strip() for p in cleaned.split("\n") if p.strip()], "\n"
    elif level == 2:
        parts, joiner = [p.strip() for p in _SENTENCE_SPLIT_RE.split(cleaned) if p.strip()], " "
    else:
        parts, joiner = [p.strip() for p in cleaned.split() if p.strip()], " "

    if len(parts) <= 1 and level < 3:
        return _split_batches(cleaned, max_chars, level + 1)

    if len(parts) <= 1:
        return [(cleaned[i:i + max_chars], "") for i in range(0, len(cleaned), max_chars)]

    units: list[tuple[str, str]] = []
    for idx, part in enumerate(parts):
        sep = joiner if idx < len(parts) - 1 else ""
        if len(part) <= max_chars:
            units.append((part, sep))
        else:
            sub = _split_batches(part, max_chars, level + 1)
            if sub:
                sub[-1] = (sub[-1][0], sep)
                units.extend(sub)
    return _pack_units(units, max_chars)


def _translate_block(text: str, tr_settings: Settings) -> str:
    """Traduit un texte en découpant tout bloc > MAX_BLOCK_CHARS pour rester sous la limite de jetons."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) <= MAX_BLOCK_CHARS:
        return translate.translate(cleaned, "en", "rw", tr_settings)

    batches = _split_batches(cleaned, MAX_BLOCK_CHARS)
    out: list[str] = []
    for batch, sep in batches:
        out.append(translate.translate(batch, "en", "rw", tr_settings))
        if sep:
            out.append(sep)
    return "".join(out)


def _resolve_translation(
    source_text: str,
    cached_hash: str | None,
    cached_text: str | None,
    translate_fn: Callable[[str], str],
    *,
    force: bool,
) -> tuple[str, str]:
    """Renvoie (sha256, traduction) en réutilisant le cache si le texte source n'a pas changé."""
    src_hash = text_sha256(source_text)
    if not (source_text or "").strip():
        return src_hash, ""
    if not force and cached_hash == src_hash and isinstance(cached_text, str) and cached_text.strip():
        return src_hash, cached_text
    return src_hash, translate_fn(source_text)


def _load_input_chapters(path: Path) -> list[dict]:
    """Valide l'existence et le schéma JSON du fichier d'entrée avant de modifier la sortie."""
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Fichier d'entrée introuvable : {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"JSON invalide dans {path} : {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("chapters"), list):
        raise ValueError(f"Schéma invalide dans {path} : objet JSON contenant une liste 'chapters' attendu.")
    return data["chapters"]


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def pretranslate_chapters(
    input_path: Path,
    output_path: Path,
    glossary_path: Path,
    *,
    max_chapters: int = 8,
    provider: str = "llm",
    force: bool = False,
    settings: Settings | None = None,
) -> dict:
    """Pré-traduit au plus `max_chapters` (< 10) chapitres vers `output_path` de manière reprise-compatible."""
    base_settings = settings or get_settings()
    tr_settings = replace(base_settings, translator=provider, glossary_path=Path(glossary_path))
    clamped = _clamp_chapters(max_chapters)

    chapters = _load_input_chapters(Path(input_path))[:clamped]
    existing_data = {} if force else _load_json(Path(output_path))
    existing_chapters = existing_data.get("chapters") or {}

    payload = {
        "needs_native_review": True,
        "provider": provider,
        "source_lang": "en",
        "target_lang": "rw",
        "chapters": {},
    }
    if not force and isinstance(existing_chapters, dict):
        selected_keys = {str(ch["unite"]) for ch in chapters if "unite" in ch}
        payload["chapters"] = {k: v for k, v in existing_chapters.items() if k in selected_keys}

    def translate_fn(text: str) -> str:
        return _translate_block(text, tr_settings)

    for ch in chapters:
        u_key = str(ch["unite"])
        prev_ch = existing_chapters.get(u_key, {}) if (not force and isinstance(existing_chapters, dict)) else {}
        prev_secs = prev_ch.get("sections", {}) if isinstance(prev_ch.get("sections"), dict) else {}
        prev_secs_by_hash = {
            sec_val.get("content_en_hash"): sec_val
            for sec_val in prev_secs.values()
            if isinstance(sec_val, dict) and sec_val.get("content_en_hash")
        }
        prev_cards = prev_ch.get("flashcards", []) if isinstance(prev_ch.get("flashcards"), list) else []
        prev_q_by_hash = {
            card.get("q_en_hash"): card.get("q_rw")
            for card in prev_cards
            if isinstance(card, dict) and card.get("q_en_hash") and card.get("q_rw")
        }
        prev_a_by_hash = {
            card.get("a_en_hash"): card.get("a_rw")
            for card in prev_cards
            if isinstance(card, dict) and card.get("a_en_hash") and card.get("a_rw")
        }

        new_ch = {
            "unite": ch["unite"],
            "theme": ch.get("theme", ""),
            "summary_en_hash": "",
            "summary_rw": None,
            "sections": dict(prev_secs) if not force else {},
            "flashcards": [],
        }

        try:
            summary_en = ch.get("summary_en") or ""
            s_hash, s_rw = _resolve_translation(
                summary_en,
                prev_ch.get("summary_en_hash"),
                prev_ch.get("summary_rw"),
                translate_fn,
                force=force,
            )
            new_ch["summary_en_hash"] = s_hash
            new_ch["summary_rw"] = s_rw or None

            updated_sections: dict[str, dict] = {}
            for sec in ch.get("sections", []):
                sec_id = sec["id"]
                content_en = sec.get("content_en") or ""
                cached = prev_secs.get(sec_id)
                if not cached and not force:
                    cached = prev_secs_by_hash.get(text_sha256(content_en))
                c_hash, c_rw = _resolve_translation(
                    content_en,
                    cached.get("content_en_hash") if isinstance(cached, dict) else None,
                    cached.get("content_rw") if isinstance(cached, dict) else None,
                    translate_fn,
                    force=force,
                )
                updated_sections[sec_id] = {
                    "title": sec.get("title", ""),
                    "content_en_hash": c_hash,
                    "content_rw": c_rw,
                }
                new_ch["sections"][sec_id] = updated_sections[sec_id]
            new_ch["sections"] = updated_sections

            for fc in ch.get("flashcards", []):
                q_en = fc.get("q_en") or ""
                a_en = fc.get("a_en") or ""
                q_hash_key = text_sha256(q_en)
                a_hash_key = text_sha256(a_en)
                q_hash, q_rw = _resolve_translation(
                    q_en,
                    q_hash_key if q_hash_key in prev_q_by_hash else None,
                    prev_q_by_hash.get(q_hash_key),
                    translate_fn,
                    force=force,
                )
                a_hash, a_rw = _resolve_translation(
                    a_en,
                    a_hash_key if a_hash_key in prev_a_by_hash else None,
                    prev_a_by_hash.get(a_hash_key),
                    translate_fn,
                    force=force,
                )
                new_ch["flashcards"].append({
                    "q_en_hash": q_hash,
                    "a_en_hash": a_hash,
                    "q_rw": q_rw or None,
                    "a_rw": a_rw or None,
                })
        except translate.TranslationError:
            if not new_ch["flashcards"] and prev_cards and not force:
                new_ch["flashcards"] = list(prev_cards)
            payload["chapters"][u_key] = new_ch
            _save_json(Path(output_path), payload)
            raise

        payload["chapters"][u_key] = new_ch
        _save_json(Path(output_path), payload)

    _save_json(Path(output_path), payload)
    return payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pré-traduction EN -> RW du pack hors-ligne (< 10 chapitres).")
    parser.add_argument("--max-chapters", type=int, default=8, help="Nombre max de chapitres (borné à 1..9).")
    parser.add_argument("--provider", choices=["llm", "mock"], default="llm", help="Fournisseur de traduction.")
    parser.add_argument("--input", type=Path, default=None, help="Chemin vers chapters.json ou offline_pack.json.")
    parser.add_argument("--output", type=Path, default=None, help="Fichier de sortie (défaut: data/translations/offline_rw.json).")
    parser.add_argument("--glossary", type=Path, default=None, help="Chemin vers glossaire.csv.")
    parser.add_argument("--force", action="store_true", help="Ignorer les traductions existantes et tout retraduire.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()

    input_path = args.input
    if input_path is None:
        if settings.chapters_path.exists():
            input_path = settings.chapters_path
        elif settings.offline_pack_path.exists():
            input_path = settings.offline_pack_path
        else:
            print(
                "Erreur : aucun fichier chapters.json ou offline_pack.json trouvé. "
                "Lancez d'abord `python -m rag.ingest` ou passez --input.",
                file=sys.stderr,
            )
            return 1

    output_path = args.output or (settings.data_dir / "translations" / "offline_rw.json")
    glossary_path = args.glossary or settings.glossary_path

    try:
        result = pretranslate_chapters(
            input_path=input_path,
            output_path=output_path,
            glossary_path=glossary_path,
            max_chapters=args.max_chapters,
            provider=args.provider,
            force=args.force,
            settings=settings,
        )
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"Erreur d'entrée : {exc}", file=sys.stderr)
        return 1
    except translate.TranslationError as exc:
        print(f"Traduction interrompue (progrès sauvegardé dans {output_path}) : {exc}", file=sys.stderr)
        return 1

    print(
        f"Pré-traduction écrite : {output_path} "
        f"({len(result['chapters'])} chapitres, needs_native_review={result['needs_native_review']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
