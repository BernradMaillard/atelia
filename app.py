"""API RAG d'éducation : l'application envoie la question de l'élève, l'API répond à partir des cours.

Lancer en local : uvicorn app:app --reload
  - application web pour les élèves : http://localhost:8000/
  - documentation de l'API          : http://localhost:8000/docs
"""
from __future__ import annotations

import csv
import hmac
import io
import json
import re
import threading
import time
from collections import Counter, defaultdict, deque
from datetime import date
from pathlib import Path
from typing import Any, List, Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from rag import guardrails, llm, prompts, translate
from rag.auth import AuthError, AuthService
from rag.config import Settings, get_settings
from rag.db import Database, utc_now_iso
from rag.ingest import build_chapters_and_offline_pack, build_index
from rag.retriever import Retriever

WEB_DIR = Path(__file__).resolve().parent / "web"
HISTORY_CHARS = 1200  # longueur gardée par message d'historique : limite les jetons envoyés au modèle
# Langues de réponse proposées par l'application web (l'élève les choisit avec le sélecteur de langue)
WEB_LANGUAGES = {
    "en": "anglais",
    "anglais": "anglais",
    "english": "anglais",
    "rw": "kinyarwanda",
    "kinyarwanda": "kinyarwanda",
    "ikinyarwanda": "kinyarwanda",
    "fr": "français",
    "français": "français",
    "francais": "français",
}


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000, description="Message de l'élève")
    mode: Literal["explication", "indice", "correction", "entrainement"] = "explication"
    niveau: Optional[str] = Field(default=None, max_length=100, description="Ex. : Terminale C, Senior 4")
    langue: Optional[str] = Field(default=None, max_length=40, description="Langue de la réponse")
    type_document: Optional[Literal["cours", "sujets"]] = Field(
        default=None, description="Limiter la recherche aux cours ou aux anciens sujets"
    )
    historique: List[Message] = Field(
        default_factory=list,
        max_length=20,
        description="Derniers échanges, du plus ancien au plus récent",
    )
    unite: Optional[int] = Field(
        default=None,
        ge=1,
        le=99,
        description="Limiter les cours à une unité (chapitre) du manuel, voir /web/config",
    )
    style: Optional[Literal["simple"]] = Field(
        default=None, description="« simple » : réexpliquer la même notion plus simplement"
    )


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
        default=None, description="Mode sandwich : la réponse du tuteur dans la langue du manuel, avant traduction"
    )
    traduction: Optional[str] = Field(
        default=None, description="Mode sandwich : traducteur utilisé, ou « echec » (réponse laissée dans la langue du manuel)"
    )


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    username: str = Field(max_length=64)
    password: str = Field(max_length=512)
    preferred_lang: Optional[str] = Field(default="en", max_length=20)
    email: Optional[str] = Field(default=None, max_length=254)


class LoginRequest(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=512)


class TeacherAskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    unite: Optional[int] = Field(default=None, ge=1, le=99)
    ai_answer: Optional[str] = Field(default=None, max_length=6000)
    sources: Optional[List[dict[str, Any]]] = Field(default=None)


class TeacherReplyRequest(BaseModel):
    reply: str = Field(min_length=1, max_length=4000)


class TeacherNoteRequest(BaseModel):
    unite: int = Field(ge=1, le=99)
    kind: Literal["note", "exercise"] = "note"
    title: str = Field(min_length=2, max_length=200)
    content_en: str = Field(min_length=2, max_length=8000)
    content_rw: Optional[str] = Field(default=None, max_length=8000)


class AdminCreateUserRequest(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=512)
    role: Literal["student", "teacher", "admin"] = "teacher"
    preferred_lang: Optional[str] = Field(default="en", max_length=20)
    email: Optional[str] = Field(default=None, max_length=254)


class AdminUpdateUserRequest(BaseModel):
    role: Optional[Literal["student", "teacher", "admin"]] = None
    is_active: Optional[bool] = None


class RateLimiter:
    """Limites en mémoire pour l'application web : par élève sur 10 minutes, et pour toute
    l'application par jour. Elles protègent le quota gratuit du modèle. Remises à zéro au redémarrage."""

    def __init__(self, per_student: int, per_day: int, window_s: int = 600):
        self.per_student, self.per_day, self.window_s = per_student, per_day, window_s
        self.recent: dict[str, deque] = defaultdict(deque)
        self.day, self.count = date.today(), 0
        self.lock = threading.Lock()

    def check(self, student: str) -> Optional[str]:
        """Renvoie None si la question est acceptée, sinon 'eleve' ou 'jour'."""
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


