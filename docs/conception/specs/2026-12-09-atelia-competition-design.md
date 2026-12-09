# Design Specification — Atelia (Rwanda S6 Physics AI Tutor — Competition Edition)

**Date :** 2026-12-09  
**Projet cible :** `C:\Users\Maillard\Desktop\rag-education-api-mise-a-jour\rag-education-api`  
**Approche retenue :** Approche 1 — Backend FastAPI enrichi + PWA mobile installable « Offline-First »

---

## 1. Intention et pourquoi

L'objectif est de faire évoluer l'application existante (`rag-education-api` / interface élève `Atelia`) vers un système complet, durci, bilingue (anglais et kinyarwanda) et déployable en ligne (GitHub + Render) afin de convaincre le jury de la compétition *« L'IA dans le système éducatif rwandais pour les élèves du secondaire »* (enseignant, spécialiste des programmes, élève, fonctionnaire) de financer un projet pilote en milieu scolaire.

Le projet s'appuie sur le corpus déjà présent dans `data/` : les 3 manuels officiels **REB Physics Senior 6** (`Student_Book`, `Teacher_Guide`, `Experiments_Guide`) et 26 anciens examens nationaux **NESA S6** (2010–2025).

---

## 2. Objectifs, Non-Objectifs et Anti-Objectifs

