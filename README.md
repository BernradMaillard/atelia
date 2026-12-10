<img src="docs/assets/atelia-logo.png" alt="Atelia AI" width="420">

# API RAG éducation : un tuteur IA à partir de vos cours et anciens sujets

Ce kit crée une **API** qu'une application d'éducation (web ou mobile) peut appeler.
L'élève pose une question ; l'API cherche les passages utiles dans **vos cours et vos anciens sujets**,
puis demande à un modèle de langage (gpt-oss, Gemma, etc.) de répondre **à partir de ces passages seulement**,
en citant ses sources et en guidant l'élève par des indices.

Aucun GPU n'est nécessaire, ni sur votre ordinateur ni sur le serveur : le modèle tourne chez un fournisseur gratuit.

```
Application de l'élève
        │  POST /ask  { "question": "...", "mode": "indice" }
        ▼
API (ce kit, hébergée gratuitement sur Render)
   1. cherche dans l'index de vos documents (BM25, mots-clés)
   2. vérifie que la notion est bien dans le cours, sinon répond « pas dans le cours »
   3. envoie la consigne pédagogique + les extraits au modèle
        │
        ▼
Modèle hébergé (Groq gratuit : gpt-oss-20b ou gpt-oss-120b)
        │
        ▼
Réponse + sources citées  →  application de l'élève
```

## Atelia, édition compétition (décembre 2026)

- **Démarrer en moins de 30 minutes :** [`QUICKSTART.md`](QUICKSTART.md)
- **Schéma d'architecture :** [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- **Livrables du concours (phases 1 à 5) :** [`docs/competition/`](docs/competition/) — plan sur 10 jours, registre
  des risques pour les mineurs, séquence pédagogique, protocoles de test, coût et latence, démo de 7 minutes,
  note de recommandation.
- **Évaluation :** [`eval/`](eval/) — 30 questions S6, 20 items EN/RW, 25 attaques (+ 10 hors échantillon),
  benchmark de modèles, Kappa de Cohen, projection de coûts ; résultats dans `eval/results/`.
- **Nouveautés :** comptes et rôles (élève, enseignant, admin ; sessions de 12 h), garde-fous d'entrée et de
  sortie, lecteur de chapitres EN/RW, séquence guidée sur la demi-vie, espace enseignant, application
  installable qui fonctionne **hors-ligne** sur 8 chapitres (recherche JavaScript, petit modèle Qwen2.5 en option).

## L'application web des élèves

Le kit contient aussi une application web prête à l'emploi (`web/index.html`), servie par l'API elle-même :
ouvrez simplement l'adresse de l'API (`http://127.0.0.1:8000/` en local, `https://<nom-du-service>.onrender.com/` en ligne).

- Quatre modes : **Explain** (explication), **Hint** (indice), **Check answer** (correction) et **Practice** (exercice de type examen).
  Après un exercice, l'application passe d'elle-même en mode correction pour vérifier la réponse de l'élève.
- Chaque réponse montre ses sources (livre ou épreuve, avec la page) ; un clic sur un numéro [1] ouvre l'extrait.
- Formules affichées proprement (KaTeX), interface pensée d'abord pour le téléphone, conversation gardée dans le navigateur.
- L'application appelle `POST /web/ask` : pas besoin de clé (elle serait visible dans la page),
  mais des limites protègent votre quota : `WEB_LIMIT_PER_STUDENT` questions par élève sur 10 minutes (20 par défaut)
  et `WEB_LIMIT_PER_DAY` questions par jour pour toute l'application (60 par défaut, sous le quota gratuit de Groq).
- **Deux langues** : un sélecteur EN / RW change l'interface et la langue des réponses. L'élève peut écrire en
  kinyarwanda ou en anglais : la question est traduite en mots-clés anglais pour chercher dans les manuels, et les
  termes du manuel restent entre parenthèses dans la réponse. Les textes en kinyarwanda de l'interface
  (`web/index.html`, objet `TEXT.rw`) sont à faire relire par un locuteur natif.
- **Chapitres** : l'indexation repère les unités des manuels (« UNIT 5: ... ») grâce au sommaire et aux numéros de
  page ; chaque passage porte sa matière, son thème (unité) et sa page. L'élève peut limiter la recherche à un chapitre.
