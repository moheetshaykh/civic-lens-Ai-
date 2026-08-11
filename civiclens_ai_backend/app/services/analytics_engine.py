"""
analytics_engine.py — Statistical Analytics Engine for CivicLens AI.

AnalyticsManager provides all statistical computations:
  - Central Tendencies: Mean, Median, Mode
  - Dispersion: Standard Deviation, Variance
  - IQR Outlier Detection (Q3 + 1.5 × IQR upper fence)
  - Frequency Distributions
  - Time-Series Volume + 7-Day Moving Averages
  - KPI Summary (unassigned, critical, resolution time, duplicates)

All calculations use NumPy and Pandas for production-grade numeric accuracy.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from statistics import mode as stats_mode, StatisticsError
from typing import Optional

import numpy as np
import pandas as pd
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Complaint, StatusEnum, PriorityEnum, CategoryEnum
from app.schemas import (
    AnalyticsSummary,
    CategoryFrequencyItem,
    KPISummary,
    OutlierReport,
    OutlierTicket,
    ResolutionStats,
    VolumeTrendPoint,
)

logger = logging.getLogger(__name__)

# String values for comparison — avoids SQLAlchemy enum type issues
STATUS_RESOLVED = StatusEnum.resolved.value      # "Resolved"
STATUS_OPEN = StatusEnum.open.value              # "Open"
STATUS_ASSIGNED = StatusEnum.assigned.value      # "Assigned"
STATUS_IN_PROGRESS = StatusEnum.in_progress.value  # "In_Progress"
PRIORITY_CRITICAL = PriorityEnum.critical.value  # "Critical"


class AnalyticsManager:
    """
    Encapsulates all statistical processing for municipal complaint data.

    Usage:
        mgr = AnalyticsManager()
        summary = mgr.get_full_summary(db)
    """

    # ── Resolution Time Statistics ────────────────────────────────────────

    def get_resolution_stats(self, db: Session) -> Optional[ResolutionStats]:
        """
        Compute central tendency and dispersion metrics for resolution times.
        Returns None if fewer than 2 resolved complaints exist.
        """
        resolved = (
            db.query(Complaint.resolution_time_hours)
            .filter(
                Complaint.status == STATUS_RESOLVED,
                Complaint.resolution_time_hours.is_not(None),
                Complaint.resolution_time_hours > 0,
            )
            .all()
        )
        times = [float(r[0]) for r in resolved]

        if len(times) < 2:
            return None

        arr = np.array(times, dtype=np.float64)

        # Central tendencies
        mean_h = float(np.mean(arr))
        median_h = float(np.median(arr))
        try:
            mode_h: Optional[float] = float(stats_mode(times))
        except StatisticsError:
            mode_h = None

        # Dispersion
        std_dev = float(np.std(arr, ddof=1))      # sample std dev
        variance = float(np.var(arr, ddof=1))      # sample variance
        min_h = float(np.min(arr))
        max_h = float(np.max(arr))

        # IQR
        q1 = float(np.percentile(arr, 25))
        q3 = float(np.percentile(arr, 75))
        iqr = q3 - q1
        upper_fence = q3 + 1.5 * iqr

        return ResolutionStats(
            mean_hours=round(mean_h, 2),
            median_hours=round(median_h, 2),
            mode_hours=round(mode_h, 2) if mode_h is not None else None,
            std_dev_hours=round(std_dev, 2),
            variance_hours=round(variance, 2),
            min_hours=round(min_h, 2),
            max_hours=round(max_h, 2),
            q1_hours=round(q1, 2),
            q3_hours=round(q3, 2),
            iqr_hours=round(iqr, 2),
            upper_fence_hours=round(upper_fence, 2),
            sample_size=len(times),
        )

    # ── IQR Outlier Detection ─────────────────────────────────────────────

    def detect_outliers(self, db: Session) -> OutlierReport:
        """
        Identify complaint tickets whose resolution time exceeds the
        IQR upper fence: Q3 + 1.5 × IQR.

        Also flags unresolved tickets open longer than the upper fence.
        """
        resolved = (
            db.query(Complaint)
            .filter(
                Complaint.resolution_time_hours.is_not(None),
                Complaint.resolution_time_hours > 0,
            )
            .all()
        )

        times = [float(c.resolution_time_hours) for c in resolved]  # type: ignore[arg-type]

        if len(times) < 4:
            # Not enough data — use default fence of 48h
            q1_h = q3_h = iqr_h = 0.0
            upper_fence = 48.0
        else:
            arr = np.array(times)
            q1_h = float(np.percentile(arr, 25))
            q3_h = float(np.percentile(arr, 75))
            iqr_h = q3_h - q1_h
            upper_fence = q3_h + 1.5 * iqr_h

        # Find outlier complaints (any non-resolved status open long enough)
        now = datetime.now(timezone.utc)
        all_unresolved = (
            db.query(Complaint)
            .filter(Complaint.status != STATUS_RESOLVED)
            .all()
        )

        outliers: list[OutlierTicket] = []

        # Add resolved outliers
        for c in resolved:
            if (c.resolution_time_hours or 0) > upper_fence:
                outliers.append(OutlierTicket(
                    id=c.id,
                    ticket_number=c.ticket_number,
                    title=c.title,
                    status=c.status,
                    priority=c.priority,
                    resolution_time_hours=round(float(c.resolution_time_hours), 2),  # type: ignore[arg-type]
                    category=c.category,
                ))

        # Add unresolved tickets open beyond fence
        for c in all_unresolved:
            created = c.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            hours_open = (now - created).total_seconds() / 3600
            if hours_open > upper_fence:
                # Avoid double-counting
                if not any(o.id == c.id for o in outliers):
                    outliers.append(OutlierTicket(
                        id=c.id,
                        ticket_number=c.ticket_number,
                        title=c.title,
                        status=c.status,
                        priority=c.priority,
                        resolution_time_hours=round(hours_open, 2),
                        category=c.category,
                    ))

        return OutlierReport(
            upper_fence_hours=round(upper_fence, 2),
            q1_hours=round(q1_h, 2),
            q3_hours=round(q3_h, 2),
            iqr_hours=round(iqr_h, 2),
            outlier_count=len(outliers),
            outliers=outliers,
        )

    # ── Category Frequency Distribution ──────────────────────────────────

    def get_category_frequency(self, db: Session) -> list[CategoryFrequencyItem]:
        """Return complaint count and percentage for each category."""
        rows = db.query(Complaint.category).all()
        total = len(rows)
        if total == 0:
            return []

        counts: dict[str, int] = {}
        for (cat,) in rows:
            key = cat if cat else "Unclassified"
            counts[key] = counts.get(key, 0) + 1

        return sorted(
            [
                CategoryFrequencyItem(
                    category=cat,
                    count=count,
                    percentage=round(count / total * 100, 1),
                )
                for cat, count in counts.items()
            ],
            key=lambda x: x.count,
            reverse=True,
        )

    # ── Ticket Volume Time-Series ─────────────────────────────────────────

    def get_volume_trend(self, db: Session, days: int = 30) -> list[VolumeTrendPoint]:
        """
        Return daily complaint counts and 7-day moving average for the past N days.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        rows = (
            db.query(Complaint.created_at)
            .filter(Complaint.created_at >= cutoff)
            .all()
        )

        # Build a complete date range for the period
        today = datetime.now(timezone.utc).date()
        start_date = (datetime.now(timezone.utc) - timedelta(days=days)).date()
        date_range = pd.date_range(start=start_date, end=today, freq="D")

        if not rows:
            # Return zero-count trend for entire range
            return [
                VolumeTrendPoint(date=str(d.date()), count=0, moving_avg=0.0)
                for d in date_range
            ]

        # Build a date-indexed Series
        raw_dates = []
        for (ts,) in rows:
            if hasattr(ts, "date"):
                raw_dates.append(ts.date())
            else:
                raw_dates.append(ts)

        date_series = pd.Series(raw_dates)
        # Count per date
        counts = date_series.value_counts()

        # Reindex to full date range (fill missing with 0)
        date_index = [d.date() for d in date_range]
        daily_counts = counts.reindex(date_index, fill_value=0)

        # 7-day moving average on integer index (avoid date-index rolling issues)
        count_values = daily_counts.values.astype(float)
        moving_avgs = []
        window = 7
        for i in range(len(count_values)):
            start = max(0, i - window + 1)
            moving_avgs.append(round(float(np.mean(count_values[start : i + 1])), 2))

        result: list[VolumeTrendPoint] = []
        for i, date_val in enumerate(date_index):
            result.append(VolumeTrendPoint(
                date=str(date_val),
                count=int(count_values[i]),
                moving_avg=moving_avgs[i],
            ))

        return result

    # ── KPI Summary ──────────────────────────────────────────────────────

    def get_kpi_summary(self, db: Session) -> KPISummary:
        """Compute all admin KPI metrics."""
        total = db.query(Complaint).count()
        unassigned = (
            db.query(Complaint).filter(Complaint.status == STATUS_OPEN).count()
        )
        critical = (
            db.query(Complaint)
            .filter(Complaint.priority == PRIORITY_CRITICAL)
            .count()
        )
        resolved = (
            db.query(Complaint).filter(Complaint.status == STATUS_RESOLVED).count()
        )
        in_progress = (
            db.query(Complaint).filter(Complaint.status == STATUS_IN_PROGRESS).count()
        )
        duplicates = (
            db.query(Complaint).filter(Complaint.is_duplicate_flag.is_(True)).count()
        )

        # Mean resolution time
        stats = self.get_resolution_stats(db)
        mean_res = stats.mean_hours if stats else None

        return KPISummary(
            total_complaints=total,
            unassigned_count=unassigned,
            critical_count=critical,
            mean_resolution_hours=mean_res,
            duplicates_flagged=duplicates,
            resolved_count=resolved,
            open_count=unassigned,
            in_progress_count=in_progress,
        )

    # ── Priority Distribution ────────────────────────────────────────────

    def get_priority_distribution(self, db: Session) -> dict[str, int]:
        """Return count of complaints per priority level."""
        rows = db.query(Complaint.priority).all()
        dist: dict[str, int] = {}
        for (pri,) in rows:
            key = pri if pri else "Unclassified"
            dist[key] = dist.get(key, 0) + 1
        return dist

    # ── Full Summary ──────────────────────────────────────────────────────

    def get_full_summary(self, db: Session, days: int = 30) -> AnalyticsSummary:
        """Aggregate all analytics into one response object for the specified number of days."""
        return AnalyticsSummary(
            kpi=self.get_kpi_summary(db),
            resolution_stats=self.get_resolution_stats(db),
            category_frequency=self.get_category_frequency(db),
            outlier_report=self.detect_outliers(db),
            volume_trend=self.get_volume_trend(db, days=days),
            priority_distribution=self.get_priority_distribution(db),
        )
