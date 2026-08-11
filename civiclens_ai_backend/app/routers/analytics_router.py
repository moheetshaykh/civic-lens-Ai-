"""
analytics_router.py — Statistical Analytics API endpoints.

Routes:
  GET /api/analytics/summary            Full analytics package
  GET /api/analytics/resolution-stats   Mean/Median/StdDev of resolution times
  GET /api/analytics/category-frequency Category frequency distribution
  GET /api/analytics/outliers           IQR outlier detection report
  GET /api/analytics/volume-trend       Time-series volume + moving average
  GET /api/analytics/priority-dist      Priority distribution breakdown
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import (
    AnalyticsSummary,
    CategoryFrequencyItem,
    OutlierReport,
    ResolutionStats,
    VolumeTrendPoint,
)
from app.services.analytics_engine import AnalyticsManager

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])
_analytics = AnalyticsManager()


@router.get(
    "/summary",
    response_model=AnalyticsSummary,
    summary="Complete analytics summary with all statistical metrics",
)
async def get_full_summary(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
) -> AnalyticsSummary:
    """
    Returns a single consolidated payload powering the entire Analytics Dashboard:
    - KPI metrics
    - Resolution time statistics (mean, median, std dev, variance)
    - Category frequency distributions
    - IQR outlier report
    - Time-series volume trend (for N days) with 7-day moving average
    - Priority distribution
    """
    return _analytics.get_full_summary(db=db, days=days)


@router.get(
    "/resolution-stats",
    response_model=ResolutionStats | dict,
    summary="Resolution time statistical metrics",
)
async def get_resolution_stats(db: Session = Depends(get_db)) -> ResolutionStats | dict:
    """
    Computes mean, median, mode, standard deviation, variance, IQR,
    and upper fence threshold on resolved complaint resolution times.
    Returns empty dict if insufficient data.
    """
    stats = _analytics.get_resolution_stats(db)
    if stats is None:
        return {"message": "Insufficient data — fewer than 2 resolved complaints"}
    return stats


@router.get(
    "/category-frequency",
    response_model=list[CategoryFrequencyItem],
    summary="Category frequency distribution",
)
async def get_category_frequency(
    db: Session = Depends(get_db),
) -> list[CategoryFrequencyItem]:
    """Returns complaint count and percentage per category — drives the bar chart widget."""
    return _analytics.get_category_frequency(db)


@router.get(
    "/outliers",
    response_model=OutlierReport,
    summary="IQR outlier detection: tickets exceeding Q3 + 1.5×IQR",
)
async def get_outliers(db: Session = Depends(get_db)) -> OutlierReport:
    """
    Identifies complaint tickets that are operational bottlenecks using
    the classical IQR method:
        upper_fence = Q3 + 1.5 × IQR

    Includes both resolved tickets with abnormally long resolution times
    AND currently open tickets that have been waiting beyond the fence threshold.
    """
    return _analytics.detect_outliers(db)


@router.get(
    "/volume-trend",
    response_model=list[VolumeTrendPoint],
    summary="Daily ticket volume with 7-day moving average",
)
async def get_volume_trend(
    days: int = Query(30, ge=7, le=365, description="Number of days to include"),
    db: Session = Depends(get_db),
) -> list[VolumeTrendPoint]:
    """
    Returns daily ticket submission counts and a 7-day rolling moving average
    for the specified time window. Populates the trend line chart widget.
    """
    return _analytics.get_volume_trend(db, days=days)


@router.get(
    "/priority-dist",
    response_model=dict,
    summary="Complaint count by priority level",
)
async def get_priority_distribution(db: Session = Depends(get_db)) -> dict:
    """Returns the count of complaints per priority level (Critical/High/Medium/Low)."""
    return _analytics.get_priority_distribution(db)
