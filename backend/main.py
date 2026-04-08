"""
LeadGen Pro - Main FastAPI Application
Production-grade lead generation backend with async scraping pipeline.
"""

import asyncio
import json
import logging
import os
import uuid
from datetime import datetime
from typing import AsyncGenerator

from fastapi import FastAPI, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from scraper.google_maps import GoogleMapsScraper
from scraper.linkedin import LinkedInEnricher
from processing.normalizer import DataNormalizer
from processing.validator import LeadValidator
from processing.deduplicator import Deduplicator
from processing.enricher import DataEnricher
from export.csv_exporter import CSVExporter
from models import SearchParams, Lead, JobStatus

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("leadgen.main")

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="LeadGen Pro API",
    description="Production-grade lead generation from Google Maps & LinkedIn",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend
frontend_path = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.exists(frontend_path):
    app.mount("/static", StaticFiles(directory=frontend_path), name="static")

# ── In-memory job store ───────────────────────────────────────────────────────
jobs: dict[str, JobStatus] = {}
job_logs: dict[str, list[str]] = {}
job_results: dict[str, list[Lead]] = {}


# ── Helpers ───────────────────────────────────────────────────────────────────
def _log(job_id: str, message: str, level: str = "INFO") -> None:
    timestamp = datetime.now().strftime("%H:%M:%S")
    entry = f"[{timestamp}] [{level}] {message}"
    job_logs.setdefault(job_id, []).append(entry)
    logger.info("[job=%s] %s", job_id, message)


async def _run_pipeline(job_id: str, params: SearchParams) -> None:
    """Full async scraping & enrichment pipeline."""
    try:
        jobs[job_id].status = "running"
        jobs[job_id].started_at = datetime.utcnow().isoformat()
        _log(job_id, f"Pipeline started — query='{params.query}', locations={params.locations}")

        # ── 1. Scrape Google Maps ──────────────────────────────────────────
        jobs[job_id].stage = "Scraping Google Maps"
        jobs[job_id].progress = 10
        _log(job_id, f"Scraping Google Maps for {len(params.locations)} location(s)...")

        scraper = GoogleMapsScraper(params)
        raw_leads = await scraper.scrape_all()
        _log(job_id, f"Collected {len(raw_leads)} raw records from Google Maps")

        # ── 2. Normalize ──────────────────────────────────────────────────
        jobs[job_id].stage = "Normalizing data"
        jobs[job_id].progress = 30
        _log(job_id, "Normalizing and standardizing fields...")

        normalizer = DataNormalizer()
        normalized = normalizer.normalize_all(raw_leads)
        _log(job_id, f"{len(normalized)} records after normalization")

        # ── 3. Validate ───────────────────────────────────────────────────
        jobs[job_id].stage = "Validating leads"
        jobs[job_id].progress = 45
        _log(job_id, "Running quality checks and validation filters...")

        validator = LeadValidator(params)
        valid_leads, rejected = await validator.validate_all(normalized)
        _log(job_id, f"{len(valid_leads)} valid leads | {len(rejected)} rejected")
        for reason, count in rejected.items():
            _log(job_id, f"  ✗ {reason}: {count}", level="DEBUG")

        # ── 4. Deduplicate ────────────────────────────────────────────────
        jobs[job_id].stage = "Deduplicating"
        jobs[job_id].progress = 60
        _log(job_id, "Removing duplicate entries...")

        deduper = Deduplicator()
        unique_leads = deduper.deduplicate(valid_leads)
        _log(job_id, f"{len(unique_leads)} unique leads after deduplication")

        # ── 5. LinkedIn Enrichment ────────────────────────────────────────
        if params.enrich_linkedin:
            jobs[job_id].stage = "LinkedIn enrichment"
            jobs[job_id].progress = 75
            _log(job_id, "Enriching leads with LinkedIn company data...")

            enricher = LinkedInEnricher()
            unique_leads = await enricher.enrich_all(unique_leads)
            _log(job_id, "LinkedIn enrichment complete")

        # ── 6. Additional Enrichment ──────────────────────────────────────
        jobs[job_id].stage = "Data enrichment"
        jobs[job_id].progress = 85
        _log(job_id, "Applying additional enrichment signals...")

        data_enricher = DataEnricher()
        enriched_leads = data_enricher.enrich(unique_leads)

        # ── 7. Export ──────────────────────────────────────────────────────
        jobs[job_id].stage = "Exporting CSV"
        jobs[job_id].progress = 95
        _log(job_id, "Generating CSV export...")

        exporter = CSVExporter()
        csv_path = exporter.export(job_id, enriched_leads)
        _log(job_id, f"CSV saved → {csv_path}")

        # ── Done ──────────────────────────────────────────────────────────
        job_results[job_id] = enriched_leads
        jobs[job_id].status = "completed"
        jobs[job_id].progress = 100
        jobs[job_id].stage = "Done"
        jobs[job_id].total_leads = len(enriched_leads)
        jobs[job_id].csv_path = csv_path
        jobs[job_id].completed_at = datetime.utcnow().isoformat()
        _log(job_id, f"✓ Pipeline complete — {len(enriched_leads)} leads ready")

    except Exception as exc:
        jobs[job_id].status = "failed"
        jobs[job_id].error = str(exc)
        _log(job_id, f"Pipeline failed: {exc}", level="ERROR")
        logger.exception("[job=%s] Unhandled pipeline error", job_id)


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    index = os.path.join(frontend_path, "index.html")
    if os.path.exists(index):
        return FileResponse(index)
    return {"message": "LeadGen Pro API", "docs": "/docs"}


@app.post("/api/scrape")
async def start_scrape(params: SearchParams, background_tasks: BackgroundTasks):
    """Start an async scraping job and return a job ID."""
    job_id = str(uuid.uuid4())[:8]
    jobs[job_id] = JobStatus(job_id=job_id, status="queued", progress=0, stage="Queued")
    job_logs[job_id] = []
    background_tasks.add_task(_run_pipeline, job_id, params)
    logger.info("Job %s queued for query='%s'", job_id, params.query)
    return {"job_id": job_id}


@app.get("/api/job/{job_id}/status")
async def get_status(job_id: str):
    if job_id not in jobs:
        return {"error": "Job not found"}
    return jobs[job_id]


@app.get("/api/job/{job_id}/logs")
async def get_logs(job_id: str):
    return {"logs": job_logs.get(job_id, [])}


@app.get("/api/job/{job_id}/results")
async def get_results(job_id: str):
    leads = job_results.get(job_id, [])
    return {"leads": [l.dict() for l in leads], "total": len(leads)}


@app.get("/api/job/{job_id}/download")
async def download_csv(job_id: str):
    job = jobs.get(job_id)
    if not job or not job.csv_path or not os.path.exists(job.csv_path):
        return {"error": "CSV not available"}
    filename = f"leads_{job_id}_{datetime.now().strftime('%Y%m%d')}.csv"
    return FileResponse(job.csv_path, media_type="text/csv", filename=filename)


@app.get("/api/jobs")
async def list_jobs():
    return {"jobs": [j.dict() for j in jobs.values()]}


@app.delete("/api/job/{job_id}")
async def delete_job(job_id: str):
    jobs.pop(job_id, None)
    job_logs.pop(job_id, None)
    job_results.pop(job_id, None)
    return {"deleted": job_id}
