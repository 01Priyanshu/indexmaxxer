"""Start and monitor the fixed local read benchmark from the dashboard."""
import logging
from threading import Lock, Thread
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException

router = APIRouter(prefix="/api/analysis", tags=["Analysis"])
logger = logging.getLogger(__name__)
_lock = Lock()
_job = {"status": "idle", "job_id": None}


def _run_benchmark():
    from experiments.compare_indexes import main
    return main()


def _worker(job_id):
    try:
        report = _run_benchmark()
        result = {"status": "succeeded", "job_id": job_id,
                  "source_report": report.name}
    except Exception:
        logger.exception("Dashboard benchmark failed")
        result = {"status": "failed", "job_id": job_id,
                  "message": "Analysis failed. Check PostgreSQL and backend logs. "
                             "Previously completed results are retained."}
    with _lock:
        _job.clear()
        _job.update(result)


@router.get("/status")
def status():
    with _lock:
        return dict(_job)


@router.post("/run", status_code=202)
def start_analysis(x_indexmaxxer_run: str | None = Header(default=None)):
    # The route accepts no SQL or file path from the browser. The custom header
    # also prevents ordinary cross-origin form submissions from starting a run.
    if x_indexmaxxer_run != "1":
        raise HTTPException(status_code=400, detail="Missing analysis request header.")
    with _lock:
        if _job["status"] == "running":
            raise HTTPException(status_code=409, detail="An analysis is already running.")
        job_id = uuid4().hex
        _job.clear()
        _job.update(status="running", job_id=job_id)
        try:
            Thread(target=_worker, args=(job_id,), daemon=True).start()
        except Exception:
            _job.update(status="failed", message="Could not start analysis.")
            raise HTTPException(status_code=500, detail="Could not start analysis.")
        return dict(_job)
