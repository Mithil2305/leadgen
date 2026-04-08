"""
LeadGen Pro - Data Models
Pydantic models for requests, leads, and job tracking.
"""

from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field, HttpUrl, validator


class SearchParams(BaseModel):
    """User-supplied search parameters from the frontend."""

    query: str = Field(..., min_length=2, description="Business type / keyword, e.g. 'dental clinic'")
    locations: list[str] = Field(..., min_items=1, description="List of city/region strings")
    min_rating: float = Field(0.0, ge=0.0, le=5.0)
    min_reviews: int = Field(0, ge=0)
    limit: int = Field(50, ge=1, le=500)

    # Boolean filters
    require_website: bool = False
    require_phone: bool = False
    require_open: bool = False
    enrich_linkedin: bool = False

    class Config:
        schema_extra = {
            "example": {
                "query": "digital marketing agency",
                "locations": ["New York, NY", "Los Angeles, CA"],
                "min_rating": 4.0,
                "min_reviews": 10,
                "limit": 100,
                "require_website": True,
                "require_phone": True,
                "require_open": False,
                "enrich_linkedin": True,
            }
        }


class Lead(BaseModel):
    """Enriched, validated business lead."""

    # Core identity
    name: str = ""
    category: str = ""
    description: str = ""

    # Ratings
    rating: Optional[float] = None
    reviews: int = 0

    # Contact
    phone: str = ""
    website: str = ""
    email: str = ""

    # Location
    address: str = ""
    city: str = ""
    state: str = ""
    country: str = ""
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    # Status
    is_open: Optional[bool] = None
    hours: str = ""

    # LinkedIn
    linkedin_url: str = ""
    linkedin_employees: str = ""
    hiring_signals: bool = False

    # Meta
    source: str = "google_maps"
    scraped_at: str = ""
    website_valid: bool = False
    phone_valid: bool = False
    query_match_score: float = 1.0

    class Config:
        extra = "allow"


class JobStatus(BaseModel):
    """Background job tracking model."""

    job_id: str
    status: str  # queued | running | completed | failed
    progress: int = 0  # 0-100
    stage: str = ""
    total_leads: int = 0
    csv_path: str = ""
    error: str = ""
    started_at: str = ""
    completed_at: str = ""

    class Config:
        extra = "allow"
