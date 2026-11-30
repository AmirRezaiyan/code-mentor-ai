import unittest
import uuid
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from tests import support
from bot.models import (
    BotUser,
    BotUserSkill,
    DailyChallenge,
    LearningRoadmap,
    LearningSkill,
    RoadmapNode,
)


class RoadmapModelTests(unittest.TestCase):
    def setUp(self):
        suffix = uuid.uuid4().hex[:12]
        self.user = BotUser.objects.create(telegram_id=int(suffix, 16))
        self.skill = LearningSkill.objects.create(
            key=f"model_skill_{suffix}",
            name="Model skill",
            description="Test catalog record.",
            category="testing",
        )
        self.roadmap = LearningRoadmap.objects.create(
            user=self.user,
            target_role="Test role",
            template_key="python_general",
            template_version=1,
        )

    def test_skill_key_and_user_skill_pair_are_unique(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                LearningSkill.objects.create(key=self.skill.key, name="Duplicate", category="testing")
        BotUserSkill.objects.create(user=self.user, skill=self.skill)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BotUserSkill.objects.create(user=self.user, skill=self.skill)

    def test_only_one_active_roadmap_per_user_and_archived_history_is_allowed(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                LearningRoadmap.objects.create(
                    user=self.user,
                    target_role="Second role",
                    template_key="python_backend",
                    template_version=1,
                )
        self.roadmap.status = "archived"
        self.roadmap.save(update_fields=("status", "updated_at"))
        new_active = LearningRoadmap.objects.create(
            user=self.user,
            target_role="New role",
            template_key="django_backend",
            template_version=1,
        )
        self.assertEqual(new_active.status, "active")

    def test_node_keys_positions_and_status_timestamp_invariants_are_enforced(self):
        first = RoadmapNode.objects.create(
            roadmap=self.roadmap,
            skill=self.skill,
            node_key="first_stage",
            title="First",
            position=0,
            status="available",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                RoadmapNode.objects.create(
                    roadmap=self.roadmap,
                    node_key="first_stage",
                    title="Duplicate key",
                    position=1,
                )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                RoadmapNode.objects.create(
                    roadmap=self.roadmap,
                    node_key="second_stage",
                    title="Duplicate position",
                    position=0,
                )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                RoadmapNode.objects.filter(pk=first.pk).update(status="completed")

    def test_legacy_and_linked_challenges_remain_usable(self):
        node = RoadmapNode.objects.create(
            roadmap=self.roadmap,
            skill=self.skill,
            node_key="challenge_stage",
            title="Challenge stage",
            position=0,
            status="available",
        )
        today = timezone.localdate()
        legacy = DailyChallenge.objects.create(
            user=self.user,
            date=today,
            title="Legacy challenge",
        )
        linked = DailyChallenge.objects.create(
            user=self.user,
            date=today + timedelta(days=1),
            title="Linked challenge",
            roadmap_node=node,
        )
        self.assertIsNone(legacy.roadmap_node_id)
        self.assertEqual(linked.roadmap_node_id, node.pk)

        node.delete()
        linked.refresh_from_db()
        self.assertIsNone(linked.roadmap_node_id)
        legacy.refresh_from_db()
        self.assertEqual(legacy.title, "Legacy challenge")


if __name__ == "__main__":
    unittest.main()