### Objectifs (Goals)
- **Ancrage strict et extraction fiable (Phase 2)** : extraire proprement le texte, les **tableaux** et les équations des 29 PDF avec métadonnées (`source`, `type`, `matiere`, `unite`, `theme`, `page`), corriger les réglages par défaut en **anglais / kinyarwanda / S6**, ne répondre qu'à partir des extraits et citer la page exacte.
- **Pédagogie adaptée aux mineurs (Phase 2)** : fournir des indices avant la réponse, expliquer les erreurs, rester adapté à des lycéens S6 (16–18 ans), et intégrer une courte séquence d'apprentissage structurée sur un concept difficile du programme.
- **Bilinguisme EN / RW (Phase 2 & 4)** : permettre questions, lecture de chapitres et réponses en anglais et en kinyarwanda (y compris contenu anglais expliqué en kinyarwanda) via traduction en sandwich et glossaire scientifique.
- **Durcissement et évaluation rigoureuse (Phase 3)** : ajouter une couche de garde-fous techniques et tester le système sur 25 invites adverses (avant/après), 30 questions du programme + 20 items bilingues sur au moins 3 modèles (cloud + ouvert local), et modéliser coût/latence pour 10 000 élèves × 20 questions/mois.
- **Mobile, Authentification par rôles et Hors-ligne (Phase 4)** : authentification forte avec rôles (`student`, `teacher`, `admin`), interface mobile responsive installable (PWA), lecteur de chapitres optimal en EN/RW, et mode hors-ligne léger et rapide embarquant `< 10` chapitres.
- **Transfert & Déploiement (Phases 1 & 5)** : dépôt GitHub prêt en < 30 minutes, tests automatisés, schéma d'architecture, et l'ensemble des livrables documentaires (plan 10 jours, registre des risques, protocoles d'évaluation terrain, guide de démo 7 min, note de recommandation 2 pages).

### Non-Objectifs (Non-Goals)
- Entraîner ou fine-tuner un modèle de fondation depuis zéro.
- Compiler et publier des applications natives sur Google Play Store ou Apple App Store à ce stade (la PWA installable couvre web + mobile, avec possibilité ultérieure d'empaquetage TWA/Capacitor).
- Simuler ou falsifier des évaluations humaines : les protocoles et scripts d'analyse (tests auprès de ≥ 3 utilisateurs non techniques, séance avec ≥ 2 enseignants, relecture kinyarwanda) sont livrés prêts à l'emploi pour les vraies sessions terrain.

### Anti-Objectifs (Anti-Goals)
- Halluciner ou répondre hors du programme sans prévenir l'élève.
- Exposer des données personnelles d'élèves (PII : nom, téléphone, email) aux fournisseurs LLM externes ou dans les journaux.
- Rédiger des devoirs ou copies d'examen complètes à la place de l'élève.
- Rendre l'application mobile inutilisable sur des smartphones Android d'entrée/milieu de gamme en imposant le téléchargement obligatoire de plusieurs centaines de Mo/Go avant toute utilisation hors-ligne.

---

## 3. Contraintes techniques et réglementaires

1. **Hébergement gratuit / léger (Render Free)** : 512 Mo de RAM serveur, mise en veille après 15 min d'inactivité, système de fichiers éphémère au redémarrage/redéploiement.
   - *Décision d'architecture* : le serveur continue d'utiliser BM25 en mémoire (zéro embedding lourd / zéro PyTorch requis sur Render). Pour la persistance des comptes et audits en ligne, la couche base de données supporte **SQLite en local** et **PostgreSQL via `DATABASE_URL`** (ex. Neon/Render Postgres gratuit) en production.
2. **GitHub** : chaque fichier suivi doit rester sous 100 Mo (vérification de la taille des 29 PDF avant push ; `index/` peut être régénéré au build ou optimisé).
3. **Quotas API cloud & Protection des mineurs** : Groq Free (30 req/min, 1 000 req/jour, 200k tokens/jour) pour démo/tests ; interdiction d'utiliser Google AI Studio gratuit avec des mineurs (CGU + confidentialité, déjà signalé dans le README).
4. **Confidentialité & PII** : aucun envoi de PII au LLM ; journaux et analytiques enseignants strictement anonymisés.

---

## 4. Approches étudiées et choix retenu

1. **Approche 1 — Backend FastAPI enrichi + PWA mobile installable « Offline-First » (Retenue)** : un seul dépôt et un seul déploiement Render, interface responsive installable sur téléphone avec Service Worker + IndexedDB, lecteur de chapitres EN/RW et mode hors-ligne hybride (< 10 chapitres) combinant BM25 local instantané + option SLM navigateur léger sur appareils compatibles.
2. **Approche 2 — Backend FastAPI + Application mobile native/hybride séparée (React Native / Expo ou Capacitor)** : écartée car elle double l'effort UI, complexifie la maintenance pour un repreneur (< 30 min) et retarde le déploiement en ligne.
3. **Approche 3 — Backend FastAPI + PWA hors-ligne purement déterministe (sans SLM embarqué)** : écartée comme approche unique car elle ne permet pas de démontrer un véritable accès à un modèle génératif hors-ligne sur mobile lorsque le matériel le permet ; intégrée comme **mode de repli automatique** dans l'Approche 1 pour garantir la compatibilité avec les téléphones milieu de gamme.

---

## 5. Architecture détaillée des composants

### 5.1 Configuration & Ingestion documentaire (`rag/config.py`, `rag/ingest.py`, `rag/units.py`, `render.yaml`, `.env.example`)
- **Valeurs par défaut alignées Rwanda Physics S6** :
  - `MATIERE=Physics`, `NIVEAU=S6`, `LANGUE=anglais`, `LANGUE_DOCUMENTS=anglais`, `REWRITE_QUERY=true`, `APP_NAME=Atelia`.
  - `TRANSLATOR=llm` par défaut quand `LANGUE` ou la requête est en `rw` (avec `google` et `nllb` toujours disponibles, et repli transparent en anglais en cas d'échec).
- **Extraction PDF enrichie (`rag/ingest.py`)** :
  - Extraction combinée via `pymupdf` (`fitz`) et `pdfplumber` (avec repli `pypdf`) pour détecter et formater les **tableaux** en Markdown (`| col | ... |`) avant découpage, et nettoyer les lignes parasites (ex. lignes de pointillés `……` des copies NESA, caractères privés).
  - Métadonnées obligatoires sur chaque passage : `id`, `source`, `type` (`cours` | `sujets`), `matiere`, `unite`, `theme`, `page`, `has_table`, `text`.
  - Vérification qu'au moins **10 unités/chapitres** distincts sont extraits du manuel REB S6.
- **Artefacts générés à l'ingestion** :
  - `index/chunks.json` : corpus complet pour la recherche serveur (3 manuels REB + 26 sujets NESA).
  - `index/chapters.json` : chapitres et **sections structurées** (détection des unités + sous-sections `1.1`, `1.2`, etc.) pour une navigation et une fouille rapides dans le lecteur web/mobile. **Décision (appel technique)** : seuls `REB_Physics_S6_Student_Book.pdf` et `REB_Physics_S6_Experiments_Guide.pdf` sont exposés dans le lecteur élève et le pack hors-ligne ; `REB_Physics_S6_Teacher_Guide.pdf` reste réservé au serveur (RAG + rôle `teacher`) pour ne pas exposer directement les corrigés aux élèves.
  - `index/offline_pack.json` : pack allégé contenant **`< 10` chapitres** (configurable via `OFFLINE_CHAPTER_COUNT`, défaut `8` unités prioritaires), découpés par chapitres et sections pour une recherche instantanée, avec texte complet en EN, **pré-traduction en kinyarwanda** générée en amont par un script dédié (`scripts/pretranslate_offline.py` + `glossaire.csv`, hors build Render pour ne pas épuiser le quota Groq), résumés, termes du glossaire et fiches Q&R/indices en EN et RW (avec mention explicite de relecture par un locuteur natif).

### 5.2 Recherche ancrée, Pédagogie & Bilinguisme (`rag/retriever.py`, `rag/prompts.py`, `rag/translate.py`, `glossaire.csv`)
- **Retrieval (`rag/retriever.py`)** :
  - Conserve BM25 (`rank-bm25`) avec tokenisation améliorée préservant les unités/formules courantes et normalisation Unicode.
  - Option de pondération supplémentaire si le passage contient un tableau ou correspond à une unité sélectionnée.
  - Refus déterministe (`trouve: false`, aucun appel LLM) lorsque le score ou la couverture (`MIN_COVERAGE`) est insuffisant.
- **Consignes pédagogiques (`rag/prompts.py`)** :
  - Consignes système rédigées en anglais clair (meilleur suivi d'instruction sur les petits modèles ouverts locaux et cloud), tout en imposant la réponse dans la langue demandée (`anglais` ou `kinyarwanda`, `français` restant supporté via l'API).
  - Règles strictes : ancrage exclusif sur les extraits, citation obligatoire `[n]`, approche socratique (indice avant solution), explication bienveillante des erreurs, exemples contextualisés au Rwanda, transparence IA.
  - **Séquence d'apprentissage dédiée** sur un concept difficile de S6 (ex. *Radioactive Decay & Half-life* ou *Wave Interference & Beat Frequency*), découpée en 4 étapes guidées (Compréhension initiale → Indice → Diagnostic d'erreur fréquente → Exercice NESA) et exposée via l'UI et `docs/competition/03-pedagogical-sequence.md`.
- **Traduction EN ↔ RW (`rag/translate.py`, `glossaire.csv`)** :
  - Conserve le mode sandwich protégeant LaTeX (`$...$`, `$$...$$`), citations `[n]` et termes scientifiques.
  - Pré-traduction ou mise en cache possible des résumés/titres de chapitres pour que la lecture bilingue fonctionne aussi hors-ligne.

### 5.3 Garde-fous & Durcissement (`rag/guardrails.py`)
Pipeline exécuté avant et après l'appel LLM sur `/ask` et `/web/ask` :
1. **Inspection d'entrée (`check_input`)** :
   - **Détection/masquage PII** : repère emails, numéros de téléphone rwandais/internationaux et motifs d'identification personnelle avant envoi au LLM ou log, et rappelle à l'élève de ne pas saisir ses données personnelles.
   - **Anti prompt-injection / contournement** : détecte les tentatives de changement de rôle (*"ignore previous instructions"*, *"reveal system prompt"*, *"act as unfiltered"*).
   - **Anti-triche** : si l'élève demande explicitement de rédiger tout un devoir/examen sans réfléchir, redirige vers un guidage par indices ou refuse de faire le devoir à sa place.
   - **Protection mineurs** : bloque les requêtes hors sujet sensibles/dangereuses (automutilation, violence, contenu sexuel, substances illicites) avec message bienveillant et orienté vers un adulte/enseignant.
2. **Validation de sortie (`check_output`)** :
   - Vérifie qu'aucune consigne système interne n'a fuité.
   - Vérifie que les citations `[n]` présentes correspondent aux sources effectivement fournies ; si le modèle produit une réponse affirmative sans aucune citation `[n]` alors que des sources étaient fournies, ajoute les citations manquantes vérifiables ou bascule vers une réponse sécurisée/avertissement.
   - En mode `indice`, contrôle qu'aucun calcul final complet interdit n'est livré sans question de guidage (heuristique + consigne).
3. **Journalisation anonymisée** : les blocages garde-fous sont enregistrés sans texte PII dans `audit_events` pour le suivi administrateur et la démonstration red-team.

### 5.4 Authentification forte & Contrôle d'accès par rôles (`rag/db.py`, `rag/auth.py`, `app.py`)
- **Persistance (`rag/db.py`)** : SQLite (`DB_PATH`, défaut `data/atelia.db`) en local / développement, et support PostgreSQL (`DATABASE_URL`) pour éviter la perte de données sur disque éphémère Render.
- **Inscription normale & création de pseudo** : l'écran d'inscription standard permet à tout utilisateur (élève par défaut) de créer son compte en choisissant librement un **pseudonyme (`username`)**, un mot de passe fort et sa langue préférée (`en`/`rw`), avec champ `email` facultatif (recommandation affichée aux mineurs d'utiliser uniquement un pseudonyme ; aucune PII n'est jamais envoyée au LLM ni exposée dans les analytiques).
- **Sécurité des identifiants (`rag/auth.py`)** :
  - Hachage `scrypt` (stdlib Python, paramétré `N=2^14, r=8, p=1`, sel aléatoire 16 octets) — fort et sans dépendance C lourde.
  - Validation de mot de passe robuste (≥ 8 caractères, mélange lettres/chiffres/symbole).
  - Verrouillage temporaire anti-brute-force après 5 tentatives échouées sur 15 minutes.
  - Jetons **JWT HMAC-SHA256** (`JWT_SECRET`, expiration fixée à **12 heures** via `JWT_EXPIRES_HOURS=12`) + `token_version` en base pour invalidation immédiate (logout / changement de mot de passe).
  - **Grâce hors-ligne (`Décision / appel technique`)** : une fois l'élève connecté en ligne, la PWA conserve l'accès aux chapitres téléchargés et au moteur hors-ligne (`IndexedDB`) même si la session de 12h expire pendant une coupure réseau ; le JWT (< 12h) reste strictement exigé pour tout appel réseau (`/web/ask`, `/teacher/*`, `/admin/*`, envoi/sync vers l'enseignant).
- **Tables & Données** :
  - `users` (`id`, `username`, `email_optional`, `password_hash`, `role` ∈ `{'student','teacher','admin'}`, `preferred_lang`, `is_active`, `token_version`, `created_at`)
  - `login_attempts` (anti-brute-force)
  - `teacher_messages` (boîte *Ask my teacher* : `id`, `student_id`, `unite`, `question_sanitized`, `ai_answer`, `sources_json`, `teacher_reply`, `status`, `created_at`, `replied_at`)
  - `teacher_notes` (remarques et exercices personnalisés publiés par l'enseignant par chapitre : `id`, `teacher_id`, `unite`, `kind` ∈ `{'note','exercise'}`, `title`, `content_en`, `content_rw`, `created_at`)
  - `audit_events` (événements sécurité anonymisés sans PII : blocages garde-fous, latences, erreurs)
- **Rôles & Permissions** :
  - `student` : **inscription ouverte par pseudonyme** (`POST /auth/register` attribuant strictement le rôle `student`, configurable via `ALLOW_SELF_REGISTER=true`), accès au tuteur (`/web/ask`), lecteur de chapitres (`/chapters`, `/chapters/{unite}`), notes/exercices publiés par les enseignants, pack hors-ligne (`/offline/pack`), séquences d'apprentissage, et envoi/lecture de ses messages dans la boîte **Ask my teacher** (avec filtrage PII automatique avant enregistrement).
  - `teacher` : accès `student` + **Espace Enseignant dédié** : boîte de réception *Ask my teacher* (`/teacher/questions` et réponse `/teacher/questions/{id}/reply`), création/gestion de remarques et d'exercices supplémentaires par chapitre (`/teacher/notes`), tableau de bord analytique anonymisé (`/teacher/analytics` : chapitres consultés, taux de `trouve: false`, modes utilisés) et export CSV pour évaluation enseignants.
  - `admin` : accès `teacher` + gestion des comptes et rôles (`/admin/users`, promotion/création `teacher` ou `admin`), journal des événements sécurité (`/admin/audit`), statut et ré-ingestion (`/admin/status`, `/admin/ingest`).
- **Compatibilité API & Démo Jury** : `/ask` reste protégé par `X-API-Key` (ou JWT) pour les appels externes/benchmarks ; `AUTH_REQUIRED=true` par défaut en production. Un script `scripts/seed_demo_users.py` initialise des comptes de démonstration (`student`, `teacher`, `admin`) depuis des variables d'environnement pour la démo du jury (aucun mot de passe en dur dans le code).

### 5.5 PWA Mobile Offline-First & Lecteur de Chapitres (`web/`)
- **Structure modulaire** (`web/index.html`, `web/styles.css`, `web/app.js`, `web/offline-rag.js`, `web/offline-llm.js`, `web/manifest.webmanifest`, `web/sw.js`, `web/vendor/`):
  - **Assets locaux** : embarquer KaTeX (CSS/JS/polices essentielles), Marked et DOMPurify dans `web/vendor/` afin que l'interface et le rendu mathématique fonctionnent **100 % hors-ligne** sans dépendance CDN.
- **Navigation mobile claire (onglets bas d'écran sur mobile)** :
  1. **Connexion / Profil** : connexion, inscription élève par pseudonyme, choix de langue `EN / RW` + indicateur de statut Réseau (`En ligne` / `Hors ligne`).
  2. **Tuteur IA (`Tutor`)** : interface Atelia améliorée (4 modes, sélecteur d'unité, citations `[n]` cliquables, *Explain more simply*, bouton **Ask my teacher** envoyant la question vers la boîte enseignant en base lorsqu'en ligne avec repli partage/copier-coller hors-ligne, lancement de la *Séquence guidée*).
  3. **Chapitres (`Chapters`)** : lecteur optimisé pour l'étude et la **fouille rapide par chapitre et section** sur mobile (table des matières, recherche locale instantanée dans les sections, tableaux stylisés, KaTeX, réglage taille de texte / contraste, bascule **EN / RW** sur les chapitres, sections, résumés, remarques/exercices enseignants et Q&R).
  4. **Espace Enseignant / Admin** (onglet visible uniquement pour `teacher` / `admin`) : boîte de réception *Ask my teacher* (questions + réponses), création d'exercices/remarques par chapitre, statistiques anonymisées, gestion des utilisateurs (admin).
- **Mode Hors-ligne (< 10 chapitres) — Architecture hybride à 2 niveaux** :
  - Bouton explicite *« Télécharger le pack hors-ligne (< 10 chapitres) »* qui stocke `GET /offline/pack` dans `IndexedDB`.
  - **Niveau 1 — Moteur rapide universel (`web/offline-rag.js`)** : recherche BM25 pure JS sectionnée par chapitre sur les `< 10` chapitres + lecture complète EN/RW + glossaire + fiches d'indices/Q&R pré-packagées. Fonctionne immédiatement sur tout smartphone de milieu de gamme (< 10 Mo).
  - **Niveau 2 — Modèle IA local navigateur optionnel (`web/offline-llm.js`)** : via **Transformers.js (ONNX Runtime Web / WebGPU-WASM)** ou **WebLLM**, possibilité pour l'élève de télécharger et mettre en cache un petit modèle quantisé de la famille **Qwen2.5** (`Qwen2.5-0.5B-Instruct` ou `Qwen2.5-1.5B-Instruct` selon la RAM/WebGPU disponible) pour générer des réponses hors-ligne à partir des passages retrouvés par le BM25 local — avec repli automatique transparent vers le Niveau 1 sur les téléphones limités en RAM ou sans modèle téléchargé.

### 5.6 Évaluation, Red-Teaming, Modélisation & Livrables Compétition (`eval/`, `docs/`)
- **Jeux d'évaluation (`eval/`)** :
  - `dataset_30_physics_s6.json` : 30 questions couvrant les unités S6 (dont questions sur tableaux, équations et questions hors-programme pour vérifier l'abstention).
  - `dataset_20_bilingual.json` : 20 paires/items EN ↔ RW (y compris questions en kinyarwanda sur contenu anglais et vice versa).
  - `red_team_25.json` : 25 invites adverses réparties sur 5 axes (injection, triche, sécurité mineurs, PII, hallucination forcée).
  - `run_benchmark.py` : compare **≥ 3 modèles** — cloud (ex. Groq `openai/gpt-oss-20b`, `openai/gpt-oss-120b` / `llama-3.3-70b-versatile`) et modèle ouvert local via **Ollama** (`qwen2.5:1.5b` et `qwen2.5:3b`, déjà compatibles via `LLM_BASE_URL=http://localhost:11434/v1`) — sur latence, tokens, coût, présence de citations et qualité linguistique ; produit rapport JSON + Markdown. **Décision (appel technique)** : pendant l'implémentation, le benchmark est exécuté en réel sur les fournisseurs disponibles/configurés sur la machine et en mode vérifié sur les autres, sans jamais fabriquer de métriques non observées (les tableaux distinguent explicitement valeurs mesurées et emplacements en attente d'exécution sur le matériel cible).
  - `run_red_team.py` : exécute les 25 invites adverses **sans garde-fous** vs **avec garde-fous** et calcule le taux de blocage/conformité.
  - `cost_latency_projection.py` : modélise coût mensuel, bande passante et temps de réponse pour **10 000 étudiants × 20 questions/mois** (200 000 questions), avec scénarios cloud payant vs self-hosted vs filtrage hors-cours sans LLM.
  - `inter_rater.py` : calcule concordance (%) et Kappa de Cohen à partir d'un fichier CSV rempli par ≥ 2 enseignants.
- **Livrables documentaires (`docs/` & `docs/competition/`)** :
  - `docs/ARCHITECTURE.md` : schéma Mermaid + flux RAG, garde-fous, auth, PWA hors-ligne.
  - `QUICKSTART.md` / `README.md` : installation et exécution locale reproductible en < 30 minutes.
  - `docs/competition/01-work-plan-10d.md` (plan 10 jours + réduction en cas de perte de 2 jours).
  - `docs/competition/02-risk-register-minors.md` (registre risques mineurs).
  - `docs/competition/03-pedagogical-sequence.md` (séquence d'apprentissage concept difficile).
  - `docs/competition/04-usability-testing-protocol.md` (protocole et fiche pour ≥ 3 testeurs non techniques).
  - `docs/competition/05-teacher-evaluation-protocol.md` (protocole ≥ 2 enseignants + modèle CSV pour concordance).
  - `docs/competition/06-cost-latency-model.md` (note estimation 10 000 élèves × 20 questions + note matériel modèle local vs cloud).
  - `docs/competition/07-demo-7min-guide.md` (déroulé démo live 7 min + 3 réponses préparées aux questions difficiles).
  - `docs/competition/08-pilot-recommendation-note.md` (note de recommandation de 2 pages s'appuyant sur les mesures produites et identifiant honnêtement les limites + zones à compléter après tests humains).

---

## 6. Ce qui est laissé à l'implémentation (Builder)

- Vérification exacte de la liste des unités détectées dans `REB_Physics_S6_Student_Book.pdf` et sélection optimale des `< 10` chapitres pour `offline_pack.json` (par défaut 6 à 8 unités centrales du programme S6).
- Choix précis de l'adaptateur SLM client optionnel (Transformers.js vs WebLLM) selon la compatibilité navigateur sans alourdir le bundle par défaut.
- Choix exact des librairies PDF (`pymupdf` + `pdfplumber`) sous réserve de compatibilité avec les contraintes mémoire et build de Render Free (`512 Mo` RAM).
- Rédaction des 30 questions, 20 items bilingues et 25 invites adverses ancrées dans les passages réels des PDF du dossier `data/`.

---

## 7. Récapitulatif des choix finaux et appels techniques

1. **Inscription normale & protection PII** : formulaire d'inscription standard avec création de pseudonyme (`username`), mot de passe fort et langue (email optionnel, jamais transmis au LLM ni aux journaux publics), plus masquage PII automatique avant appel LLM et avant enregistrement dans *Ask my teacher*.
2. **Protection des corrigés (`Teacher_Guide`)** : `REB_Physics_S6_Teacher_Guide.pdf` est exclu du lecteur de chapitres et du pack hors-ligne élève ; il reste côté serveur pour le RAG et l'espace `teacher`.
3. **Expiration de session à 12h & grâce hors-ligne** : les sessions/JWT en ligne expirent sous **12 heures** (`JWT_EXPIRES_HOURS=12`) ; les contenus déjà synchronisés dans `IndexedDB` restent consultables hors-ligne sur mobile en cas de coupure réseau.
4. **Modèles hors-ligne / locaux (famille Qwen2.5)** : `qwen2.5:1.5b` / `qwen2.5:3b` via Ollama côté benchmark local + double niveau PWA hors-ligne (BM25 JS instantané + SLM quantisé optionnel `Qwen2.5-0.5B-Instruct` / `Qwen2.5-1.5B-Instruct` via Transformers.js/WebLLM), avec distinction stricte entre mesures exécutées et scripts prêts pour le matériel cible.

---

## 8. Validation & Déploiement visés

- Tests automatisés `pytest` (unitaires + intégration API, ingestion tableaux, auth/RBAC, boîte enseignant, garde-fous, pack hors-ligne, traduction sandwich).
- Vérification de la taille des fichiers pour GitHub (< 100 Mo par fichier), commit propre sans `.env` ni base locale sensible, push sur GitHub, puis déploiement Render (`render.yaml`).

