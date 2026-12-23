"""Le panneau admin partage une seule barre, et les proches, leurs envois et les voix se suivent."""

def test_admin_pages_share_the_panel():
    from app import app

    client = app.test_client()
    hub = client.get("/admin")
    assert hub.status_code == 200
    accueil = hub.data.decode("utf-8")
    assert "Proches et voix" in accueil
    assert "/admin/courrier" not in accueil and "/admin/voix" not in accueil      # une seule carte
    assert "Bulles" in accueil
    assert "Configurer les Jeux" not in accueil
    assert "Enregistrer la voix" not in accueil

    for path in (
        "/admin/personnes",
        "/admin/personnes/classer",
        "/admin/memory",
        "/admin/puzzle",
        "/admin/planning",
        "/admin/games",
        "/admin/courrier",
        "/admin/voix",
        "/admin/process/photo",
        "/admin/process/writing",
        "/admin/process/story",
        "/admin/process/music",
    ):
        page = client.get(path)
        assert page.status_code == 200, path
        text = page.data.decode("utf-8")
        assert "Panneau d'administration" in text, path
        assert "maison-btn" not in text, path
        assert "OnigiriX" not in text, path
        assert "voix.js" not in text, path

    for path in ("/admin/personnes", "/admin/courrier", "/admin/voix"):
        page = client.get(path).data.decode("utf-8")
        assert page.count('aria-current="page"') == 1, path
        for autre in ("/admin/personnes", "/admin/courrier", "/admin/voix"):
            assert 'href="{}"'.format(autre) in page, path

    photos = client.get("/admin/process/photo").data.decode("utf-8")
    assert "colonne" in photos
    planning = client.get("/admin/planning").data.decode("utf-8")
    assert "style.css" not in planning