- **« Explain more simply »** réexplique la même notion plus simplement ; **« Ask my teacher »** prépare un message
  (question, réponse et pages) à envoyer à l'enseignant quand l'élève a un doute.
- L'interface dit clairement que le tuteur est une IA (badge « AI », message d'accueil et avertissement).
- `APP_NAME` change le nom affiché ; `WEB_APP=false` désactive l'application et ne laisse que l'API.
- La route `/ask`, protégée par `APP_API_KEY`, reste disponible pour une autre application (mobile, par exemple).

## Kinyarwanda : la traduction « en sandwich »

Les modèles de langage écrivent encore mal le kinyarwanda. Le mode sandwich les fait travailler là où ils sont fiables :
1. la question de l'élève est traduite en anglais (la langue des manuels) ;
2. le tuteur répond en anglais, à partir des passages du manuel ;
3. la réponse est traduite en kinyarwanda. L'élève peut toujours afficher la version anglaise.

Les formules, les références [1] et les termes du **glossaire** ne sont jamais traduits.
`glossaire.csv` : une ligne par terme ; colonne `rw` vide pour garder le terme anglais du manuel,
remplie pour imposer un terme kinyarwanda. Faites-le valider par des enseignants rwandais.

Réglage `TRANSLATOR` dans `.env` :

| Valeur | Traducteur | À savoir |
|---|---|---|
| `none` (défaut) | aucun : le modèle répond directement en kinyarwanda | comparaison de référence |
| `google` | Google Cloud Translation, clé `GOOGLE_TRANSLATE_API_KEY` | 500 000 caractères gratuits par mois, puis 20 $ par million (déc. 2026) ; une réponse fait environ 1 500 caractères |
| `llm` | un modèle de langage, éventuellement plus fort que le tuteur : `TRANSLATE_LLM_BASE_URL`, `TRANSLATE_LLM_MODEL`, `TRANSLATE_LLM_API_KEY` | par défaut, le même modèle que le tuteur |
| `nllb` | modèle NLLB affiné pour l'éducation par Digital Umuganda (`NLLB_MODEL`), sur la machine | `pip install transformers sentencepiece torch` ; lent sans GPU, trop lourd pour Render gratuit ; licence non commerciale du modèle NLLB d'origine |

Si la traduction échoue, l'élève reçoit la réponse en anglais avec un message d'explication, plutôt que rien.
Pour la phase de tests, comparez `none`, `google` et `llm` sur les mêmes items bilingues, notés par des locuteurs natifs.

## 1. Les briques gratuites (vérifiées en décembre 2026)

| Brique | Service | Ce qui est gratuit | Limite à connaître |
|---|---|---|---|
| Modèle | **Groq** (gpt-oss-20b, gpt-oss-120b) | Clé sans carte bancaire | Limites par modèle (requêtes et tokens par minute et par jour) : à vérifier dans la console Groq, elles changent |
| Hébergement de l'API | **Render** (Free web service) | 750 h/mois, 512 Mo de RAM | Se met en veille après 15 min sans requête ; le réveil prend environ 1 min |
| Code | **GitHub** | Dépôt public ou privé | — |
| Recherche | BM25, inclus dans l'API | Rien à installer en plus | Recherche par mots-clés (voir § 7) |

Ordre de grandeur : une question consomme environ 2 500 à 3 500 tokens (consigne + extraits + réponse).
Le quota gratuit de Groq permet donc **quelques dizaines de questions par jour** : parfait pour développer et faire une démo, pas pour une classe entière.

## 2. Essayer sur votre ordinateur (CPU seulement)

Prérequis : Python 3.10 ou plus.

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate      Linux/Mac : source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows : copy .env.example .env
```

Dans `.env`, mettez `LLM_PROVIDER=mock` pour un premier essai sans clé (réponses simulées).

```bash
python -m rag.ingest          # construit l'index à partir du dossier data/
uvicorn app:app --reload      # lance l'API
```

Ouvrez **http://localhost:8000/docs** : vous pouvez tester `/ask` directement dans le navigateur.

Pour des vraies réponses : créez une clé gratuite sur https://console.groq.com/keys, mettez-la dans `LLM_API_KEY`
et remettez `LLM_PROVIDER=openai_compat`.

Tests automatiques : `pip install pytest` puis `python -m pytest -q`.

## 3. Ajouter vos documents

```
data/
  cours/    → supports de cours, manuels, fiches (un fichier par chapitre, c'est l'idéal)
  sujets/   → anciens sujets d'examen, avec leur corrigé dans le même fichier si possible
