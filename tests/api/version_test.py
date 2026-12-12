import json
import os
import re


def test_version_endpoint_returns_version(client):
    from skylines import __version__

    response = client.get("/version")
    assert response.status_code == 200

    data = response.json
    assert data["version"] == __version__


def test_version_endpoint_prefers_skylines_version_env(client, monkeypatch):
    monkeypatch.setenv("SKYLINES_VERSION", "0.2.2-test")

    response = client.get("/version")
    assert response.status_code == 200

    data = response.json
    assert data["version"] == "0.2.2-test"


def test_version_endpoint_falls_back_when_env_empty(client, monkeypatch):
    from skylines import __version__

    monkeypatch.setenv("SKYLINES_VERSION", "")

    response = client.get("/version")
    assert response.status_code == 200

    data = response.json
    assert data["version"] == __version__


def test_version_endpoint_returns_git_sha_when_set(client, monkeypatch):
    monkeypatch.setenv("SKYLINES_GIT_SHA", "abc1234")

    response = client.get("/version")
    assert response.status_code == 200

    data = response.json
    assert data["git_sha"] == "abc1234"


def test_version_endpoint_returns_null_git_sha_when_unset(client, monkeypatch):
    monkeypatch.delenv("SKYLINES_GIT_SHA", raising=False)

    response = client.get("/version")
    assert response.status_code == 200

    data = response.json
    assert data["git_sha"] is None


def test_version_is_valid_semver():
    from skylines import __version__

    semver_pattern = r"^\d+\.\d+\.\d+(-[\w.]+)?(\+[\w.]+)?$"
    assert re.match(
        semver_pattern, __version__
    ), "__version__ is not valid SemVer: {}".format(__version__)


def test_version_matches_ember_package_json():
    from skylines import __version__

    package_json_path = os.path.join(
        os.path.dirname(__file__), "..", "..", "ember", "package.json"
    )
    with open(package_json_path, "r") as f:
        package_data = json.load(f)

    ember_version = package_data.get("version")
    assert (
        __version__ == ember_version
    ), "skylines.__version__ ({}) does not match ember/package.json version ({})".format(
        __version__, ember_version
    )
