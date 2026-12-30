"""Celery task registration, serialization, and ContextTask behaviour."""
from __future__ import absolute_import

from celery import Celery
from flask import Flask, current_app
from kombu.serialization import registry
from pytest import raises

from skylines.worker import tasks
from skylines.worker.celery import celery


EXPECTED_TASKS = (
    "skylines.worker.tasks.analyse_flight",
    "skylines.worker.tasks.find_meetings",
    "skylines.worker.tasks.upload_to_weglide",
)


def _configured_serializer():
    """Return the active task serializer on Celery 3.1 and 5.x."""
    return celery.conf.get("task_serializer") or celery.conf.get(
        "CELERY_TASK_SERIALIZER"
    )


def test_background_tasks_are_registered_under_current_names():
    for name in EXPECTED_TASKS:
        assert name in celery.tasks

    assert tasks.analyse_flight.name == EXPECTED_TASKS[0]
    assert tasks.find_meetings.name == EXPECTED_TASKS[1]
    assert tasks.upload_to_weglide.name == EXPECTED_TASKS[2]


def test_task_arguments_survive_configured_serializer():
    serializer = _configured_serializer()
    assert serializer

    # Representative argument tuples for each task.
    payloads = (
        (42, 2048, 6144, 512),
        (99,),
        (7, u"123", u"1987-02-24"),
    )

    for args in payloads:
        content_type, content_encoding, body = registry.dumps(
            args, serializer=serializer
        )
        # accept=[content_type] avoids mutating global kombu trust state.
        restored = registry.loads(
            body,
            content_type=content_type,
            content_encoding=content_encoding,
            accept=[content_type],
        )
        # JSON (Celery 5 default) returns lists; pickle keeps tuples.
        assert list(restored) == list(args)


def test_context_task_pushes_bound_app_on_apply():
    """ContextTask must push the app passed to init_app when apply() runs."""
    bound_app = Flask("context-task-bound")
    isolated = Celery("context-task-test")
    isolated.init_app(bound_app)

    @isolated.task
    def which_app():
        return current_app._get_current_object()

    assert which_app.apply().get() is bound_app

    # Without ContextTask, apply() does not push an app context.
    bare = Celery("context-task-bare")

    @bare.task
    def which_app_bare():
        return current_app._get_current_object()

    with raises(RuntimeError):
        which_app_bare.apply().get()
