# Phase 2 — Séquence d'apprentissage : la demi-vie (Unité 5, S6)

**Pourquoi ce concept ?** La décroissance radioactive est exponentielle ; beaucoup d'élèves raisonnent de façon
linéaire (« deux demi-vies = tout a disparu »). C'est une question fréquente des épreuves NESA de physique S6.

**Où la trouver dans l'application :** onglet *Guided path* (route `GET /sequence/radioactive-decay`), en anglais
et en kinyarwanda. Chaque étape a un bouton *Work on it with the tutor* qui ouvre le tuteur dans le bon mode.

**Sources :** REB Physics S6 Student's Book, Unité 5, pages 162, 163, 171 et 175 ; Experiments Guide, pages 68–69 ;
NESA S6 2024 Physics II, pages 10–11.

**Objectif :** relier la constante de désintégration λ à la demi-vie T½ et résoudre un problème de type NESA sans
erreur de soustraction linéaire.

| Étape | Mode du tuteur | Activité | Ce que l'enseignant observe |
| --- | --- | --- | --- |
| 1. Diagnostic | Explain | Un hôpital de Kigali garde 80 mg d'un radio-isotope de demi-vie 6 h : combien reste-t-il après 6 h, puis après 12 h, **sans formule** ? | L'élève divise-t-il par 2 à chaque demi-vie, ou soustrait-il 40 mg deux fois ? |
| 2. Indice guidé | Hint | À partir de $N = N_0 e^{-\lambda t}$ avec $N(T_{1/2}) = N_0/2$ : quelle étape isole $\lambda T_{1/2}$ ? Vérifier avec le carbone 14 (5730 ans). | Arrive-t-il seul à $T_{1/2} = \ln 2 / \lambda$ après l'indice (diviser par $N_0$, prendre $\ln$) ? |
| 3. Idée fausse | Check answer | « Si 50 % se désintègre en une demi-vie, 100 % se désintègre en deux. » Trouver l'erreur. | Explique-t-il qu'il reste 25 % (la moitié de ce qui restait) ? |
| 4. Entraînement examen | Practice | 32 g deviennent 2 g en 96 jours : trouver T½, puis la masse après 96 jours de plus ; vérifier en mode Check answer. | 4 demi-vies → T½ = 24 jours ; 2 g → 0,125 g. Utilise-t-il le mode correction ? |

## Principes pédagogiques appliqués

- **Indice avant réponse** : l'étape 2 est en mode Hint ; le tuteur pose une question au lieu de donner la formule.
- **Contexte rwandais** : l'exemple de l'hôpital de Kigali ; les consignes du tuteur demandent des exemples locaux.
- **Erreur rendue visible** : l'étape 3 part d'une erreur fréquente plutôt que d'une règle.
- **Format d'examen** : l'étape 4 reprend la forme des questions NESA (calcul en deux parties).
- **Autonomie suivie** : chaque étape peut être marquée « faite » (progression gardée sur le téléphone).

## Évaluation de la séquence (en pilote)

Avant/après sur 5 questions courtes (dont 2 de type « reste après n demi-vies ») ; mesurer la part d'élèves qui
évitent l'erreur linéaire. **Aucun résultat n'est disponible avant les tests en classe.**
