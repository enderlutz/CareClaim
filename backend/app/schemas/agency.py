"""Pydantic schemas for Agency endpoints."""
from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class AgencyBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    npi: str = Field(..., min_length=10, max_length=10, description="10-digit NPI")
    tax_id: Optional[str] = None
    fhir_url: Optional[str] = None
    ingestion_mode: str = Field(default="file_upload", pattern="^(fhir|file_upload|api)$")
    billing_rate: Optional[float] = None
    contact_name: Optional[str] = None
    contact_email: Optional[EmailStr] = None
    contact_phone: Optional[str] = None
    ehr_type: Optional[str] = None
    clearinghouse: str = Field(default="waystar", pattern="^(waystar|changehealthcare)$")


class AgencyCreate(AgencyBase):
    fhir_client_id: Optional[str] = None
    fhir_client_secret: Optional[str] = None
    payer_config: Optional[Dict[str, Any]] = None


class AgencyUpdate(BaseModel):
    name: Optional[str] = None
    fhir_url: Optional[str] = None
    ingestion_mode: Optional[str] = None
    billing_rate: Optional[float] = None
    contact_name: Optional[str] = None
    contact_email: Optional[EmailStr] = None
    contact_phone: Optional[str] = None
    active: Optional[bool] = None
    ehr_type: Optional[str] = None
    payer_config: Optional[Dict[str, Any]] = None


class AgencyRead(AgencyBase):
    id: UUID
    active: bool
    address: Optional[Dict[str, Any]] = None
    payer_config: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AgencyStats(BaseModel):
    agency_id: UUID
    total_claims: int
    pending_review: int
    approved: int
    submitted: int
    paid: int
    denied: int
    total_billed: float
    total_paid: float
    clean_claim_rate: float
    denial_rate: float
    avg_denial_risk_score: float
