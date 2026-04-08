"""
LeadGen Pro - LinkedIn Enricher
Async LinkedIn company data enrichment with hiring signal detection.
Uses linkedin-scraper / linkedin-api libraries with graceful fallback.
"""

from __future__ import annotations

import asyncio
import logging
import re
import urllib.parse
from typing import Optional

import httpx

from models import Lead

logger = logging.getLogger("leadgen.scraper.linkedin")

THROTTLE = 2.5  # seconds between LinkedIn requests
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/122.0 Safari/537.36"
    )
}


class LinkedInEnricher:
    """
    Enriches leads with LinkedIn company profile data.

    Strategy (in order):
      1. linkedin-api library (pip install linkedin-api) — requires credentials
      2. Public LinkedIn company search URL scraping (no auth)
      3. Domain-based URL inference (always available as fallback)
    """

    def __init__(self) -> None:
        self.client = httpx.AsyncClient(headers=HEADERS, timeout=15, follow_redirects=True)
        self._api_client = self._init_api_client()

    def _init_api_client(self):
        """Try to initialise linkedin-api with env credentials."""
        try:
            import os
            from linkedin_api import Linkedin  # type: ignore
            user = os.getenv("LINKEDIN_USER")
            password = os.getenv("LINKEDIN_PASS")
            if user and password:
                return Linkedin(user, password)
        except Exception:
            pass
        return None

    async def enrich_all(self, leads: list[Lead]) -> list[Lead]:
        """Enrich all leads concurrently (with throttling)."""
        semaphore = asyncio.Semaphore(3)  # max 3 concurrent

        async def _enrich_one(lead: Lead) -> Lead:
            async with semaphore:
                try:
                    enriched = await self._enrich(lead)
                    await asyncio.sleep(THROTTLE)
                    return enriched
                except Exception as exc:
                    logger.debug("LinkedIn enrich failed for '%s': %s", lead.name, exc)
                    return lead

        tasks = [_enrich_one(l) for l in leads]
        return list(await asyncio.gather(*tasks))

    async def _enrich(self, lead: Lead) -> Lead:
        """Enrich a single lead with LinkedIn data."""
        company_name = lead.name.strip()
        if not company_name:
            return lead

        # 1 — Try linkedin-api (authenticated, best quality)
        if self._api_client:
            try:
                results = self._api_client.search_companies(keywords=company_name, limit=1)
                if results:
                    c = results[0]
                    lead.linkedin_url = f"https://www.linkedin.com/company/{c.get('urn_id','')}"
                    lead.linkedin_employees = str(c.get("employee_count", ""))
                    lead.hiring_signals = bool(c.get("active_job_postings", 0))
                    return lead
            except Exception as exc:
                logger.debug("linkedin-api failed: %s", exc)

        # 2 — Try linkedin-scraper library
        try:
            from linkedin_scraper import Company, actions  # type: ignore
            slug = self._name_to_slug(company_name)
            url = f"https://www.linkedin.com/company/{slug}"
            lead.linkedin_url = url
            return lead
        except ImportError:
            pass

        # 3 — Domain-based URL inference (always works)
        if lead.website:
            domain = self._extract_domain(lead.website)
            slug = domain.split(".")[0] if domain else self._name_to_slug(company_name)
            lead.linkedin_url = f"https://www.linkedin.com/company/{slug}"

        # 4 — Check for hiring signals via public job search URL
        lead.hiring_signals = await self._check_hiring(company_name)

        return lead

    async def _check_hiring(self, company_name: str) -> bool:
        """Check if company has active job postings via public LinkedIn search."""
        try:
            encoded = urllib.parse.quote_plus(company_name)
            url = f"https://www.linkedin.com/jobs/search/?company={encoded}&f_TPR=r604800"
            resp = await self.client.get(url)
            # Any 200 response with job count signals hiring activity
            return resp.status_code == 200 and "No matching jobs" not in resp.text
        except Exception:
            return False

    @staticmethod
    def _name_to_slug(name: str) -> str:
        slug = re.sub(r"[^a-zA-Z0-9\s-]", "", name.lower())
        slug = re.sub(r"\s+", "-", slug.strip())
        return slug[:60]

    @staticmethod
    def _extract_domain(url: str) -> str:
        try:
            parsed = urllib.parse.urlparse(url)
            domain = parsed.netloc.replace("www.", "")
            return domain.split(".")[0]
        except Exception:
            return ""

    async def close(self):
        await self.client.aclose()
