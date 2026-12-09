"""Recherche des passages pertinents avec BM25 (par mots-clés).

BM25 ne demande ni GPU ni modèle à télécharger : il tient dans un serveur gratuit de 512 Mo.
"""
from __future__ import annotations

import json
import re
import unicodedata
from copy import deepcopy
from pathlib import Path

from rank_bm25 import BM25Okapi

from .ingest import is_teacher_source, structure_chapters

STOPWORDS = set("""
le la les l un une des de du d et en a au aux pour par sur sous dans est sont etre avoir ai as avons avez ont
que qui quoi ce cet cette ces se sa son ses leur leurs il elle ils elles on nous vous je j tu te me moi toi
ne n pas plus ou comment pourquoi quel quelle quels quelles avec sans mais donc or ni car si y c qu s m t
the an of to in is are and or for on with what why how which this that be it as at by from
dit dire explique expliquer explique donne donner peux peut faut veux aide aider svp stp merci bonjour
please explain tell give can could me my
""".split())


LIGATURES = str.maketrans({"œ": "oe", "æ": "ae", "ß": "ss", "’": "'"})


def _light_stem(token: str) -> str:
    """Retire le pluriel simple (s, x) pour que « nœuds » trouve « nœud »."""
    if len(token) > 3 and token[-1] in "sx" and not token.isdigit():
        return token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    text = text.lower().translate(LIGATURES)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    tokens = re.findall(r"[a-z0-9]+", text)
    return [_light_stem(t) for t in tokens if t not in STOPWORDS and (len(t) > 1 or t.isdigit())]


class Retriever:
    def __init__(self, index_path: Path, chapters_path: Path | None = None):
        self.index_path = Path(index_path)
        payload = json.loads(self.index_path.read_text(encoding="utf-8"))
        self.chunks: list[dict] = payload.get("chunks", [])
        self.chapters_path = (
            Path(chapters_path)
            if chapters_path is not None
            else self.index_path.parent / "chapters.json"
        )
        # le titre de l'unité est indexé avec le passage : il aide à trouver le passage qui traite vraiment du sujet
        corpus = [tokenize(c["text"] + " " + c["source"] + " " + (c.get("theme") or "")) for c in self.chunks]
        self.token_sets = [set(tokens) for tokens in corpus]
        self.vocabulary = set().union(*self.token_sets) if self.token_sets else set()
        self.bm25 = BM25Okapi(corpus) if self.chunks else None

    def _load_base_chapters(self) -> list[dict]:
        if getattr(self, "_chapters_cache", None) is not None:
            return self._chapters_cache
        if self.chapters_path.exists():
            raw = json.loads(self.chapters_path.read_text(encoding="utf-8")).get("chapters", [])
            chapters = [ch for ch in raw if not is_teacher_source(ch.get("source"))]
        else:
            chapters = structure_chapters(self.chunks)
        self._chapters_cache = chapters
        return self._chapters_cache

    def _teacher_excerpts_for_unit(self, unite: int) -> list[dict]:
        excerpts = [
            {
                "id": c.get("id"),
                "source": c.get("source"),
                "section": c.get("section"),
                "page": c.get("page"),
                "has_table": bool(c.get("has_table")),
                "text": c.get("text", ""),
            }
            for c in self.chunks
            if c.get("type") == "cours"
            and is_teacher_source(c.get("source"))
            and c.get("unite") is not None
            and int(c["unite"]) == int(unite)
        ]
        excerpts.sort(key=lambda item: (item["page"] if item["page"] is not None else 0, item["id"] or 0))
        return excerpts

    def _format_chapter(self, chapter: dict, include_teacher: bool) -> dict:
        out = deepcopy(chapter)
        if include_teacher:
            out["teacher_excerpts"] = self._teacher_excerpts_for_unit(int(out["unite"]))
        else:
            out.pop("teacher_excerpts", None)
        return out

    def chapters(self, include_teacher: bool = False) -> list[dict]:
        """Renvoie les chapitres structurés (Teacher_Guide exclu par défaut)."""
        return [self._format_chapter(ch, include_teacher) for ch in self._load_base_chapters()]

    def chapter_detail(self, unite: int, include_teacher: bool = False) -> dict | None:
        """Renvoie un chapitre structuré par numéro d'unité, avec extraits enseignant si autorisé."""
        for ch in self._load_base_chapters():
            if ch.get("unite") is not None and int(ch["unite"]) == int(unite):
                return self._format_chapter(ch, include_teacher)
        return None

    def unknown_ratio(self, text: str) -> float:
        """Part des mots d'une question absents de tous les documents (proche de 1 : autre langue que le cours)."""
        tokens = tokenize(text)
        if not tokens:
            return 0.0
        return sum(1 for t in tokens if t not in self.vocabulary) / len(tokens)

    def search(self, query: str, k: int = 4, types: list[str] | None = None,
               unite: int | None = None) -> list[dict]:
        """Renvoie les k meilleurs passages, avec leur score BM25 et leur couverture
        (part des mots de la question présents dans le passage, de 0 à 1).
        unite : ne garder, parmi les cours, que les passages de cette unité (les anciens sujets restent)."""
        if not self.bm25:
            return []
        tokens = tokenize(query)
        if not tokens:
            return []
        wanted = set(tokens)
        scores = self.bm25.get_scores(tokens)
        order = sorted(range(len(self.chunks)), key=lambda i: scores[i], reverse=True)
        results = []
        for i in order:
            chunk = self.chunks[i]
            if types and chunk["type"] not in types:
                continue
            if unite is not None and chunk["type"] == "cours" and chunk.get("unite") != unite:
                continue
            if scores[i] <= 0:
                break
            coverage = len(wanted & self.token_sets[i]) / len(wanted)
            results.append({**chunk, "score": round(float(scores[i]), 3), "couverture": round(coverage, 2)})
            if len(results) >= k:
                break
        return results

    def documents(self) -> list[dict]:
        counts: dict[tuple[str, str], int] = {}
        for c in self.chunks:
            key = (c["source"], c["type"])
            counts[key] = counts.get(key, 0) + 1
        return [{"source": s, "type": t, "passages": n} for (s, t), n in sorted(counts.items())]

    def themes(self) -> list[dict]:
        """Unités des manuels : [{"unite": 5, "theme": "Unit 5: Atomic nuclei...", "passages": 120}]."""
        if getattr(self, "_themes", None) is not None:
            return self._themes
        titles: dict[int, dict[str, int]] = {}
        for c in self.chunks:
            n = c.get("unite")
            if c["type"] == "cours" and n is not None and c.get("theme"):
                titles.setdefault(n, {})
                titles[n][c["theme"]] = titles[n].get(c["theme"], 0) + 1
        self._themes = [{"unite": n, "theme": max(t, key=t.get), "passages": sum(t.values())}
                        for n, t in sorted(titles.items())]
        return self._themes

    def theme_title(self, unite: int) -> str:
        for item in self.themes():
            if item["unite"] == unite:
                return item["theme"]
        return ""
