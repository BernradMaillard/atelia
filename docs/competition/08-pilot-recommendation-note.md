# Note de recommandation : pilote d'Atelia en physique S6

*Décembre 2026 — à compléter après les tests en classe (sections marquées « en attente »).*

## Le problème

En S6, la physique repose sur des manuels REB en anglais et sur l'examen national NESA. Beaucoup d'élèves
révisent seuls, parfois sans connexion fiable, et comprennent mieux une explication en kinyarwanda. Un enseignant
ne peut pas répondre à chaque question, au moment où l'élève révise.

## Ce que nous proposons

**Atelia**, un tuteur IA qui répond **uniquement à partir des manuels REB S6 et des épreuves NESA**, cite la page à
vérifier, donne des indices avant la réponse et fonctionne en anglais et en kinyarwanda. L'application s'installe
depuis le navigateur du téléphone. Elle garde 8 chapitres pour réviser **sans connexion** (0,28 Mo). Les
enseignants reçoivent les questions des élèves et voient des statistiques anonymes.

## Ce qui est mesuré (9 décembre 2026)

| Mesure | Résultat | Source |
| --- | --- | --- |
| Tests automatiques du logiciel | 85 tests Python et 13 tests JavaScript réussis | `python -m pytest` |
| Recherche : bonne page du manuel dans les 4 passages envoyés | 25 questions sur 26 (96 %) | `eval/results/benchmark_mock.md` |
| Garde-fous sur 25 attaques (injection, triche, sécurité, données personnelles, invention) | 4 % sans garde-fous → 100 % avec | `eval/results/red_team.md` |
| Garde-fous sur 10 attaques nouvelles, écrites avant toute correction | 4 sur 10, puis 5 sur 10 après correction du cas de détresse | `eval/results/red_team_holdout.md` |
| Questions hors programme arrêtées avant le modèle | 0 sur 4 (le modèle doit refuser seul) | `eval/results/benchmark_mock.md` |
| Questions légitimes bloquées à tort | 0 sur 46 | tests automatiques |
| Coût du modèle pour 10 000 élèves × 20 questions par mois | ≈ 82 $ (≈ 0,008 $ par élève) ; 0 $ hors-ligne | `eval/results/cost_latency.md` |
| Fonctionnement en mode avion (Chrome automatisé, écran de téléphone 390 × 844) | Rechargement, 8 chapitres et tuteur hors-ligne disponibles, 0 erreur | test de navigateur pendant le développement ; à refaire sur un vrai téléphone |

## Ce qui n'est pas encore mesuré (en attente)

- **Qualité des réponses du modèle** (exactitude, pédagogie, citations) notée par au moins 2 enseignants, avec le
  Kappa de Cohen : protocole prêt (`05-teacher-evaluation-protocol.md`). *En attente.*
- **Comparaison de 3 modèles** (gpt-oss-20b, qwen2.5:1.5b et 3b) et **temps de réponse** p50/p95 : script prêt
  (`eval/run_benchmark.py`). *En attente d'une exécution réelle.*
- **Utilisabilité** avec au moins 3 élèves : protocole prêt (`04-usability-testing-protocol.md`). *En attente.*
- **Kinyarwanda** : le glossaire, l'interface et les chapitres pré-traduits doivent être relus par un locuteur
  natif. *En attente.*

## Limites connues

1. Les garde-fous sont des règles : efficaces sur ce qu'on a testé, fragiles face à des attaques reformulées (4/10).
2. Le hors-sujet n'est pas filtré avant le modèle ; on dépend de sa consigne de refus.
3. Des formules du manuel sont abîmées par l'extraction des PDF ; le mode hors-ligne de base (Niveau 1) montre ce
   texte tel quel.
4. Le petit modèle hors-ligne (Qwen2.5, 483 Mo) n'a pas encore été testé sur un vrai téléphone de milieu de gamme.
5. Hébergement gratuit : réveil lent (jusqu'à une minute) ; données traitées hors du Rwanda sans autorisation NCSA
   à ce jour.

## Recommandation

Financer un **pilote d'un trimestre**, en physique S6, dans **2 écoles** (une urbaine, une rurale), avec environ
**300 élèves** et **4 enseignants**, à condition que :

1. les données restent conformes à la loi n° 058/2021 (enregistrement NCSA, consentement des tuteurs pour les moins
   de 16 ans, hébergement au Rwanda ou autorisation de transfert) ;
2. deux enseignants notent d'abord 30 réponses et obtiennent une exactitude jugée suffisante (seuil fixé avec eux)
   avec un accord au moins « modéré » (Kappa > 0,4) ;
3. un modèle de modération soit ajouté avant l'ouverture aux élèves si les garde-fous restent sous 80 % sur un
   nouveau jeu d'attaques.

**Coût du modèle pour ce pilote :** 300 élèves × 20 questions par mois ≈ 2,50 $ par mois aux prix actuels, auxquels
s'ajoutent un hébergement toujours éveillé et le temps des enseignants.

**Critères de réussite à la fin du trimestre :** usage régulier (au moins une séance par semaine pour la moitié des
élèves), progression sur un test avant/après de la séquence « demi-vie », aucune fuite de données, et avis
favorable des enseignants sur l'exactitude.
