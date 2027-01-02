from datetime import datetime, timedelta

from tests.data import add_fixtures, live_fix, users


def test_live_skips_unknown_pilot_ids(db_session, client):
    john = users.john()
    fix = live_fix.create(john, datetime.utcnow() - timedelta(minutes=5), 10, 20)
    add_fixtures(db_session, john, fix)

    res = client.get("/live/{id},999999".format(id=john.id))
    assert res.status_code == 200
    assert [pilot["id"] for pilot in res.json["pilots"]] == [john.id]


def test_live_unknown_pilots_are_404(client):
    res = client.get("/live/999999")
    assert res.status_code == 404
