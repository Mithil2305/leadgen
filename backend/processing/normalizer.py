"""
LeadGen Pro - Data Normalizer
Standardizes and cleans all raw lead fields.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime

import phonenumbers
from models import Lead

import logging
logger = logging.getLogger("leadgen.processing.normalizer")


class DataNormalizer:
    """Normalizes raw scraped data into consistent Lead objects."""

    def normalize_all(self, leads: list[Lead]) -> list[Lead]:
        normalized = [self._normalize(l) for l in leads]
        logger.debug("Normalized %d leads", len(normalized))
        return normalized

    def _normalize(self, lead: Lead) -> Lead:
        lead.name = self._clean_text(lead.name)
        lead.category = self._clean_text(lead.category)
        lead.address = self._clean_text(lead.address)
        lead.city = self._clean_city(lead.city)
        lead.state = self._clean_text(lead.state)
        lead.country = self._clean_text(lead.country)
        lead.phone = self._normalize_phone(lead.phone)
        lead.website = self._normalize_url(lead.website)
        lead.email = self._clean_text(lead.email).lower()
        lead.hours = self._clean_text(lead.hours)

        # Rating clamp
        if lead.rating is not None:
            lead.rating = max(0.0, min(5.0, float(lead.rating)))

        # Reviews floor
        lead.reviews = max(0, int(lead.reviews or 0))

        # Timestamp
        if not lead.scraped_at:
            lead.scraped_at = datetime.utcnow().isoformat()

        return lead

    # ── Field-level cleaners ──────────────────────────────────────────────────

    @staticmethod
    def _clean_text(value: str) -> str:
        if not value:
            return ""
        # Normalize unicode (NFC), strip whitespace, collapse internal spaces
        value = unicodedata.normalize("NFC", str(value))
        value = re.sub(r"\s+", " ", value).strip()
        return value

    @staticmethod
    def _clean_city(city: str) -> str:
        if not city:
            return ""
        # Remove state abbreviations like "New York, NY" → "New York"
        city = city.split(",")[0].strip()
        return re.sub(r"\s+", " ", city)

    @staticmethod
    def _normalize_phone(raw: str) -> str:
        if not raw:
            return ""
        raw = raw.strip()
        try:
            parsed = phonenumbers.parse(raw, "US")
            return phonenumbers.format_number(
                parsed, phonenumbers.PhoneNumberFormat.E164
            )
        except Exception:
            # Try removing common formatting and return digits-only
            digits = re.sub(r"[^\d+]", "", raw)
            return digits if len(digits) >= 7 else raw

    @staticmethod
    def _normalize_url(url: str) -> str:
        if not url:
            return ""
        url = url.strip()
        if url and not url.startswith(("http://", "https://")):
            url = "https://" + url
        # Remove trailing slashes for consistency
        return url.rstrip("/")
