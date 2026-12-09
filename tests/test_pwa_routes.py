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
