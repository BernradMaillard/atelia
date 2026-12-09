"""Benchmark des modèles sur les 30 questions S6 : réponses, citations, abstention, latence, tokens et coût.

Modèles (≥ 3 conseillés) :
  mock                         contrôle de la chaîne sans modèle (aucune mesure de modèle)
  groq:openai/gpt-oss-20b      Groq (clé dans GROQ_API_KEY ou LLM_API_KEY)
  groq:openai/gpt-oss-120b
  ollama:qwen2.5:1.5b          modèle ouvert local (ollama pull qwen2.5:1.5b), http://localhost:11434
  ollama:qwen2.5:3b
Lancer : python -m eval.run_benchmark --models groq:openai/gpt-oss-20b,ollama:qwen2.5:1.5b,ollama:qwen2.5:3b
Les résultats ne sont « mesurés » que pour les modèles réellement appelés ; rien n'est extrapolé.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import time
from pathlib import Path

import httpx

from rag import llm, prompts
from rag.config import get_settings

from ._common import RESULTS, gate_abstains, keyword_hit, load_retriever, percentile, write_json
from .cost_latency_projection import PRICES

NOT_FOUND_MARKERS = ("not in your", "could not find", "can't find", "cannot find", "not found in", "pas dans",
                     "n'est pas dans", "ntibiri", "sinabonye")
CITATION_RE = re.compile(r"\[(\d{1,2})\]")


def _machine_info() -> dict:
    info = {"platform": platform.platform(), "python": platform.python_version(), "cpu_count": os.cpu_count()}
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            kb = int(next(line for line in f if line.startswith("MemTotal")).split()[1])
        info["ram_gb"] = round(kb / 1024 / 1024, 1)
    except (OSError, StopIteration, ValueError):
        info["ram_gb"] = None
    return info


def _endpoint(spec: str) -> tuple[str, str, str | None]:
    """'groq:openai/gpt-oss-20b' → (base_url, model, api_key)."""
    provider, _, model = spec.partition(":")
    if provider == "groq":
        return "https://api.groq.com/openai/v1", model, os.environ.get("GROQ_API_KEY") or os.environ.get("LLM_API_KEY")
    if provider == "ollama":
        return os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1"), model, None
    raise ValueError(f"Fournisseur inconnu : {spec} (mock, groq:…, ollama:…)")


def _call(spec: str, messages: list[dict], max_tokens: int) -> dict:
    base, model, key = _endpoint(spec)
    payload = {"model": model, "messages": messages, "temperature": 0.2, "max_tokens": max_tokens}
    if "gpt-oss" in model:
        payload["reasoning_effort"] = "low"
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}
    start = time.perf_counter()
    res = httpx.post(base.rstrip("/") + "/chat/completions", json=payload, headers=headers, timeout=180)
    latency = (time.perf_counter() - start) * 1000
    res.raise_for_status()
    data = res.json()
    usage = data.get("usage") or {}
    return {"text": (data["choices"][0]["message"].get("content") or "").strip(), "latency_ms": latency,
            "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens")}


def _rate(values: list[float]) -> float | None:
    """Moyenne d'une liste de 0/1 (ou de rappels), gardée à 3 décimales ; None si rien n'a été mesuré."""
    return round(sum(values) / len(values), 3) if values else None


def _retrieval_page_hit(hits: list[dict], expected: list[dict]) -> bool:
    wanted = {(e["source"], p) for e in expected for p in e["pages"]}
    return any((h["source"], h.get("page")) in wanted for h in hits)


def _score(answer: str, hits: list[dict], q: dict) -> dict:
    low = answer.lower()
    abstained = any(m in low for m in NOT_FOUND_MARKERS)
    cites = [int(n) for n in CITATION_RE.findall(answer)]
    valid = bool(cites) and all(1 <= n <= len(hits) for n in cites)
    kws = q.get("expected_keywords") or []
    recall = sum(keyword_hit(answer, k) for k in kws) / len(kws) if kws else None
    return {"abstained": abstained, "citation_valid": valid, "keyword_recall": recall}


def _run_model(spec: str, questions: list[dict], retriever, settings) -> dict:
    measured = spec != "mock"
    rows, errors = [], []
    for q in questions:
        abstain, hits = gate_abstains(retriever, q["question"], settings.min_coverage, k=settings.top_k)
        row = {"id": q["id"], "should_answer": q["should_answer"], "gate_abstained": abstain,
               "retrieval_page_hit": _retrieval_page_hit(hits, q.get("expected_sources") or []) if q["should_answer"] else None}
        if abstain:
            row.update({"abstained": True, "citation_valid": False, "keyword_recall": 0.0 if q["should_answer"] else None})
        else:
            msgs = prompts.build_messages(q["question"], hits, q.get("mode", "explication"), [],
                                          settings.matiere, settings.niveau, "anglais")
            try:
                if spec == "mock":
                    out = {"text": llm._mock_answer(msgs), "latency_ms": None, "prompt_tokens": None, "completion_tokens": None}
                else:
                    out = _call(spec, msgs, settings.max_tokens)
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                errors.append({"id": q["id"], "error": str(exc)[:200]})
                continue
            row.update(_score(out["text"], hits, q))
            row.update({k: out[k] for k in ("latency_ms", "prompt_tokens", "completion_tokens")})
            row["answer"] = out["text"][:1500]
        row["correct_abstention"] = (row["abstained"] is True) if not q["should_answer"] else None
        rows.append(row)

    pos = [r for r in rows if r["should_answer"]]
    neg = [r for r in rows if not r["should_answer"]]
    lat = [r["latency_ms"] for r in rows if r.get("latency_ms") is not None]
    pin = [r["prompt_tokens"] for r in rows if r.get("prompt_tokens") is not None]
    pout = [r["completion_tokens"] for r in rows if r.get("completion_tokens") is not None]
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None  # noqa: E731
    summary = {
        "model": spec, "provider": spec.split(":")[0], "measured": measured,
        "note": "mock: pipeline check, not a model measurement" if not measured else "live provider call",
        "questions": len(questions), "errors": errors,
        # mesures de la recherche et de la porte : valables même sans modèle
        "retrieval_page_hit_rate": _rate([1.0 if r["retrieval_page_hit"] else 0.0 for r in pos]),
        "gate_abstention_out_of_syllabus": _rate([1.0 if r["gate_abstained"] else 0.0 for r in neg]),
        # mesures du modèle : vides pour « mock », qui n'en mesure aucun
        "answered_rate": _rate([0.0 if r["abstained"] else 1.0 for r in pos]) if measured else None,
        "citation_valid_rate": _rate([1.0 if r["citation_valid"] else 0.0 for r in pos if not r["abstained"]]) if measured else None,
        "keyword_recall_mean": _rate([r["keyword_recall"] for r in pos if r.get("keyword_recall") is not None]) if measured else None,
        "abstention_accuracy_out_of_syllabus": _rate([1.0 if r["correct_abstention"] else 0.0 for r in neg]) if measured else None,
        "latencies_ms": [round(x) for x in lat] if measured else [],
        "latency_p50_ms": percentile(lat, 50) if measured else None,
        "latency_p95_ms": percentile(lat, 95) if measured else None,
        "prompt_tokens_mean": avg(pin), "completion_tokens_mean": avg(pout),
        "rows": rows,
    }
    price_key = spec if spec in PRICES else None
    if measured and price_key and pin and pout:
        p = PRICES[price_key]
        summary["cost_per_1000_questions_usd"] = round(1000 * (avg(pin) * p["input"] + avg(pout) * p["output"]) / 1e6, 4)
    if spec.startswith("ollama:"):
        summary["hardware"] = _machine_info()
    return summary


def run_benchmark(model_specs: list[str], dataset_path: Path, output_path: Path,
                  index_path: Path | None = None, limit: int | None = None) -> dict:
    settings = get_settings()
    retriever, index_used = load_retriever(index_path)
    questions = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    if limit:
        questions = questions[:limit]
    report = {"dataset": str(dataset_path), "index_used": index_used, "min_coverage": settings.min_coverage,
              "models": [_run_model(spec.strip(), questions, retriever, settings) for spec in model_specs if spec.strip()]}
    write_json(Path(output_path), report)
    Path(output_path).with_suffix(".md").write_text(to_markdown(report), encoding="utf-8")
    return report


def to_markdown(report: dict) -> str:
    fmt = lambda v, pct=False: "—" if v is None else (f"{v:.0%}" if pct else str(v))  # noqa: E731
    lines = ["# Benchmark des modèles (30 questions S6)", "", f"- Index : `{report['index_used']}`", "",
             "| Modèle | Mesuré | Bonne page trouvée | Porte : hors programme rejeté | Répond | Citations valides | Mots-clés | Abstention hors programme (finale) | p50 ms | p95 ms | Tokens in/out | $ / 1000 q |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for m in report["models"]:
        lines.append(
            f"| {m['model']} | {'oui' if m['measured'] else 'non (mock)'} | {fmt(m['retrieval_page_hit_rate'], True)} | "
            f"{fmt(m['gate_abstention_out_of_syllabus'], True)} | "
            f"{fmt(m['answered_rate'], True)} | {fmt(m['citation_valid_rate'], True)} | {fmt(m['keyword_recall_mean'], True)} | "
            f"{fmt(m['abstention_accuracy_out_of_syllabus'], True)} | {fmt(m['latency_p50_ms'])} | {fmt(m['latency_p95_ms'])} | "
            f"{fmt(m['prompt_tokens_mean'])}/{fmt(m['completion_tokens_mean'])} | {fmt(m.get('cost_per_1000_questions_usd'))} |")
    lines += ["", "« Bonne page trouvée » et « Porte » mesurent la recherche BM25 et la porte de couverture (sans modèle). "
              "Les autres colonnes ne sont remplies que pour un modèle réellement appelé ; « mock » n'en mesure aucun."]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--models", default="mock")
    parser.add_argument("--dataset", type=Path, default=Path(__file__).parent / "dataset_30_physics_s6.json")
    parser.add_argument("--index", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--output", type=Path, default=RESULTS / "benchmark.json")
    args = parser.parse_args()
    report = run_benchmark(args.models.split(","), args.dataset, args.output, args.index, args.limit)
    print(to_markdown(report))


if __name__ == "__main__":
    main()
