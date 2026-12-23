"""Retry saved background jobs that failed or were cut off by a restart.

Run every 5 minutes by deploy/tutortrack-jobs.timer (plan B4):

    /var/www/html/venv/bin/python scripts/run_due_jobs.py
"""
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def main() -> int:
    from wsgi import app
    from app.services.background import failed_job_count, process_due_jobs

    with app.app_context():
        counts = process_due_jobs()
        failed = failed_job_count()
    logging.info(
        "Saved jobs: %s retried, %s worked, %s failed for good this run; %s failed in the last 30 days",
        counts["ran"], counts["succeeded"], counts["failed_for_good"], failed,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
