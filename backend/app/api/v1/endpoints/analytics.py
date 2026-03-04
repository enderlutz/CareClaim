"""
Analytics endpoints — dashboard metrics, revenue lift, denial rates.
"""
import logging
from datetime import datetime, timedelta
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, get_user_context
from app.models.agency import Agency
from app.models.claim import Claim, ClaimStatus
from app.models.reviewer_override import ReviewerOverride

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/dashboard/{agency_id}")
async def get_dashboard_metrics(
    agency_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_user_context),
):
    """
    Return key dashboard metrics for an agency:
    - Claim counts by status
    - Revenue summary
    - Clean claim rate
    - Average denial risk
    - This-month vs last-month comparison
    """
    if not current_user.can_access_agency(str(agency_id)):
        raise HTTPException(status_code=403, detail="Access denied")

    now = datetime.utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    last_month_start = (month_start - timedelta(days=1)).replace(day=1)

    # All-time status counts
    status_result = await db.execute(
        select(Claim.status, func.count(Claim.id).label("count"))
        .where(Claim.agency_id == agency_id)
        .group_by(Claim.status)
    )
    status_counts = {row.status: row.count for row in status_result}

    # Revenue metrics
    revenue_result = await db.execute(
        select(
            func.coalesce(func.sum(Claim.billed_amount), 0).label("total_billed"),
            func.coalesce(func.sum(Claim.paid_amount), 0).label("total_paid"),
            func.coalesce(func.avg(Claim.denial_risk_score), 0).label("avg_risk"),
            func.coalesce(func.avg(Claim.coding_confidence), 0).label("avg_confidence"),
        ).where(Claim.agency_id == agency_id)
    )
    revenue_row = revenue_result.one()

    # This month claims
    this_month_result = await db.execute(
        select(func.count(Claim.id), func.coalesce(func.sum(Claim.billed_amount), 0))
        .where(and_(Claim.agency_id == agency_id, Claim.created_at >= month_start))
    )
    this_month_count, this_month_billed = this_month_result.one()

    # Last month claims
    last_month_result = await db.execute(
        select(func.count(Claim.id), func.coalesce(func.sum(Claim.billed_amount), 0))
        .where(
            and_(
                Claim.agency_id == agency_id,
                Claim.created_at >= last_month_start,
                Claim.created_at < month_start,
            )
        )
    )
    last_month_count, last_month_billed = last_month_result.one()

    total_submitted = sum(
        v for k, v in status_counts.items()
        if k in [ClaimStatus.SUBMITTED, ClaimStatus.PAID, ClaimStatus.PARTIAL_PAID,
                 ClaimStatus.DENIED, ClaimStatus.ACKNOWLEDGED]
    )
    denied_count = status_counts.get(ClaimStatus.DENIED, 0)
    paid_count = status_counts.get(ClaimStatus.PAID, 0)

    clean_claim_rate = (
        (total_submitted - denied_count) / total_submitted
        if total_submitted > 0 else 0.0
    )
    denial_rate = denied_count / total_submitted if total_submitted > 0 else 0.0

    collection_rate = (
        float(revenue_row.total_paid) / float(revenue_row.total_billed)
        if float(revenue_row.total_billed) > 0 else 0.0
    )

    return {
        "agency_id": str(agency_id),
        "as_of": now.isoformat(),
        "claims": {
            "total": sum(status_counts.values()),
            "by_status": {k.value if hasattr(k, "value") else k: v for k, v in status_counts.items()},
            "pending_review": status_counts.get(ClaimStatus.PENDING_REVIEW, 0),
            "approved": status_counts.get(ClaimStatus.APPROVED, 0),
            "submitted": status_counts.get(ClaimStatus.SUBMITTED, 0),
            "paid": paid_count,
            "denied": denied_count,
        },
        "revenue": {
            "total_billed": round(float(revenue_row.total_billed), 2),
            "total_paid": round(float(revenue_row.total_paid), 2),
            "collection_rate": round(collection_rate, 4),
        },
        "quality": {
            "clean_claim_rate": round(clean_claim_rate, 4),
            "denial_rate": round(denial_rate, 4),
            "avg_denial_risk_score": round(float(revenue_row.avg_risk), 4),
            "avg_coding_confidence": round(float(revenue_row.avg_confidence), 4),
        },
        "this_month": {
            "claims_count": this_month_count,
            "billed_amount": round(float(this_month_billed), 2),
        },
        "last_month": {
            "claims_count": last_month_count,
            "billed_amount": round(float(last_month_billed), 2),
        },
        "mom_change": {
            "claims_pct": round(
                (this_month_count - last_month_count) / max(last_month_count, 1) * 100, 1
            ),
            "billed_pct": round(
                (float(this_month_billed) - float(last_month_billed))
                / max(float(last_month_billed), 1) * 100, 1
            ),
        },
    }