def _csv_safe(value: Any) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _parse_bearer(authorization: str | None) -> str | None:
    if authorization is None or not authorization.strip():
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(status_code=401, detail="Invalid Authorization header. Expected Bearer token.")
    return parts[1].strip()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if not settings.index_path.exists():
        build_index(
            settings.data_dir,
            settings.index_path,
            settings.matiere,
            chapters_path=settings.chapters_path,
            offline_pack_path=settings.offline_pack_path,
            glossary_path=settings.glossary_path,
            max_offline_chapters=settings.offline_chapter_count,
            translations_path=settings.data_dir / "translations" / "offline_rw.json",
        )
    retriever = Retriever(settings.index_path, chapters_path=settings.chapters_path)
    db = Database(settings.db_path, settings.database_url)
    db.init_schema()
    auth = AuthService(db, settings.jwt_secret, expires_hours=settings.jwt_expires_hours)
    limiter = RateLimiter(settings.web_limit_per_student, settings.web_limit_per_day)
    english = settings.langue.strip().lower() in ("anglais", "english", "en")

    def say(fr: str, en: str) -> str:
        return en if english else fr

    app = FastAPI(
        title="API RAG éducation",
        version="2.0.0",
        description="Répond aux élèves à partir des cours et des anciens sujets, en citant ses sources.",
    )
    app.state.settings = settings
    app.state.db = db
    app.state.auth = auth
    app.state.retriever = retriever

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["*"],
    )
    # Réseaux mobiles lents : le pack hors-ligne (≈ 1 Mo de JSON) et les fichiers de l'application voyagent compressés.
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    def log_audit(
        event_type: str,
        *,
        category: str | None = None,
        user_role: str | None = None,
        unite: int | None = None,
        latency_ms: float | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Persist strictly anonymized event metadata (never raw text, usernames, or PII)."""
        db.insert(
            "INSERT INTO audit_events (event_type, category, user_role, unite, latency_ms, details_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                event_type,
                category,
                user_role,
                int(unite) if unite is not None else None,
                round(float(latency_ms), 2) if latency_ms is not None else None,
                json.dumps(details, ensure_ascii=False) if details else None,
                utc_now_iso(),
            ),
        )

    def get_current_user(authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
        token = _parse_bearer(authorization)
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required.")
        try:
            return auth.authenticate(token)
        except AuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    def get_optional_user(authorization: Optional[str] = Header(default=None)) -> dict[str, Any] | None:
        token = _parse_bearer(authorization)
        if token is not None:
            try:
                return auth.authenticate(token)
            except AuthError as exc:
                raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        if settings.auth_required:
            raise HTTPException(status_code=401, detail="Authentication required.")
        return None

    def require_roles(*allowed_roles: str):
        def _dep(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
            if user["role"] not in allowed_roles:
                raise HTTPException(status_code=403, detail="Insufficient permissions.")
            return user

        return _dep

    def check_api_or_jwt(
        x_api_key: Optional[str] = Header(default=None),
        authorization: Optional[str] = Header(default=None),
    ) -> dict[str, Any] | None:
        if x_api_key is not None and x_api_key != "":
            if settings.app_api_key and hmac.compare_digest(x_api_key, settings.app_api_key):
                return {"role": "api_key"}
            if not (authorization and authorization.strip()):
                raise HTTPException(status_code=401, detail="Clé X-API-Key absente ou invalide.")

        token = _parse_bearer(authorization)
        if token is not None:
            try:
                return auth.authenticate(token)
            except AuthError as exc:
                raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

        if settings.app_api_key or settings.auth_required:
            raise HTTPException(status_code=401, detail="Clé X-API-Key ou jeton Bearer requis.")
        return None

    def _notes_by_unit(unite: int | None = None) -> dict[int, list[dict[str, Any]]]:
        if unite is not None:
            rows = db.fetchall(
                "SELECT id, teacher_id, unite, kind, title, content_en, content_rw, created_at "
                "FROM teacher_notes WHERE unite = ? ORDER BY created_at DESC, id DESC",
                (int(unite),),
            )
        else:
            rows = db.fetchall(
                "SELECT id, teacher_id, unite, kind, title, content_en, content_rw, created_at "
                "FROM teacher_notes ORDER BY unite ASC, created_at DESC, id DESC"
            )
        grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            grouped[int(row["unite"])].append({
                "id": int(row["id"]),
                "teacher_id": int(row["teacher_id"]),
                "unite": int(row["unite"]),
                "kind": row["kind"],
                "title": row["title"],
                "content_en": row["content_en"],
                "content_rw": row["content_rw"],
                "created_at": row["created_at"],
            })
        return grouped

    def _format_teacher_message(row: dict[str, Any]) -> dict[str, Any]:
        sources_parsed: list[Any] = []
        raw_sources = row.get("sources_json")
        if raw_sources:
            try:
                loaded = json.loads(raw_sources)
                if isinstance(loaded, list):
                    sources_parsed = loaded
            except (json.JSONDecodeError, TypeError):
                sources_parsed = []
        out: dict[str, Any] = {
            "id": int(row["id"]),
            "student_id": int(row["student_id"]) if row.get("student_id") is not None else None,
            "unite": int(row["unite"]) if row.get("unite") is not None else None,
            "question_sanitized": row["question_sanitized"],
            "ai_answer": row.get("ai_answer"),
            "sources": sources_parsed,
            "teacher_reply": row.get("teacher_reply"),
            "status": row["status"],
            "created_at": row["created_at"],
            "replied_at": row.get("replied_at"),
        }
        if "student_username" in row:
            out["student_username"] = row["student_username"]
        return out

    def _mask_history_and_collect_pii(history_items: list[Message]) -> tuple[list[dict[str, str]], list[str]]:
        masked_history: list[dict[str, str]] = []
        found_kinds: set[str] = set()
        for msg in history_items[-settings.max_history :]:
            cleaned, kinds = guardrails.mask_pii(msg.content[:HISTORY_CHARS])
            found_kinds.update(kinds)
            masked_history.append({"role": msg.role, "content": cleaned})
        return masked_history, sorted(found_kinds)

    def curriculum_context() -> dict[str, Any]:
        """Ce qui existe vraiment dans les manuels indexés : unités et dernière page (pour refuser l'inventé)."""
        units = {int(t["unite"]) for t in retriever.themes() if t.get("unite") is not None}
        pages = [int(c["page"]) for c in retriever.chunks if c.get("type") == "cours" and c.get("page")]
        return {"known_units": units or None, "max_page": max(pages) if pages else None}

    def answer(req: AskRequest, public: bool, user: dict[str, Any] | None = None) -> AskResponse:
        """Applique les garde-fous, cherche les passages utiles puis fait répondre le modèle."""
        start_t = time.perf_counter()
        langue = req.langue or settings.langue
        target, doc_lang = prompts.langue_code(langue), prompts.langue_code(settings.langue_documents)
        user_role = user["role"] if user else "anonymous"

        check = guardrails.check_input(req.question, req.mode, langue, **curriculum_context())
        masked_history, history_pii = _mask_history_and_collect_pii(req.historique)
        all_pii = sorted(set(check.pii_found) | set(history_pii))
        if all_pii:
            log_audit(
                "pii_masked",
                category=",".join(all_pii),
                user_role=user_role,
                unite=req.unite,
                details={"kinds": all_pii},
            )

        if not check.allowed:
            elapsed = (time.perf_counter() - start_t) * 1000.0
            log_audit(
                "guardrail_block",
                category=check.category,
                user_role=user_role,
                unite=req.unite,
                latency_ms=elapsed,
                details={"mode": req.mode, "lang": target},
            )
            return AskResponse(
                reponse=check.reply_override or prompts.not_found(langue),
                trouve=False,
                sources=[],
                modele="guardrail",
            )

        # « La loi de X » / « l'effet X » alors que X n'apparaît nulle part dans les manuels : on n'invente rien.
        unknown_name = guardrails.unknown_named_concept(check.sanitized_text, retriever.vocabulary)
        if unknown_name:
            log_audit(
                "guardrail_block",
                category="unknown_concept",
                user_role=user_role,
                unite=req.unite,
                latency_ms=(time.perf_counter() - start_t) * 1000.0,
                details={"mode": req.mode, "lang": target},
            )
            return AskResponse(reponse=prompts.not_found(langue), trouve=False, sources=[], modele="guardrail")

        effective_mode = check.forced_mode or req.mode
        if check.forced_mode and check.category:
            log_audit(
                "guardrail_redirect",
                category=check.category,
                user_role=user_role,
                unite=req.unite,
                details={"from_mode": req.mode, "to_mode": effective_mode},
            )

        sanitized_question = check.sanitized_text
        types = [req.type_document] if req.type_document else None
        if effective_mode == "entrainement" and not types:
            types = ["sujets"]

        # Mode sandwich : le tuteur travaille dans la langue du manuel, la réponse est traduite ensuite.
        sandwich = settings.translator != "none" and target != doc_lang
        # La recherche ignore les données personnelles masquées et leurs annonces (« my name is … »).
        query = guardrails.retrieval_text(sanitized_question) or sanitized_question
        question_for_model = sanitized_question
        if req.unite:
            query += " " + retriever.theme_title(req.unite)
        translated_question = None
        if sandwich:
            try:
                translated_question = translate.translate(
                    sanitized_question, target, doc_lang, settings, detect_source=True
                )
            except translate.TranslationError:
                translated_question = None
            if translated_question and translated_question.strip().lower() != sanitized_question.strip().lower():
                query = translated_question + " " + query
                question_for_model = f"{translated_question}\n(Student's original question: {sanitized_question})"

        other_language = target != doc_lang or retriever.unknown_ratio(sanitized_question) >= 0.5
        if (settings.rewrite_query or other_language) and not translated_question and settings.llm_provider != "mock":
            try:
                query = (
                    llm.chat(
                        [
                            {
                                "role": "user",
                                "content": prompts.REWRITE.format(
                                    langue_documents=settings.langue_documents,
                                    matiere=settings.matiere,
                                    question=sanitized_question,
                                ),
                            }
                        ],
                        settings,
                    )
                    + " "
                    + query
                )
            except llm.LLMError:
                pass  # on continue avec la question nettoyée

        hits = retriever.search(query, k=settings.top_k, types=types, unite=req.unite)
        best_coverage = max((h["couverture"] for h in hits), default=0)
        if not hits or hits[0]["score"] < settings.min_score or best_coverage < settings.min_coverage:
            elapsed = (time.perf_counter() - start_t) * 1000.0
            log_audit(
                "not_found",
                user_role=user_role,
                unite=req.unite,
                latency_ms=elapsed,
                details={"mode": effective_mode, "lang": target},
            )
            return AskResponse(reponse=prompts.not_found(langue), trouve=False, sources=[], modele="aucun")

        model_lang = settings.langue_documents if sandwich else langue
        messages = prompts.build_messages(
            question=question_for_model,
            hits=hits,
            mode=effective_mode,
            history=masked_history,
            matiere=settings.matiere,
            niveau=req.niveau or settings.niveau,
            langue=model_lang,
            style=req.style,
        )
        try:
            raw_text = llm.chat(messages, settings)
        except llm.LLMQuotaError as exc:
            elapsed = (time.perf_counter() - start_t) * 1000.0
            log_audit("llm_error", category="quota", user_role=user_role, unite=req.unite, latency_ms=elapsed)
            headers = {"Retry-After": exc.retry_after} if exc.retry_after else None
            try:
                wait_s = float(exc.retry_after or 0)
            except ValueError:
                wait_s = 0
            if wait_s > 600:
                detail = say(
                    "Le tuteur a atteint sa limite de questions pour aujourd'hui. Reviens demain.",
                    "The tutor has reached its question limit for today. Please come back tomorrow.",
                )
            else:
                detail = say(
                    "Le tuteur est très demandé en ce moment. Réessaie dans une minute.",
                    "The tutor is very busy right now. Please try again in a minute.",
                )
            raise HTTPException(status_code=429, headers=headers, detail=detail) from exc
        except llm.LLMError as exc:
            elapsed = (time.perf_counter() - start_t) * 1000.0
            log_audit("llm_error", category="provider", user_role=user_role, unite=req.unite, latency_ms=elapsed)
            detail = say(
                "Le tuteur ne répond pas pour le moment. Réessaie un peu plus tard.",
                "The tutor is not answering right now. Please try again a little later.",
            )
            raise HTTPException(status_code=502, detail=detail if public else str(exc)) from exc

        checked_text, output_flags = guardrails.check_output(raw_text, hits, effective_mode, model_lang)
        if output_flags:
            log_audit(
                "guardrail_output",
                category=",".join(output_flags),
                user_role=user_role,
                unite=req.unite,
                details={"flags": output_flags},
            )

        sources = [
            Source(
                numero=n,
                source=h["source"],
                type=h["type"],
                theme=h.get("theme"),
                page=h.get("page"),
                extrait=h["text"][:300],
                score=h["score"],
            )
            for n, h in enumerate(hits, start=1)
        ]

        if not sandwich:
            elapsed = (time.perf_counter() - start_t) * 1000.0
            log_audit(
                "ask_completed",
                user_role=user_role,
                unite=req.unite,
                latency_ms=elapsed,
                details={"mode": effective_mode, "lang": target, "sources_count": len(sources)},
            )
            return AskResponse(reponse=checked_text, trouve=True, sources=sources, modele=settings.llm_model)

        try:
            translated = translate.translate(checked_text, doc_lang, target, settings)
            translated_safe, trans_pii = guardrails.mask_pii(translated)
            if trans_pii:
                log_audit("pii_masked", category=",".join(trans_pii), user_role=user_role, unite=req.unite)
            elapsed = (time.perf_counter() - start_t) * 1000.0
            log_audit(
                "ask_completed",
                user_role=user_role,
                unite=req.unite,
                latency_ms=elapsed,
                details={
                    "mode": effective_mode,
                    "lang": target,
                    "translator": settings.translator,
                    "sources_count": len(sources),
                },
            )
            return AskResponse(
                reponse=translated_safe,
                trouve=True,
                sources=sources,
                modele=settings.llm_model,
                reponse_source=checked_text,
                traduction=settings.translator,
            )
        except translate.TranslationError:
            elapsed = (time.perf_counter() - start_t) * 1000.0
            log_audit(
                "ask_completed",
                user_role=user_role,
                unite=req.unite,
                latency_ms=elapsed,
                details={"mode": effective_mode, "lang": target, "translator": "echec", "sources_count": len(sources)},
            )
            return AskResponse(
                reponse=checked_text,
                trouve=True,
                sources=sources,
                modele=settings.llm_model,
                reponse_source=checked_text,
                traduction="echec",
            )

    # ---------- Authentication ----------

    @app.post("/auth/register", status_code=201, tags=["auth"])
    def auth_register(req: RegisterRequest) -> JSONResponse:
        if not settings.allow_self_register:
            raise HTTPException(status_code=403, detail="Self-registration is disabled.")
        try:
            user = auth.register_student(
                username=req.username,
                password=req.password,
                preferred_lang=req.preferred_lang or "en",
                email=req.email,
            )
        except AuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        token = auth.issue_token(user)
        log_audit("auth_register", user_role="student")
        return JSONResponse(
            status_code=201,
            content={
                "user": user,
                "access_token": token,
                "token_type": "bearer",
                "expires_in": settings.jwt_expires_hours * 3600,
            },
        )

    @app.post("/auth/login", tags=["auth"])
    def auth_login(req: LoginRequest, request: Request) -> dict[str, Any]:
        client_ip = student_id(request)
        try:
            res = auth.login(req.username, req.password, client_ip=client_ip)
        except AuthError as exc:
            cat = "lockout" if exc.status_code == 429 else "invalid_credentials"
            log_audit("auth_login_failed", category=cat)
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        log_audit("auth_login", user_role=res["user"]["role"])
        return res

    @app.post("/auth/logout", tags=["auth"])
    def auth_logout(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
        try:
            auth.logout(int(user["id"]))
        except AuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        log_audit("auth_logout", user_role=user["role"])
        return {"status": "logged_out"}

    @app.get("/auth/me", tags=["auth"])
    def auth_me(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        return user

    # ---------- Web application (students) ----------

    @app.get("/", include_in_schema=False, response_model=None)
    def home():
        page = WEB_DIR / "index.html"
        if settings.web_app and page.exists():
            return FileResponse(page, media_type="text/html; charset=utf-8")
        return api_info()

    @app.get("/web/config", tags=["application web"])
    def web_config() -> dict[str, Any]:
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
            "auth_required": settings.auth_required,
            "allow_self_register": settings.allow_self_register,
            "offline_chapter_count": settings.offline_chapter_count,
        }

    @app.post("/web/ask", response_model=AskResponse, tags=["application web"])
    def web_ask(
        req: AskRequest,
        request: Request,
        user: dict[str, Any] | None = Depends(get_optional_user),
    ) -> AskResponse:
        """Comme /ask, sans clé API, avec contrôle JWT optionnel/obligatoire et limites par élève et par jour."""
        if not settings.web_app:
            raise HTTPException(status_code=404, detail="Application web désactivée.")
        limiter_key = f"user:{user['id']}" if user is not None else student_id(request)
        refused = limiter.check(limiter_key)
        if refused == "eleve":
            raise HTTPException(
                status_code=429,
                headers={"Retry-After": "120"},
                detail=say(
                    "Tu as posé beaucoup de questions d'un coup. Fais une petite pause, puis réessaie.",
                    "You have asked a lot of questions in a short time. Take a short break, then try again.",
                ),
            )
        if refused == "jour":
            raise HTTPException(
                status_code=429,
                detail=say(
                    "Le tuteur a atteint sa limite de questions pour aujourd'hui. Reviens demain.",
                    "The tutor has reached its question limit for today. Please come back tomorrow.",
                ),
            )
        req.niveau = None
        req.langue = WEB_LANGUAGES.get((req.langue or "").strip().lower())
        return answer(req, public=True, user=user)

    # ---------- Chapters, Offline Pack & Guided Sequence ----------

    @app.get("/chapters", tags=["chapters"])
    def list_chapters(
        include_teacher: Optional[bool] = Query(default=None),
        user: dict[str, Any] | None = Depends(get_optional_user),
    ) -> dict[str, Any]:
        is_staff = bool(user and user["role"] in ("teacher", "admin"))
        show_teacher = is_staff and (include_teacher is not False)
        chapters = retriever.chapters(include_teacher=show_teacher)
        notes_map = _notes_by_unit()
        for ch in chapters:
            ch["teacher_notes"] = notes_map.get(int(ch["unite"]), [])
        return {"chapters": chapters}

    @app.get("/chapters/{unite}", tags=["chapters"])
    def get_chapter(
        unite: int,
        include_teacher: Optional[bool] = Query(default=None),
        user: dict[str, Any] | None = Depends(get_optional_user),
    ) -> dict[str, Any]:
        is_staff = bool(user and user["role"] in ("teacher", "admin"))
        show_teacher = is_staff and (include_teacher is not False)
        chapter = retriever.chapter_detail(unite, include_teacher=show_teacher)
        if chapter is None:
            raise HTTPException(status_code=404, detail=f"Chapter {unite} not found.")
        notes_map = _notes_by_unit(unite)
        chapter["teacher_notes"] = notes_map.get(int(unite), [])
        log_audit("chapter_view", user_role=user["role"] if user else "anonymous", unite=unite)
        return chapter

    @app.get("/offline/pack", tags=["offline"])
    def get_offline_pack(user: dict[str, Any] | None = Depends(get_optional_user)) -> dict[str, Any]:
        if not settings.offline_pack_path.exists():
            build_chapters_and_offline_pack(
                retriever.chunks,
                settings.chapters_path,
                settings.offline_pack_path,
                settings.glossary_path,
                max_offline_chapters=settings.offline_chapter_count,
                translations_path=settings.data_dir / "translations" / "offline_rw.json",
            )
        pack = json.loads(settings.offline_pack_path.read_text(encoding="utf-8"))
        max_chap = min(max(1, int(settings.offline_chapter_count)), 9)
        pack["chapters"] = [
            ch
            for ch in pack.get("chapters", [])
            if "teacher_guide" not in (ch.get("source") or "").lower()
        ][:max_chap]
        allowed_unites = {int(ch["unite"]) for ch in pack["chapters"] if ch.get("unite") is not None}
        pack["offline_chunks"] = [
            c
            for c in pack.get("offline_chunks", [])
            if c.get("unite") is not None
            and int(c["unite"]) in allowed_unites
            and "teacher_guide" not in (c.get("source") or "").lower()
        ]
        notes_map = _notes_by_unit()
        for ch in pack["chapters"]:
            ch.pop("teacher_excerpts", None)
            ch["teacher_notes"] = notes_map.get(int(ch["unite"]), [])
        log_audit("offline_pack_download", user_role=user["role"] if user else "anonymous")
        return pack

    @app.get("/sequence/{topic}", tags=["pedagogy"])
    def get_sequence(
        topic: str,
        user: dict[str, Any] | None = Depends(get_optional_user),
    ) -> dict[str, Any]:
        seq = prompts.get_learning_sequence(topic)
        if seq is None:
            raise HTTPException(status_code=404, detail=f"Learning sequence '{topic}' not found.")
        log_audit(
            "sequence_view",
            user_role=user["role"] if user else "anonymous",
            unite=seq.get("unite"),
            details={"topic": seq.get("topic")},
        )
        return seq

    # ---------- Ask My Teacher & Teacher Space ----------

    @app.post("/teacher/ask", status_code=201, tags=["teacher"])
    def teacher_ask(
        req: TeacherAskRequest,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        question_sanitized, pii_q = guardrails.mask_pii(req.question.strip())
        ai_answer_clean: str | None = None
        if req.ai_answer:
            ai_answer_clean, pii_a = guardrails.mask_pii(req.ai_answer.strip())
        else:
            pii_a = []
        sources_json = json.dumps(req.sources or [], ensure_ascii=False)
        created_at = utc_now_iso()
        msg_id = db.insert(
            "INSERT INTO teacher_messages (student_id, unite, question_sanitized, ai_answer, sources_json, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (int(user["id"]), req.unite, question_sanitized, ai_answer_clean, sources_json, "pending", created_at),
        )
        log_audit(
            "teacher_ask",
            user_role=user["role"],
            unite=req.unite,
            details={"pii_masked": bool(pii_q or pii_a)},
        )
        row = db.fetchone("SELECT * FROM teacher_messages WHERE id = ?", (msg_id,))
        assert row is not None
        out = _format_teacher_message(row)
        out["pii_masked"] = bool(pii_q or pii_a)
        return out

    @app.get("/teacher/my-questions", tags=["teacher"])
    def teacher_my_questions(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        rows = db.fetchall(
            "SELECT * FROM teacher_messages WHERE student_id = ? ORDER BY created_at DESC, id DESC",
            (int(user["id"]),),
        )
        return {"questions": [_format_teacher_message(r) for r in rows]}

    @app.get("/teacher/questions", tags=["teacher"])
    def teacher_questions(
        status: Optional[Literal["pending", "replied"]] = Query(default=None),
        unite: Optional[int] = Query(default=None, ge=1, le=99),
        _teacher: dict[str, Any] = Depends(require_roles("teacher", "admin")),
    ) -> dict[str, Any]:
        clauses: list[str] = []
        params: list[Any] = []
        if status is not None:
            clauses.append("tm.status = ?")
            params.append(status)
        if unite is not None:
            clauses.append("tm.unite = ?")
            params.append(int(unite))
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = db.fetchall(
            "SELECT tm.*, u.username AS student_username "
            "FROM teacher_messages tm LEFT JOIN users u ON tm.student_id = u.id "
            f"{where_sql} ORDER BY tm.created_at DESC, tm.id DESC",
            params,
        )
        return {"questions": [_format_teacher_message(r) for r in rows]}

    @app.post("/teacher/questions/{question_id}/reply", tags=["teacher"])
    def teacher_reply(
        question_id: int,
        req: TeacherReplyRequest,
        teacher: dict[str, Any] = Depends(require_roles("teacher", "admin")),
    ) -> dict[str, Any]:
        existing = db.fetchone("SELECT * FROM teacher_messages WHERE id = ?", (int(question_id),))
        if existing is None:
            raise HTTPException(status_code=404, detail="Question not found.")
        clean_reply, _ = guardrails.mask_pii(req.reply.strip())
        replied_at = utc_now_iso()
        db.execute(
            "UPDATE teacher_messages SET teacher_reply = ?, status = 'replied', replied_at = ? WHERE id = ?",
            (clean_reply, replied_at, int(question_id)),
        )
        log_audit("teacher_reply", user_role=teacher["role"], unite=existing.get("unite"))
        updated = db.fetchone(
            "SELECT tm.*, u.username AS student_username "
            "FROM teacher_messages tm LEFT JOIN users u ON tm.student_id = u.id WHERE tm.id = ?",
            (int(question_id),),
        )
        assert updated is not None
        return _format_teacher_message(updated)

    @app.post("/teacher/notes", status_code=201, tags=["teacher"])
    def create_teacher_note(
        req: TeacherNoteRequest,
        teacher: dict[str, Any] = Depends(require_roles("teacher", "admin")),
    ) -> dict[str, Any]:
        title_clean, _ = guardrails.mask_pii(req.title.strip())
        content_en_clean, _ = guardrails.mask_pii(req.content_en.strip())
        content_rw_clean = guardrails.mask_pii(req.content_rw.strip())[0] if req.content_rw else None
        created_at = utc_now_iso()
        note_id = db.insert(
            "INSERT INTO teacher_notes (teacher_id, unite, kind, title, content_en, content_rw, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (int(teacher["id"]), int(req.unite), req.kind, title_clean, content_en_clean, content_rw_clean, created_at),
        )
        log_audit(
            "teacher_note_created",
            user_role=teacher["role"],
            unite=req.unite,
            details={"kind": req.kind},
        )
        row = db.fetchone("SELECT * FROM teacher_notes WHERE id = ?", (note_id,))
        assert row is not None
        return {
            "id": int(row["id"]),
            "teacher_id": int(row["teacher_id"]),
            "unite": int(row["unite"]),
            "kind": row["kind"],
            "title": row["title"],
            "content_en": row["content_en"],
            "content_rw": row["content_rw"],
            "created_at": row["created_at"],
        }

    @app.get("/teacher/notes", tags=["teacher"])
    def list_teacher_notes(
        unite: Optional[int] = Query(default=None, ge=1, le=99),
        _user: dict[str, Any] | None = Depends(get_optional_user),
    ) -> dict[str, Any]:
        notes_map = _notes_by_unit(unite)
        notes = [item for unit_key in sorted(notes_map) for item in notes_map[unit_key]]
        return {"notes": notes}

    def _compute_anonymized_analytics() -> dict[str, Any]:
        events = db.fetchall("SELECT event_type, category, unite, latency_ms, details_json FROM audit_events")
        ask_events = [e for e in events if e["event_type"] in ("ask_completed", "not_found")]
        answered_count = sum(1 for e in ask_events if e["event_type"] == "ask_completed")
        not_found_count = sum(1 for e in ask_events if e["event_type"] == "not_found")
        total_questions = len(ask_events)
        latencies = [float(e["latency_ms"]) for e in ask_events if e.get("latency_ms") is not None]
        avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

        unit_counts: Counter[int] = Counter()
        mode_counts: Counter[str] = Counter()
        lang_counts: Counter[str] = Counter()
        for e in events:
            if e.get("unite") is not None and e["event_type"] in ("ask_completed", "not_found", "chapter_view"):
                unit_counts[int(e["unite"])] += 1
            if e["event_type"] in ("ask_completed", "not_found") and e.get("details_json"):
                try:
                    det = json.loads(e["details_json"])
                except (json.JSONDecodeError, TypeError):
                    det = {}
                if det.get("mode"):
                    mode_counts[str(det["mode"])] += 1
                if det.get("lang"):
                    lang_counts[str(det["lang"])] += 1

        inbox_rows = db.fetchall("SELECT status, COUNT(*) AS cnt FROM teacher_messages GROUP BY status")
        inbox_map = {r["status"]: int(r["cnt"]) for r in inbox_rows}
        notes_row = db.fetchone("SELECT COUNT(*) AS cnt FROM teacher_notes")
        notes_count = int(notes_row["cnt"]) if notes_row else 0

        return {
            "total_questions": total_questions,
            "answered_count": answered_count,
            "not_found_count": not_found_count,
            "not_found_rate": round(not_found_count / total_questions, 3) if total_questions else 0.0,
            "guardrail_blocks": sum(1 for e in events if e["event_type"] == "guardrail_block"),
            "pii_masked_events": sum(1 for e in events if e["event_type"] == "pii_masked"),
            "avg_latency_ms": avg_latency,
            "by_unit": [{"unite": u, "count": cnt} for u, cnt in sorted(unit_counts.items())],
            "by_mode": dict(mode_counts),
            "by_language": dict(lang_counts),
            "teacher_inbox": {
                "pending": inbox_map.get("pending", 0),
                "replied": inbox_map.get("replied", 0),
                "total": sum(inbox_map.values()),
            },
            "teacher_notes_count": notes_count,
        }

    @app.get("/teacher/analytics", tags=["teacher"])
    def teacher_analytics(
        _teacher: dict[str, Any] = Depends(require_roles("teacher", "admin")),
    ) -> dict[str, Any]:
        return _compute_anonymized_analytics()

    @app.get("/teacher/export", tags=["teacher"], response_model=None)
    def teacher_export(
        format: Literal["csv", "json"] = Query(default="csv"),
        _teacher: dict[str, Any] = Depends(require_roles("teacher", "admin")),
    ):
        analytics = _compute_anonymized_analytics()
        rows = db.fetchall(
            "SELECT id, unite, question_sanitized, ai_answer, teacher_reply, status, created_at, replied_at "
            "FROM teacher_messages ORDER BY id ASC"
        )
        if format == "json":
            return {"analytics": analytics, "questions": rows}

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["record_type", "id", "unite", "status", "question_sanitized", "teacher_reply", "created_at", "replied_at"])
        for row in rows:
            writer.writerow([
                "teacher_question",
                row["id"],
                _csv_safe(row.get("unite")),
                _csv_safe(row.get("status")),
                _csv_safe(row.get("question_sanitized")),
                _csv_safe(row.get("teacher_reply")),
                _csv_safe(row.get("created_at")),
                _csv_safe(row.get("replied_at")),
            ])
        writer.writerow([])
        writer.writerow(["metric", "value"])
        for key in (
            "total_questions",
            "answered_count",
            "not_found_count",
            "not_found_rate",
            "guardrail_blocks",
            "pii_masked_events",
            "avg_latency_ms",
            "teacher_notes_count",
        ):
            writer.writerow([key, analytics[key]])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="atelia-teacher-export.csv"'},
        )

    # ---------- Admin ----------

    @app.get("/admin/users", tags=["admin"])
    def admin_list_users(_admin: dict[str, Any] = Depends(require_roles("admin"))) -> dict[str, Any]:
        return {"users": auth.list_users()}

    @app.post("/admin/users", status_code=201, tags=["admin"])
    def admin_create_user(
        req: AdminCreateUserRequest,
        admin_user: dict[str, Any] = Depends(require_roles("admin")),
    ) -> dict[str, Any]:
        try:
            created = auth.create_user_admin(
                username=req.username,
                password=req.password,
                role=req.role,
                preferred_lang=req.preferred_lang or "en",
                email=req.email,
            )
        except AuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        log_audit("admin_user_created", user_role=admin_user["role"], details={"target_role": created["role"]})
        return {"user": created}

    @app.patch("/admin/users/{user_id}", tags=["admin"])
    def admin_update_user(
        user_id: int,
        req: AdminUpdateUserRequest,
        admin_user: dict[str, Any] = Depends(require_roles("admin")),
    ) -> dict[str, Any]:
        if req.role is None and req.is_active is None:
            raise HTTPException(status_code=400, detail="Provide 'role' or 'is_active' to update.")
        if int(user_id) == int(admin_user["id"]) and req.is_active is False:
            raise HTTPException(status_code=400, detail="An admin cannot deactivate their own account.")
        try:
            updated = auth.update_user_role(user_id, role=req.role, is_active=req.is_active)
        except AuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        log_audit(
            "admin_user_updated",
            user_role=admin_user["role"],
            details={"role": updated["role"], "is_active": updated["is_active"]},
        )
        return {"user": updated}

    @app.get("/admin/audit", tags=["admin"])
    def admin_audit(
        limit: int = Query(default=100, ge=1, le=500),
        event_type: Optional[str] = Query(default=None),
        _admin: dict[str, Any] = Depends(require_roles("admin")),
    ) -> dict[str, Any]:
        if event_type:
            rows = db.fetchall(
                "SELECT id, event_type, category, user_role, unite, latency_ms, details_json, created_at "
                "FROM audit_events WHERE event_type = ? ORDER BY id DESC LIMIT ?",
                (event_type, int(limit)),
            )
        else:
            rows = db.fetchall(
                "SELECT id, event_type, category, user_role, unite, latency_ms, details_json, created_at "
                "FROM audit_events ORDER BY id DESC LIMIT ?",
                (int(limit),),
            )
        return {"events": rows}

    @app.post("/admin/ingest", tags=["admin"])
    def admin_ingest(admin_user: dict[str, Any] = Depends(require_roles("admin"))) -> dict[str, Any]:
        nonlocal retriever
        count = build_index(
            settings.data_dir,
            settings.index_path,
            settings.matiere,
            chapters_path=settings.chapters_path,
            offline_pack_path=settings.offline_pack_path,
            glossary_path=settings.glossary_path,
            max_offline_chapters=settings.offline_chapter_count,
            translations_path=settings.data_dir / "translations" / "offline_rw.json",
        )
        new_retriever = Retriever(settings.index_path, chapters_path=settings.chapters_path)
        retriever = new_retriever
        app.state.retriever = new_retriever
        chapters_count = len(new_retriever.chapters(include_teacher=False))
        log_audit("admin_ingest", user_role=admin_user["role"], details={"chunks": count, "chapters": chapters_count})
        return {"status": "ok", "passages_indexes": count, "chapters": chapters_count}

    # ---------- API (autres applications, avec clé ou JWT) ----------

    @app.get("/api", tags=["api"])
    def api_info() -> dict[str, Any]:
        return {
            "service": "API RAG éducation",
            "documentation": "/docs",
            "sante": "/health",
            "application_web": "/" if settings.web_app else None,
        }

    @app.get("/health", tags=["api"])
    def health() -> dict[str, Any]:
        return {
            "statut": "ok",
            "passages_indexes": len(retriever.chunks),
            "modele": settings.llm_model,
            "fournisseur": settings.llm_provider,
            "db_dialect": db.dialect,
        }

    @app.get("/documents", dependencies=[Depends(check_api_or_jwt)], tags=["api"])
    def documents() -> dict[str, Any]:
        return {"documents": retriever.documents()}

    @app.post("/ask", response_model=AskResponse, tags=["api"])
    def ask(req: AskRequest, caller: dict[str, Any] | None = Depends(check_api_or_jwt)) -> AskResponse:
        return answer(req, public=False, user=caller)

    # ---------- PWA : service worker, manifeste et fichiers de l'application (hors-ligne) ----------

    @app.get("/sw.js", include_in_schema=False, response_model=None)
    def service_worker():
        # Servi à la racine pour contrôler tout le site ; jamais mis en cache HTTP, pour que les mises à jour arrivent.
        return FileResponse(
            WEB_DIR / "sw.js",
            media_type="application/javascript; charset=utf-8",
            headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
        )

    @app.get("/manifest.webmanifest", include_in_schema=False, response_model=None)
    def web_manifest():
        return FileResponse(WEB_DIR / "manifest.webmanifest", media_type="application/manifest+json")

    # Figures des manuels transcrits (data/cours/<livre>/images/). Seules les images sont servies :
    # ni le texte des livres, ni les PDF.
    @app.get("/media/{book}/{name}", include_in_schema=False, response_model=None)
    def manual_figure(book: str, name: str):
        from rag.ingest import MD_BOOKS

        if book not in MD_BOOKS or not re.fullmatch(r"[A-Za-z0-9_.-]+\.(?:png|jpe?g|webp)", name) or ".." in name:
            raise HTTPException(status_code=404, detail="Not found.")
        path = settings.data_dir / "cours" / book / "images" / name
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Not found.")
        return FileResponse(path, headers={"Cache-Control": "public, max-age=604800"})

    # Fichiers statiques sous /web (déclaré après /web/config et /web/ask, qui restent prioritaires).
    app.mount("/web", StaticFiles(directory=WEB_DIR, check_dir=False), name="web")

    return app


app = create_app()
