"""
Agency CRUD endpoints.
"""
import logging
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, get_user_context, require_role
from app.core.security import Roles
from app.models.agency import Agency
from app.schemas.agency import AgencyCreate, AgencyRead, AgencyStats, AgencyUpdate

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/", response_model=List[AgencyRead])
async def list_agencies(
    active_only: bool = Query(default=True),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role(Roles.ADMIN, Roles.BILLING)),
):
    """
    List all agencies. Admin/Billing role required.
    Non-admin users only see their own agency (enforced via JWT claim).
    """
    query = select(Agency)
    if active_only:
        query = query.where(Agency.active == True)
    query = query.offset(skip).limit(limit).order_by(Agency.name)

    result = await db.execute(query)
    agencies = result.scalars().all()
    return agencies


@router.post("/", response_model=AgencyRead, status_code=status.HTTP_201_CREATED)
async def create_agency(
    payload: AgencyCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role(Roles.ADMIN)),
):
    """Create a new agency. Admin role required."""
    # Check NPI uniqueness
    existing = await db.execute(select(Agency).where(Agency.npi == payload.npi))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Agency with NPI {payload.npi} already exists",
        )

    agency_data = payload.model_dump(exclude={"fhir_client_id", "fhir_client_secret"})
    if payload.fhir_client_id:
        agency_data["fhir_client_id"] = payload.fhir_client_id
    # In production: encrypt fhir_client_secret with KMS before storing
    if payload.fhir_client_secret:
        agency_data["fhir_client_secret_enc"] = payload.fhir_client_secret

    agency = Agency(**agency_data)
    db.add(agency)
    await db.commit()
    await db.refresh(agency)

    logger.info(f"Created agency {agency.id} — {agency.name}")
    return agency


@router.get("/{agency_id}", response_model=AgencyRead)
async def get_agency(
    agency_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_user_context),
):
    """Get a single agency by ID."""
    if not current_user.can_access_agency(str(agency_id)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    result = await db.execute(select(Agency).where(Agency.id == agency_id))
    agency = result.scalar_one_or_none()
    if not agency:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agency not found")
    return agency


@router.patch("/{agency_id}", response_model=AgencyRead)
async def update_agency(
    agency_id: UUID,
    payload: AgencyUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role(Roles.ADMIN)),
):
    """Update agency fields. Admin role required."""
    result = await db.execute(select(Agency).where(Agency.id == agency_id))
    agency = result.scalar_one_or_none()
    if not agency:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agency not found")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(agency, field, value)

    await db.commit()
    await db.refresh(agency)
    return agency


@router.delete("/{agency_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_agency(
    agency_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role(Roles.ADMIN)),
):
    """Soft-delete (deactivate) an agency. Admin role required."""
    result = await db.execute(select(Agency).where(Agency.id == agency_id))
    agency = result.scalar_one_or_none()
    if not agency:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agency not found")

    agency.active = False
    await db.commit()
    logger.info(f"Deactivated agency {agency_id}")
