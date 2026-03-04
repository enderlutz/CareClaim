"""Pydantic schemas for Patient endpoints."""
from datetime import date, datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class PatientBase(BaseModel):
    agency_id: UUID
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    middle_name: Optional[str] = None
    dob: Optional[date] = None
    gender: Optional[str] = None
    mrn: Optional[str] = None
    fhir_patient_id: Optional[str] = None
    mbi: Optional[str] = Field(None, description="Medicare Beneficiary Identifier")
    hic_number: Optional[str] = None


class PatientCreate(PatientBase):
    insurance_info: Optional[Dict[str, Any]] = None
    address: Optional[Dict[str, Any]] = None
    phone: Optional[str] = None
    email: Optional[EmailStr] = None


class PatientUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    dob: Optional[date] = None
    insurance_info: Optional[Dict[str, Any]] = None
    mbi: Optional[str] = None
    address: Optional[Dict[str, Any]] = None


class PatientRead(PatientBase):
    id: UUID
    insurance_info: Optional[Dict[str, Any]] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(p for p in parts if p)


class PatientListResponse(BaseModel):
    items: list[PatientRead]
    total: int
    page: int
    page_size: int
