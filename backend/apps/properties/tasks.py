"""Celery tasks for the properties app."""
import logging

from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(name="apps.properties.tasks.evaluate_property")
def evaluate_property(property_id, actor_id=None):
    """Compute and store a PropertyEvaluation. Thin wrapper around the service."""
    from django.contrib.auth import get_user_model

    from .models import Property
    from .services import evaluate_property as run_evaluation

    try:
        prop = Property.objects.get(pk=property_id)
    except Property.DoesNotExist:
        logger.warning("evaluate_property: property %s no longer exists", property_id)
        return None

    actor = None
    if actor_id:
        actor = get_user_model().objects.filter(pk=actor_id).first()

    evaluation = run_evaluation(prop, actor=actor)
    return evaluation.pk