```

- Formats lus : `.pdf` (avec du texte sélectionnable), `.docx`, `.txt`, `.md`.
- **PDF scannés** (photos de pages) : le texte n'est pas lisible tel quel. Passez-les d'abord à l'OCR,
  par exemple avec `ocrmypdf` dans un notebook Kaggle ou Colab gratuit, puis remettez le PDF obtenu dans `data/`.
- Les PDF gardent leur numéro de page : l'API le renvoie dans les sources.
- Supprimez les deux fichiers `exemple_…` : ils ne servent qu'aux tests.

### Transcrire un manuel PDF en Markdown (recommandé pour les manuels du REB)

Le texte des PDF du REB est souvent mal encodé (formules, symboles, lettres grecques). Le script Python
`scripts/transcription/transcrire.py` extrait tout le contenu d'un manuel et le convertit en fichiers `.md`,
un par unité :

- **texte** décodé à partir des polices du PDF (plus de « ͶǤʹǤͳ » à la place de « 4.2.1 ») ;
- **formules** converties en LaTeX (`$...$`, `$$...$$`), ou gardées en image si la lecture est douteuse ;
- **figures** recadrées et enregistrées dans `images/`, insérées à leur place dans le texte ;
- **tableaux** en tableaux Markdown, titres et listes reconnus, en-têtes et pieds de page retirés ;
- un repère `<!-- pdf-page: N -->` en tête de chaque page, pour citer la page du livre.

```bash
pip install -r scripts/transcription/requirements.txt   # + Tesseract (voir le README du script)
python scripts/transcription/transcrire.py data/cours/REB_Physics_S6_Student_Book.pdf --out sortie_markdown
```

Copiez ensuite les fichiers d'un livre (`Unit-*.md`, `00-Introduction.md` et `images/`) dans
`data/cours/Student_Book/` (ou `Teacher_Guide/`, `Experiments_Guide/`), puis lancez `python -m rag.ingest`.
Quand ce dossier existe, l'indexation lit le Markdown **à la place** du PDF du même livre ; les citations
gardent le nom du PDF et ses numéros de page. Supprimez le dossier pour revenir au PDF. Les figures sont
servies par l'application sous `/media/<livre>/<image>` (jamais le texte ni les PDF). Détails :
[`scripts/transcription/README.md`](scripts/transcription/README.md).
- Après chaque ajout : `python -m rag.ingest` (en ligne, Render le fait à chaque déploiement).

## 4. Mettre l'API en ligne gratuitement (Render)

1. Créez un dépôt sur GitHub et envoyez-y ce dossier (le fichier `.env` n'est pas envoyé, c'est voulu).
2. Créez un compte sur https://render.com, puis **New → Blueprint** et choisissez votre dépôt.
   Render lit `render.yaml` et prépare le service gratuit.
3. Render vous demande deux secrets :
   - `LLM_API_KEY` : votre clé Groq ;
   - `APP_API_KEY` : une longue chaîne que vous inventez ; votre application l'enverra pour prouver qu'elle a le droit d'appeler l'API.
4. Attendez la fin du déploiement. Votre API répond sur `https://<nom-du-service>.onrender.com`.
   Vérifiez avec `https://<nom-du-service>.onrender.com/health`.

Pour changer de matière ou de niveau : modifiez `MATIERE`, `NIVEAU` et `LANGUE` dans les variables d'environnement de Render.

## 5. Appeler l'API depuis votre application

```bash
curl -X POST https://<nom-du-service>.onrender.com/ask \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <votre APP_API_KEY>" \
  -d '{"question": "Pourquoi le courant est le même avant et après une lampe ?", "mode": "indice", "niveau": "Première"}'
```

```javascript
const res = await fetch("https://<nom-du-service>.onrender.com/ask", {
  method: "POST",
  headers: { "Content-Type": "application/json", "X-API-Key": APP_API_KEY },
  body: JSON.stringify({
    question: "Que dit la loi des nœuds ?",
    mode: "explication",              // explication | indice | correction | entrainement
    historique: [],                   // derniers échanges : [{ role: "user"|"assistant", content: "..." }]
  }),
});
const data = await res.json();       // { reponse, trouve, sources: [{numero, source, type, page, extrait, score}], modele }
```

