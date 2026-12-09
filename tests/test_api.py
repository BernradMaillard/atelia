"""Tests de bout en bout avec un modèle simulé (aucune clé ni connexion nécessaire).

Lancer : python -m pytest -q   (utilise les petits documents de tests/fixtures, pas ceux de data/)
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent


def make_client(monkeypatch, tmp_path, **env):
    base = {
        "LLM_PROVIDER": "mock",
        # petits documents d'exemple, indépendants de ceux que vous mettez dans data/
        "DATA_DIR": str(ROOT / "tests" / "fixtures"),
        "INDEX_PATH": str(tmp_path / "chunks.json"),
        "DB_PATH": str(tmp_path / "app.db"),
        "DATABASE_URL": "",
        "CHAPTERS_PATH": str(tmp_path / "chapters.json"),
        "OFFLINE_PACK_PATH": str(tmp_path / "offline_pack.json"),
        "APP_API_KEY": "",
        "AUTH_REQUIRED": "false",
        "ALLOW_SELF_REGISTER": "true",
        "OFFLINE_CHAPTER_COUNT": "8",
        "TRANSLATOR": "none",
        "MATIERE": "Physique",
        "NIVEAU": "secondaire",
        "LANGUE": "français",
        "LANGUE_DOCUMENTS": "français",
        "REWRITE_QUERY": "false",
        "MIN_SCORE": "0",
        "MIN_COVERAGE": "0.5",
        "WEB_APP": "true",
        "WEB_LIMIT_PER_STUDENT": "100",
        "WEB_LIMIT_PER_DAY": "1000",
    }
    base.update(env)
    for key, value in base.items():
        monkeypatch.setenv(key, value)
    from app import create_app
    from rag.config import get_settings
    return TestClient(create_app(get_settings()))


def test_health(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path)
    data = client.get("/health").json()
    assert data["statut"] == "ok"
    assert data["passages_indexes"] > 0


def test_question_dans_le_cours(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path)
    r = client.post("/ask", json={"question": "Que dit la loi des nœuds ?"})
    assert r.status_code == 200
    data = r.json()
    assert data["trouve"] is True
    assert data["sources"], "des sources doivent être citées"
    assert any("noeud" in s["extrait"].lower() or "nœud" in s["extrait"].lower() for s in data["sources"])


def test_question_hors_cours(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path)
    r = client.post("/ask", json={"question": "Explique la photosynthèse des plantes vertes"})
    data = r.json()
    assert data["trouve"] is False
    assert data["sources"] == []


def test_mode_entrainement_utilise_les_sujets(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path)
    r = client.post("/ask", json={"question": "exercice loi des mailles résistors en série", "mode": "entrainement"})
    data = r.json()
    assert data["trouve"] is True
    assert all(s["type"] == "sujets" for s in data["sources"])


def test_cle_api_obligatoire(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, APP_API_KEY="secret-test")
    assert client.post("/ask", json={"question": "loi des nœuds"}).status_code == 401
    ok = client.post("/ask", json={"question": "loi des nœuds"}, headers={"X-API-Key": "secret-test"})
    assert ok.status_code == 200


def test_question_trop_courte(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path)
    assert client.post("/ask", json={"question": "?"}).status_code == 422


# ---------- application web ----------

def test_page_web_servie_sur_la_racine(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, APP_NAME="Atelia")
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "/web/ask" in r.text


def test_config_web(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, APP_NAME="Atelia")
    data = client.get("/web/config").json()
    assert data["app_name"] == "Atelia"
    assert data["matiere"] == "Physique"
    assert data["cours"] >= 1 and data["sujets"] >= 1


def test_web_ask_sans_cle(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, APP_API_KEY="secret-test")
    r = client.post("/web/ask", json={"question": "Que dit la loi des nœuds ?"})
    assert r.status_code == 200
    assert r.json()["trouve"] is True


def test_web_limite_par_eleve(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, WEB_LIMIT_PER_STUDENT="2")
    for _ in range(2):
        assert client.post("/web/ask", json={"question": "loi des nœuds"}).status_code == 200
    r = client.post("/web/ask", json={"question": "loi des nœuds"})
    assert r.status_code == 429
    assert "pause" in r.json()["detail"]


def test_web_limite_par_jour(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, WEB_LIMIT_PER_DAY="1")
    assert client.post("/web/ask", json={"question": "loi des nœuds"}).status_code == 200
    r = client.post("/web/ask", json={"question": "loi des nœuds"}, headers={"X-Forwarded-For": "10.0.0.9"})
    assert r.status_code == 429
    assert "demain" in r.json()["detail"]


def test_web_desactivee(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, WEB_APP="false")
    assert client.get("/").json()["documentation"] == "/docs"
    assert client.post("/web/ask", json={"question": "loi des nœuds"}).status_code == 404


def test_pas_trouve_en_anglais(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, LANGUE="anglais")
    data = client.post("/web/ask", json={"question": "Explique la photosynthèse des plantes vertes"}).json()
    assert data["trouve"] is False
    assert data["reponse"].startswith("I can't find")


# ---------- langues, chapitres, explication plus simple ----------

def test_pas_trouve_en_kinyarwanda(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path)
    data = client.post("/web/ask", json={"question": "photosynthèse des plantes vertes", "langue": "rw"}).json()
    assert data["trouve"] is False
    assert data["reponse"].startswith("Sinabonye")


def test_langue_hors_liste_ignoree(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, LANGUE="anglais")
    data = client.post("/web/ask", json={"question": "photosynthèse des plantes vertes", "langue": "klingon"}).json()
    assert data["reponse"].startswith("I can't find")


def test_explication_plus_simple(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path)
    r = client.post("/web/ask", json={"question": "Que dit la loi des nœuds ?", "style": "simple"})
    assert r.status_code == 200 and r.json()["trouve"] is True
    assert client.post("/web/ask", json={"question": "loi des nœuds", "style": "autre"}).status_code == 422


def test_config_donne_chapitres_et_langues(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path)
    data = client.get("/web/config").json()
    assert isinstance(data["themes"], list)
    assert "kinyarwanda" in data["langues"] and "anglais" in data["langues"]


def test_filtre_par_unite(tmp_path):
    import json
    from rag.retriever import Retriever
    chunks = [
        {"id": 0, "source": "cours/book.pdf", "type": "cours", "unite": 5, "theme": "Unit 5: Atomic nuclei",
         "page": 150, "text": "The half-life of a radioactive source is the time for half of the nuclei to decay."},
        {"id": 1, "source": "cours/book.pdf", "type": "cours", "unite": 13, "theme": "Unit 13: Radiations and medicine",
         "page": 366, "text": "The biological half-life and the effective half-life of a radioactive tracer."},
        {"id": 2, "source": "sujets/exam.pdf", "type": "sujets", "unite": None, "theme": None,
         "page": 4, "text": "Define the half-life of a radioactive source."},
    ]
    # quelques passages sans rapport, pour que BM25 ait un vrai corpus
    for i, topic in enumerate(["sound waves and beats", "greenhouse effect", "optical fibre", "lasers", "quarks"]):
        chunks.append({"id": 3 + i, "source": "cours/book.pdf", "type": "cours", "unite": i + 20,
                       "theme": f"Unit {i + 20}", "page": 10 + i, "text": f"A short lesson about {topic}."})
    index = tmp_path / "chunks.json"
    index.write_text(json.dumps({"chunks": chunks}), encoding="utf-8")
    r = Retriever(index)
    hits = r.search("half-life radioactive", k=5, unite=5)
    assert {h["id"] for h in hits} == {0, 2}  # le cours de l'unité 5 et l'ancien sujet, pas l'unité 13
    assert {"unite": 5, "theme": "Unit 5: Atomic nuclei", "passages": 1} in r.themes()
    assert r.unknown_ratio("Half-life ni iki") > 0 and r.unknown_ratio("radioactive half-life") == 0


def test_detection_des_unites():
    from rag.units import detect_units
    toc = ("Table of contents\nUNIT 1: SOUND WAVES ........ 1\nUNIT 2: CLIMATE CHANGE AND\n"
           "GREENHOUSE EFFECT ........ 5\nUNIT 3: LASERS ........ 9\n")
    pages = [(1, "Cover"), (2, toc)]
    for pdf_page in range(3, 15):
        printed = pdf_page - 2  # page imprimée 1 = page 3 du PDF
        pages.append((pdf_page, f"{printed}\nSome physics text on page {printed}.\nPhysics Senior 6"))
    units = detect_units(pages)
    assert 2 not in units and units[3] == (1, "Unit 1: Sound waves")
    assert units[7] == (2, "Unit 2: Climate change and greenhouse effect")
    assert units[11][0] == 3 and units[14][0] == 3


# ---------- traduction « en sandwich » ----------

def test_sandwich_traduit_la_reponse(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, TRANSLATOR="mock", GLOSSARY_PATH=str(tmp_path / "absent.csv"))
    data = client.post("/web/ask", json={"question": "Que dit la loi des nœuds ?", "langue": "rw"}).json()
    assert data["trouve"] is True and data["traduction"] == "mock"
    assert data["reponse_source"].startswith("(Réponse simulée")
    assert data["reponse"] == data["reponse"].upper()   # le traducteur simulé met en majuscules
    assert "[1]" in data["reponse"]                      # les références ne sont pas traduites


def test_sandwich_repli_si_traduction_impossible(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, TRANSLATOR="google", GOOGLE_TRANSLATE_API_KEY="")
    data = client.post("/web/ask", json={"question": "Que dit la loi des nœuds ?", "langue": "rw"}).json()
    assert data["trouve"] is True and data["traduction"] == "echec"
    assert data["reponse"] == data["reponse_source"]


def test_sandwich_inactif_dans_la_langue_du_manuel(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, TRANSLATOR="mock")
    data = client.post("/web/ask", json={"question": "Que dit la loi des nœuds ?", "langue": "fr"}).json()
    assert data["reponse_source"] is None and data["traduction"] is None


def test_glossaire_et_protection(tmp_path):
    from rag.translate import glossary_pairs, load_glossary, split_line, to_html, from_html, _mock
    path = tmp_path / "glossaire.csv"
    path.write_text("# commentaire\nen,rw,note\nhalf-life,,garder l'anglais\nwavelength,uburebure bw'umuraba,\n",
                    encoding="utf-8")
    pairs = glossary_pairs(load_glossary(path), "en", "rw")
    assert pairs == {"half-life": "half-life", "wavelength": "uburebure bw'umuraba"}
    prefix, parts = split_line("- The **half-life** $T_{1/2}$ and the wavelength [2].")
    out = prefix + from_html(_mock(to_html(parts, pairs)))
    assert out.startswith("- THE **half-life** $T_{1/2}$ AND THE uburebure bw'umuraba [2]")
