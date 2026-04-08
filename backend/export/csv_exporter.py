"""
LeadGen Pro - CSV Exporter
Generates clean, consistently-structured CSV exports.
"""

from __future__ import annotations

import csv
import logging
import os
from datetime import datetime

from models import Lead

logger = logging.getLogger("leadgen.export.csv")

EXPORT_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "exports")

FIELDS = [
    "name",
    "category",
    "rating",
    "reviews",
    "lead_score",
    "phone",
    "phone_valid",
    "website",
    "website_valid",
    "email",
    "address",
    "city",
    "state",
    "country",
    "latitude",
    "longitude",
    "is_open",
    "hours",
    "linkedin_url",
    "linkedin_employees",
    "hiring_signals",
    "description",
    "source",
    "scraped_at",
]


class CSVExporter:
    def __init__(self):
        os.makedirs(EXPORT_DIR, exist_ok=True)

    def export(self, job_id: str, leads: list[Lead]) -> str:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"leads_{job_id}_{timestamp}.csv"
        path = os.path.join(EXPORT_DIR, filename)

        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
            writer.writeheader()

            for lead in leads:
                row = {
                    "lead_score": lead.query_match_score,
                    **lead.dict(include=set(FIELDS)),
                }
                # Booleans to human-readable
                row["is_open"] = "Yes" if lead.is_open else ("No" if lead.is_open is False else "Unknown")
                row["phone_valid"] = "Yes" if lead.phone_valid else "No"
                row["website_valid"] = "Yes" if lead.website_valid else "No"
                row["hiring_signals"] = "Yes" if lead.hiring_signals else "No"
                writer.writerow(row)

        logger.info("Exported %d leads → %s", len(leads), path)
        return path
