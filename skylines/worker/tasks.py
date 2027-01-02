from celery.utils.log import get_task_logger
from sqlalchemy.sql.expression import and_, or_

from skylines.database import db
from skylines.lib.xcsoar_ import analysis
from skylines.worker.celery import celery
from skylines.model import Flight, FlightPathChunks, FlightMeetings

logger = get_task_logger(__name__)


@celery.task
def analyse_flight(flight_id, full=2048, triangle=6144, sprint=512):
    logger.info("Analysing flight %d" % flight_id)

    flight = Flight.get(flight_id)
    if flight is None:
        logger.warning("Flight %d no longer exists." % flight_id)
        return

    if analysis.analyse_flight(flight, full, triangle, sprint):
        db.session.commit()
    else:
        logger.warning("Analysis of flight %d failed." % flight_id)


@celery.task
def find_meetings(flight_id):
    logger.info("Searching for near flights of flight %d" % flight_id)

    flight = Flight.get(flight_id)
    if flight is None:
        logger.warning("Flight %d no longer exists." % flight_id)
        return

    # Update FlightPathChunks of current flight
    FlightPathChunks.update_flight_path(flight)

    other_flights = FlightPathChunks.get_near_flights(flight)

    # delete all previous detected points between src and dst
    for key in other_flights:
        FlightMeetings.query().filter(
            or_(
                and_(
                    FlightMeetings.source == flight,
                    FlightMeetings.destination_id == key,
                ),
                and_(
                    FlightMeetings.destination == flight,
                    FlightMeetings.source_id == key,
                ),
            )
        ).delete()

    # Insert new meetings into table
    for flight_id, meetings in other_flights.items():
        other_flight = Flight.get(flight_id)
        if other_flight is None:
            continue

        for meeting in meetings:
            FlightMeetings.add_meeting(
                flight, other_flight, meeting["times"][0], meeting["times"][-1]
            )

    db.session.commit()


@celery.task
def upload_to_weglide(igc_file_id, weglide_user_id, weglide_birthday):
    from skylines import weglide

    weglide.upload(igc_file_id, weglide_user_id, weglide_birthday)
