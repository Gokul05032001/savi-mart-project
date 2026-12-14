"""Decision pack assembly and final expansion recommendation."""
import json
import logging

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import ActivityLog, Role
from apps.properties import services as property_services
from apps.properties.models import PropertyStatus
from apps.properties.serializers import PropertyDetailSerializer
from apps.properties.services import Conflict

from .models import FinalExpansionRecommendation, RecommendationStatus

logger = logging.getLogger(__name__)


def log_activity(actor, action, entity_type, entity_id, **metadata):
    return ActivityLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        metadata=metadata,
    )


def _dedupe(items):
    seen, out = set(), []
    for item in items:
        key = json.dumps(item, sort_keys=True, default=str)
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def _f(value):
    return float(value) if value is not None else None


def _cost_details(prop):
    rent = _f(prop.monthly_rent)
    area = _f(prop.building_area_sqft) or 0.0
    return {
        "monthly_rent": rent,
        "annual_rent": round(rent * 12, 2) if rent is not None else None,
        "rent_per_sqft": round(rent / area, 2) if rent is not None and area > 0 else None,
        "building_area_sqft": area,
        "rent_is_mock": prop.rent_is_mock,
        "currency": "INR",
    }


def _analysis_summary(analysis):
    if analysis is None:
        return None
    return {
        "id": analysis.pk,
        "area": analysis.area_id,
        "area_name": getattr(analysis.area, "name", None),
        "overall_score": analysis.overall_score,
        "component_scores": analysis.component_scores,
        "strengths": analysis.strengths,
        "risks": analysis.risks,
        "opportunities": analysis.opportunities,
        "explanation": analysis.explanation,
        "is_demo_data": getattr(analysis, "is_demo_data", False),
        "completed_at": analysis.completed_at,
    }


def build_decision_pack(prop, request=None):
    from apps.catchments.serializers import CatchmentReportSerializer
    from apps.properties.serializers import (
        PropertyEvaluationSerializer,
        PropertyStatusHistorySerializer,
    )

    context = {"request": request}
    evaluation = prop.latest_evaluation()
    analysis = property_services.find_area_analysis(prop)
    report = property_services.get_property_catchment_report(prop)

    blockers, warnings = [], []
    if prop.status not in property_services.RECOMMENDABLE and (
        prop.status != PropertyStatus.RECOMMENDED_FOR_EXPANSION
    ):
        blockers.append(
            f"Property status {prop.status} is not eligible; it must be SHORTLISTED, "
            "CATCHMENT_STUDY_COMPLETED or APPROVED."
        )
    if evaluation is None:
        blockers.append("Property has no evaluation yet. Run an evaluation first.")
    if analysis is None:
        warnings.append("No completed area analysis covers this property.")
    if report is None:
        warnings.append("No catchment report is available for this property.")
    if evaluation is not None and evaluation.is_demo_data:
        warnings.append("Evaluation uses demo / mock data.")

    strengths = _dedupe(
        (evaluation.strengths if evaluation else [])
        + (analysis.strengths if analysis is not None else [])
        + (report.opportunities if report else [])
    )
    risks = _dedupe(
        (evaluation.risks if evaluation else [])
        + (analysis.risks if analysis is not None else [])
        + (report.risks if report else [])
    )
    history = prop.status_history.select_related("changed_by")[:10]
    existing = (
        FinalExpansionRecommendation.objects.filter(property=prop).order_by("-created_at").first()
    )
    return {
        "property": PropertyDetailSerializer(prop, context=context).data,
        "evaluation": PropertyEvaluationSerializer(evaluation, context=context).data
        if evaluation
        else None,
        "area_analysis": _analysis_summary(analysis),
        "catchment_report": CatchmentReportSerializer(report, context=context).data
        if report
        else None,
        "cost_details": _cost_details(prop),
        "strengths": strengths,
        "risks": risks,
        "readiness": {
            "can_recommend": not blockers and prop.status != PropertyStatus.RECOMMENDED_FOR_EXPANSION,
            "blockers": blockers,
            "warnings": warnings,
        },
        "existing_recommendation": existing.pk if existing else None,
        "status_history": PropertyStatusHistorySerializer(history, many=True).data,
        "generated_at": timezone.now(),
    }


def recommend_property(
    prop,
    actor,
    reason,
    strengths=None,
    risks=None,
    cost_details=None,
    supporting_evidence=None,
):
    if actor.role != Role.BD_MANAGER:
        raise PermissionDenied("Only a BD Manager can recommend a property for expansion.")
    if not (reason or "").strip():
        raise ValidationError({"reason": "A reason for the recommendation is required."})
    if prop.status == PropertyStatus.RECOMMENDED_FOR_EXPANSION:
        raise Conflict("This property is already recommended for expansion.")

    with transaction.atomic():
        prop = type(prop).objects.select_for_update().get(pk=prop.pk)
        if prop.status == PropertyStatus.RECOMMENDED_FOR_EXPANSION:
            raise Conflict("This property is already recommended for expansion.")
        evaluation = prop.latest_evaluation()
        if prop.status not in property_services.RECOMMENDABLE:
            raise ValidationError(
                {"status": f"Property status {prop.status} is not eligible for final recommendation."}
            )
        if evaluation is None:
            raise ValidationError({"detail": "Property has no evaluation yet. Run an evaluation first."})
        analysis = property_services.find_area_analysis(prop)
        report = property_services.get_property_catchment_report(prop)

        warnings = []
        if analysis is None:
            warnings.append("No completed area analysis was available at decision time.")
        if report is None:
            warnings.append("No catchment report was available at decision time.")

        stores = evaluation.distance_to_stores or {}
        evidence = {
            "evaluation_score": evaluation.score,
            "evaluation_recommendation": evaluation.recommendation,
            "component_scores": evaluation.component_scores,
            "area_analysis_score": analysis.overall_score if analysis is not None else None,
            "catchment_totals": report.totals if report else None,
            "nearest_store_m": stores.get("nearest_m"),
            "is_demo_data": evaluation.is_demo_data,
            "warnings": warnings,
            "decided_at": timezone.now().isoformat(),
        }
        evidence.update(supporting_evidence or {})
        merged = build_decision_pack_lists(prop, evaluation, analysis, report)
        recommendation = FinalExpansionRecommendation.objects.create(
            property=prop,
            area_analysis=analysis,
            property_evaluation=evaluation,
            catchment_report=report,
            strengths=strengths if strengths is not None else merged["strengths"],
            risks=risks if risks is not None else merged["risks"],
            reason=reason.strip(),
            supporting_evidence=evidence,
            cost_details={**_cost_details(prop), **(cost_details or {})},
            decided_by=actor,
            status=RecommendationStatus.RECOMMENDED_FOR_EXPANSION,
        )
        property_services.change_status(
            prop,
            PropertyStatus.RECOMMENDED_FOR_EXPANSION,
            actor,
            f"Final expansion recommendation #{recommendation.pk}: {reason.strip()}",
        )
        log_activity(
            actor,
            "expansion_recommended",
            "property",
            prop.pk,
            recommendation_id=recommendation.pk,
            score=evaluation.score,
            warnings=warnings,
        )
    return recommendation


def build_decision_pack_lists(prop, evaluation, analysis, report):
    return {
        "strengths": _dedupe(
            (evaluation.strengths or [])
            + ((analysis.strengths or []) if analysis is not None else [])
            + ((report.opportunities or []) if report else [])
        ),
        "risks": _dedupe(
            (evaluation.risks or [])
            + ((analysis.risks or []) if analysis is not None else [])
            + ((report.risks or []) if report else [])
        ),
    }
