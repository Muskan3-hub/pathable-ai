"""Accessibility intelligence: scoring, confidence and geographic analysis.

The accessibility score and the confidence score are separate. The score
summarises how accessible an area looks from the evidence. The confidence
score says how much we trust that evidence. Missing data never means
accessible: it lowers confidence and is listed as an unknown factor.
"""
from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models import ObstructionReport, ObstructionCategory
from app.models.enums import Severity, VerificationStatus
from app.services import osm as osm_service
from app.services import reports as report_service
from app.services import trust as trust_service

SEVERITY_PENALTY = {
    "low": 4.0,
    "medium": 8.0,
    "high": 15.0,
    "critical": 25.0,
}

CONFIDENCE_HIGH = 70.0
CONFIDENCE_MEDIUM = 40.0


@dataclass
class AccessibilityFactor:
    key: str
    label: str
    impact: float
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {"key": self.key, "label": self.label, "impact": round(self.impact, 1), "detail": self.detail}


@dataclass
class KnownObstacle:
    id: str
    category: str
    severity: str
    status: str
    distance_m: float | None
    created_at: str
    credibility: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "category": self.category,
            "severity": self.severity,
            "status": self.status,
            "distance_m": self.distance_m,
            "created_at": self.created_at,
            "credibility": self.credibility,
        }


@dataclass
class AssessmentResult:
    latitude: float
    longitude: float
    radius_m: int
    accessibility_score: float | None
    confidence_score: float
    classification: str
    confidence_classification: str
    factors: list[AccessibilityFactor]
    verified_obstruction_count: int
    pending_obstruction_count: int
    total_obstruction_count: int
    supporting_reports: int
    known_obstacles: list[KnownObstacle]
    unknown_factors: list[str]
    infrastructure: dict[str, Any] | None
    data_sources: list[str]
    last_updated: datetime | None
    evidence_count: int
    missing_information: list[str]
    explanation: str
    counts_by_category: dict[str, int]
    counts_by_severity: dict[str, int]
    counts_by_status: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return {
            "latitude": self.latitude,
            "longitude": self.longitude,
            "radius_m": self.radius_m,
            "accessibility_score": self.accessibility_score,
            "confidence_score": round(self.confidence_score, 1),
            "classification": self.classification,
            "confidence_classification": self.confidence_classification,
            "factors": [f.to_dict() for f in self.factors],
            "verified_obstruction_count": self.verified_obstruction_count,
            "pending_obstruction_count": self.pending_obstruction_count,
            "total_obstruction_count": self.total_obstruction_count,
            "supporting_reports": self.supporting_reports,
            "known_obstacles": [o.to_dict() for o in self.known_obstacles],
            "unknown_factors": self.unknown_factors,
            "infrastructure": self.infrastructure,
            "data_sources": self.data_sources,
            "last_updated": self.last_updated.isoformat() if self.last_updated else None,
            "evidence_count": self.evidence_count,
            "missing_information": self.missing_information,
            "explanation": self.explanation,
            "counts_by_category": self.counts_by_category,
            "counts_by_severity": self.counts_by_severity,
            "counts_by_status": self.counts_by_status,
        }


async def _reports_in_radius(
    session: AsyncSession, lat: float, lon: float, radius_m: int, now: datetime
) -> list[ObstructionReport]:
    point_geography = func.geography(func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326))
    location_geography = func.geography(ObstructionReport.location)
    distance = func.ST_Distance(location_geography, point_geography)
    result = await session.execute(
        select(ObstructionReport, distance)
        .options(
            # minimal relations
        )
        .where(
            func.ST_DWithin(location_geography, point_geography, float(radius_m)),
        )
        .order_by(distance.asc())
        .limit(500)
    )
    rows = result.all()
    reports: list[ObstructionReport] = []
    for report, _dist in rows:
        # lazy-load category/reporter via separate? We'll attach below
        reports.append(report)
    # load relations
    if reports:
        ids = [r.id for r in reports]
        loaded = await session.execute(
            select(ObstructionReport)
            .where(ObstructionReport.id.in_(ids))
            .options(
                # use report options minimal: category, reporter, verifications, votes
            )
        )
        # fallback: use original rows; relations may be lazy but async session can't lazy load. Load explicitly.
    # Reload with options
    if reports:
        ids = [r.id for r in reports]
        from app.services.reports import _report_options

        result2 = await session.execute(
            select(ObstructionReport)
            .where(ObstructionReport.id.in_(ids))
            .options(*_report_options())
        )
        by_id = {r.id: r for r in result2.scalars().all()}
        reports = [by_id[r.id] for r in reports if r.id in by_id]
    return reports


