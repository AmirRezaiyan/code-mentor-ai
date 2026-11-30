import unittest
from dataclasses import replace

from tests import support
from bot.roadmap_templates import (
    RoadmapTemplate,
    RoadmapTemplateNode,
    TemplateValidationError,
    get_template,
    select_template,
    topological_order,
    validate_all_templates,
    validate_template,
)


class RoadmapTemplateTests(unittest.TestCase):
    def setUp(self):
        self.valid = RoadmapTemplate(
            key="test_path",
            version=1,
            target_role="Test role",
            description="Test path",
            nodes=(
                RoadmapTemplateNode("python_fundamentals", "python_fundamentals"),
                RoadmapTemplateNode("oop", "oop", ("python_fundamentals",)),
            ),
        )

    def test_curated_templates_are_valid_and_select_by_goal(self):
        validate_all_templates()
        self.assertEqual(select_template("Django Backend Developer").key, "django_backend")
        self.assertEqual(select_template("Learn Django", "JavaScript").key, "django_backend")
        self.assertEqual(select_template("Backend engineer").key, "python_backend")
        self.assertEqual(select_template("Learn Python", "Python").key, "python_general")
        self.assertEqual(select_template("Backend engineer", "JavaScript").key, "general_backend")
        self.assertEqual(select_template("Build software", "Go").key, "general_developer")
        self.assertEqual(get_template("python_backend").version, 1)

    def test_topological_order_respects_dependencies_and_preference(self):
        nodes = (
            RoadmapTemplateNode("python_fundamentals", "python_fundamentals"),
            RoadmapTemplateNode("oop", "oop", ("python_fundamentals",)),
            RoadmapTemplateNode("git", "git"),
        )
        ordered = topological_order(nodes, ("oop", "git", "python_fundamentals"))
        self.assertEqual([node.key for node in ordered], ["git", "python_fundamentals", "oop"])

    def test_duplicate_skill_keys_and_node_identifiers_are_rejected(self):
        duplicate_skill = replace(
            self.valid,
            nodes=(self.valid.nodes[0], RoadmapTemplateNode("other", "python_fundamentals")),
        )
        with self.assertRaisesRegex(TemplateValidationError, "Duplicate skill"):
            validate_template(duplicate_skill)
        duplicate_node = replace(self.valid, nodes=(self.valid.nodes[0], replace(self.valid.nodes[0])))
        with self.assertRaisesRegex(TemplateValidationError, "Duplicate node"):
            validate_template(duplicate_node)

    def test_unknown_skills_and_missing_prerequisites_are_rejected(self):
        unknown = replace(self.valid, nodes=(RoadmapTemplateNode("unknown", "not_in_catalog"),))
        with self.assertRaisesRegex(TemplateValidationError, "Unknown skill"):
            validate_template(unknown)
        missing = replace(self.valid, nodes=(RoadmapTemplateNode("oop", "oop", ("missing",)),))
        with self.assertRaisesRegex(TemplateValidationError, "missing prerequisites"):
            validate_template(missing)

    def test_self_references_cycles_invalid_difficulty_and_version_are_rejected(self):
        cases = (
            (replace(self.valid, nodes=(RoadmapTemplateNode("oop", "oop", ("oop",)),)), "itself"),
            (
                replace(self.valid, nodes=(
                    RoadmapTemplateNode("oop", "oop", ("python_fundamentals",)),
                    RoadmapTemplateNode("python_fundamentals", "python_fundamentals", ("oop",)),
                )),
                "cycle",
            ),
            (replace(self.valid, nodes=(RoadmapTemplateNode("oop", "oop", difficulty="expert"),)), "difficulty"),
            (replace(self.valid, version=0), "version"),
        )
        for template, expected in cases:
            with self.subTest(expected=expected), self.assertRaisesRegex(TemplateValidationError, expected):
                validate_template(template)

    def test_optional_nodes_cannot_be_prerequisites_of_required_nodes(self):
        invalid = replace(
            self.valid,
            nodes=(
                RoadmapTemplateNode("git", "git", required=False),
                RoadmapTemplateNode("oop", "oop", ("git",)),
            ),
        )
        with self.assertRaisesRegex(TemplateValidationError, "Optional node"):
            validate_template(invalid)


if __name__ == "__main__":
    unittest.main()
