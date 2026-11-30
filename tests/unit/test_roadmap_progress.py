import unittest
import uuid

from django.utils import timezone
from tests import support
from bot.models import BotUser, LearningRoadmap, LearningSkill, RoadmapNode
from bot.services.roadmap_progress_service import (
    RoadmapTransitionError,
    complete_node,
    complete_node_from_challenge,
    roadmap_completion_percentage,
    start_node,
)


class RoadmapProgressTests(unittest.TestCase):
    def setUp(self):
        suffix = uuid.uuid4().hex[:12]
        self.user = BotUser.objects.create(telegram_id=int(suffix, 16))
        self.roadmap = LearningRoadmap.objects.create(
            user=self.user,
            target_role="Python backend developer",
            template_key="python_backend",
            template_version=1,
        )
        self.skill_a = LearningSkill.objects.create(key=f"python_{suffix}", name="Python", category="language")
        self.skill_b = LearningSkill.objects.create(key=f"oop_{suffix}", name="OOP", category="concept")
        self.first = RoadmapNode.objects.create(
            roadmap=self.roadmap,
            skill=self.skill_a,
            node_key="python_fundamentals",
            title="Python",
            position=0,
            status="available",
        )
        self.second = RoadmapNode.objects.create(
            roadmap=self.roadmap,
            skill=self.skill_b,
            node_key="oop",
            title="OOP",
            position=1,
            status="locked",
        )
        self.second.prerequisites.add(self.first)

    def test_available_node_can_start_and_complete_then_unlock_dependent(self):
        started = start_node(self.user.pk, self.roadmap.pk, self.first.pk)
        self.assertEqual(started.status, "in_progress")
        completed = complete_node(self.user.pk, self.roadmap.pk, self.first.pk)
        self.assertEqual(completed.status, "completed")
        self.second.refresh_from_db()
        self.assertEqual(self.second.status, "available")
        self.assertEqual(roadmap_completion_percentage(self.roadmap), 50)

    def test_locked_node_cannot_start_and_available_node_cannot_be_completed(self):
        with self.assertRaises(RoadmapTransitionError):
            start_node(self.user.pk, self.roadmap.pk, self.second.pk)
        with self.assertRaises(RoadmapTransitionError):
            complete_node(self.user.pk, self.roadmap.pk, self.first.pk)

    def test_completion_is_idempotent_and_records_known_skill(self):
        start_node(self.user.pk, self.roadmap.pk, self.first.pk)
        first_result = complete_node(self.user.pk, self.roadmap.pk, self.first.pk)
        second_result = complete_node(self.user.pk, self.roadmap.pk, self.first.pk)
        self.assertEqual(first_result.pk, second_result.pk)
        self.assertEqual(self.user.known_skills.count(), 1)
        self.assertEqual(self.user.known_skills.get().source, "roadmap_completed")

    def test_challenge_completion_only_affects_linked_eligible_node(self):
        self.assertTrue(complete_node_from_challenge(self.first.pk, self.user.pk))
        self.assertFalse(complete_node_from_challenge(self.first.pk, self.user.pk))
        self.second.refresh_from_db()
        self.assertEqual(self.second.status, "available")
        self.assertTrue(complete_node_from_challenge(self.second.pk, self.user.pk))
        self.assertFalse(complete_node_from_challenge(self.second.pk, self.user.pk))

    def test_archived_roadmap_cannot_be_updated_by_stale_action(self):
        self.roadmap.status = "archived"
        self.roadmap.save(update_fields=("status", "updated_at"))
        with self.assertRaises(RoadmapTransitionError):
            start_node(self.user.pk, self.roadmap.pk, self.first.pk)

    def test_completion_percentage_uses_node_counts(self):
        self.first.status = "completed"
        self.first.completed_at = timezone.now()
        self.first.save(update_fields=("status", "completed_at", "updated_at"))
        self.assertEqual(roadmap_completion_percentage(self.roadmap), 50)


if __name__ == "__main__":
    unittest.main()