async def _reports_in_bbox(
    session: AsyncSession, bbox: tuple[float, float, float, float], now: datetime
) -> list[ObstructionReport]:
    min_lon, min_lat, max_lon, max_lat = bbox
    result = await session.execute(
        select(ObstructionReport)
        .where(
            func.ST_Intersects(
                ObstructionReport.location,
                func.ST_MakeEnvelope(min_lon, min_lat, max_lon, max_lat, 4326),
            )
        )
        .options(*__import__("app.services.reports", fromlist=["_report_options"])._report_options())
        .limit(2000)
    )
    return list(result.scalars().all())


def _freshness_weight(report: ObstructionReport, now: datetime, validity_days: int) -> float:
    age_days = max(0.0, (now - report.created_at).total_seconds() / 86400.0)
    # 1.0 when fresh, decays to 0.2 after validity period
    if age_days <= 0:
        return 1.0
    factor = 1.0 - (age_days / max(1, validity_days)) * 0.8
    return max(0.2, factor)


async def assess(
    session: AsyncSession,
    latitude: float,
    longitude: float,
    radius_m: int | None = None,
    now: datetime | None = None,
    osm: osm_service.OsmInfrastructure | None = None,
) -> AssessmentResult:
    settings = get_settings()
    moment = now or datetime.now(UTC)
    radius = radius_m if radius_m is not None else settings.accessibility_default_radius_m
    radius = max(50, min(radius, settings.accessibility_max_radius_m))

    reports = await _reports_in_radius(session, latitude, longitude, radius, moment)

    # OSM
    if osm is None:
        try:
            osm = await osm_service.OsmService(settings).get_infrastructure(
                latitude, longitude, settings.osm_radius_m
            )
        except Exception:
            osm = None

    # counts
    verified_count = 0
    pending_count = 0
    total = len(reports)
    known_obstacles: list[KnownObstacle] = []
    counts_cat: dict[str, int] = {}
    counts_sev: dict[str, int] = {}
    counts_status: dict[str, int] = {}
    last_updated: datetime | None = None

    factors: list[AccessibilityFactor] = []
    score = 100.0

    # obstruction penalties
    obstruction_impact = 0.0
    for r in reports:
        st = report_service.effective_status(r, moment)
        if st not in (VerificationStatus.PENDING, VerificationStatus.VERIFIED):
            continue
        cat_name = r.category.name if r.category else "Unknown"
        counts_cat[cat_name] = counts_cat.get(cat_name, 0) + 1
        counts_sev[r.severity] = counts_sev.get(r.severity, 0) + 1
        counts_status[st.value] = counts_status.get(st.value, 0) + 1

        # credibility
        dup_count = int(getattr(r, "_duplicate_count", 0) or 0)
        cred = trust_service.compute_credibility(r, now=moment, duplicate_count=dup_count, settings=settings)
        cred_score = cred.score

        if st == VerificationStatus.VERIFIED:
            verified_count += 1
            weight = 1.0
        else:
            pending_count += 1
            weight = 0.35

        fresh = _freshness_weight(r, moment, settings.verification_validity_days)
        sev_pen = SEVERITY_PENALTY.get(r.severity, 8.0)
        # scale by credibility (0-100) and freshness
        cred_factor = max(0.3, cred_score / 100.0)
        penalty = sev_pen * weight * fresh * cred_factor
        obstruction_impact -= penalty

        dist = None
        # distance not computed here; skip
        known_obstacles.append(
            KnownObstacle(
                id=str(r.id),
                category=cat_name,
                severity=r.severity,
                status=st.value,
                distance_m=None,
                created_at=r.created_at.isoformat(),
                credibility=cred_score,
            )
        )
        if last_updated is None or r.updated_at > last_updated:
            last_updated = r.updated_at

    # cap obstruction penalty
    obstruction_impact = max(-60.0, obstruction_impact)
    factors.append(
        AccessibilityFactor(
            key="obstructions",
            label="Verified and pending obstructions",
            impact=obstruction_impact,
            detail=(
                f"{verified_count} verified and {pending_count} pending obstruction(s) "
                f"in {radius} m. Penalties depend on severity, freshness and credibility."
            ),
        )
    )

    # infrastructure factors
    infra_dict = None
    unknown_factors: list[str] = []
    missing_info: list[str] = []
    data_sources: list[str] = ["PostgreSQL/PostGIS obstruction reports"]

    if osm is not None:
        infra_dict = osm.to_dict()
        if osm.available:
            data_sources.append(osm.data_source)
            if osm.retrieved_at and (last_updated is None or osm.retrieved_at > last_updated):
                last_updated = osm.retrieved_at

        # surface
        bad_surface = any(s in NEGATIVE_SURFACES for s in osm.surfaces) if osm.surfaces else False
        if osm.surfaces:
            if bad_surface:
                score_infra = -8.0
                factors.append(AccessibilityFactor("surface", "Surface quality", -8.0, f"Surface(s): {', '.join(osm.surfaces)}. Some are rough or unpaved."))
                obstruction_impact += 0  # placeholder
            else:
                factors.append(AccessibilityFactor("surface", "Surface quality", 0.0, f"Surface(s): {', '.join(osm.surfaces)}. No negative surface detected."))
        else:
            unknown_factors.append("Surface quality is not recorded for this area.")
            missing_info.append("surface")

        # wheelchair
        if osm.wheelchair in ("no", "limited"):
            factors.append(AccessibilityFactor("wheelchair", "Wheelchair access", -15.0, f"OSM wheelchair tag is '{osm.wheelchair}'."))
        elif osm.wheelchair == "yes":
            factors.append(AccessibilityFactor("wheelchair", "Wheelchair access", 5.0, "OSM wheelchair tag is 'yes'."))
        else:
            unknown_factors.append("Wheelchair accessibility is not recorded (OSM tag missing).")
            missing_info.append("wheelchair")

        # kerb
        if osm.kerb in ("raised", "yes"):
            factors.append(AccessibilityFactor("kerb", "Kerb height", -6.0, f"Kerb: {osm.kerb}."))
        elif osm.kerb in ("lowered", "flush", "no"):
            factors.append(AccessibilityFactor("kerb", "Kerb height", 2.0, f"Kerb: {osm.kerb}."))
        else:
            unknown_factors.append("Kerb height is not recorded.")
            missing_info.append("kerb")

        # smoothness
        if osm.smoothness and osm.smoothness in BAD_SMOOTHNESS:
            factors.append(AccessibilityFactor("smoothness", "Surface smoothness", -6.0, f"Smoothness: {osm.smoothness}."))
        elif osm.smoothness:
            factors.append(AccessibilityFactor("smoothness", "Surface smoothness", 2.0, f"Smoothness: {osm.smoothness}."))
        else:
            unknown_factors.append("Surface smoothness is not recorded.")
            missing_info.append("smoothness")

        # incline
        if osm.incline:
            try:
                val = float(osm.incline.replace("%", "").strip())
                if val > 8:
                    factors.append(AccessibilityFactor("incline", "Slope", -8.0, f"Incline: {osm.incline}."))
                else:
                    factors.append(AccessibilityFactor("incline", "Slope", 0.0, f"Incline: {osm.incline}."))
            except ValueError:
                unknown_factors.append("Slope value could not be parsed.")
                missing_info.append("incline")
        else:
            unknown_factors.append("Slope (incline) is not recorded.")
            missing_info.append("incline")

        # width
        if osm.width_m is not None:
            if osm.width_m < 0.9:
                factors.append(AccessibilityFactor("width", "Pathway width", -8.0, f"Width: {osm.width_m} m."))
            else:
                factors.append(AccessibilityFactor("width", "Pathway width", 2.0, f"Width: {osm.width_m} m."))
        else:
            unknown_factors.append("Pathway width is not recorded.")
            missing_info.append("width")

        # tactile paving
        if osm.tactile_paving in ("no", "false", "0"):
            factors.append(AccessibilityFactor("tactile_paving", "Tactile paving", -3.0, "Tactile paving is marked as absent."))
        elif osm.tactile_paving in ("yes", "true", "1"):
            factors.append(AccessibilityFactor("tactile_paving", "Tactile paving", 3.0, "Tactile paving is present."))
        else:
            unknown_factors.append("Tactile paving status is not recorded.")
            missing_info.append("tactile_paving")

        # ramps
        if osm.ramps and osm.ramps > 0:
            factors.append(AccessibilityFactor("ramps", "Wheelchair ramps", 4.0, f"{osm.ramps} ramp(s) recorded."))
        else:
            # only unknown if no data; if elements present but no ramp tag, could be missing
            if osm.element_count > 0:
                unknown_factors.append("Wheelchair ramp availability is not recorded.")
                missing_info.append("ramps")

        if osm.element_count == 0:
            unknown_factors.append("No pedestrian infrastructure data found in OpenStreetMap for this area.")
            missing_info.append("osm_coverage")
    else:
        unknown_factors.append("OpenStreetMap integration unavailable; infrastructure data not retrieved.")
        missing_info.append("osm")

    # apply infra impacts
    infra_impact = sum(f.impact for f in factors if f.key != "obstructions")
    # base obstruction impact already in obstruction_impact; combine
    total_impact = obstruction_impact + infra_impact
    # cap
    total_impact = max(-80.0, min(20.0, total_impact))
    score = 100.0 + total_impact
    score = max(0.0, min(100.0, score))

    # confidence
    evidence_count = verified_count + (1 if osm and osm.available and osm.element_count > 0 else 0)
    # add OSM tag count
    osm_tag_count = 0
    if osm and osm.available:
        osm_tag_count = sum(len(v) for v in osm.tags_present.values())
    evidence_count += osm_tag_count

    confidence = 30.0
    if verified_count > 0:
        confidence += min(35.0, verified_count * 15.0)
    if pending_count > 0:
        confidence += min(10.0, pending_count * 3.0)
    if osm and osm.available and osm.element_count > 0:
        confidence += 15.0
        confidence += min(15.0, osm_tag_count * 1.5)
    # recency
    if last_updated is not None:
        age_days = (moment - last_updated).total_seconds() / 86400.0
        if age_days <= settings.verification_validity_days:
            confidence += 10.0
        elif age_days <= settings.verification_validity_days * 2:
            confidence += 5.0
    # conflicting evidence penalty
    conflicting = any(
        # report has both? We approximate: if area has verified and pending? Not exactly. Use mixed verification counts per report.
        False for _ in []
    )
    # per-report mixed verification
    mixed_reports = 0
    for r in reports:
        ev = trust_service.verification_evidence(r)
        if int(ev["confirmations"]) > 0 and int(ev["rejections"]) > 0:
            mixed_reports += 1
    if mixed_reports > 0:
        confidence -= min(15.0, mixed_reports * 5.0)
    # unknown factors penalty
    confidence -= min(12.0, len(unknown_factors) * 2.0)
    # coverage: if no OSM data
    if not (osm and osm.available and osm.element_count > 0):
        confidence -= 5.0
    confidence = max(0.0, min(100.0, confidence))

    # classification
    has_any_evidence = total > 0 or (osm is not None and osm.available and osm.element_count > 0)
    if not has_any_evidence or confidence < 25.0:
        classification = "Unknown / insufficient data"
        accessibility_score = None
    else:
        accessibility_score = round(score, 1)
        if score >= 80:
            classification = "Higher accessibility confidence"
        elif score >= 60:
            classification = "Moderate accessibility concerns"
        elif score >= 40:
            classification = "Significant accessibility concerns"
        elif score >= 20:
            classification = "Poor accessibility conditions"
        else:
            classification = "Severe accessibility concerns"

    if confidence >= CONFIDENCE_HIGH:
        conf_class = "High"
    elif confidence >= CONFIDENCE_MEDIUM:
        conf_class = "Medium"
    else:
        conf_class = "Low"

    # explanation
    if accessibility_score is None:
        explanation = (
            "There is not enough verified information to score accessibility for this area. "
            f"{len(unknown_factors)} unknown factor(s) were found. "
            "Missing data is not treated as accessibility."
        )
    else:
        explanation = (
            f"Accessibility score {accessibility_score}/100 ({classification}). "
            f"Based on {verified_count} verified and {pending_count} pending obstruction(s) "
            f"within {radius} m and available infrastructure data. "
            f"Confidence is {conf_class.lower()} ({round(confidence, 1)}/100)."
        )

    supporting = verified_count

    return AssessmentResult(
        latitude=latitude,
        longitude=longitude,
        radius_m=radius,
        accessibility_score=accessibility_score,
        confidence_score=confidence,
        classification=classification,
        confidence_classification=conf_class,
        factors=factors,
        verified_obstruction_count=verified_count,
        pending_obstruction_count=pending_count,
        total_obstruction_count=total,
        supporting_reports=supporting,
        known_obstacles=known_obstacles[:50],
        unknown_factors=unknown_factors,
        infrastructure=infra_dict,
        data_sources=data_sources,
        last_updated=last_updated,
        evidence_count=evidence_count,
        missing_information=missing_info,
        explanation=explanation,
        counts_by_category=counts_cat,
        counts_by_severity=counts_sev,
        counts_by_status=counts_status,
    )


