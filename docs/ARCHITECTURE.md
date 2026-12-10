# Architecture d'Atelia

Atelia est un tuteur de physique S6 pour les élèves rwandais. Un seul serveur FastAPI (hébergeable sur Render
gratuit, 512 Mo de RAM) sert à la fois l'API et une application web installable (PWA) qui continue de
fonctionner **sans connexion** sur les chapitres téléchargés.

## 1. Vue d'ensemble

```mermaid
flowchart LR
  subgraph Phone["Téléphone de l'élève (PWA installable)"]
    UI["Interface EN / RW<br/>web/app.js"]
    SW["Service worker<br/>web/sw.js<br/>(coquille + polices + KaTeX)"]
    IDB[("IndexedDB<br/>pack < 10 chapitres<br/>≈ 1 Mo, 0,28 Mo compressé")]
    L1["Niveau 1 hors-ligne<br/>BM25 JS<br/>web/offline-rag.js"]
    L2["Niveau 2 hors-ligne (option)<br/>Qwen2.5 0.5B / 1.5B<br/>web/offline-llm.js"]
    UI --- SW
    UI --- IDB
    IDB --> L1
    L1 --> L2
  end

  subgraph Server["Serveur FastAPI (app.py) — Render"]
    AUTH["Comptes & rôles<br/>rag/auth.py (scrypt, JWT 12 h)"]
    GIN["Garde-fous d'entrée<br/>rag/guardrails.py"]
    RET["Recherche BM25 + porte<br/>« pas dans le cours »<br/>rag/retriever.py"]
    PR["Consignes pédagogiques<br/>rag/prompts.py"]
    TR["Traduction sandwich EN↔RW<br/>rag/translate.py + glossaire.csv"]
    GOUT["Garde-fous de sortie<br/>(citations, fuites, PII)"]
    DB[("SQLite / PostgreSQL<br/>rag/db.py<br/>comptes, boîte enseignant,<br/>journal anonymisé")]
  end

  LLM["Modèle en ligne<br/>Groq gpt-oss-20b"]

  UI -- "HTTPS + JWT" --> AUTH
  AUTH --> GIN --> RET --> PR --> LLM
  LLM --> GOUT --> TR --> UI
  AUTH --- DB
  GIN -. "événements sans données personnelles" .-> DB
```

## 2. Préparation des documents (une fois, au déploiement)

```mermaid
flowchart LR
  SRC["3 manuels REB S6 (PDF)"] --> TR["scripts/transcription/transcrire.py<br/>texte décodé, formules LaTeX, figures, tableaux"]
  TR --> MD["data/cours/Student_Book, Teacher_Guide, Experiments_Guide<br/>un .md par unité + images/"]
  MD --> ING["rag/ingest.py<br/>unités, sections, passages<br/>(le Markdown remplace le PDF du même livre)"]
  SUJ["data/sujets (26 épreuves NESA, PDF)"] --> ING
  ING --> CH["index/chunks.json<br/>≈ 2 950 passages"]
  ING --> CP["index/chapters.json<br/>14 unités en sections"]
  ING --> OP["index/offline_pack.json<br/>8 chapitres, sans le guide de l'enseignant"]
  TRS["scripts/pretranslate_offline.py<br/>(traduction RW relue par un natif)"] --> OP
```

Les figures des manuels sont servies par l'application sous `/media/<livre>/<image>` et gardées hors-ligne
après la première lecture d'une leçon.

Le guide de l'enseignant (`Teacher_Guide`) sert à la recherche du tuteur mais n'est **jamais** montré dans le
lecteur des élèves ni mis dans le pack hors-ligne.

## 3. Une question en ligne

```mermaid
sequenceDiagram
  participant E as Élève
  participant A as API /web/ask
  participant G as Garde-fous
  participant R as Recherche BM25
  participant M as Modèle (Groq)
  E->>A: question (EN ou RW) + jeton 12 h
  A->>G: masquer nom / téléphone / e-mail / n° d'identité
  G-->>A: bloqué (injection, sécurité, données d'autrui, hors programme) → réponse de refus
  G->>R: texte de recherche (sans données personnelles ni cadrage de triche)
  R-->>A: 4 passages + couverture ; trop faible → « pas dans tes manuels »
  A->>M: consignes (mode, langue, niveau) + 4 passages numérotés (≈ 1 250 tokens)
  M-->>A: réponse avec citations [n]
  A->>G: vérifier citations, fuites de consignes, données personnelles
  A-->>E: réponse + pages à vérifier (+ traduction RW si activée)
```

## 4. Hors-ligne : qui répond ?

```mermaid
flowchart TD
  Q["Question de l'élève"] --> ON{"Réseau ?"}
  ON -- oui --> API["API en ligne (section 3)"]
  ON -- non --> PK{"Pack téléchargé ?"}
  PK -- non --> MSG["Message : télécharger le pack quand tu seras en ligne"]
  PK -- oui --> S["BM25 JS sur le pack"]
  S --> C{"Couverture ≥ 0,5 ?"}
  C -- non --> NF["« Pas dans tes chapitres téléchargés »"]
  C -- oui --> MDL{"Qwen2.5 chargé sur le téléphone ?"}
  MDL -- oui --> L2["Niveau 2 : réponse générée à partir des passages, avec [n]"]
  MDL -- non / erreur --> L1["Niveau 1 : fiche relue + passages du manuel avec [n]"]
```

Session : le jeton expire après **12 heures** pour tout appel réseau ; hors connexion, l'élève garde l'accès à ce
qui est déjà sur son téléphone (lecture et tuteur hors-ligne) et se reconnecte en revenant en ligne.

## 5. Rôles

| Rôle | Créé par | Peut |
| --- | --- | --- |
| `student` | Inscription libre (pseudonyme + mot de passe fort) | Tuteur, chapitres, séquence, pack hors-ligne, « Ask my teacher », voir ses réponses |
| `teacher` | Un administrateur | + boîte des questions, réponses, remarques et exercices par chapitre, statistiques anonymes, export CSV/JSON |
| `admin` | Un administrateur (ou `scripts/seed_demo_users.py`) | + comptes et rôles, journal anonymisé, reconstruction de l'index |

L'inscription publique force toujours le rôle `student`, même si la requête demande `admin`.

## 6. Choix et limites assumées

- **BM25 plutôt qu'embeddings** : tient dans 512 Mo sans GPU et marche aussi en JavaScript sur le téléphone.
  Mesuré sur 26 questions : la bonne page est dans les 4 passages envoyés pour 25 questions (96 %).
- **La porte « pas dans le cours » est faible face au hors-sujet** : elle compte tous les mots de la question.
  Sur 4 questions hors programme, elle n'en arrête aucune ; c'est alors la consigne donnée au modèle qui doit faire
  refuser. Piste : pondérer la couverture par la rareté des mots (IDF).
- **Formules des PDF** : l'extraction abîme une partie des équations (ex. « A = A₀ e^{-λt} » devient du texte
  cassé) ; le Niveau 1 hors-ligne, qui montre le texte du manuel, en hérite. Piste : transcrire les manuels avec
  un outil qui garde les formules (Marker, MinerU) avant l'indexation.
- **Garde-fous à base de règles** : 25/25 sur le jeu red-team qui a servi à les corriger, mais 4/10 sur 10 attaques
  écrites avant toute correction. Piste : ajouter un modèle de modération (par ex. un classifieur de sécurité)
  avant l'appel au tuteur.
