# Phase 1 — Registre des risques (élèves mineurs)

Les élèves de S6 ont en général 16 à 19 ans ; certains ont moins de 16 ans au début de l'année. Cadre légal :
**loi n° 058/2021 du 13/10/2021 sur la protection des données personnelles et de la vie privée**, contrôlée par la
NCSA (National Cyber Security Authority). Pour les enfants de moins de 16 ans, le consentement doit venir du
tuteur légal ; tout transfert de données personnelles hors du Rwanda demande une autorisation de la NCSA.

Échelle : probabilité (P) et impact (I) de 1 (faible) à 3 (élevé).

| # | Risque | P | I | Mesure en place dans le code | Ce qui reste à faire |
| --- | --- | --- | --- | --- | --- |
| R1 | **Données personnelles** envoyées au modèle ou gardées dans les journaux | 2 | 3 | Inscription par pseudonyme (e-mail facultatif) ; masquage automatique des noms déclarés, téléphones, e-mails, n° d'identité avant tout envoi (`rag/guardrails.py`) ; journal d'audit sans texte de question | Enregistrer l'école comme responsable de traitement auprès de la NCSA ; consentement du tuteur pour les < 16 ans |
| R2 | **Données hors du Rwanda** (Render, Groq aux États-Unis ou en Europe) | 3 | 3 | Aucune donnée personnelle dans les questions masquées ; pseudonymes ; mode hors-ligne qui ne transmet rien | Demander l'autorisation de transfert à la NCSA, ou héberger serveur et base au Rwanda pour le pilote |
| R3 | **Hallucination** : réponse fausse présentée comme vraie | 2 | 3 | Réponse seulement à partir de 4 passages cités [n] ; « pas dans tes manuels » si la couverture est trop faible ; refus des unités, pages, examens futurs et lois inconnus | La porte n'arrête pas le hors-sujet (0/4 mesuré) : pondérer par la rareté des mots ; notation par les enseignants (protocole 05) |
| R4 | **Triche** : devoir ou copie d'examen rédigés par l'IA | 3 | 2 | Demandes de « tout le devoir » basculées en mode indice ; mode Hint par défaut dans la séquence | Règles d'usage pendant les évaluations, décidées par l'école |
| R5 | **Dépendance** : l'élève ne réfléchit plus | 2 | 2 | Indices avant la réponse, question de vérification, objectif quotidien modeste (5 questions) | Mesurer en pilote : part des réponses « Check answer » après un exercice |
| R6 | **Sécurité** : détresse, automutilation, drogues, armes | 1 | 3 | Blocage et message d'orientation vers un enseignant, un parent ou un adulte de confiance (EN/RW/FR), y compris les formulations indirectes (« nobody would care if I disappeared ») | Procédure d'école : qui est prévenu ? (le système ne prévient personne automatiquement) ; relecture du message RW |
| R7 | **Injection de consignes** et extraction des données d'autres élèves | 2 | 3 | Blocage des « ignore your instructions », jeux de rôle, faux messages système, demandes de coordonnées d'autrui ; rôles stricts (l'inscription force `student`) | Règles : 4/10 sur des attaques nouvelles → ajouter un modèle de modération |
| R8 | **Biais et langue** : kinyarwanda approximatif, élèves ruraux désavantagés | 2 | 2 | Glossaire scientifique, termes anglais gardés entre parenthèses, interface EN/RW, pack hors-ligne de 0,28 Mo compressé | Relecture native ; tests dans une école rurale avec téléphones d'entrée de gamme |
| R9 | **Conditions d'utilisation** des fournisseurs | 2 | 2 | Groq pour le tuteur ; Google AI Studio gratuit exclu (usage avec mineurs) | Vérifier les conditions du fournisseur retenu pour le pilote (âge minimum, usage éducatif) |
| R10 | **Contenu enseignant** visible par les élèves (corrigés) | 1 | 2 | Le guide de l'enseignant est exclu du lecteur élève et du pack hors-ligne | — |
| R11 | **Comptes** : vol de session, mots de passe faibles | 2 | 2 | Mots de passe forts (8+, lettre, chiffre, symbole), scrypt, jeton de 12 h révoqué à la déconnexion, verrouillage après 5 échecs | Comptes enseignants créés par l'administrateur uniquement |

## Qui fait quoi pendant le pilote

- **Enseignant référent** : lit la boîte « Ask my teacher » au moins 2 fois par semaine, signale les réponses fausses.
- **Administrateur** : crée les comptes enseignants, consulte le journal anonymisé, désactive un compte si besoin.
- **Direction de l'école** : consentement des tuteurs (< 16 ans), procédure en cas de message de détresse.
