"""Record analyse_flight Celery task behaviour."""
from __future__ import absolute_import

import os
from datetime import date, datetime, timedelta

from pytest import approx

from skylines.model import ContestLeg, Flight, FlightPhase
from skylines.worker import tasks
from tests.data import igcs
from tests.worker.conftest import add_recorded_flight

EMPTY_IGC_PATH = os.path.join(os.path.dirname(igcs.simple_path), "empty.igc")

# Classic legs and the non-aggregate phase match xcsoar 0.7.0 and the Python 3
# XCSoar build on simple.igc. OLC triangle / DMSt are not pinned (DMSt is
# absent on the Python 3 build).
# Heights come from pressure_alt_to_qnh_alt(), which rounds; truncating
# would yield 301 at the first leg boundary on Python 2.7.
CLASSIC_LEGS = (
    (
        datetime(2011, 6, 18, 9, 11, 23),
        datetime(2011, 6, 18, 9, 13, 50),
        4240,
        143,
        302,
    ),
    (datetime(2011, 6, 18, 9, 13, 50), datetime(2011, 6, 18, 9, 14, 10), 789, 302, 360),
    (datetime(2011, 6, 18, 9, 14, 10), datetime(2011, 6, 18, 9, 14, 25), 582, 360, 374),
    (datetime(2011, 6, 18, 9, 14, 25), datetime(2011, 6, 18, 9, 14, 45), 760, 374, 392),
    (
        datetime(2011, 6, 18, 9, 14, 45),
        datetime(2011, 6, 18, 9, 15, 20),
        1081,
        392,
        481,
    ),
    (datetime(2011, 6, 18, 9, 15, 20), datetime(2011, 6, 18, 9, 15, 40), 401, 481, 529),
)

# Aggregate performance rows from save_phases() on hornet (xcsoar 0.7.0).
# Same values on the Python 3 XCSoar build; raw fraction*100 is not an
# exact half for any of these five rows.
# (phase_type, circling_direction, count, fraction, duration_seconds)
AGGREGATE_PHASES = (
    (FlightPhase.PT_CIRCLING, FlightPhase.CD_TOTAL, 25, 43, 4756),
    (FlightPhase.PT_CIRCLING, FlightPhase.CD_LEFT, 6, 17, 800),
    (FlightPhase.PT_CIRCLING, FlightPhase.CD_RIGHT, 12, 39, 1872),
    (FlightPhase.PT_CIRCLING, FlightPhase.CD_MIXED, 7, 44, 2084),
    (FlightPhase.PT_CRUISE, FlightPhase.CD_TOTAL, 25, 57, 6256),
)


def test_analyse_flight_persists_results(db_session, files_folder, john):
    flight = add_recorded_flight(
        db_session,
        john,
        igcs.simple_path,
        filename="simple.igc",
        md5="ebc87aa50aec6a6667e1c9251a68a90e",
    )
    flight.needs_analysis = True
    flight.olc_classic_distance = None
    flight.olc_triangle_distance = None
    flight.olc_plus_score = None
    # Stored times without locations are overwritten by analysis.
    flight.takeoff_time = datetime(2011, 6, 18, 8, 0, 0)
    flight.landing_time = datetime(2011, 6, 18, 10, 0, 0)
    db_session.commit()

    tasks.analyse_flight.run(flight.id)

    db_session.expire_all()
    flight = Flight.get(flight.id)

    assert flight.takeoff_time == datetime(2011, 6, 18, 9, 11, 23)
    assert flight.landing_time == datetime(2011, 6, 18, 9, 15, 40)
    assert flight.scoring_start_time == datetime(2011, 6, 18, 9, 11, 23)
    assert flight.scoring_end_time == datetime(2011, 6, 18, 9, 15, 40)
    assert flight.needs_analysis is False
    assert flight.olc_classic_distance == approx(7872, abs=5)

    classic_legs = (
        ContestLeg.query()
        .filter_by(flight_id=flight.id, contest_type=u"olc_plus", trace_type=u"classic")
        .order_by(ContestLeg.start_time)
        .all()
    )
    assert len(classic_legs) == len(CLASSIC_LEGS)
    for leg, (start, end, distance, start_height, end_height) in zip(
        classic_legs, CLASSIC_LEGS
    ):
        assert leg.start_time == start
        assert leg.end_time == end
        assert leg.distance == approx(distance, abs=5)
        assert leg.start_height == start_height
        assert leg.end_height == end_height

    phases = (
        FlightPhase.query()
        .filter_by(flight_id=flight.id)
        .order_by(FlightPhase.id)
        .all()
    )
    assert len(phases) == 6

    non_aggregate = [phase for phase in phases if not phase.aggregate]
    assert len(non_aggregate) == 1
    assert non_aggregate[0].phase_type == FlightPhase.PT_POWERED
    assert non_aggregate[0].start_time == datetime(2011, 6, 18, 9, 7, 49)
    assert non_aggregate[0].end_time == datetime(2011, 6, 18, 9, 15, 40)


def test_analyse_flight_persists_aggregate_phases(db_session, files_folder, john):
    flight = add_recorded_flight(
        db_session,
        john,
        igcs.hornet_path,
        filename="hornet.igc",
        md5="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1",
        igc_kwargs=dict(date_utc=date(2018, 4, 14)),
        date_local=date(2018, 4, 14),
        takeoff_time=datetime(2018, 4, 14, 10, 13, 55),
        landing_time=datetime(2018, 4, 14, 13, 19, 19),
    )
    flight.needs_analysis = True
    db_session.commit()

    tasks.analyse_flight.run(flight.id)

    aggregates = (
        FlightPhase.query()
        .filter_by(flight_id=flight.id, aggregate=True)
        .order_by(FlightPhase.id)
        .all()
    )
    assert len(aggregates) == len(AGGREGATE_PHASES)
    for phase, (phase_type, direction, count, fraction, duration_s) in zip(
        aggregates, AGGREGATE_PHASES
    ):
        assert phase.phase_type == phase_type
        assert phase.circling_direction == direction
        assert phase.count == count
        assert phase.fraction == fraction
        assert phase.duration == timedelta(seconds=duration_s)


def test_analyse_flight_failure_leaves_flight_unchanged(db_session, files_folder, john):
    flight = add_recorded_flight(
        db_session,
        john,
        # empty.igc has headers but no fixes; analysis returns False.
        EMPTY_IGC_PATH,
        filename="empty.igc",
        md5="emptyemptyemptyemptyemptyempty00",
    )
    flight.needs_analysis = True
    flight.olc_classic_distance = 1234
    flight.takeoff_time = datetime(2011, 6, 18, 8, 0, 0)
    flight.landing_time = datetime(2011, 6, 18, 10, 0, 0)
    db_session.commit()

    before = (
        flight.takeoff_time,
        flight.landing_time,
        flight.needs_analysis,
        flight.olc_classic_distance,
    )

    tasks.analyse_flight.run(flight.id)

    db_session.expire_all()
    flight = Flight.get(flight.id)
    assert (
        flight.takeoff_time,
        flight.landing_time,
        flight.needs_analysis,
        flight.olc_classic_distance,
    ) == before
    assert ContestLeg.query().filter_by(flight_id=flight.id).count() == 0
    assert FlightPhase.query().filter_by(flight_id=flight.id).count() == 0
