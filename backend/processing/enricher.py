"""
LeadGen Pro - Data Enricher
Adds derived signals: lead score, email guessing, business size category.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from models import Lead


class DataEnricher:
    """Attaches derived fields to each lead post-scraping."""

    def enrich(self, leads: list[Lead]) -> list[Lead]:
        return [self._enrich_one(l) for l in leads]

    def _enrich_one(self, lead: Lead) -> Lead:
        # Infer email from website domain if missing
        if not lead.email and lead.website:
            domain = self._extract_domain(lead.website)
            if domain:
                lead.email = f"info@{domain}"

        # Lead quality score (0-100)
        lead.query_match_score = self._score(lead)

        return lead

    @staticmethod
    def _score(lead: Lead) -> float:
        score = 0.0

        # Rating contribution (max 25)
        if lead.rating:
            score += (lead.rating / 5.0) * 25

        # Review count (max 20, log-scaled)
        if lead.reviews:
            import math
            score += min(20, math.log1p(lead.reviews) * 3)

        # Has website (15)
        if lead.website_valid:
            score += 15
        elif lead.website:
            score += 8

        # Has phone (15)
        if lead.phone_valid:
            score += 15
        elif lead.phone:
            score += 8

        # LinkedIn present (10)
        if lead.linkedin_url:
            score += 10

        # Hiring signal (10)
        if lead.hiring_signals:
            score += 10

        # Currently open (5)
        if lead.is_open:
            score += 5

        return round(min(100.0, score), 1)

    @staticmethod
    def _extract_domain(url: str) -> str:
        try:
            return urlparse(url).netloc.replace("www.", "")
        except Exception:
            return ""
