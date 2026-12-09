# Projection : 10 000 élèves × 20 questions = 200 000 questions / mois

- Tokens par question : 1254 en entrée, 550 en sortie (source : input measured on index/chunks.json (chars/4); output = assumption)
- Prix : 0.17 $ / 0.36 $ par million (groq:openai/gpt-oss-20b, console.groq.com/docs/models (prix en vigueur au 2026-12-01), relevé le 2026-12-09)
- **Coût modèle : 82.25 $ / mois, soit 0.0082 $ par élève**

| Scénario | Modèle | Coût / mois | Note |
| --- | --- | --- | --- |
| cloud_groq | groq:openai/gpt-oss-20b | 82.25 $ | Toutes les questions vont au modèle en ligne. |
| cloud_groq_sandwich_llm | groq:openai/gpt-oss-20b | 123.64 $ | 50% des questions en kinyarwanda, traduites aller-retour par le même modèle. |
| cloud_groq_120b | groq:openai/gpt-oss-120b | 160.88 $ | Modèle plus grand, pour comparaison. |
| offline_level1 | none (BM25 JS on the phone) | 0 $ | Questions traitées hors-ligne sur le pack (< 10 chapitres) : aucun appel au modèle. |
| self_hosted | qwen2.5 via Ollama/vLLM | à chiffrer | Dépend du serveur loué ou acheté : à chiffrer avec un devis réel (non estimé ici). |

## Temps de réponse

Non mesuré ici : Lancer eval/run_benchmark.py sur un vrai modèle pour mesurer p50/p95.

## Données

Pack hors-ligne compressé : 0.28 Mo par élève, soit 2.82 Go pour un téléchargement par élève.
