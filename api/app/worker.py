import logging
import signal
import time

from app.core.database import SessionLocal
from app.services.alerting import evaluate_alert_rules
from app.services.queue import get_redis_client, process_queue_once

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("aetherops.worker")

_running = True


def _handle_stop(_signum, _frame):
    global _running
    _running = False


def run_worker(poll_interval: float = 0.5, alert_eval_interval: float = 30.0) -> None:
    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)
    logger.info("Starting AetherOps background worker + alert evaluator")
    last_alert_eval = 0.0

    while _running:
        r = get_redis_client()
        db = SessionLocal()
        try:
            if r is not None:
                stats = process_queue_once(r, db, batch_size=100)
                if stats["processed"] or stats["retried"] or stats["dlq"]:
                    logger.info("Queue batch: %s", stats)

            now = time.monotonic()
            if now - last_alert_eval >= alert_eval_interval:
                res = evaluate_alert_rules(db)
                if res["incidents_created"]:
                    logger.info("Alert evaluation created incidents: %s", res)
                last_alert_eval = now
        finally:
            db.close()
        time.sleep(poll_interval)


if __name__ == "__main__":
    run_worker()
