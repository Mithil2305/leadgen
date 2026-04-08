"""
LeadGen Pro - Deduplicator
Multi-signal deduplication: name similarity, phone, website domain.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import urlparse

from models import Lead

logger = logging.getLogger("leadgen.processing.deduplicator")


def _extract_domain(url: str) -> str:
    try:
        parsed = urlparse(url)
        return parsed.netloc.replace("www.", "").lower()
    except Exception:
        return ""


def _normalize_name(name: str) -> str:
    """Lowercase, strip punctuation and common suffixes for comparison."""
    name = name.lower()
    name = re.sub(r"[^a-z0-9\s]", "", name)
    for suffix in ["llc", "inc", "ltd", "co", "corp", "group", "agency", "studio"]:
        name = re.sub(rf"\b{suffix}\b", "", name)
    return re.sub(r"\s+", " ", name).strip()


class Deduplicator:
    """
    Removes duplicate leads using a multi-signal approach:
      1. Exact phone number match
      2. Exact website domain match
      3. Near-identical normalized business name + city
    """

    def deduplicate(self, leads: list[Lead]) -> list[Lead]:
        seen_phones: set[str] = set()
        seen_domains: set[str] = set()
        seen_name_city: set[str] = set()
        unique: list[Lead] = []

        for lead in leads:
            dupe = False

            # Phone dedup
            if lead.phone and lead.phone_valid:
                if lead.phone in seen_phones:
                    dupe = True
                else:
                    seen_phones.add(lead.phone)

            # Domain dedup
            domain = _extract_domain(lead.website)
            if not dupe and domain:
                if domain in seen_domains:
                    dupe = True
                else:
                    seen_domains.add(domain)

            # Name + city dedup
            if not dupe:
                key = f"{_normalize_name(lead.name)}|{lead.city.lower()}"
                if key in seen_name_city:
                    dupe = True
                else:
                    seen_name_city.add(key)

            if not dupe:
                unique.append(lead)

        removed = len(leads) - len(unique)
        if removed:
            logger.info("Deduplication: removed %d duplicates, %d unique", removed, len(unique))
        return unique
