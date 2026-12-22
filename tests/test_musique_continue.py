"""La musique qui continue pendant la navigation : cadre, titre suivant, scripts de son."""

from pathlib import Path

import pytest

import app as application

RACINE = Path(__file__).resolve().parent.parent
MUSIQUES = [
    {"title": "A & é.mp4", "tags": ["X"]},
    {"title": "B.mp4", "tags": ["X"]},
    {"title": "C.mp4", "tags": []},
]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(application, "load_data",
                        lambda: {**application.DEFAULT_DB, "music": MUSIQUES})
    return application.app.test_client()


def test_adresse_directe_rend_le_cadre_et_l_iframe_rend_l_accueil(client):
    cadre = client.get("/", headers={"Sec-Fetch-Dest": "document"})
    accueil = client.get("/", headers={"Sec-Fetch-Dest": "iframe"})
    assert 'id="musique-bouton"' in cadre.get_data(as_text=True)
    assert "BONJOUR MANON" in accueil.get_data(as_text=True)
    assert cadre.headers["Vary"] == "Sec-Fetch-Dest"
    assert cadre.headers["Cache-Control"] == "no-store"
    assert "BONJOUR MANON" in client.get("/").get_data(as_text=True)


def test_titre_suivant_suit_la_playlist_puis_le_hasard(client):
    suite = client.get("/api/musique/suivante?titre=A&tag=X&index=0").get_json()
    assert (suite["titre"], suite["tag"], suite["index"]) == ("B.mp4", "X", 1)
    for _ in range(10):
        fin = client.get("/api/musique/suivante?titre=B.mp4&tag=X&index=1").get_json()
        assert fin["titre"] != "B.mp4"
        assert fin["tag"] == ""


def test_titre_suivant_sans_musique(client, monkeypatch):
    monkeypatch.setattr(application, "load_data", lambda: {"music": []})
    assert client.get("/api/musique/suivante").status_code == 404


def test_retour_dans_musique_sur_le_titre_en_cours(client):
    for _ in range(5):
        page = client.get("/music", query_string={"titre": "A & é.mp4"}).get_data(as_text=True)
        assert '<h1 class="track-title" style="font-size: 1.8rem; color: #333;">A &amp; é.mp4</h1>' in page


def test_son_js_est_charge_avant_voix_js_partout():
    pages = [RACINE / "templates/base.html", *sorted((RACINE / "games").glob("*/index.html"))]
    for page in pages:
        texte = page.read_text(encoding="utf-8")
        if "js/voix.js" in texte:
            assert 0 < texte.index("js/son.js") < texte.index("js/voix.js"), page


@pytest.mark.parametrize("nom", ["video_player", "story_read", "compter_play", "writing_play"])
def test_pages_avec_leur_propre_son_mettent_la_musique_en_pause(nom):
    texte = (RACINE / f"templates/{nom}.html").read_text(encoding="utf-8")
    assert "{% block musique %}pause{% endblock %}" in texte
