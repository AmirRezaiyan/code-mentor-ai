import importlib
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

from tests import support


migration = importlib.import_module("bot.migrations.0032_learning_gamification")


class FakeQuery:
    def __init__(self, rows):
        self.rows = list(rows)

    def using(self, alias):
        return self

    def only(self, *fields):
        return self

    def filter(self, **criteria):
        return FakeQuery([
            row for row in self.rows
            if all(getattr(row, key) == value for key, value in criteria.items())
        ])

    def iterator(self, chunk_size=None):
        return iter(self.rows)


class FakeEvent:
    def __init__(self, **values):
        self.__dict__.update(values)


class FakeEventManager:
    def __init__(self):
        self.created = []

    def using(self, alias):
        return self

    def bulk_create(self, rows, batch_size=None, ignore_conflicts=False):
        self.created.extend(rows)


class FakeModel:
    def __init__(self, rows):
        self.objects = FakeQuery(rows)


class FakeEventModel:
    def __init__(self):
        self.objects = FakeEventManager()


class FakeApps:
    def __init__(self, models):
        self.models = models

    def get_model(self, app_label, model_name):
        if app_label != "bot":
            raise AssertionError("Unexpected app label")
        return self.models[model_name]


class LearningGamificationMigrationTests(unittest.TestCase):
    def test_backfill_creates_unique_rewards_with_original_event_timestamps(self):
        challenge_time = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
        assessment_time = datetime(2026, 12, 2, 11, 0, tzinfo=timezone.utc)
        review_time = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
        roadmap_time = datetime(2026, 12, 4, 13, 0, tzinfo=timezone.utc)
        milestone_time = datetime(2026, 12, 5, 14, 0, tzinfo=timezone.utc)
        project_time = datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc)
        code_feedback_time = datetime(2026, 12, 7, 16, 0, tzinfo=timezone.utc)
        review_code_time = datetime(2026, 12, 8, 17, 0, tzinfo=timezone.utc)

        event_model = FakeEventModel()
        apps = FakeApps({
            "LearningPointEvent": event_model,
            "ChallengeAttempt": FakeModel([
                SimpleNamespace(id=1, user_id=101, created_at=challenge_time),
            ]),
            "SkillAssessmentRun": FakeModel([
                SimpleNamespace(id=2, user_id=101, status="completed", completed_at=assessment_time),
                SimpleNamespace(id=3, user_id=101, status="cancelled", completed_at=None),
            ]),
            "SkillReviewRun": FakeModel([
                SimpleNamespace(
                    id=4,
                    user_id=101,
                    updated_at=review_time,
                    answers={
                        "0": {"skill_key": "testing", "question_id": "testing_easy", "answer": "a", "correct": True},
                        "1": {"skill_key": "testing", "question_id": "testing_medium", "answer": "b", "correct": False},
                        "2": {"correct": True},
                        "3": "malformed",
                    },
                ),
            ]),
            "RoadmapNode": FakeModel([
                SimpleNamespace(id=5, roadmap=SimpleNamespace(user_id=101), status="completed", completed_at=roadmap_time),
                SimpleNamespace(id=6, roadmap=SimpleNamespace(user_id=101), status="locked", completed_at=None),
            ]),
            "ProjectMilestone": FakeModel([
                SimpleNamespace(id=7, project=SimpleNamespace(user_id=101), status="completed", completed_at=milestone_time),
            ]),
            "UserProject": FakeModel([
                SimpleNamespace(id=8, user_id=101, status="completed", completed_at=project_time),
            ]),
            "CodeFeedback": FakeModel([
                SimpleNamespace(id=9, user_id=101, created_at=code_feedback_time),
            ]),
            "StandaloneCodeReview": FakeModel([
                SimpleNamespace(id=10, user_id=101, created_at=review_code_time),
            ]),
        })

        migration.backfill_learning_points(
            apps,
            schema_editor=SimpleNamespace(connection=SimpleNamespace(alias="default")),
        )

        events = event_model.objects.created
        by_source = {(item.event_type, item.source_key): item for item in events}
        expected = {
            ("challenge_completed", "1"): (10, challenge_time),
            ("skill_assessment_completed", "2"): (15, assessment_time),
            ("skill_review_answered", "4:0"): (2, review_time),
            ("skill_review_answered", "4:1"): (2, review_time),
            ("roadmap_node_completed", "5"): (10, roadmap_time),
            ("project_milestone_completed", "7"): (10, milestone_time),
            ("project_completed", "8"): (25, project_time),
            ("challenge_code_review", "9"): (3, code_feedback_time),
            ("standalone_code_review", "10"): (3, review_code_time),
        }

        self.assertEqual(len(events), len(expected))
        self.assertEqual(set(by_source), set(expected))
        for source, (points, created_at) in expected.items():
            with self.subTest(source=source):
                self.assertEqual(by_source[source].user_id, 101)
                self.assertEqual(by_source[source].points, points)
                self.assertEqual(by_source[source].created_at, created_at)


if __name__ == "__main__":
    unittest.main()