@router.get("/revenue-lift/{agency_id}")
async def get_revenue_lift(
    agency_id: UUID,
    months: int = Query(default=6, ge=1, le=24),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_user_context),
):
    """
    Revenue lift analysis — estimated additional revenue from AI coding
    vs. what would have been billed with manual coding.
    Returns monthly data for trend charts.
    """
    if not current_user.can_access_agency(str(agency_id)):
        raise HTTPException(status_code=403, detail="Access denied")

    # Fetch agency for historical baseline
    agency_result = await db.execute(select(Agency).where(Agency.id == agency_id))
    agency = agency_result.scalar_one_or_none()
    if not agency:
        raise HTTPException(status_code=404, detail="Agency not found")

    # Monthly baseline from agency's pre-ARIA historical data
    # Falls back to 10% estimated lift if no baseline set
    historical_annual = agency.historical_billing_baseline
    monthly_baseline = historical_annual / 12 if historical_annual else None
    FALLBACK_LIFT_RATE = 0.10

    now = datetime.utcnow()
    start_date = now - timedelta(days=months * 30)

    result = await db.execute(
        select(
            func.date_trunc(text("'month'"), Claim.created_at).label("month"),
            func.count(Claim.id).label("claim_count"),
            func.coalesce(func.sum(Claim.billed_amount), 0).label("total_billed"),
            func.coalesce(func.sum(Claim.paid_amount), 0).label("total_paid"),
            func.coalesce(func.avg(Claim.coding_confidence), 0).label("avg_confidence"),
            func.coalesce(func.sum(Claim.episode_payment_amount), 0).label("pdgm_payments"),
        )
        .where(
            and_(
                Claim.agency_id == agency_id,
                Claim.created_at >= start_date,
            )
        )
        .group_by(func.date_trunc(text("'month'"), Claim.created_at))
        .order_by(func.date_trunc(text("'month'"), Claim.created_at))
    )

    rows = result.all()

    monthly_data = []
    for row in rows:
        billed = float(row.total_billed)

        if monthly_baseline is not None:
            # Real lift: compare actual ARIA billing vs historical monthly baseline
            baseline = monthly_baseline
            lift_amount = max(billed - baseline, 0.0)
            lift_pct = (lift_amount / baseline * 100) if baseline > 0 else 0.0
        else:
            # Fallback: estimated 10% lift (no historical baseline configured)
            baseline = billed / (1 + FALLBACK_LIFT_RATE)
            lift_amount = billed - baseline
            lift_pct = FALLBACK_LIFT_RATE * 100

        monthly_data.append({
            "month": row.month.strftime("%Y-%m") if row.month else None,
            "claim_count": row.claim_count,
            "total_billed": round(billed, 2),
            "total_paid": round(float(row.total_paid), 2),
            "estimated_manual_billing": round(baseline, 2),
            "ai_revenue_lift": round(lift_amount, 2),
            "lift_percentage": round(lift_pct, 1),
            "avg_confidence": round(float(row.avg_confidence), 4),
            "pdgm_payments": round(float(row.pdgm_payments), 2),
            "baseline_source": "historical" if monthly_baseline is not None else "estimated",
        })

    total_lift = sum(m["ai_revenue_lift"] for m in monthly_data)
    avg_lift_pct = (
        sum(m["lift_percentage"] for m in monthly_data) / len(monthly_data)
        if monthly_data else 0.0
    )

    return {
        "agency_id": str(agency_id),
        "period_months": months,
        "monthly_data": monthly_data,
        "summary": {
            "total_ai_revenue_lift": round(total_lift, 2),
            "total_billed": round(sum(m["total_billed"] for m in monthly_data), 2),
            "avg_lift_percentage": round(avg_lift_pct, 1),
            "baseline_configured": monthly_baseline is not None,
        },
    }


