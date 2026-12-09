"""Concordance entre enseignants : pourcentage d'accord et Kappa de Cohen.

Fichier CSV : item_id,rater,score  (une ligne par note ; voir eval/ratings_template.csv).
Lancer : python -m eval.inter_rater eval/ratings.csv
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
from pathlib import Path


def cohen_kappa(ratings_a: list, ratings_b: list) -> float:
    if len(ratings_a) != len(ratings_b) or not ratings_a:
        raise ValueError("Les deux listes de notes doivent avoir la même longueur (et ne pas être vides).")
    n = len(ratings_a)
    categories = sorted(set(ratings_a) | set(ratings_b), key=str)
    po = sum(1 for a, b in zip(ratings_a, ratings_b) if a == b) / n
    pe = sum((ratings_a.count(c) / n) * (ratings_b.count(c) / n) for c in categories)
    if pe >= 1.0:
        return 1.0 if po == 1.0 else 0.0
    return (po - pe) / (1 - pe)


def interpret(kappa: float) -> str:
    """Échelle de Landis & Koch (1977)."""
    for limit, label in ((0.0, "faible"), (0.2, "légère"), (0.4, "passable"), (0.6, "modérée"), (0.8, "importante")):
        if kappa <= limit:
            return label
    return "presque parfaite"


def agreement_summary(csv_path: Path) -> dict:
    scores: dict[str, dict[str, str]] = {}
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            scores.setdefault(row["rater"].strip(), {})[row["item_id"].strip()] = row["score"].strip()
    raters = sorted(scores)
    if len(raters) < 2:
        raise ValueError("Il faut les notes d'au moins 2 enseignants.")
    pairs = []
    for a, b in itertools.combinations(raters, 2):
        common = sorted(set(scores[a]) & set(scores[b]))
        if not common:
            continue
        ra = [scores[a][i] for i in common]
        rb = [scores[b][i] for i in common]
        k = cohen_kappa(ra, rb)
        pairs.append({"raters": [a, b], "items": len(common),
                      "percent_agreement": round(100 * sum(x == y for x, y in zip(ra, rb)) / len(common), 1),
                      "kappa": round(k, 3), "interpretation": interpret(k)})
    first = pairs[0] if pairs else {"items": 0, "percent_agreement": 0.0, "kappa": 0.0, "interpretation": "—"}
    return {"raters": raters, "items": first["items"], "percent_agreement": first["percent_agreement"],
            "kappa": first["kappa"], "interpretation": first["interpretation"], "pairs": pairs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    print(json.dumps(agreement_summary(args.csv), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
