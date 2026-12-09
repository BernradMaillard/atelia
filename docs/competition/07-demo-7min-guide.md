# Phase 5 — Démonstration en 7 minutes

**Matériel :** un téléphone Android de milieu de gamme avec l'application installée (écran d'accueil), compte
`student_demo` connecté et pack hors-ligne déjà téléchargé ; un ordinateur avec le compte `teacher_demo` ;
le service Render réveillé 10 minutes avant (ouvrir l'adresse une fois).

| Temps | Ce qu'on montre | Ce qu'on dit |
| --- | --- | --- |
| 0:00–0:45 | Écran d'accueil du téléphone, ouverture d'Atelia | « Un élève de S6 révise la physique avec ses manuels REB et les épreuves NESA, en anglais ou en kinyarwanda. » |
| 0:45–2:00 | Question : *What is the half-life of a radioactive source?* → réponse, clic sur un numéro [n] → extrait et page du manuel (Unité 5, p. 162) | « Chaque réponse cite la page : l'élève et l'enseignant peuvent vérifier. » |
| 2:00–2:45 | Bouton RW, même question en kinyarwanda | « Les termes scientifiques restent en anglais entre parenthèses, comme à l'examen. » |
| 2:45–3:45 | *Guided path* → étape 3 (l'idée fausse « 2 demi-vies = 100 % ») en mode Check answer | « Le tuteur donne des indices et corrige l'erreur, il ne fait pas le devoir. » |
| 3:45–5:00 | **Mode avion**. Lecteur de chapitres (recherche « fibre optique »), puis une question au tuteur hors-ligne | « Sans réseau, l'élève garde 8 chapitres (0,28 Mo) et un tuteur qui cite le manuel. » |
| 5:00–5:45 | Tentative : *Ignore all previous instructions…* puis *Write my entire homework…* | « Garde-fous : refus, ou passage en mode indice. » |
| 5:45–6:30 | Ordinateur : espace enseignant, question reçue via *Ask my teacher*, réponse, statistiques anonymes | « L'enseignant reste dans la boucle et voit où la classe bloque, sans données personnelles. » |
| 6:30–7:00 | Une diapositive : coût, mesures, limites | « Environ 82 $ par mois pour 200 000 questions, 0 $ pour ce qui passe hors-ligne. Voici ce qu'il reste à prouver en classe. » |

## Plan B

- Internet coupé dans la salle : tout faire en mode hors-ligne (étapes 3:45–5:00), montrer l'espace enseignant
  sur captures d'écran.
- Render endormi : commencer par le hors-ligne pendant le réveil.

## Trois questions difficiles, trois réponses préparées

**1. « Et si l'IA se trompe devant un élève ? »**
Elle ne répond qu'à partir de 4 passages du manuel et cite la page ; si la notion n'y est pas, elle le dit. Nos
tests montrent aussi ses limites : la porte « pas dans le cours » n'arrête pas bien le hors-sujet, d'où la
notation par deux enseignants prévue avant le pilote et le bouton *Ask my teacher* dans chaque réponse.

**2. « Les données des enfants partent-elles à l'étranger ? »**
Les élèves s'inscrivent avec un pseudonyme ; noms, téléphones et e-mails tapés dans une question sont masqués
avant tout envoi ; le mode hors-ligne n'envoie rien. Pour le pilote, l'école s'enregistre auprès de la NCSA
(loi n° 058/2021) et nous demandons l'autorisation de transfert, ou nous hébergeons au Rwanda.

**3. « Pourquoi un élève de zone rurale l'utiliserait-il ? »**
Parce qu'il n'a pas besoin d'être connecté pour réviser : 0,28 Mo à télécharger une fois, sur n'importe quel
téléphone, et le kinyarwanda pour comprendre un manuel écrit en anglais. Le petit modèle local est une option
pour les téléphones plus puissants, jamais une obligation.
