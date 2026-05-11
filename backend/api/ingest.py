import structlog
from fastapi import APIRouter, BackgroundTasks

from backend.ingestion.pipeline import IngestionPipeline
from backend.models.ingest import IngestRequest

router = APIRouter(prefix="/api/v1")
log = structlog.get_logger()


@router.post("/ingest")
async def trigger_ingest(req: IngestRequest, bg: BackgroundTasks):
    bg.add_task(IngestionPipeline().run, req.url, req.source, req.max_pages)
    log.info("ingest_accepted", url=req.url, source=req.source, max_pages=req.max_pages)
    return {"status": "accepted", "url": req.url, "source": req.source}
