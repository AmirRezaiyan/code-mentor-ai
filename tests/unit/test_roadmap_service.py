import json
import unittest
import uuid
from dataclasses import replace
from unittest.mock import AsyncMock, patch

from asgiref.sync import sync_to_async
from tests import support
from bot.ai.providers import MockProvider
from bot.models import BotUser, BotUserSkill, LearningRoadmap
from bot.roadmap_templates import get_template
from bot.services import roadmap_service
from bot.services.roadmap_progress_service import complete_node, start_node


def response_for(template, *, reverse=False):
    nodes = [node for node in template.nodes if node.required]
    if reverse:
        nodes.reverse()
    return json.dumps({
        "nodes": [
            {
                "skill_key": node.skill_key,
                "objectives": ["Practice the skill in a small project."],
                "difficulty": node.difficulty,
            }
            for node in nodes
        ]
    })


class RoadmapPersonalizationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.template = get_template("django_backend")

    async def test_valid_ai_response_is_validated_and_topologically_ordered(self):
        personalized = roadmap_service.parse_personalization_response(
            response_for(self.template, reverse=True), self.template
        )
        positions = {node.template_node.key: index for index, node in enumerate(personalized)}
        for node in personalized:
            for prerequisite in node.template_node.prerequisites:
                self.assertLess(positions[prerequisite], positions[node.template_node.key])
        self.assertEqual(len(personalized), sum(node.required for node in self.template.nodes))

    async def test_invalid_json_schema_and_unknown_skill_are_rejected(self):
        with self.assertRaises(roadmap_service.PersonalizationValidationError):
            roadmap_service.parse_personalization_response("not json", self.template)
        with self.assertRaisesRegex(roadmap_service.PersonalizationValidationError, "schema"):
            roadmap_service.parse_personalization_response('{"nodes": [], "extra": true}', self.template)
        invalid = json.loads(response_for(self.template))
        invalid["nodes"][0]["skill_key"] = "invented_skill"
        with self.assertRaisesRegex(roadmap_service.PersonalizationValidationError, "unapproved"):
            roadmap_service.parse_personalization_response(json.dumps(invalid), self.template)

    async def test_missing_required_nodes_duplicate_nodes_and_invalid_difficulty_are_rejected(self):
        missing = json.loads(response_for(self.template))
        missing["nodes"].pop()
        with self.assertRaisesRegex(roadmap_service.PersonalizationValidationError, "required"):
            roadmap_service.parse_personalization_response(json.dumps(missing), self.template)

        duplicate = json.loads(response_for(self.template))
        duplicate["nodes"].append(dict(duplicate["nodes"][0]))
        with self.assertRaisesRegex(roadmap_service.PersonalizationValidationError, "duplicate"):
            roadmap_service.parse_personalization_response(json.dumps(duplicate), self.template)

        bad_difficulty = json.loads(response_for(self.template))
        bad_difficulty["nodes"][0]["difficulty"] = "expert"
        with self.assertRaisesRegex(roadmap_service.PersonalizationValidationError, "difficulty"):
            roadmap_service.parse_personalization_response(json.dumps(bad_difficulty), self.template)

    async def test_selected_optional_node_requires_its_optional_prerequisite(self):
        payload = json.loads(response_for(self.template))
        background_task = next(node for node in self.template.nodes if node.key == "background_tasks")
        payload["nodes"].append({
            "skill_key": background_task.skill_key,
            "objectives": ["Run a retryable task."],
            "difficulty": "hard",
        })
        with self.assertRaisesRegex(roadmap_service.PersonalizationValidationError, "prerequisite"):
            roadmap_service.parse_personalization_response(json.dumps(payload), self.template)

    async def test_provider_failure_and_invalid_response_fall_back_to_trusted_template(self):
        for result in (RuntimeError("provider unavailable"), "not json"):
            with self.subTest(result=type(result).__name__), patch.object(
                roadmap_service._provider_manager,
                "generate_with_fallback",
                AsyncMock(side_effect=result if isinstance(result, Exception) else None, return_value=result if isinstance(result, str) else None),
            ):
                user = type("Profile", (), {
                    "primary_language": "Python",
                    "experience_level": "junior",
                    "goal": "Django backend developer",
                    "adaptive_difficulty": "medium",
                })()
                nodes, used_fallback = await roadmap_service.personalize_template(user, self.template, set(), set())
                self.assertTrue(used_fallback)
                self.assertEqual(len(nodes), len(self.template.nodes))
                self.assertEqual({node.template_node.key for node in nodes}, {node.key for node in self.template.nodes})

    async def test_existing_mock_provider_response_uses_valid_template_fallback(self):
        user = type("Profile", (), {
            "primary_language": "Python",
            "experience_level": "junior",
            "goal": "Django backend developer",
            "adaptive_difficulty": "medium",
        })()
        prompt = roadmap_service.build_personalization_prompt(user, self.template, set(), set())
        mock_response = await MockProvider().generate(prompt)
        with patch.object(
            roadmap_service._provider_manager,
            "generate_with_fallback",
            AsyncMock(return_value=mock_response),
        ):
            nodes, used_fallback = await roadmap_service.personalize_template(user, self.template, set(), set())
        self.assertTrue(used_fallback)
        self.assertEqual(len(nodes), len(self.template.nodes))


class RoadmapLifecycleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.user = BotUser.objects.create(
            telegram_id=uuid.uuid4().int % 9_000_000_000 + 1_000_000,
            primary_language="Python",
            experience_level="mid",
            goal="Django backend developer",
            adaptive_difficulty="medium",
        )
        self.template = get_template("django_backend")
        self.fallback = roadmap_service.fallback_personalization(self.template)
        self.personalize_patch = patch.object(
            roadmap_service,
            "personalize_template",
            AsyncMock(return_value=(self.fallback, True)),
        )
        self.personalize_patch.start()
        self.addCleanup(self.personalize_patch.stop)

    async def test_roadmap_creation_stores_snapshot_known_skills_and_initial_states(self):
        roadmap = await roadmap_service.create_or_replace_roadmap(
            self.user.pk,
            known_skill_keys={"python_fundamentals"},
        )
        self.assertEqual(roadmap.status, "active")
        self.assertEqual(roadmap.template_key, "django_backend")
        self.assertEqual(roadmap.profile_snapshot["primary_language"], "Python")
        self.assertEqual(roadmap.profile_snapshot["known_skills"], ["python_fundamentals"])
        first = await sync_to_async(roadmap.nodes.get)(node_key="python_fundamentals")
        dependent = await sync_to_async(roadmap.nodes.get)(node_key="oop")
        self.assertEqual(first.status, "completed")
        self.assertIsNotNone(first.completed_at)
        self.assertEqual(dependent.status, "available")
        known_count = await sync_to_async(BotUserSkill.objects.filter(user=self.user, source="self_reported").count)()
        self.assertEqual(known_count, 1)

    async def test_repeated_initial_request_is_idempotent(self):
        first = await roadmap_service.create_or_replace_roadmap(self.user.pk)
        second = await roadmap_service.create_or_replace_roadmap(self.user.pk)
        self.assertEqual(first.pk, second.pk)
        active_count = await sync_to_async(LearningRoadmap.objects.filter(user=self.user, status="active").count)()
        self.assertEqual(active_count, 1)

    async def test_explicit_replacement_archives_old_and_preserves_completed_skill_progress(self):
        previous = await roadmap_service.create_or_replace_roadmap(
            self.user.pk,
            known_skill_keys={"python_fundamentals"},
        )
        git = await sync_to_async(previous.nodes.get)(node_key="git")
        await sync_to_async(start_node)(self.user.pk, previous.pk, git.pk)
        await sync_to_async(complete_node)(self.user.pk, previous.pk, git.pk)

        replacement = await roadmap_service.create_or_replace_roadmap(
            self.user.pk,
            replacement_roadmap_id=previous.pk,
        )
        await sync_to_async(previous.refresh_from_db)()
        self.assertEqual(previous.status, "archived")
        self.assertEqual(replacement.status, "active")
        python_node = await sync_to_async(replacement.nodes.get)(node_key="python_fundamentals")
        git_node = await sync_to_async(replacement.nodes.get)(node_key="git")
        self.assertEqual(python_node.status, "completed")
        self.assertEqual(git_node.status, "completed")

    async def test_stale_replacement_confirmation_does_not_replace_current_roadmap(self):
        first = await roadmap_service.create_or_replace_roadmap(self.user.pk)
        replacement = await roadmap_service.create_or_replace_roadmap(
            self.user.pk,
            replacement_roadmap_id=first.pk,
        )
        stale_retry = await roadmap_service.create_or_replace_roadmap(
            self.user.pk,
            replacement_roadmap_id=first.pk,
        )
        self.assertEqual(stale_retry.pk, replacement.pk)
        active_count = await sync_to_async(LearningRoadmap.objects.filter(user=self.user, status="active").count)()
        self.assertEqual(active_count, 1)

    async def test_replacement_does_not_carry_completion_across_skill_revision(self):
        previous = await roadmap_service.create_or_replace_roadmap(self.user.pk)
        python_node = await sync_to_async(previous.nodes.get)(node_key="python_fundamentals")
        await sync_to_async(start_node)(self.user.pk, previous.pk, python_node.pk)
        await sync_to_async(complete_node)(self.user.pk, previous.pk, python_node.pk)

        updated_definition = replace(roadmap_service.SKILLS["python_fundamentals"], revision=2)
        with patch.dict(roadmap_service.SKILLS, {"python_fundamentals": updated_definition}):
            replacement = await roadmap_service.create_or_replace_roadmap(
                self.user.pk,
                replacement_roadmap_id=previous.pk,
            )

        new_python_node = await sync_to_async(replacement.nodes.get)(node_key="python_fundamentals")
        self.assertEqual(new_python_node.skill_revision, 2)
        self.assertNotEqual(new_python_node.status, "completed")


if __name__ == "__main__":
    unittest.main()
