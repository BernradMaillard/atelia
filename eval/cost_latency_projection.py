"""Projection mensuelle : coût du modèle, données transférées et temps de réponse pour N élèves × M questions.

Aucun chiffre n'est inventé : les prix sont datés avec leur source, les tokens par question viennent d'une mesure
sur l'index réel (ou sont marqués « hypothèse »), et la latence n'est donnée que si des mesures sont fournies.

Lancer : python -m eval.cost_latency_projection [--index index/chunks.json] [--latencies eval/results/benchmark.json]
"""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

from ._common import RESULTS, percentile, write_json

# Prix Groq par million de tokens (entrée, sortie). Source : documentation des modèles Groq
# (console.groq.com/docs/models), prix en vigueur depuis le 2026-12-01, relevés le 2026-12-09.
PRICES = {
    "groq:openai/gpt-oss-20b": {"input": 0.17, "output": 0.36},
    "groq:openai/gpt-oss-120b": {"input": 0.33, "output": 0.71},
}
PRICE_SOURCE = "console.groq.com/docs/models (prix en vigueur au 2026-12-01)"
PRICE_AS_OF = "2026-12-09"

# Hypothèses par défaut (remplacées par la mesure sur l'index quand --index est donné).
DEFAULT_INPUT_TOKENS = 1300    # 4 passages + consignes + question (mesuré à ≈ 1 250-1 300 sur l'index S6 physique)
DEFAULT_OUTPUT_TOKENS = 550    # réponse courte avec citations (hypothèse, à remplacer par la mesure du benchmark)


def _cost(questions: int, tin: float, tout: float, price: dict) -> float:
    return questions * (tin * price["input"] + tout * price["output"]) / 1_000_000


def project_monthly_scale(
    students: int = 10_000,
    questions_per_student: int = 20,
    input_tokens: float = DEFAULT_INPUT_TOKENS,
    output_tokens: float = DEFAULT_OUTPUT_TOKENS,
    model: str = "groq:openai/gpt-oss-20b",
    tokens_source: str = "assumption",
    measured_latencies_ms: list[float] | None = None,
    pack_bytes_gzip: int | None = None,
    rw_share: float = 0.5,
) -> dict:
    total = students * questions_per_student
    price = PRICES[model]
    cloud = _cost(total, input_tokens, output_tokens, price)
    # Mode sandwich avec traduction par le modèle (élèves en kinyarwanda) : 2 appels de plus par question RW,
    # question rw→en (~ consignes 150 + question 60 → 60) et réponse en→rw (~ consignes 150 + réponse → réponse × 1,2).
    rw_q = int(total * rw_share)
    extra_in = 150 + 60 + 150 + output_tokens
    extra_out = 60 + output_tokens * 1.2
    sandwich = cloud + _cost(rw_q, extra_in, extra_out, price)
    big = _cost(total, input_tokens, output_tokens, PRICES["groq:openai/gpt-oss-120b"])
    scenarios = [
        {"name": "cloud_groq", "model": model, "monthly_llm_cost_usd": round(cloud, 2),
         "note": "Toutes les questions vont au modèle en ligne."},
        {"name": "cloud_groq_sandwich_llm", "model": model, "monthly_llm_cost_usd": round(sandwich, 2),
         "note": f"{rw_share:.0%} des questions en kinyarwanda, traduites aller-retour par le même modèle."},
        {"name": "cloud_groq_120b", "model": "groq:openai/gpt-oss-120b", "monthly_llm_cost_usd": round(big, 2),
         "note": "Modèle plus grand, pour comparaison."},
        {"name": "offline_level1", "model": "none (BM25 JS on the phone)", "monthly_llm_cost_usd": 0,
         "note": "Questions traitées hors-ligne sur le pack (< 10 chapitres) : aucun appel au modèle."},
        {"name": "self_hosted", "model": "qwen2.5 via Ollama/vLLM", "monthly_llm_cost_usd": None,
         "note": "Dépend du serveur loué ou acheté : à chiffrer avec un devis réel (non estimé ici)."},
    ]
    if measured_latencies_ms:
        latency = {"status": "measured", "n": len(measured_latencies_ms),
                   "p50_ms": percentile(measured_latencies_ms, 50), "p95_ms": percentile(measured_latencies_ms, 95)}
    else:
        latency = {"status": "not_measured", "note": "Lancer eval/run_benchmark.py sur un vrai modèle pour mesurer p50/p95."}
    bandwidth = None
    if pack_bytes_gzip:
        bandwidth = {"offline_pack_gzip_mb": round(pack_bytes_gzip / 1e6, 2),
                     "one_download_per_student_gb": round(pack_bytes_gzip * students / 1e9, 2)}
    return {
        "students": students,
        "questions_per_student": questions_per_student,
        "total_questions": total,
        "tokens": {"input_per_question": round(input_tokens), "output_per_question": round(output_tokens), "source": tokens_source},
        "prices": {"model": model, "input_per_million_usd": price["input"], "output_per_million_usd": price["output"],
                   "source": PRICE_SOURCE, "as_of": PRICE_AS_OF},
        "monthly_llm_cost_usd": round(cloud, 2),
        "cost_per_student_per_month_usd": round(cloud / students, 4),
        "cost_per_question_usd": round(cloud / total, 6),
        "scenarios": scenarios,
        "latency": latency,
        "bandwidth": bandwidth,
    }


