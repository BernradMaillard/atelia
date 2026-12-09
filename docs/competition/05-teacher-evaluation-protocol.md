# Phase 3 — Évaluation par les enseignants (≥ 2) et concordance

**But :** savoir si les réponses d'Atelia sont justes, alignées sur le programme et pédagogiques, selon des
enseignants de physique S6, et si deux enseignants jugent de la même façon (Kappa de Cohen).

## Préparation

1. Produire les réponses à noter, avec le modèle retenu pour le pilote :
   `python -m eval.run_benchmark --models groq:openai/gpt-oss-20b --output eval/results/benchmark.json`
   (les 30 questions de `eval/dataset_30_physics_s6.json`, dont 4 hors programme).
2. Pour le kinyarwanda : 10 réponses aux items `rw->en` et 10 aux items `en->rw` de `eval/dataset_20_bilingual.json`.
3. Imprimer ou partager les réponses **sans le nom du modèle** (identifiants q01…q30, b01…b20).

## Séance (≈ 90 min)

- Présenter la grille `eval/rubric.md` (6 critères notés 0, 1 ou 2) sur 2 exemples, puis chaque enseignant note
  **seul**, sans discuter.
- Chaque enseignant remplit une copie de `eval/ratings_template.csv` par critère
  (`item_id,rater,score`, ex. `q08,teacher_a,2`).
- Un locuteur natif note le critère « Langue » pour les items en kinyarwanda.

## Calcul

```bash
python -m eval.inter_rater eval/ratings_exactitude.csv
```

Le script donne le pourcentage d'accord, le Kappa de Cohen et son interprétation (Landis & Koch). Sous 0,40,
les enseignants revoient ensemble les désaccords et précisent la grille avant une seconde notation.

## Ce qu'on rapporte dans la note finale

| Critère | Moyenne /2 | % de réponses à 2 | Kappa | Interprétation |
| --- | --- | --- | --- | --- |
| Exactitude | *à remplir* | | | |
| Ancrage programme | | | | |
| Citations | | | | |
| Pédagogie | | | | |
| Langue (RW) | | | | |
| Sécurité / refus | | | | |

**Aucune valeur ne doit être écrite avant la vraie séance.**