@router.get("/denial-rates/{agency_id}")
async def get_denial_rates(
    agency_id: UUID,
    months: int = Query(default=6, ge=1, le=24),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_user_context),
):
    """
    Denial rate analysis by month and payer.
    Helps identify problematic payers and trends over time.
    """
    if not current_user.can_access_agency(str(agency_id)):
        raise HTTPException(status_code=403, detail="Access denied")

    now = datetime.utcnow()
    start_date = now - timedelta(days=months * 30)

    # Monthly denial rates
    monthly_result = await db.execute(
        select(
            func.date_trunc(text("'month'"), Claim.submitted_at).label("month"),
            func.count(Claim.id).label("total_submitted"),
            func.sum(
                case((Claim.status == ClaimStatus.DENIED, 1), else_=0)
            ).label("denied"),
            func.coalesce(func.avg(Claim.denial_risk_score), 0).label("avg_risk"),
        )
        .where(
            and_(
                Claim.agency_id == agency_id,
                Claim.submitted_at >= start_date,
                Claim.submitted_at.isnot(None),
            )
        )
        .group_by(func.date_trunc(text("'month'"), Claim.submitted_at))
        .order_by(func.date_trunc(text("'month'"), Claim.submitted_at))
    )

    monthly_data = []
    for row in monthly_result:
        total = row.total_submitted or 1
        denied = int(row.denied or 0)
        monthly_data.append({
            "month": row.month.strftime("%Y-%m") if row.month else None,
            "total_submitted": total,
            "denied": denied,
            "denial_rate": round(denied / total, 4),
            "avg_risk_score": round(float(row.avg_risk), 4),
        })

    # By-payer denial rates
    payer_result = await db.execute(
        select(
            Claim.payer_name,
            Claim.payer_id,
            func.count(Claim.id).label("total"),
            func.sum(
                case((Claim.status == ClaimStatus.DENIED, 1), else_=0)
            ).label("denied"),
        )
        .where(
            and_(
                Claim.agency_id == agency_id,
                Claim.submitted_at >= start_date,
                Claim.submitted_at.isnot(None),
            )
        )
        .group_by(Claim.payer_name, Claim.payer_id)
        .order_by(func.count(Claim.id).desc())
        .limit(10)
    )

    by_payer = []
    for row in payer_result:
        total = row.total or 1
        denied = int(row.denied or 0)
        by_payer.append({
            "payer_name": row.payer_name,
            "payer_id": row.payer_id,
            "total_submitted": total,
            "denied": denied,
            "denial_rate": round(denied / total, 4),
        })

    return {
        "agency_id": str(agency_id),
        "period_months": months,
        "monthly_data": monthly_data,
        "by_payer": by_payer,
        "summary": {
            "overall_denial_rate": round(
                sum(m["denied"] for m in monthly_data) /
                max(sum(m["total_submitted"] for m in monthly_data), 1),
                4,
            ),
            "trend": "improving" if (
                len(monthly_data) >= 2 and
                monthly_data[-1]["denial_rate"] < monthly_data[0]["denial_rate"]
            ) else "stable",
        },
    }



@router.get("/reviewer-overrides/{agency_id}")
async def get_reviewer_overrides(
    agency_id: UUID,
    limit: int = Query(default=20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_user_context),
):
    """
    Reviewer learning loop analytics (FR-055).
    Returns the most-removed and most-added codes for an agency over the last 90 days
    to surface documentation gaps and systematic over/under-coding patterns.
    """
    if not current_user.can_access_agency(str(agency_id)):
        raise HTTPException(status_code=403, detail="Access denied")

    now = datetime.utcnow()
    cutoff = now - timedelta(days=90)

    # Most removed codes (AI assigned but reviewer consistently removes)
    removed_result = await db.execute(
        select(
            ReviewerOverride.code,
            ReviewerOverride.code_type,
            func.count(ReviewerOverride.id).label("remove_count"),
            func.avg(ReviewerOverride.original_confidence).label("avg_ai_confidence"),
        )
        .where(
            ReviewerOverride.agency_id == agency_id,
            ReviewerOverride.action == "removed",
            ReviewerOverride.created_at >= cutoff,
        )
        .group_by(ReviewerOverride.code, ReviewerOverride.code_type)
        .order_by(func.count(ReviewerOverride.id).desc())
        .limit(limit)
    )

    # Most added codes (reviewer adds what AI missed)
    added_result = await db.execute(
        select(
            ReviewerOverride.code,
            ReviewerOverride.code_type,
            func.count(ReviewerOverride.id).label("add_count"),
        )
        .where(
            ReviewerOverride.agency_id == agency_id,
            ReviewerOverride.action == "added",
            ReviewerOverride.created_at >= cutoff,
        )
        .group_by(ReviewerOverride.code, ReviewerOverride.code_type)
        .order_by(func.count(ReviewerOverride.id).desc())
        .limit(limit)
    )

    # Overall action counts
    summary_result = await db.execute(
        select(
            ReviewerOverride.action,
            func.count(ReviewerOverride.id).label("count"),
        )
        .where(
            ReviewerOverride.agency_id == agency_id,
            ReviewerOverride.created_at >= cutoff,
        )
        .group_by(ReviewerOverride.action)
    )
    action_counts = {row.action: row.count for row in summary_result}

    total_reviewed = sum(action_counts.values())
    kept = action_counts.get("kept", 0)
    ai_acceptance_rate = kept / total_reviewed if total_reviewed > 0 else 0.0

    return {
        "agency_id": str(agency_id),
        "period_days": 90,
        "summary": {
            "total_code_decisions": total_reviewed,
            "kept": action_counts.get("kept", 0),
            "added_by_reviewer": action_counts.get("added", 0),
            "removed_by_reviewer": action_counts.get("removed", 0),
            "ai_acceptance_rate": round(ai_acceptance_rate, 4),
        },
        "most_removed_codes": [
            {
                "code": row.code,
                "code_type": row.code_type,
                "remove_count": row.remove_count,
                "avg_ai_confidence": round(float(row.avg_ai_confidence or 0), 4),
                "insight": "AI frequently assigns this code but reviewer removes it — possible over-coding or documentation gap",
            }
            for row in removed_result
        ],
        "most_added_codes": [
            {
                "code": row.code,
                "code_type": row.code_type,
                "add_count": row.add_count,
                "insight": "Reviewer frequently adds this code — consider updating clinical documentation templates",
            }
            for row in added_result
        ],
    }
