from django.db import models, transaction
from django.utils import timezone

from bot.models import BotUserSkill, LearningRoadmap, RoadmapNode


class RoadmapTransitionError(ValueError):
    pass


def _recompute_availability(roadmap: LearningRoadmap) -> None:
    nodes = list(roadmap.nodes.prefetch_related("prerequisites").order_by("position", "id"))
    completed_ids = {node.pk for node in nodes if node.status == "completed"}
    for node in nodes:
        if node.status in {"completed", "in_progress"}:
            continue
        prerequisite_ids = set(node.prerequisites.values_list("id", flat=True))
        next_status = "available" if prerequisite_ids.issubset(completed_ids) else "locked"
        if node.status != next_status:
            node.status = next_status
            node.save(update_fields=("status", "updated_at"))


@transaction.atomic
def start_node(user_id: int, roadmap_id: int, node_id: int) -> RoadmapNode:
    roadmap = LearningRoadmap.objects.select_for_update().filter(
        pk=roadmap_id,
        user_id=user_id,
        status="active",
    ).first()
    if roadmap is None:
        raise RoadmapTransitionError("This roadmap is no longer active.")
    node = RoadmapNode.objects.select_for_update().filter(roadmap=roadmap, pk=node_id).first()
    if node is None:
        raise RoadmapTransitionError("This roadmap stage is no longer available.")
    if node.status in {"in_progress", "completed"}:
        return node
    if node.status != "available":
        raise RoadmapTransitionError("Complete the prerequisites before starting this stage.")
    prerequisites = list(node.prerequisites.values_list("status", flat=True))
    if any(status != "completed" for status in prerequisites):
        _recompute_availability(roadmap)
        raise RoadmapTransitionError("Complete the prerequisites before starting this stage.")
    node.status = "in_progress"
    node.save(update_fields=("status", "updated_at"))
    return node


@transaction.atomic
def complete_node(user_id: int, roadmap_id: int, node_id: int) -> RoadmapNode:
    roadmap = LearningRoadmap.objects.select_for_update().filter(
        pk=roadmap_id,
        user_id=user_id,
        status="active",
    ).first()
    if roadmap is None:
        raise RoadmapTransitionError("This roadmap is no longer active.")
    node = RoadmapNode.objects.select_for_update().filter(roadmap=roadmap, pk=node_id).first()
    if node is None:
        raise RoadmapTransitionError("This roadmap stage is no longer available.")
    if node.status == "completed":
        return node
    if node.status != "in_progress":
        raise RoadmapTransitionError("Start this stage before marking it complete.")
    if node.prerequisites.exclude(status="completed").exists():
        raise RoadmapTransitionError("Complete the prerequisites before this stage.")

    now = timezone.now()
    node.status = "completed"
    node.completed_at = now
    node.save(update_fields=("status", "completed_at", "updated_at"))
    if node.skill_id:
        BotUserSkill.objects.get_or_create(
            user_id=user_id,
            skill_id=node.skill_id,
            defaults={"source": "roadmap_completed"},
        )
    _recompute_availability(roadmap)
    from bot.services.learning_gamification_service import record_learning_event_sync
    record_learning_event_sync(user_id, "roadmap_node_completed", str(node.pk))
    return node


@transaction.atomic
def complete_node_from_challenge(node_id: int, user_id: int) -> bool:
    """Complete only the active roadmap node explicitly linked to an accepted challenge."""
    node = RoadmapNode.objects.select_for_update().filter(
        pk=node_id,
        roadmap__user_id=user_id,
        roadmap__status="active",
    ).first()
    if node is None or node.status == "completed":
        return False
    if node.status not in {"available", "in_progress"}:
        return False
    if node.prerequisites.exclude(status="completed").exists():
        return False

    node.status = "completed"
    node.completed_at = timezone.now()
    node.save(update_fields=("status", "completed_at", "updated_at"))
    if node.skill_id:
        BotUserSkill.objects.get_or_create(
            user_id=user_id,
            skill_id=node.skill_id,
            defaults={"source": "roadmap_completed"},
        )
    _recompute_availability(node.roadmap)
    from bot.services.learning_gamification_service import record_learning_event_sync
    record_learning_event_sync(user_id, "roadmap_node_completed", str(node.pk))
    return True


def get_next_roadmap_node_sync(user_id: int, roadmap_id: int | None = None) -> RoadmapNode | None:
    query = RoadmapNode.objects.filter(
        roadmap__user_id=user_id,
        roadmap__status="active",
        status__in=("in_progress", "available"),
    ).select_related("skill", "roadmap").prefetch_related("prerequisites")
    if roadmap_id is not None:
        query = query.filter(roadmap_id=roadmap_id)
    priority = models.Case(
        models.When(status="in_progress", then=models.Value(0)),
        default=models.Value(1),
        output_field=models.IntegerField(),
    )
    return query.order_by(priority, "position", "id").first()


def roadmap_completion_percentage(roadmap: LearningRoadmap) -> int:
    total = roadmap.nodes.count()
    if not total:
        return 0
    completed = roadmap.nodes.filter(status="completed").count()
    return round(completed * 100 / total)
