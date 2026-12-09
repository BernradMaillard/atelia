"""API RAG d'éducation : l'application envoie la question de l'élève, l'API répond à partir des cours.

Lancer en local : uvicorn app:app --reload
  - application web pour les élèves : http://localhost:8000/
  - documentation de l'API          : http://localhost:8000/docs
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from datetime import date
from pathlib import Path
from typing import List, Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from rag import llm, prompts, translate
from rag.config import Settings, get_settings
from rag.ingest import build_index
from rag.retriever import Retriever

WEB_DIR = Path(__file__).resolve().parent / "web"
HISTORY_CHARS = 1200  # longueur gardée par message d'historique : limite les jetons envoyés au modèle
# Langues de réponse proposées par l'application web (l'élève les choisit avec le sélecteur de langue)
WEB_LANGUAGES = {"en": "anglais", "anglais": "anglais", "english": "anglais",
                 "rw": "kinyarwanda", "kinyarwanda": "kinyarwanda", "ikinyarwanda": "kinyarwanda",
                 "fr": "français", "français": "français", "francais": "français"}


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000, description="Message de l'élève")
    mode: Literal["explication", "indice", "correction", "entrainement"] = "explication"
    niveau: Optional[str] = Field(default=None, max_length=100, description="Ex. : Terminale C, Senior 4")
    langue: Optional[str] = Field(default=None, max_length=40, description="Langue de la réponse")
    type_document: Optional[Literal["cours", "sujets"]] = Field(
        default=None, description="Limiter la recherche aux cours ou aux anciens sujets")
    historique: List[Message] = Field(default_factory=list, max_length=20,
                                      description="Derniers échanges, du plus ancien au plus récent")
    unite: Optional[int] = Field(default=None, ge=1, le=99,
                                 description="Limiter les cours à une unité (chapitre) du manuel, voir /web/config")
    style: Optional[Literal["simple"]] = Field(
        default=None, description="« simple » : réexpliquer la même notion plus simplement")


class Source(BaseModel):
    numero: int
    source: str
    type: str
    theme: Optional[str] = None
    page: Optional[int]
    extrait: str
    score: float


class AskResponse(BaseModel):
    reponse: str
    trouve: bool
    sources: List[Source]
    modele: str
    reponse_source: Optional[str] = Field(
        default=None, description="Mode sandwich : la réponse du tuteur dans la langue du manuel, avant traduction")
    traduction: Optional[str] = Field(
        default=None, description="Mode sandwich : traducteur utilisé, ou « echec » (réponse laissée dans la langue du manuel)")


class RateLimiter:
    """Limites en mémoire pour l'application web : par élève (adresse IP) sur 10 minutes, et pour toute
    l'application par jour. Elles protègent le quota gratuit du modèle. Remises à zéro au redémarrage."""

    def __init__(self, per_student: int, per_day: int, window_s: int = 600):
        self.per_student, self.per_day, self.window_s = per_student, per_day, window_s
        self.recent: dict[str, deque] = defaultdict(deque)
        self.day, self.count = date.today(), 0
        self.lock = threading.Lock()

    def check(self, student: str) -> Optional[str]:
        """Renvoie None si la question est acceptée, sinon "eleve" ou "jour"."""
        now = time.monotonic()
        with self.lock:
            if date.today() != self.day:
                self.day, self.count = date.today(), 0
            if len(self.recent) > 5000:  # ménage : oublie les élèves inactifs
                for key in [k for k, q in self.recent.items() if not q or now - q[-1] > self.window_s]:
                    del self.recent[key]
            queue = self.recent[student]
            while queue and now - queue[0] > self.window_s:
                queue.popleft()
            if self.per_student and len(queue) >= self.per_student:
                return "eleve"
            if self.per_day and self.count >= self.per_day:
                return "jour"
            queue.append(now)
            self.count += 1
            return None


