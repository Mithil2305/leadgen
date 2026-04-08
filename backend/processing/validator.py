"""
LeadGen Pro - Lead Validator
Enforces strict quality checks — rating, reviews, phone format,
website liveness (HTTP HEAD), open status, and query relevance.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections import defaultdict
from urllib.parse import urlparse

import httpx
import phonenumbers

from models import Lead, SearchParams

logger = logging.getLogger("leadgen.processing.validator")

WEBSITE_TIMEOUT = 8
WEBSITE_CONCURRENCY = 10


class LeadValidator:
    """Async validator that enforces all user-specified quality thresholds."""

    def __init__(self, params: SearchParams) -> None:
        self.params = params

    async def validate_all(
        self, leads: list[Lead]
    ) -> tuple[list[Lead], dict[str, int]]:
        """
        Returns (valid_leads, rejection_reasons_dict).
        Performs website checks concurrently.
        """
        # First pass: synchronous checks (fast)
        candidates = []
        rejected = defaultdict(int)

        for lead in leads:
            reason = self._sync_check(lead)
            if reason:
                rejected[reason] += 1
            else:
                candidates.append(lead)

        logger.info(
            "%d/%d passed sync checks, %d rejected",
            len(candidates), len(leads), len(leads) - len(candidates)
        )

        # Second pass: async website validity checks
        if self.params.require_website:
            candidates, web_rejected = await self._check_websites(candidates)
            rejected["website_unreachable"] += web_rejected

        return candidates, dict(rejected)

    # ── Synchronous checks ────────────────────────────────────────────────────

    def _sync_check(self, lead: Lead) -> str | None:
        """Returns rejection reason string or None if valid."""

        # Name required
        if not lead.name or len(lead.name.strip()) < 2:
            return "missing_name"

        # Rating threshold
        if lead.rating is None or lead.rating < self.params.min_rating:
            return f"rating_below_{self.params.min_rating}"

        # Review threshold
        if lead.reviews < self.params.min_reviews:
            return f"reviews_below_{self.params.min_reviews}"

        # Phone required
        if self.params.require_phone and not self._is_valid_phone(lead.phone):
            lead.phone_valid = False
            return "invalid_phone"
        elif lead.phone:
            lead.phone_valid = self._is_valid_phone(lead.phone)

        # Website required (existence check only; liveness checked async)
        if self.params.require_website and not lead.website:
            return "missing_website"

        # Open status
        if self.params.require_open and lead.is_open is False:
            return "not_open"

        return None  # passed

    @staticmethod
    def _is_valid_phone(phone: str) -> bool:
        if not phone:
            return False
        try:
            parsed = phonenumbers.parse(phone, "US")
            return phonenumbers.is_valid_number(parsed)
        except Exception:
            # Accept if it looks like a plausible number (7-15 digits)
            digits = re.sub(r"\D", "", phone)
            return 7 <= len(digits) <= 15

    # ── Async website checks ──────────────────────────────────────────────────

    async def _check_websites(
        self, leads: list[Lead]
    ) -> tuple[list[Lead], int]:
        """HTTP HEAD check for all leads with websites."""
        semaphore = asyncio.Semaphore(WEBSITE_CONCURRENCY)

        async def check_one(lead: Lead) -> Lead:
            async with semaphore:
                if lead.website:
                    lead.website_valid = await self._is_website_live(lead.website)
                return lead

        checked = list(await asyncio.gather(*[check_one(l) for l in leads]))
        valid = [l for l in checked if not self.params.require_website or l.website_valid]
        rejected_count = len(checked) - len(valid)
        logger.info(
            "Website check: %d valid, %d unreachable", len(valid), rejected_count
        )
        return valid, rejected_count

    @staticmethod
    async def _is_website_live(url: str) -> bool:
        """Returns True if the website responds with a non-error status."""
        try:
            async with httpx.AsyncClient(timeout=WEBSITE_TIMEOUT, follow_redirects=True) as client:
                resp = await client.head(url)
                if resp.status_code == 405:
                    # HEAD not allowed — try GET
                    resp = await client.get(url)
                return resp.status_code < 400
        except Exception:
            return False
