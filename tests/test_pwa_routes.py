"""PWA hors-ligne : routes statiques, contrat du service worker et moteur de recherche JS hors-ligne."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from rag.retriever import tokenize
from tests.test_api import make_client

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
NODE = shutil.which("node")


def test_pwa_shell_manifest_sw_and_vendor_served(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path)
    assert client.get("/manifest.webmanifest").status_code == 200
    assert "application/javascript" in client.get("/sw.js").headers["content-type"]
    assert client.get("/web/offline-rag.js").status_code == 200
    llm_js = client.get("/web/offline-llm.js")
    assert llm_js.status_code == 200 and "usedSLM" in llm_js.text and "Qwen2.5" in llm_js.text
    assert client.get("/web/vendor/katex.min.js").status_code == 200
    sw_text = (WEB / "sw.js").read_text(encoding="utf-8")
    assert "/web/vendor/" in sw_text and "/web/offline-rag.js" in sw_text


def test_service_worker_scope_and_manifest_are_installable(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path)
    sw = client.get("/sw.js")
    assert sw.headers.get("service-worker-allowed") == "/"
    manifest = client.get("/manifest.webmanifest")
    assert "manifest+json" in manifest.headers["content-type"]
    data = manifest.json()
    assert data["start_url"] == "/" and data["display"] == "standalone"
    sizes = {icon["sizes"] for icon in data["icons"]}
    assert {"192x192", "512x512"} <= sizes
    for icon in data["icons"]:
        assert client.get(icon["src"]).status_code == 200


def test_app_shell_works_without_any_cdn():
    """Tout ce que la page charge vient de /web : rien ne casse en mode avion."""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "/web/ask" in html  # Ruling 5 : le test historique de la page d'accueil le vérifie
    external = re.findall(r"""(?:src|href)=["'](https?://[^"']+)""", html)
    assert external == []
    for asset in ("/web/app.js", "/web/styles.css", "/manifest.webmanifest"):
        assert asset in html
    sw_text = (WEB / "sw.js").read_text(encoding="utf-8")
    for js in WEB.glob("*.js"):
        if js.name != "sw.js":
            assert f"/web/{js.name}" in sw_text, f"{js.name} manque dans le précache du service worker"
    for vendor in ("katex.min.js", "katex.min.css", "marked.min.js", "purify.min.js"):
        assert (WEB / "vendor" / vendor).exists()
        assert f"/web/vendor/{vendor}" in sw_text


@pytest.mark.skipif(NODE is None, reason="Node.js absent")
def test_js_tokenizer_matches_python_tokenizer():
    """La recherche hors-ligne doit découper les mots exactement comme le serveur."""
    samples = [
        "Que dit la loi des nœuds ?",
        "What is the HALF-LIFE of Carbon-14 (5730 years)?",
        "Explique l'effet photoélectrique, s'il te plaît",
        "Igihe cyo kwigabanyamo kabiri ni iki?",
        "E = mc² and λ = h/p",
    ]
    script = (
        "import { tokenize } from './web/offline-rag.js';"
        f"console.log(JSON.stringify({json.dumps(samples)}.map(tokenize)));"
    )
    out = subprocess.run(
        [NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, timeout=60
    )
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [tokenize(s) for s in samples]


@pytest.mark.skipif(NODE is None, reason="Node.js absent")
def test_offline_js_modules_pass_node_tests():
    files = sorted(str(f) for f in (ROOT / "tests" / "js").glob("*.test.mjs"))
    assert files
    out = subprocess.run([NODE, "--test", *files], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stdout[-3000:] + out.stderr[-2000:]


def test_big_downloads_are_gzip_compressed_for_slow_mobile_networks(monkeypatch, tmp_path):
    """Le pack hors-ligne et les fichiers de l'application voyagent compressés (≈ 3 à 4 fois moins de données)."""
    client = make_client(monkeypatch, tmp_path)
    for path in ("/web/app.js", "/offline/pack"):
        r = client.get(path, headers={"Accept-Encoding": "gzip"})
        assert r.status_code == 200
        assert r.headers.get("content-encoding") == "gzip", path


def test_service_worker_cache_lookups_ignore_vary():
    """Le serveur répond « Vary: Origin, Accept-Encoding » ; les modules JS et les polices sont demandés avec
    un en-tête Origin que le précache n'avait pas. Sans ignoreVary, app.js manque hors-ligne et l'appli ne démarre pas."""
    sw_text = (WEB / "sw.js").read_text(encoding="utf-8")
    lookups = re.findall(r"\.match\(([^)]*)\)", sw_text)
    assert lookups
    shared = "const MATCH = { ignoreVary: true }" in sw_text
    for args in lookups:
        assert "ignoreVary: true" in args or (shared and "MATCH" in args), args


def test_every_icon_used_by_the_page_or_manifest_exists_and_works_offline():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    manifest = json.loads((WEB / "manifest.webmanifest").read_text(encoding="utf-8"))
    app_js = (WEB / "app.js").read_text(encoding="utf-8")
    sw_text = (WEB / "sw.js").read_text(encoding="utf-8")
    used = set(re.findall(r"/web/icons/[\w.-]+", html + app_js)) | {i["src"] for i in manifest["icons"]}
    assert used
    for path in used:
        assert (ROOT / path.lstrip("/")).exists(), path
        assert f'"{path}"' in sw_text, f"{path} absent du précache"


def test_service_worker_only_caches_the_app_page_for_navigations():
    """Relecture finale : une visite de /docs remplaçait la page « / » gardée pour le hors-ligne (vu dans Chrome)."""
    sw_text = (WEB / "sw.js").read_text(encoding="utf-8")
    assert 'if (url.pathname === "/") event.respondWith(networkFirst(request, "/"))' in sw_text


def test_unit_illustrations_exist_are_lightweight_and_precached():
    """Chaque unité 1..14 a une image légère (<= 50 ko) issue du manuel et préchargée hors-ligne."""
    sw_text = (WEB / "sw.js").read_text(encoding="utf-8")
    app_js = (WEB / "app.js").read_text(encoding="utf-8")
    styles_css = (WEB / "styles.css").read_text(encoding="utf-8")
    for unit in range(1, 15):
        img = WEB / "units" / f"unit-{unit}.jpg"
        assert img.exists(), f"Image manquante pour l'unité {unit}: {img}"
        size_kb = img.stat().st_size / 1024
        assert 5 <= size_kb <= 50, f"{img.name} trop lourde ou vide ({size_kb:.1f} KB)"
        assert f"/web/units/unit-{unit}.jpg" in sw_text, f"{img.name} absente du précache SW"
    assert "/web/units/unit-" in app_js
    assert "unit-grid" in styles_css
    assert "#EEE9FC" in app_js and "#FCE8E3" in app_js


def test_fonts_are_atkinson_for_text_and_lexend_for_titles_served_locally():
    """Maquette : Atkinson Hyperlegible Next (texte, I/l/1 et O/0 bien distincts) et Lexend (titres), hors-ligne."""
    index_html = (WEB / "index.html").read_text(encoding="utf-8")
    styles_css = (WEB / "styles.css").read_text(encoding="utf-8")
    sw_text = (WEB / "sw.js").read_text(encoding="utf-8")
    assert "/web/vendor/fonts-ui/fonts.css" in index_html
    assert "nunito" not in (index_html + styles_css + sw_text).lower()
    assert '"Atkinson Hyperlegible Next"' in styles_css and '"Lexend"' in styles_css
    fonts_css = (WEB / "vendor" / "fonts-ui" / "fonts.css").read_text(encoding="utf-8")
    for family in ("atkinson-hyperlegible-next", "lexend"):
        for subset in ("latin", "latin-ext"):
            name = f"{family}-{subset}-wght-normal.woff2"
            assert (WEB / "vendor" / "fonts-ui" / name).stat().st_size > 5_000
            assert f"/web/vendor/fonts-ui/{name}" in fonts_css
            assert f"/web/vendor/fonts-ui/{name}" in sw_text


def test_unit_photos_are_free_licence_with_credits_in_me_not_on_the_chapters_screen():
    """Photos libres (Wikimedia Commons) : crédits complets dans « Me », pas de ligne de crédit sur l'accueil."""
    app_js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "REB Physics Senior 6 Student" not in app_js and "credit-line" not in app_js
    block = app_js[app_js.index("const PHOTO_CREDITS"):]
    block = block[:block.index("];")]
    assert block.count("commons.wikimedia.org/wiki/File:") == 14
    for licence in ("CC0", "Public domain", "CC BY 2.0", "CC BY-SA 3.0", "CC BY-SA 4.0", "CC BY 4.0"):
        assert licence in block
    assert "photoCredits" in app_js and "renderPhotoCredits" in app_js


def _contrast(hex_a: str, hex_b: str) -> float:
    def lum(h: str) -> float:
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    hi, lo = sorted((lum(hex_a), lum(hex_b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_colour_tokens_follow_60_30_10_and_stay_readable():
    """Maquette 60/30/10 : fond blanc, surfaces gris-bleu, bleu Atelia en accent ; textes lisibles (≥ 4,5:1)."""
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    token = lambda name: re.search(r"--%s:\s*(#[0-9A-Fa-f]{6})" % name, css).group(1)
    assert token("bg").upper() == "#FFFFFF"
    assert token("surface").upper() == "#F2F5F9"
    assert token("blue").upper() == "#1566C9"
    assert _contrast("#FFFFFF", token("blue")) >= 4.5      # texte blanc sur les boutons bleus
    assert _contrast(token("muted"), "#FFFFFF") >= 4.5     # texte secondaire sur fond blanc
    assert _contrast(token("muted"), token("surface")) >= 4.5
    assert _contrast(token("ink"), "#FFFFFF") >= 7


def test_tutor_screen_is_decluttered_like_the_mockup():
    """Retour téléphone (« c'est saturé ») : en-tête court, pas de compteur de jeu ni de grand titre sur le tuteur,
    modes en sélecteur simple, boutons plats ; la langue se choisit dans « Me » (et sur l'écran de connexion)."""
    index_html = (WEB / "index.html").read_text(encoding="utf-8")
    styles_css = (WEB / "styles.css").read_text(encoding="utf-8")
    app_js = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'id="courseLine"' not in index_html            # « Physics · Se… » tronqué : redondant avec le chapitre
    assert 'class="goal"' not in index_html               # barre 0/5, flamme, étoile retirées du tuteur
    welcome = app_js[app_js.index("function renderWelcome"):app_js.index("function renderAll")]
    assert "t().title(" not in welcome and "t().lead" not in welcome and "smallPrint(" not in welcome
    assert "border-bottom-width: 4px" not in styles_css   # plus de relief « 3D »
    assert "box-shadow: 0 4px 0" not in styles_css
    assert "text-transform: uppercase" not in styles_css  # plus de majuscules criardes
    assert "langGroup\").hidden" in app_js                # sélecteur d'en-tête seulement sur l'écran de connexion
    assert "renderLanguagePicker" in app_js               # langue en tête de « Me »
    buildmodes = app_js[app_js.index("function buildModes"):app_js.index("function themeList")]
    assert "icon(" not in buildmodes                      # modes : texte seul
