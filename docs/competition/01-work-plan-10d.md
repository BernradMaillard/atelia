# Phase 1 — Plan de travail sur 10 jours

Hypothèse : une équipe de 2 personnes (un développeur, une personne pédagogie et terrain), un enseignant de
physique S6 et un locuteur natif du kinyarwanda disponibles quelques heures. Le code de base existe déjà
(voir `docs/ARCHITECTURE.md`) : les 10 jours servent à le fiabiliser et à produire des preuves.

| Jour | Objectif | Livrable vérifiable |
| --- | --- | --- |
| J1 | Corpus propre : 3 manuels REB S6 + 26 épreuves NESA, réindexation, contrôle des unités et des tableaux | `index/` régénéré, 14 unités, 0 passage de pointillés |
| J2 | Transcription des formules des chapitres du pack hors-ligne (Marker ou MinerU), relue sur 20 équations | Formules lisibles dans le lecteur et le Niveau 1 |
| J3 | Benchmark réel : gpt-oss-20b, gpt-oss-120b, qwen2.5:1.5b/3b (Ollama) sur les 30 questions | `eval/results/benchmark.json` mesuré |
| J4 | Garde-fous : nouveau jeu hors échantillon de 25 attaques, ajout d'un modèle de modération si < 80 % | `eval/results/red_team_holdout.*` |
| J5 | Kinyarwanda : relecture native du glossaire et des 8 chapitres pré-traduits | `glossaire.csv` et `data/translations/offline_rw.json` relus |
| J6 | Tests d'utilisabilité avec ≥ 3 élèves S6 (protocole 04) | Fiches remplies, 5 problèmes classés |
| J7 | Séance avec ≥ 2 enseignants : notation à l'aveugle de 30 réponses (protocole 05) | `ratings.csv`, Kappa calculé |
| J8 | Corrections issues de J6–J7, test sur un vrai téléphone de milieu de gamme en mode avion | Liste des corrections, captures |
| J9 | Déploiement Render + PostgreSQL, comptes de démo, répétition de la démo 7 min | Adresse publique stable |
| J10 | Note de recommandation finalisée avec les mesures de J3–J8 | `08-pilot-recommendation-note.md` complété |

## Si l'on perd 2 jours

On garde ce qui produit des preuves et on reporte ce qui améliore le confort :

1. **Fusionner J3 et J4** : benchmark réel sur 2 modèles seulement (gpt-oss-20b et qwen2.5:1.5b) et red-team
   hors échantillon le même jour, sans ajout de modèle de modération (il devient une recommandation).
2. **Réduire J2** à l'unité 5 (demi-vie), celle de la séquence guidée et de la démo.
3. **Ne pas couper** J6 et J7 : sans élèves ni enseignants, la note de recommandation n'a pas de preuve humaine.

Ce qui est reporté est écrit dans la note finale, à la rubrique « limites ».
