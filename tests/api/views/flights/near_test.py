from datetime import datetime
from shutil import copyfile

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString

from skylines.lib import files
from tests.data import add_fixtures, flights, igcs, users


def test_near_interpolates_between_fixes(db_session, client, files_folder):
    john = users.john()
    jane = users.jane()

    query_igc = igcs.simple(owner=john)
    nearby_igc = igcs.simple(
        owner=jane, filename="nearby.igc", md5="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    )
    query_flight = flights.one(igc_file=query_igc)
    nearby = flights.one(
        igc_file=nearby_igc,
        takeoff_time=datetime(2011, 6, 18, 9, 0, 0),
        landing_time=datetime(2011, 6, 18, 10, 0, 0),
        timestamps=[
            datetime(2011, 6, 18, 9, 0, 0),
            datetime(2011, 6, 18, 9, 10, 0),
            datetime(2011, 6, 18, 10, 0, 0),
        ],
        locations=from_shape(
            LineString([(8.0, 50.0), (8.0, 50.0), (8.08, 50.0)]), srid=4326
        ),
    )
    add_fixtures(db_session, query_flight, nearby, john, jane)
    copyfile(igcs.simple_path, files.filename_to_path(query_igc.filename))
    copyfile(igcs.simple_path, files.filename_to_path(nearby_igc.filename))

    # 09:35 is halfway between 09:10 and 10:00. The closest stored fix is
    # about 2.9 km from lon 8.04; the interpolated position is on the query.
    res = client.get(
        "/flights/{id}/near?lat=50.0&lon=8.04&time=34500".format(id=query_flight.id)
    )
    assert res.status_code == 200
    assert len(res.json["flights"]) == 1


def test_near_exact_fix_time_uses_the_fix(db_session, client, files_folder):
    john = users.john()
    jane = users.jane()

    query_igc = igcs.simple(owner=john)
    nearby_igc = igcs.simple(
        owner=jane, filename="nearby.igc", md5="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    )
    query_flight = flights.one(igc_file=query_igc)
    nearby = flights.one(
        igc_file=nearby_igc,
        takeoff_time=datetime(2011, 6, 18, 9, 0, 0),
        landing_time=datetime(2011, 6, 18, 10, 0, 0),
        timestamps=[
            datetime(2011, 6, 18, 9, 0, 0),
            datetime(2011, 6, 18, 9, 30, 0),
            datetime(2011, 6, 18, 10, 0, 0),
        ],
        locations=from_shape(
            LineString([(8.0, 50.0), (8.04, 50.01), (8.08, 50.0)]), srid=4326
        ),
    )
    add_fixtures(db_session, query_flight, nearby, john, jane)
    copyfile(igcs.simple_path, files.filename_to_path(query_igc.filename))
    copyfile(igcs.simple_path, files.filename_to_path(nearby_igc.filename))

    # 09:30 is exactly the middle fix, queried at its position. The fix is
    # off the straight line between its neighbors, so interpolating between
    # the neighbors instead of using the fix would miss by about 1.1 km.
    res = client.get(
        "/flights/{id}/near?lat=50.01&lon=8.04&time=34200".format(id=query_flight.id)
    )
    assert res.status_code == 200
    assert len(res.json["flights"]) == 1