def student_id(request: Request) -> str:
    # Derrière Render, l'adresse de l'élève est la première de X-Forwarded-For.
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "inconnu"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if not settings.index_path.exists():
        build_index(settings.data_dir, settings.index_path, settings.matiere)
    retriever = Retriever(settings.index_path)
    limiter = RateLimiter(settings.web_limit_per_student, settings.web_limit_per_day)
    english = settings.langue.strip().lower() in ("anglais", "english", "en")

    def say(fr: str, en: str) -> str:
        return en if english else fr

    app = FastAPI(
        title="API RAG éducation",
        version="1.1.0",
        description="Répond aux élèves à partir des cours et des anciens sujets, en citant ses sources.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    def check_key(x_api_key: Optional[str] = Header(default=None)) -> None:
        if settings.app_api_key and x_api_key != settings.app_api_key:
            raise HTTPException(status_code=401, detail="Clé X-API-Key absente ou invalide.")

    def answer(req: AskRequest, public: bool) -> AskResponse:
        """Cherche les passages utiles puis fait répondre le modèle. public=True : messages pour l'élève."""
        types = [req.type_document] if req.type_document else None
        if req.mode == "entrainement" and not types:
            types = ["sujets"]

        langue = req.langue or settings.langue
        target, doc_lang = prompts.langue_code(langue), prompts.langue_code(settings.langue_documents)
        # Mode sandwich : le tuteur travaille dans la langue du manuel, la réponse est traduite ensuite.
        sandwich = settings.translator != "none" and target != doc_lang
        query = req.question
        question_for_model = req.question
        if req.unite:
            query += " " + retriever.theme_title(req.unite)
        translated_question = None
        if sandwich:
            try:
                translated_question = translate.translate(req.question, target, doc_lang, settings, detect_source=True)
            except translate.TranslationError:
                translated_question = None
            if translated_question and translated_question.strip().lower() != req.question.strip().lower():
                query = translated_question + " " + query
                question_for_model = f"{translated_question}\n(Question écrite par l'élève : {req.question})"
        # Sinon, la question est traduite en mots-clés de la langue du cours quand l'élève écrit dans une autre
        # langue (réglage REWRITE_QUERY, réponse demandée dans une autre langue, ou mots absents des documents).
        other_language = target != doc_lang or retriever.unknown_ratio(req.question) >= 0.5
        if (settings.rewrite_query or other_language) and not translated_question and settings.llm_provider != "mock":
            try:
                query = llm.chat([{"role": "user", "content": prompts.REWRITE.format(
                    langue_documents=settings.langue_documents, matiere=settings.matiere,
                    question=req.question)}], settings) + " " + query
            except llm.LLMError:
                pass  # on continue avec la question brute

        hits = retriever.search(query, k=settings.top_k, types=types, unite=req.unite)
        best_coverage = max((h["couverture"] for h in hits), default=0)
        if not hits or hits[0]["score"] < settings.min_score or best_coverage < settings.min_coverage:
            return AskResponse(reponse=prompts.not_found(langue), trouve=False, sources=[], modele="aucun")

        history = [{"role": m.role, "content": m.content[:HISTORY_CHARS]}
                   for m in req.historique][-settings.max_history:]
        messages = prompts.build_messages(
            question=question_for_model, hits=hits, mode=req.mode, history=history,
            matiere=settings.matiere, niveau=req.niveau or settings.niveau,
            langue=settings.langue_documents if sandwich else langue, style=req.style)
        try:
            text = llm.chat(messages, settings)
        except llm.LLMQuotaError as exc:
            headers = {"Retry-After": exc.retry_after} if exc.retry_after else None
            try:
                wait_s = float(exc.retry_after or 0)
            except ValueError:
                wait_s = 0
            if wait_s > 600:  # quota du jour épuisé chez le fournisseur du modèle
                detail = say("Le tuteur a atteint sa limite de questions pour aujourd'hui. Reviens demain.",
                             "The tutor has reached its question limit for today. Please come back tomorrow.")
            else:
                detail = say("Le tuteur est très demandé en ce moment. Réessaie dans une minute.",
                             "The tutor is very busy right now. Please try again in a minute.")
            raise HTTPException(status_code=429, headers=headers, detail=detail) from exc
        except llm.LLMError as exc:
            detail = say("Le tuteur ne répond pas pour le moment. Réessaie un peu plus tard.",
                         "The tutor is not answering right now. Please try again a little later.")
            raise HTTPException(status_code=502, detail=detail if public else str(exc)) from exc

        sources = [Source(numero=n, source=h["source"], type=h["type"], theme=h.get("theme"), page=h.get("page"),
                          extrait=h["text"][:300], score=h["score"])
                   for n, h in enumerate(hits, start=1)]
        if not sandwich:
            return AskResponse(reponse=text, trouve=True, sources=sources, modele=settings.llm_model)
        try:
            translated = translate.translate(text, doc_lang, target, settings)
            return AskResponse(reponse=translated, trouve=True, sources=sources, modele=settings.llm_model,
                               reponse_source=text, traduction=settings.translator)
        except translate.TranslationError:
            # La traduction a échoué : mieux vaut une réponse juste en anglais que pas de réponse.
            return AskResponse(reponse=text, trouve=True, sources=sources, modele=settings.llm_model,
                               reponse_source=text, traduction="echec")

    # ---------- Application web (élèves) ----------

    @app.get("/", include_in_schema=False, response_model=None)
    def home():
        page = WEB_DIR / "index.html"
        if settings.web_app and page.exists():
            return FileResponse(page, media_type="text/html; charset=utf-8")
        return api_info()

    @app.get("/web/config", tags=["application web"])
    def web_config() -> dict:
        if not settings.web_app:
            raise HTTPException(status_code=404, detail="Application web désactivée.")
        docs = retriever.documents()
        return {
            "app_name": settings.app_name,
            "matiere": settings.matiere,
            "niveau": settings.niveau,
            "langue": settings.langue,
            "cours": sum(1 for d in docs if d["type"] == "cours"),
            "sujets": sum(1 for d in docs if d["type"] == "sujets"),
            "themes": retriever.themes(),
            "langues": sorted(set(WEB_LANGUAGES.values())),
            "traduction": settings.translator,
        }

    @app.post("/web/ask", response_model=AskResponse, tags=["application web"])
    def web_ask(req: AskRequest, request: Request) -> AskResponse:
        """Comme /ask, sans clé, mais avec des limites par élève et par jour."""
        if not settings.web_app:
            raise HTTPException(status_code=404, detail="Application web désactivée.")
        refused = limiter.check(student_id(request))
        if refused == "eleve":
            raise HTTPException(status_code=429, headers={"Retry-After": "120"}, detail=say(
                "Tu as posé beaucoup de questions d'un coup. Fais une petite pause, puis réessaie.",
                "You have asked a lot of questions in a short time. Take a short break, then try again."))
        if refused == "jour":
            raise HTTPException(status_code=429, detail=say(
                "Le tuteur a atteint sa limite de questions pour aujourd'hui. Reviens demain.",
                "The tutor has reached its question limit for today. Please come back tomorrow."))
        # Le niveau reste celui du serveur ; la langue de réponse est choisie par l'élève dans une liste fermée.
        req.niveau = None
        req.langue = WEB_LANGUAGES.get((req.langue or "").strip().lower())
        return answer(req, public=True)

    # ---------- API (autres applications, avec clé) ----------

    @app.get("/api", tags=["api"])
    def api_info() -> dict:
        return {"service": "API RAG éducation", "documentation": "/docs", "sante": "/health",
                "application_web": "/" if settings.web_app else None}

    @app.get("/health", tags=["api"])
    def health() -> dict:
        return {"statut": "ok", "passages_indexes": len(retriever.chunks), "modele": settings.llm_model,
                "fournisseur": settings.llm_provider}

    @app.get("/documents", dependencies=[Depends(check_key)], tags=["api"])
    def documents() -> dict:
        return {"documents": retriever.documents()}

    @app.post("/ask", response_model=AskResponse, dependencies=[Depends(check_key)], tags=["api"])
    def ask(req: AskRequest) -> AskResponse:
        return answer(req, public=False)

    return app


app = create_app()
