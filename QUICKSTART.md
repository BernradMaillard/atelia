# Démarrer Atelia en moins de 30 minutes

Objectif : une personne qui reprend le projet le fait tourner sur son ordinateur, puis en ligne, sans aide.
Durées indicatives sur un ordinateur portable ordinaire (CPU, pas de GPU).

## 0. Prérequis (5 min)

- Python **3.12** (3.10 minimum) et Git.
- Une clé Groq gratuite : <https://console.groq.com/keys> (ou `LLM_PROVIDER=mock` pour essayer sans clé).

## 1. Installer (5 min)

```bash
git clone <adresse-du-dépôt> atelia && cd atelia
python -m venv .venv
# Windows : .venv\Scripts\activate        Linux / Mac : source .venv/bin/activate
pip install -r requirements.txt
```

## 2. Configurer (3 min)

```bash
cp .env.example .env          # Windows : copy .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Ouvrez `.env` et remplissez au minimum :

| Variable | Valeur |
| --- | --- |
| `LLM_API_KEY` | votre clé Groq (collez-la vous-même ; ne la partagez jamais) |
| `JWT_SECRET` | la longue chaîne affichée par la commande ci-dessus |
| `AUTH_REQUIRED` | `true` (connexion obligatoire) ou `false` pour une démo ouverte |
| `TRANSLATOR` | `llm` pour le kinyarwanda en sandwich, `none` pour répondre directement |

Sans `JWT_SECRET`, l'application en invente un à chaque démarrage : toutes les sessions sont alors perdues au redémarrage.

## 3. Construire l'index (1 à 3 min)

```bash
python -m rag.ingest
```

Attendu : environ 2 600 passages, `index/chapters.json` (14 unités) et `index/offline_pack.json` (8 chapitres).

## 4. Comptes de démonstration (1 min)

```bash
# mots de passe : 8 caractères minimum avec une lettre, un chiffre et un symbole
export DEMO_ADMIN_PASS='...' DEMO_TEACHER_PASS='...' DEMO_STUDENT_PASS='...'
# Windows PowerShell : $env:DEMO_ADMIN_PASS='...'; $env:DEMO_TEACHER_PASS='...'; $env:DEMO_STUDENT_PASS='...'
python scripts/seed_demo_users.py
```

Crée `admin_demo`, `teacher_demo` et `student_demo`. Les élèves peuvent aussi s'inscrire eux-mêmes (pseudonyme).

## 5. Lancer (1 min)

```bash
uvicorn app:app --reload
```

- Application : <http://127.0.0.1:8000/> (sur téléphone : « Ajouter à l'écran d'accueil »).
- Documentation de l'API : <http://127.0.0.1:8000/docs>.
- Essai hors-ligne : onglet **Me** → *Download offline pack*, puis Chrome → outils de développement → *Network* →
  *Offline*, rechargez : les chapitres et le tuteur hors-ligne restent disponibles.

## 6. Vérifier (2 min)

```bash
python -m pytest -q                       # tests (sans clé ni internet ; Node.js en plus pour les tests JavaScript)
python -m eval.run_red_team               # 25 invites adverses, sans puis avec garde-fous
python -m eval.cost_latency_projection --index index/chunks.json --pack index/offline_pack.json
python -m eval.run_benchmark --models groq:openai/gpt-oss-20b --limit 10   # mesure réelle (consomme le quota)
```

## 7. Mettre en ligne sur Render (10 min)

1. Poussez le dépôt sur GitHub (dépôt **privé** : les manuels REB ne doivent pas être republiés).
2. Render → *New* → *Blueprint* → choisissez le dépôt : `render.yaml` crée le service (build : installation puis
   `python -m rag.ingest`).
3. Dans *Environment*, saisissez `LLM_API_KEY`, `JWT_SECRET`, `APP_API_KEY` et, pour garder les comptes entre deux
   redémarrages, `DATABASE_URL` (PostgreSQL gratuit Render ou Neon). Sans `DATABASE_URL`, les comptes SQLite
   disparaissent à chaque redéploiement.
4. Le service gratuit s'endort après 15 minutes sans visite : la première question peut prendre jusqu'à une minute.

## Où trouver quoi

| Besoin | Fichier |
| --- | --- |
| Schéma d'ensemble | `docs/ARCHITECTURE.md` |
| Livrables du concours | `docs/competition/` |
| Jeux d'évaluation et scripts | `eval/` (résultats dans `eval/results/`) |
| Glossaire EN → RW | `glossaire.csv` |
| Pré-traduction du pack | `python scripts/pretranslate_offline.py --max-chapters 8 --provider llm` |
