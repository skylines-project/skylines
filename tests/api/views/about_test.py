def test_imprint(app, client):
    app.config["SKYLINES_IMPRINT"] = "foobar"

    res = client.get("/imprint")
    assert res.status_code == 200
    assert res.json == {"content": "foobar"}


def test_team(client):
    res = client.get("/team")
    assert res.status_code == 200

    content = res.json["content"]
    assert "## Developers" in content
    assert "* Tobias Bieniek (<tobias.bieniek@gmx.de> // maintainer)\n" in content
    assert "## Developers" in content


def test_license(client):
    res = client.get("/license")
    assert res.status_code == 200

    content = res.json["content"]
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in content


def test_privacy(client):
    res = client.get("/privacy")
    assert res.status_code == 200

    content = res.json["content"]
    assert "# Privacy Policy" in content
    assert "Philipp Wollschlegel" in content


def test_changelog(client):
    res = client.get("/changelog")
    assert res.status_code == 200

    content = res.json["content"]
    assert "# Changelog" in content
    assert "## [0.2.0]" in content
    assert "## [0.2.1]" in content
    assert "## [0.3.0]" in content
    assert "## [0.3.1]" in content
    assert "## [0.3.2]" in content
    assert "## [0.4.0]" in content

    latest = res.json["latest"]
    assert latest["title"].startswith("0.4.0")
    assert isinstance(latest["items"], list)
    assert 1 <= len(latest["items"]) <= 3
