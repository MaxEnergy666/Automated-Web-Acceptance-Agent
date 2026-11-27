"""Redis/Celery delivery transports only a run ID. MySQL owns all lifecycle decisions."""

import logging
from dataclasses import dataclass
from pathlib import Path

from celery import Celery
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from .observations import DEFAULT_OBSERVATIONS
from .records import RecordError, record_store
from .task_store import TaskJobs
from .task_worker import execute_task, reconcile_orphans

LOG = logging.getLogger(__name__)
TASK = "acceptance.p5.execute"


@dataclass(frozen=True)
class TaskSettings:
    redis_port: int = 6382
    fixture_port: int = 8072
    root: Path = Path("artifacts/p5/jobs")
    observations: Path = DEFAULT_OBSERVATIONS
    rag_root: Path | None = None
    cache: bool = True
    resend_seconds: int = 30


def celery_app(settings):
    queue = Celery("website-acceptance", broker=f"redis://127.0.0.1:{settings.redis_port}/0")
    queue.conf.update(
        task_default_queue="acceptance-p5",
        accept_content=["json"], task_serializer="json", result_backend=None, task_ignore_result=True,
        task_acks_late=False, task_publish_retry=False,
        worker_prefetch_multiplier=1, worker_disable_prefetch=True, worker_enable_remote_control=False,
        broker_connection_timeout=1, broker_connection_retry_on_startup=True,
        broker_transport_options={"global_keyprefix": "acceptance-p5:", "socket_connect_timeout": 0.5,
                                  "socket_timeout": 1, "visibility_timeout": 300},
    )

    @queue.task(name=TASK)
    def run_one(run_id):
        execute_task(settings, run_id)

    return queue


def deliver(jobs, broker, resend_seconds):
    for run_id in jobs.due():
        attempt = jobs.reserve_delivery(run_id, resend_seconds)
        if attempt is None:
            continue
        sent = False
        try:
            broker.send_task(TASK, args=[run_id], retry=False, ignore_result=True)
            sent = True
        except (OperationalError, RedisError, OSError):
            LOG.info("Delivery deferred for %s", run_id)
        jobs.delivery_outcome(run_id, attempt, sent)
        if not sent:
            break  # One unreachable broker applies to the whole batch.


def dispatch_loop(settings, stop):
    with celery_app(settings) as broker:
        while not stop.is_set():
            try:
                with record_store() as records:
                    jobs = TaskJobs(records, settings.redis_port)
                    reconcile_orphans(jobs)
                    deliver(jobs, broker, settings.resend_seconds)
            except (OSError, RuntimeError, RecordError, SQLAlchemyError) as error:
                LOG.warning("Task maintenance will retry: %s", type(error).__name__)
            stop.wait(1)


def serve_worker(settings):
    with celery_app(settings) as broker:
        broker.worker_main(["worker", "--pool=solo", "--concurrency=1", "--loglevel=WARNING",
                            "--without-gossip", "--without-mingle", "--without-heartbeat"])
