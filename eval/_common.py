"""Outils partagés par les scripts d'évaluation : chargement de l'index et porte « pas dans le cours »."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from rag.config import get_settings
from rag.ingest import build_index
from rag.retriever import Retriever

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval" / "results"


def load_retriever(index_path: Path | None = None) -> tuple[Retriever, str]:
    """L'index demandé, sinon celui de l'application (index/chunks.json), sinon les petits documents de tests/fixtures.

    Renvoie aussi une étiquette qui dit quel index a servi : elle est écrite dans chaque rapport."""
    candidates = [Path(index_path)] if index_path else [get_settings().index_path]
    for path in candidates:
        if path and Path(path).exists():
            chapters = Path(path).parent / "chapters.json"
            try:
                label = Path(path).resolve().relative_to(ROOT).as_posix()
            except ValueError:
                label = str(path)
            return Retriever(Path(path), chapters_path=chapters if chapters.exists() else None), f"index:{label}"
    tmp = Path(tempfile.mkdtemp()) / "chunks.json"
    build_index(ROOT / "tests" / "fixtures", tmp)
    return Retriever(tmp), "fixtures:tests/fixtures (pas l'index réel : lancer d'abord python -m rag.ingest)"


def gate_abstains(retriever: Retriever, query: str, min_coverage: float, min_score: float = 0.0, k: int = 4) -> tuple[bool, list[dict]]:
    """Même règle que app.py : pas de passage, score trop bas ou couverture < MIN_COVERAGE → « pas dans le cours »."""
    hits = retriever.search(query, k=k) if query.strip() else []
    best = max((h["couverture"] for h in hits), default=0)
    abstain = not hits or hits[0]["score"] < min_score or best < min_coverage
    return abstain, hits


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def keyword_hit(text: str, keyword: str) -> bool:
    """Un mot-clé attendu, avec variantes séparées par « | » (ex. "0.693|ln 2")."""
    low = (text or "").lower()
    return any(alt.strip().lower() in low for alt in keyword.split("|") if alt.strip())


def percentile(values: list[float], pct: float) -> float | None:
    """Percentile au rang le plus proche (pas d'interpolation) ; None s'il n'y a aucune mesure."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, min(len(ordered), int(-(-pct * len(ordered) // 100))))
    return ordered[rank - 1]