Les quatre modes :

| Mode | Ce que fait le tuteur |
|---|---|
| `explication` | Explique pas à pas avec un exemple du cours, puis pose une question de vérification |
| `indice` | Donne seulement un indice, jamais la réponse |
| `correction` | L'élève envoie sa réponse à un exercice ; le tuteur dit ce qui est juste ou faux, et pourquoi |
| `entrainement` | Propose un nouvel exercice inspiré des anciens sujets (recherche limitée au dossier `sujets/`) |

Codes de réponse : `401` clé absente ou fausse, `429` quota du modèle atteint (réessayer plus tard),
`502` fournisseur du modèle en erreur. Si la notion n'est pas dans vos documents, l'API répond `trouve: false`
**sans appeler le modèle** : cela économise le quota et évite les inventions.

## 6. Changer de modèle (trois variables suffisent)

L'API parle à tout fournisseur compatible OpenAI. Changez `LLM_BASE_URL`, `LLM_MODEL` et `LLM_API_KEY` :

| Fournisseur | LLM_BASE_URL | Remarque |
|---|---|---|
| Groq (par défaut) | `https://api.groq.com/openai/v1` | `openai/gpt-oss-20b` ou `openai/gpt-oss-120b` |
| Google AI Studio (Gemma, Gemini) | `https://generativelanguage.googleapis.com/v1beta/openai/` | Voir l'avertissement ci-dessous |
| Ollama sur un ordinateur | `http://localhost:11434/v1` | Pour un modèle ouvert en local (pas adapté à 2 Go de GPU) |
| Votre modèle fine-tuné | URL d'un serveur vLLM | Hébergement payant : il n'existe pas d'hébergement GPU gratuit et permanent |

**Avertissement Google AI Studio** : les conditions de l'API Gemini exigent d'avoir 18 ans et interdisent de l'utiliser
dans une application destinée aux moins de 18 ans ou susceptible d'être utilisée par eux. En gratuit, Google peut aussi
utiliser les questions et réponses pour améliorer ses produits. À réserver à vos tests personnels, pas à une
application pour des élèves du secondaire. Vérifiez de la même façon les conditions de tout fournisseur avant
d'ouvrir l'application à des mineurs.

`LLM_REASONING_EFFORT=low` (gpt-oss) donne des réponses plus rapides et économise les tokens.
Si une réponse arrive vide, augmentez `LLM_MAX_TOKENS`.

## 7. Améliorer la recherche

- BM25 cherche par mots-clés. Il marche bien quand l'élève emploie les mots du cours.
- Si l'élève écrit dans une autre langue que vos documents (kinyarwanda, anglais…), mettez `REWRITE_QUERY=true` :
  le modèle traduit d'abord la question en mots-clés dans la langue du cours (`LANGUE_DOCUMENTS`). Cela coûte une requête de plus.
- `MIN_COVERAGE` (0,5 par défaut) règle la sévérité : c'est la part des mots de la question qu'on doit retrouver
  dans un passage pour répondre. Plus haut, l'API dit plus souvent « pas dans le cours » ; plus bas, elle répond plus souvent.
- `TOP_K` (4 par défaut) : nombre d'extraits envoyés au modèle. Plus d'extraits = plus de contexte, mais plus de tokens.

## 8. Passer à l'échelle

Quand l'application aura de vrais utilisateurs, les quotas gratuits ne suffiront plus. Deux changements, sans toucher au code :
- **Modèle** : passer Groq en offre payante, à l'usage (0,17 $ par million de tokens en entrée et 0,36 $ en sortie
  pour gpt-oss-20b, prix en vigueur depuis le 1er décembre 2026). Pour 10 000 élèves × 20 questions par mois, cela fait
  environ 82 $ par mois (détail et scénarios : `docs/competition/06-cost-latency-model.md`).
- **Hébergement** : passer le service Render sur une instance payante (à partir de 7 $ par mois) pour supprimer la mise en veille.

## 9. Sécurité

- Gardez `APP_API_KEY` secrète et changez-la si elle fuite.
- N'envoyez aucune donnée personnelle d'élève (nom, téléphone, école) dans les questions : l'API n'en a pas besoin.
- Limitez `ALLOWED_ORIGINS` au domaine de votre application quand elle sera en ligne.
