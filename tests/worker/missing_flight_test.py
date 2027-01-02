from skylines.worker import tasks


def test_analyse_flight_missing_flight_is_noop(db_session):
    tasks.analyse_flight.run(999999)


def test_find_meetings_missing_flight_is_noop(db_session):
    tasks.find_meetings.run(999999)
