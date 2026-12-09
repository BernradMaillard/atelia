"""Réglages lus dans les variables d'environnement (fichier .env en local, secrets en ligne)."""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_EPHEMERAL_JWT_SECRET = secrets.token_urlsafe(32)


def _env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value if value not in (None, "") else default


def _bool_env(name: str, default: str) -> bool:
    return (_env(name, default) or default).strip().lower() in ("1", "true", "oui", "yes")


def _int_env(name: str, default: int, *, minimum: int | None = None, maximum: int | None = None) -> int:
    raw = _env(name)
    try:
        value = int(raw) if raw is not None else default
    except ValueError:
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _resolve(path: str) -> Path:
    """Chemin relatif : compté depuis le dossier du kit."""
    candidate = Path(path)
    return candidate if candidate.is_absolute() else ROOT / candidate


def _load_dotenv() -> None:
    """Charge un fichier .env s'il existe, sans écraser les variables déjà définies."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    index_path: Path
    llm_provider: str
    llm_base_url: str
    llm_api_key: str | None
    llm_model: str
    llm_reasoning_effort: str | None
    temperature: float
    max_tokens: int
    app_api_key: str | None
    allowed_origins: list[str]
    matiere: str
    niveau: str
    langue: str
    langue_documents: str
    top_k: int
    min_score: float
    min_coverage: float
    rewrite_query: bool
    max_history: int
    app_name: str
    web_app: bool
    web_limit_per_student: int
    web_limit_per_day: int
    translator: str
    google_translate_key: str | None
    translate_llm_base_url: str
    translate_llm_model: str
    translate_llm_api_key: str | None
    nllb_model: str
    glossary_path: Path
    db_path: Path
    database_url: str | None
    jwt_secret: str
    jwt_expires_hours: int
    auth_required: bool
    allow_self_register: bool
    offline_chapter_count: int
    chapters_path: Path
    offline_pack_path: Path


def get_settings() -> Settings:
    _load_dotenv()
    origins = _env("ALLOWED_ORIGINS", "*") or "*"
    index_path = Path(_env("INDEX_PATH", str(ROOT / "index" / "chunks.json")))
    return Settings(
        data_dir=Path(_env("DATA_DIR", str(ROOT / "data"))),
        index_path=index_path,
        # "openai_compat" : tout fournisseur compatible OpenAI (Groq, Google AI Studio, OpenRouter, Ollama, vLLM)
        # "mock" : réponses simulées, pour tester sans clé ni internet
        llm_provider=_env("LLM_PROVIDER", "openai_compat"),
        llm_base_url=_env("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
        llm_api_key=_env("LLM_API_KEY"),
        llm_model=_env("LLM_MODEL", "openai/gpt-oss-20b"),
        llm_reasoning_effort=_env("LLM_REASONING_EFFORT"),
        temperature=float(_env("LLM_TEMPERATURE", "0.3")),
        max_tokens=int(_env("LLM_MAX_TOKENS", "1200")),
        app_api_key=_env("APP_API_KEY"),
        allowed_origins=[o.strip() for o in origins.split(",") if o.strip()],
        matiere=_env("MATIERE", "Physics"),
        niveau=_env("NIVEAU", "S6"),
        langue=_env("LANGUE", "anglais"),
        langue_documents=_env("LANGUE_DOCUMENTS", "anglais"),
        top_k=int(_env("TOP_K", "4")),
        min_score=float(_env("MIN_SCORE", "0")),
        # part minimale des mots de la question retrouvés dans un passage pour répondre
        min_coverage=float(_env("MIN_COVERAGE", "0.5")),
        rewrite_query=_bool_env("REWRITE_QUERY", "true"),
        max_history=int(_env("MAX_HISTORY", "6")),
        # --- Application web servie sur / ---
        app_name=_env("APP_NAME", "Atelia") or "Atelia",
        web_app=_bool_env("WEB_APP", "true"),
        # questions autorisées par élève (adresse IP) sur 10 minutes
        web_limit_per_student=int(_env("WEB_LIMIT_PER_STUDENT", "20")),
        # questions autorisées par jour pour toute l'application. 60 : reste sous le quota gratuit de Groq
        # (200 000 tokens/jour, environ 3 000 par question). À augmenter avec une offre payante.
        web_limit_per_day=int(_env("WEB_LIMIT_PER_DAY", "60")),
        # --- Traduction « en sandwich » : réponse en langue du cours, puis traduite dans la langue de l'élève ---
        # none : le modèle répond directement dans la langue de l'élève ; google, llm, nllb : voir rag/translate.py
        translator=(_env("TRANSLATOR", "llm") or "llm").lower(),
        google_translate_key=_env("GOOGLE_TRANSLATE_API_KEY"),
        translate_llm_base_url=_env("TRANSLATE_LLM_BASE_URL") or _env("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
        translate_llm_model=_env("TRANSLATE_LLM_MODEL") or _env("LLM_MODEL", "openai/gpt-oss-20b"),
        translate_llm_api_key=_env("TRANSLATE_LLM_API_KEY") or _env("LLM_API_KEY"),
        nllb_model=_env("NLLB_MODEL", "DigitalUmuganda/Nllb_finetuned_education_en_kin"),
        glossary_path=_resolve(_env("GLOSSARY_PATH", "glossaire.csv")),
        db_path=_resolve(_env("DB_PATH", str(ROOT / "data" / "atelia.db"))),
        database_url=_env("DATABASE_URL"),
        jwt_secret=_env("JWT_SECRET") or _EPHEMERAL_JWT_SECRET,
        jwt_expires_hours=_int_env("JWT_EXPIRES_HOURS", 12, minimum=1, maximum=12),
        auth_required=_bool_env("AUTH_REQUIRED", "true"),
        allow_self_register=_bool_env("ALLOW_SELF_REGISTER", "true"),
        offline_chapter_count=_int_env("OFFLINE_CHAPTER_COUNT", 8, minimum=1, maximum=9),
        chapters_path=_resolve(_env("CHAPTERS_PATH") or str(index_path.parent / "chapters.json")),
        offline_pack_path=_resolve(_env("OFFLINE_PACK_PATH") or str(index_path.parent / "offline_pack.json")),
    )