def measure_prompt_tokens(index_path: Path, dataset_path: Path) -> float:
    """Taille moyenne du message envoyé au modèle (consignes + 4 passages + question), en tokens ≈ caractères / 4."""
    from rag import prompts
    from rag.config import get_settings

    from ._common import gate_abstains, load_retriever

    settings = get_settings()
    retriever, _ = load_retriever(index_path)
    sizes = []
    for q in json.loads(Path(dataset_path).read_text(encoding="utf-8")):
        if not q.get("should_answer"):
            continue
        abstain, hits = gate_abstains(retriever, q["question"], settings.min_coverage, k=settings.top_k)
        if abstain:
            continue
        msgs = prompts.build_messages(q["question"], hits, "explication", [], settings.matiere, settings.niveau, "anglais")
        sizes.append(sum(len(m["content"]) for m in msgs) / 4)
    return sum(sizes) / len(sizes) if sizes else DEFAULT_INPUT_TOKENS


def to_markdown(p: dict) -> str:
    lines = [
        f"# Projection : {p['students']:,} élèves × {p['questions_per_student']} questions = {p['total_questions']:,} questions / mois".replace(",", " "),
        "",
        f"- Tokens par question : {p['tokens']['input_per_question']} en entrée, {p['tokens']['output_per_question']} en sortie "
        f"(source : {p['tokens']['source']})",
        f"- Prix : {p['prices']['input_per_million_usd']} $ / {p['prices']['output_per_million_usd']} $ par million "
        f"({p['prices']['model']}, {p['prices']['source']}, relevé le {p['prices']['as_of']})",
        f"- **Coût modèle : {p['monthly_llm_cost_usd']} $ / mois, soit {p['cost_per_student_per_month_usd']} $ par élève**",
        "",
        "| Scénario | Modèle | Coût / mois | Note |",
        "| --- | --- | --- | --- |",
    ]
    for s in p["scenarios"]:
        cost = "à chiffrer" if s["monthly_llm_cost_usd"] is None else f"{s['monthly_llm_cost_usd']} $"
        lines.append(f"| {s['name']} | {s['model']} | {cost} | {s['note']} |")
    lat = p["latency"]
    lines += ["", "## Temps de réponse", "",
              f"p50 = {lat['p50_ms']} ms, p95 = {lat['p95_ms']} ms sur {lat['n']} mesures." if lat["status"] == "measured"
              else "Non mesuré ici : " + lat["note"]]
    if p.get("bandwidth"):
        b = p["bandwidth"]
        lines += ["", "## Données", "", f"Pack hors-ligne compressé : {b['offline_pack_gzip_mb']} Mo par élève, "
                  f"soit {b['one_download_per_student_gb']} Go pour un téléchargement par élève."]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--students", type=int, default=10_000)
    parser.add_argument("--questions", type=int, default=20)
    parser.add_argument("--index", type=Path, default=None, help="mesurer les tokens d'entrée sur cet index")
    parser.add_argument("--pack", type=Path, default=None, help="offline_pack.json pour la bande passante")
    parser.add_argument("--latencies", type=Path, default=None, help="benchmark.json avec des latences mesurées")
    parser.add_argument("--output", type=Path, default=RESULTS / "cost_latency.json")
    args = parser.parse_args()
    tin, source = DEFAULT_INPUT_TOKENS, "assumption"
    if args.index:
        tin = measure_prompt_tokens(args.index, Path(__file__).parent / "dataset_30_physics_s6.json")
        source = f"input measured on {args.index} (chars/4); output = assumption"
    lat = None
    if args.latencies and args.latencies.exists():
        bench = json.loads(args.latencies.read_text(encoding="utf-8"))
        lat = [x for m in bench.get("models", []) if m.get("measured") for x in m.get("latencies_ms", [])] or None
    pack = len(gzip.compress(args.pack.read_bytes())) if args.pack and args.pack.exists() else None
    proj = project_monthly_scale(args.students, args.questions, input_tokens=tin, tokens_source=source,
                                 measured_latencies_ms=lat, pack_bytes_gzip=pack)
    write_json(args.output, proj)
    args.output.with_suffix(".md").write_text(to_markdown(proj), encoding="utf-8")
    print(f"{proj['total_questions']} questions → {proj['monthly_llm_cost_usd']} $ / mois → {args.output}")


if __name__ == "__main__":
    main()
