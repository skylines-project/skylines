import click
from skylines import create_celery_app
from skylines.worker.celery import celery

manager = click.Group(help="Perform operations related to the Celery task queue")


@manager.command()
def runworker():
    """ Runs the Celery background worker process """
    create_celery_app()
    celery.worker_main(["skylines.worker", "--loglevel=INFO"])
