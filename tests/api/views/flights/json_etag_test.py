from shutil import copyfile

from skylines.lib import files
from tests.api import auth_for
from tests.data import add_fixtures, flights, igcs, users


def test_json_etag_changes_after_competition_id_update(
    db_session, client, files_folder
):
    john = users.john()
    igc = igcs.simple(owner=john)
    flight = flights.one(igc_file=igc, competition_id="AA")
    add_fixtures(db_session, flight, john)
    copyfile(igcs.simple_path, files.filename_to_path(igc.filename))

    res = client.get("/flights/{id}/json".format(id=flight.id), headers=auth_for(john))
    assert res.status_code == 200
    assert res.json["additional"]["competition_id"] == "AA"
    etag = res.headers.get("ETag") or res.headers.get("Etag")
    assert etag

    res = client.post(
        "/flights/{id}".format(id=flight.id),
        headers=auth_for(john),
        json={"competitionId": "BB"},
    )
    assert res.status_code == 200

    res = client.get(
        "/flights/{id}/json".format(id=flight.id),
        headers=dict(auth_for(john), **{"If-None-Match": etag}),
    )
    assert res.status_code == 200
    assert res.json["additional"]["competition_id"] == "BB"
