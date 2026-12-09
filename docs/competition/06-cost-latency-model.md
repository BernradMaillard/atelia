# Phase 3 — Coût, données et temps de réponse : 10 000 élèves × 20 questions par mois

Chiffres reproductibles avec :
`python -m eval.cost_latency_projection --index index/chunks.json --pack index/offline_pack.json`
(résultat : `eval/results/cost_latency.md`). Mesuré le 9 décembre 2026 sur l'index réel (physique S6).

## 1. Ce qui est envoyé au modèle

Le cours n'est **jamais** envoyé en entier : pour chaque question, l'API envoie les consignes, la question et les
**4 meilleurs passages** (≈ 730 caractères chacun). Taille mesurée sur l'index réel : **≈ 1 254 tokens en entrée**
(caractères / 4). La sortie est estimée à 550 tokens (hypothèse à remplacer par la mesure du benchmark réel).
Les PDF (70 Mo) ne sont pas nécessaires en ligne : seul l'index (≈ 2,6 Mo) l'est.

## 2. Coût mensuel (200 000 questions)

Prix Groq relevés le 9 décembre 2026 dans la documentation des modèles (en vigueur depuis le 1er décembre 2026) :
gpt-oss-20b 0,17 $ / million de tokens en entrée, 0,36 $ en sortie ; gpt-oss-120b 0,33 $ / 0,71 $.

| Scénario | Coût / mois | Par élève / mois |
| --- | --- | --- |
| Tout en ligne, gpt-oss-20b | **82,25 $** | 0,008 $ |
| Idem + kinyarwanda « sandwich » traduit par le modèle (50 % des questions) | 123,64 $ | 0,012 $ |
| Tout en ligne, gpt-oss-120b (comparaison) | 160,88 $ | 0,016 $ |
| Questions traitées hors-ligne (Niveau 1 ou 2 sur le téléphone) | 0 $ | 0 $ |
| Serveur maison (Qwen2.5 sur GPU loué ou acheté) | à chiffrer sur devis | — |

Leviers : chaque question traitée hors-ligne retire son coût ; un cache des questions fréquentes par chapitre
évite de repayer la même réponse ; la traduction relue une fois pour toutes (pack pré-traduit) remplace la
traduction à la volée.

Pour une démonstration ou un petit pilote, l'offre gratuite de Groq peut suffire : vérifier ses limites du
moment dans la console Groq (requêtes par minute et tokens par jour), car elles changent.

## 3. Données transférées

- Pack hors-ligne (8 chapitres + glossaire + index de recherche) : **0,28 Mo compressé** par élève (1 Mo brut),
  soit 2,8 Go pour un téléchargement par chacun des 10 000 élèves.
- Application (code, polices, KaTeX) mise en cache au premier passage : < 1 Mo.
- Une question en ligne : quelques ko dans chaque sens.
- Modèle local optionnel (Niveau 2) : **483 Mo** (Qwen2.5 0,5B, WebGPU) à 1,22 Go (Qwen2.5 1,5B) — à
  télécharger une fois, en Wi-Fi, seulement par les élèves dont le téléphone le permet.

## 4. Temps de réponse

**Non mesuré à ce jour** : aucun appel réel au modèle n'a encore été fait depuis l'environnement d'évaluation.
Mesure à faire (p50 et p95) avec :
`python -m eval.run_benchmark --models groq:openai/gpt-oss-20b,ollama:qwen2.5:1.5b,ollama:qwen2.5:3b`
puis relancer la projection avec `--latencies eval/results/benchmark.json`.

À prévoir : le service Render gratuit s'endort après 15 minutes sans visite ; la première question peut alors
prendre jusqu'à une minute. Un service payant (toujours éveillé) supprime ce délai pour le pilote.

## 5. Modèle local contre modèle en ligne : matériel

| Option | Où il tourne | Taille | Matériel indicatif | Remarque |
| --- | --- | --- | --- | --- |
| gpt-oss-20b (Groq) | En ligne | — | Aucun côté école | Coût par question, données hors du Rwanda |
| qwen2.5:1.5b (Ollama) | Serveur de l'école | 986 Mo | PC récent, 8 Go de RAM, sans GPU | À mesurer avec `run_benchmark` (qualité, latence) |
| qwen2.5:3b (Ollama) | Serveur de l'école | 1,9 Go | 16 Go de RAM conseillés | Idem |
| Qwen2.5 0,5B (navigateur) | Téléphone de l'élève | 483–512 Mo | ≈ 4 Go de RAM ; WebGPU accélère | Réponses courtes, qualité à vérifier par les enseignants |
| Niveau 1 (BM25 JS) | Téléphone de l'élève | 0,28 Mo | Tout téléphone | Montre le manuel, ne rédige pas |

Tailles Ollama relevées sur la page de la bibliothèque qwen2.5 (décembre 2026) ; tailles navigateur relevées sur
les fichiers ONNX d'onnx-community. Les besoins en RAM des modèles locaux sont indicatifs tant que le benchmark
n'a pas été lancé sur le matériel cible.
