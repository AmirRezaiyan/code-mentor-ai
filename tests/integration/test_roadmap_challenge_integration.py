import unittest
import uuid

from django.utils import timezone
from tests import support
from bot.models import (
    BotUser,
    ChallengeAttempt,
    DailyChallenge,
    LearningRoadmap,
    LearningSkill,
    LearningPointEvent,
    RoadmapNode,
    SubmissionClaim,
)
from bot.services.challenge_service import finalize_submission, record_failed_submission


class RoadmapChallengeFinalizationTests(unittest.TestCase):
    def setUp(self):
        self.user = BotUser.objects.create(
            telegram_id=uuid.uuid4().int % 9_000_000_000 + 1_000_000,
            primary_language="Python",
            experience_level="mid",
            goal="Django backend developer",
        )
        self.today = timezone.localdate()
        self.skill = LearningSkill.objects.create(
            key=f"integration_skill_{uuid.uuid4().hex[:12]}",
            name="Integration skill",
            category="testing",
        )
        self.roadmap = LearningRoadmap.objects.create(
            user=self.user,
            target_role="Django backend developer",
            template_key="django_backend",
            template_version=1,
        )
        self.node = RoadmapNode.objects.create(
            roadmap=self.roadmap,
            skill=self.skill,
            node_key="integration_stage",
            title="Integration stage",
            position=0,
            status="available",
        )
        self.challenge = DailyChallenge.objects.create(
            user=self.user,
            date=self.today,
            challenge_key=f"integration-{uuid.uuid4().hex[:12]}",
            title="Roadmap challenge",
            description="Practice the linked stage.",
            roadmap_node=self.node,
        )
        self.claim_token = uuid.uuid4()
        SubmissionClaim.objects.create(
            user=self.user,
            date=self.today,
            claim_token=self.claim_token,
        )

    def test_successful_linked_submission_completes_only_its_node(self):
        result = finalize_submission(
            self.user.pk,
            self.today,
            self.claim_token,
            self.challenge.challenge_key,
            self.user.telegram_id,
            501,
        )

        self.node.refresh_from_db()
        self.assertTrue(result["created"])
        self.assertTrue(result["roadmap_node_completed"])
        self.assertEqual(self.node.status, "completed")
        self.assertEqual(ChallengeAttempt.objects.filter(user=self.user, date=self.today).count(), 1)
        rewards = list(LearningPointEvent.objects.filter(user=self.user).values_list("event_type", "points"))
        self.assertCountEqual(
            rewards,
            [("challenge_completed", 10), ("roadmap_node_completed", 10)],
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.adaptive_difficulty, "medium")

    def test_failed_linked_submission_does_not_complete_node_or_record_attempt(self):
        result = record_failed_submission(
            self.user.pk,
            self.today,
            self.claim_token,
            self.challenge.challenge_key,
            self.user.telegram_id,
            502,
        )

        self.node.refresh_from_db()
        self.assertTrue(result["recorded"])
        self.assertEqual(self.node.status, "available")
        self.assertFalse(ChallengeAttempt.objects.filter(user=self.user, date=self.today).exists())
        self.assertFalse(LearningPointEvent.objects.filter(user=self.user).exists())

    def test_unlinked_success_preserves_attempt_behavior(self):
        self.challenge.roadmap_node = None
        self.challenge.save(update_fields=("roadmap_node",))
        result = finalize_submission(
            self.user.pk,
            self.today,
            self.claim_token,
            self.challenge.challenge_key,
            self.user.telegram_id,
            503,
        )

        self.node.refresh_from_db()
        self.assertTrue(result["created"])
        self.assertNotIn("roadmap_node_completed", result)
        self.assertEqual(self.node.status, "available")
        self.assertEqual(ChallengeAttempt.objects.filter(user=self.user, date=self.today).count(), 1)
        rewards = list(LearningPointEvent.objects.filter(user=self.user).values_list("event_type", "points"))
        self.assertEqual(rewards, [("challenge_completed", 10)])


if __name__ == "__main__":
    unittest.main()
