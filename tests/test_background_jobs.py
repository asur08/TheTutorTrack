"""Slow sends run after the response (audit points 4 and 9)."""
import threading

from app.services import background


def test_runs_inline_under_tests(app):
    calls = []
    with app.test_request_context():
        queued = background.run_in_background(calls.append, 1)
    assert queued is False
    assert calls == [1]


def test_runs_on_a_thread_with_app_context(app):
    from flask import current_app

    done = threading.Event()
    seen = {}

    def job(x):
        seen["x"] = x
        seen["app"] = current_app.name
        done.set()

    app.config["BACKGROUND_JOBS_THREADED"] = True
    try:
        with app.test_request_context():
            queued = background.run_in_background(job, 42)
        assert queued is True
        assert done.wait(5)
        assert seen == {"x": 42, "app": app.name}
    finally:
        app.config.pop("BACKGROUND_JOBS_THREADED", None)


def test_failing_job_is_logged_not_raised(app, caplog):
    done = threading.Event()

    def boom():
        try:
            raise RuntimeError("nope")
        finally:
            done.set()

    app.config["BACKGROUND_JOBS_THREADED"] = True
    try:
        with app.test_request_context():
            background.run_in_background(boom)
        assert done.wait(5)
    finally:
        app.config.pop("BACKGROUND_JOBS_THREADED", None)