async def assess_area(
    session: AsyncSession,
    bbox: tuple[float, float, float, float],
    now: datetime | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    moment = now or datetime.now(UTC)
    reports = await _reports_in_bbox(session, bbox, moment)
    # aggregate counts
    counts_cat: dict[str, int] = {}
    counts_sev: dict[str, int] = {}
    counts_status: dict[str, int] = {}
    verified = 0
    pending = 0
    last_updated = None
    for r in reports:
        st = report_service.effective_status(r, moment)
        if st not in (VerificationStatus.PENDING, VerificationStatus.VERIFIED):
            # still count status
            pass
        cat = r.category.name if r.category else "Unknown"
        counts_cat[cat] = counts_cat.get(cat, 0) + 1
        counts_sev[r.severity] = counts_sev.get(r.severity, 0) + 1
        counts_status[st.value] = counts_status.get(st.value, 0) + 1
        if st == VerificationStatus.VERIFIED:
            verified += 1
        elif st == VerificationStatus.PENDING:
            pending += 1
        if last_updated is None or r.updated_at > last_updated:
            last_updated = r.updated_at

    # use center of bbox for OSM
    min_lon, min_lat, max_lon, max_lat = bbox
    center_lat = (min_lat + max_lat) / 2
    center_lon = (min_lon + max_lon) / 2
    # assess center with radius approximating bbox half-diagonal capped
    half = max(
        100,
        min(
            settings.accessibility_max_radius_m,
            int(
                111000
                * math.sqrt(
                    ((max_lat - min_lat) / 2) ** 2
                    + ((max_lon - min_lon) * math.cos(math.radians(center_lat)) / 2) ** 2
                )
            ),
        ),
    )
    result = await assess(
        session, center_lat, center_lon, radius_m=half, now=moment
    )
    d = result.to_dict()
    d["bbox"] = {"min_lon": min_lon, "min_lat": min_lat, "max_lon": max_lon, "max_lat": max_lat}
    d["area_report_count"] = len(reports)
    d["counts_by_category"] = counts_cat
    d["counts_by_severity"] = counts_sev
    d["counts_by_status"] = counts_status
    return d


async def assess_factors(
    session: AsyncSession, latitude: float, longitude: float, radius_m: int | None = None
) -> dict[str, Any]:
    result = await assess(session, latitude, longitude, radius_m=radius_m)
    return {
        "latitude": latitude,
        "longitude": longitude,
        "radius_m": result.radius_m,
        "factors": [f.to_dict() for f in result.factors],
        "unknown_factors": result.unknown_factors,
        "accessibility_score": result.accessibility_score,
        "confidence_score": result.confidence_score,
    }
