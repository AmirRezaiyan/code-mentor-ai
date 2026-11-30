"""Versioned, trusted learning-roadmap templates and graph validation."""

from __future__ import annotations

from dataclasses import dataclass
import heapq
import re
from collections.abc import Mapping, Sequence


DIFFICULTY_LEVELS = ("easy", "medium", "hard")
_STABLE_KEY = re.compile(r"^[a-z][a-z0-9_]{1,79}$")


@dataclass(frozen=True)
class LearningSkillDefinition:
    key: str
    name: str
    description: str
    category: str
    aliases: tuple[str, ...] = ()
    revision: int = 1


@dataclass(frozen=True)
class RoadmapTemplateNode:
    key: str
    skill_key: str
    prerequisites: tuple[str, ...] = ()
    difficulty: str = "medium"
    objectives: tuple[str, ...] = ()
    required: bool = True


@dataclass(frozen=True)
class RoadmapTemplate:
    key: str
    version: int
    target_role: str
    description: str
    nodes: tuple[RoadmapTemplateNode, ...]


SKILLS: dict[str, LearningSkillDefinition] = {
    skill.key: skill
    for skill in (
        LearningSkillDefinition("python_fundamentals", "Python fundamentals", "Core syntax, data types, control flow, and functions.", "language", ("python basics",)),
        LearningSkillDefinition("programming_fundamentals", "Programming language fundamentals", "Core syntax, data types, control flow, and functions in the learner's primary language.", "language"),
        LearningSkillDefinition("oop", "Object-oriented programming", "Classes, composition, inheritance, and object-model basics.", "concept", ("object oriented programming",)),
        LearningSkillDefinition("git", "Git and collaboration", "Version control, branches, commits, and pull-request workflows.", "tooling"),
        LearningSkillDefinition("data_structures", "Data structures and problem solving", "Common data structures, complexity, and practical problem solving.", "concept"),
        LearningSkillDefinition("testing", "Automated testing", "Test design, test frameworks, fixtures, and regression testing.", "quality"),
        LearningSkillDefinition("http", "HTTP and web fundamentals", "Requests, responses, methods, status codes, and web application basics.", "web"),
        LearningSkillDefinition("sql", "SQL fundamentals", "Relational data, queries, joins, and schema design.", "data"),
        LearningSkillDefinition("postgresql", "PostgreSQL", "Indexes, constraints, transactions, and PostgreSQL operations.", "data"),
        LearningSkillDefinition("django", "Django", "Models, ORM, views, routing, forms, and application structure.", "framework"),
        LearningSkillDefinition("authentication", "Authentication and authorization", "Identity, permissions, sessions, and secure access control.", "security"),
        LearningSkillDefinition("django_rest_framework", "Django REST Framework", "Serializers, API views, permissions, and REST API design.", "framework", ("drf",)),
        LearningSkillDefinition("rest_api_design", "REST API design", "Resource modeling, request validation, status codes, and API versioning.", "web"),
        LearningSkillDefinition("redis", "Redis and caching", "Cache design, invalidation, and Redis data structures.", "infrastructure"),
        LearningSkillDefinition("background_tasks", "Background tasks", "Asynchronous jobs, retries, and task queue operations.", "infrastructure"),
        LearningSkillDefinition("docker", "Docker fundamentals", "Images, containers, volumes, and local development workflows.", "infrastructure"),
    )
}


TEMPLATES: dict[str, RoadmapTemplate] = {
    "general_backend": RoadmapTemplate(
        key="general_backend",
        version=1,
        target_role="Backend developer",
        description="A language-neutral backend path that adapts core programming work to the learner's primary language.",
        nodes=(
            RoadmapTemplateNode("programming_fundamentals", "programming_fundamentals", objectives=("Use core syntax and functions in your primary language",)),
            RoadmapTemplateNode("git", "git", objectives=("Track changes and collaborate with branches",)),
            RoadmapTemplateNode("oop", "oop", ("programming_fundamentals",), objectives=("Organize code with clear boundaries",)),
            RoadmapTemplateNode("testing", "testing", ("programming_fundamentals",), objectives=("Write automated tests for behavior",)),
            RoadmapTemplateNode("http", "http", ("git",), objectives=("Understand HTTP requests and responses",)),
            RoadmapTemplateNode("sql", "sql", ("programming_fundamentals",), objectives=("Query and model relational data",)),
            RoadmapTemplateNode("postgresql", "postgresql", ("sql",), objectives=("Use indexes, constraints, and transactions",)),
            RoadmapTemplateNode("rest_api_design", "rest_api_design", ("http",), objectives=("Design resource-oriented endpoints", "Validate requests and return useful status codes")),
            RoadmapTemplateNode("authentication", "authentication", ("rest_api_design",), objectives=("Protect endpoints with authentication and permissions",)),
            RoadmapTemplateNode("docker", "docker", ("git",), objectives=("Build and run an application container",), required=False),
            RoadmapTemplateNode("redis", "redis", ("http",), difficulty="hard", objectives=("Choose cache keys and expiry",), required=False),
            RoadmapTemplateNode("background_tasks", "background_tasks", ("redis",), difficulty="hard", objectives=("Run and retry background jobs",), required=False),
        ),
    ),
    "general_developer": RoadmapTemplate(
        key="general_developer",
        version=1,
        target_role="Software developer",
        description="A language-neutral path through programming fundamentals, collaboration, and software quality.",
        nodes=(
            RoadmapTemplateNode("programming_fundamentals", "programming_fundamentals", objectives=("Use core syntax and functions in your primary language",)),
            RoadmapTemplateNode("data_structures", "data_structures", ("programming_fundamentals",), objectives=("Choose suitable data structures",)),
            RoadmapTemplateNode("git", "git", objectives=("Track changes and collaborate with branches",)),
            RoadmapTemplateNode("testing", "testing", ("programming_fundamentals",), objectives=("Write tests and prevent regressions",)),
            RoadmapTemplateNode("oop", "oop", ("programming_fundamentals",), objectives=("Organize code with clear boundaries",), required=False),
            RoadmapTemplateNode("http", "http", ("git",), objectives=("Understand APIs and HTTP behavior",), required=False),
            RoadmapTemplateNode("sql", "sql", ("programming_fundamentals",), objectives=("Read and write relational queries",), required=False),
        ),
    ),
    "python_backend": RoadmapTemplate(
        key="python_backend",
        version=1,
        target_role="Python backend developer",
        description="A practical Python backend path from core language skills to deployable web services.",
        nodes=(
            RoadmapTemplateNode("python_fundamentals", "python_fundamentals", objectives=("Write small functions", "Use core collections and exceptions")),
            RoadmapTemplateNode("git", "git", objectives=("Use commits and branches", "Review a change through a pull request")),
            RoadmapTemplateNode("oop", "oop", ("python_fundamentals",), objectives=("Model behavior with classes", "Prefer composition where appropriate")),
            RoadmapTemplateNode("testing", "testing", ("python_fundamentals",), objectives=("Write focused unit tests", "Use tests to prevent regressions")),
            RoadmapTemplateNode("http", "http", ("git",), objectives=("Explain request and response lifecycles", "Use HTTP methods and status codes")),
            RoadmapTemplateNode("sql", "sql", ("python_fundamentals",), objectives=("Write joins and aggregate queries", "Design relational tables")),
            RoadmapTemplateNode("postgresql", "postgresql", ("sql",), objectives=("Use constraints and indexes", "Explain transaction behavior")),
            RoadmapTemplateNode("django", "django", ("oop", "git", "http"), objectives=("Build a Django application", "Use the ORM and migrations")),
            RoadmapTemplateNode("authentication", "authentication", ("django", "http"), objectives=("Apply authentication and permissions", "Avoid common access-control mistakes")),
            RoadmapTemplateNode("django_rest_framework", "django_rest_framework", ("django", "authentication"), objectives=("Build a validated REST endpoint", "Apply API permissions")),
            RoadmapTemplateNode("redis", "redis", ("django",), difficulty="hard", objectives=("Choose cache keys and expiry", "Reason about invalidation"), required=False),
            RoadmapTemplateNode("background_tasks", "background_tasks", ("django", "redis"), difficulty="hard", objectives=("Move slow work to a task", "Handle retries safely"), required=False),
            RoadmapTemplateNode("docker", "docker", ("git",), objectives=("Build and run an application image", "Configure local service dependencies"), required=False),
        ),
    ),
    "django_backend": RoadmapTemplate(
        key="django_backend",
        version=1,
        target_role="Django backend developer",
        description="A Django-focused backend path covering web foundations, APIs, data, and production concerns.",
        nodes=(
            RoadmapTemplateNode("python_fundamentals", "python_fundamentals", objectives=("Use functions, collections, and exceptions",)),
            RoadmapTemplateNode("git", "git", objectives=("Use commits and branches",)),
            RoadmapTemplateNode("oop", "oop", ("python_fundamentals",), objectives=("Use classes and composition",)),
            RoadmapTemplateNode("http", "http", ("git",), objectives=("Understand HTTP requests and responses",)),
            RoadmapTemplateNode("testing", "testing", ("python_fundamentals",), objectives=("Write and maintain automated tests",)),
            RoadmapTemplateNode("sql", "sql", ("python_fundamentals",), objectives=("Query and model relational data",)),
            RoadmapTemplateNode("django", "django", ("oop", "http", "git"), objectives=("Build a Django application with the ORM",)),
            RoadmapTemplateNode("postgresql", "postgresql", ("sql",), objectives=("Use indexes, constraints, and transactions",)),
            RoadmapTemplateNode("authentication", "authentication", ("django", "http"), objectives=("Protect views and API resources",)),
            RoadmapTemplateNode("django_rest_framework", "django_rest_framework", ("django", "authentication"), objectives=("Build and test REST endpoints",)),
            RoadmapTemplateNode("redis", "redis", ("django",), difficulty="hard", objectives=("Use a cache with safe invalidation",), required=False),
            RoadmapTemplateNode("background_tasks", "background_tasks", ("django", "redis"), difficulty="hard", objectives=("Run retryable background jobs",), required=False),
            RoadmapTemplateNode("docker", "docker", ("git",), objectives=("Containerize the application",), required=False),
        ),
    ),
    "python_general": RoadmapTemplate(
        key="python_general",
        version=1,
        target_role="Python developer",
        description="A broad Python path focused on language fluency, problem solving, quality, and practical tools.",
        nodes=(
            RoadmapTemplateNode("python_fundamentals", "python_fundamentals", objectives=("Write clear functions", "Use core Python data types")),
            RoadmapTemplateNode("data_structures", "data_structures", ("python_fundamentals",), objectives=("Choose suitable data structures", "Estimate common operation costs")),
            RoadmapTemplateNode("oop", "oop", ("python_fundamentals",), objectives=("Organize code with classes and composition",)),
            RoadmapTemplateNode("git", "git", objectives=("Track changes and collaborate with branches",)),
            RoadmapTemplateNode("testing", "testing", ("python_fundamentals",), objectives=("Write reliable tests", "Use tests during refactoring")),
            RoadmapTemplateNode("http", "http", ("git",), objectives=("Understand APIs and HTTP behavior",), required=False),
            RoadmapTemplateNode("sql", "sql", ("python_fundamentals",), objectives=("Read and write relational queries",), required=False),
        ),
    ),
}


class TemplateValidationError(ValueError):
    pass


def validate_template(
    template: RoadmapTemplate,
    catalog: Mapping[str, LearningSkillDefinition] = SKILLS,
) -> None:
    if not isinstance(template.version, int) or isinstance(template.version, bool) or template.version < 1:
        raise TemplateValidationError("Template version must be a positive integer.")
    if not _STABLE_KEY.fullmatch(template.key):
        raise TemplateValidationError("Template key is invalid.")

    node_keys: set[str] = set()
    skill_keys: set[str] = set()
    nodes_by_key: dict[str, RoadmapTemplateNode] = {}
    for node in template.nodes:
        if not _STABLE_KEY.fullmatch(node.key):
            raise TemplateValidationError(f"Invalid node key: {node.key!r}.")
        if node.key in node_keys:
            raise TemplateValidationError(f"Duplicate node identifier: {node.key}.")
        if node.skill_key in skill_keys:
            raise TemplateValidationError(f"Duplicate skill key: {node.skill_key}.")
        if node.skill_key not in catalog:
            raise TemplateValidationError(f"Unknown skill reference: {node.skill_key}.")
        revision = catalog[node.skill_key].revision
        if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
            raise TemplateValidationError(f"Invalid skill revision for {node.skill_key}.")
        if node.difficulty not in DIFFICULTY_LEVELS:
            raise TemplateValidationError(f"Invalid difficulty for {node.key}: {node.difficulty}.")
        node_keys.add(node.key)
        skill_keys.add(node.skill_key)
        nodes_by_key[node.key] = node

    for node in template.nodes:
        if node.key in node.prerequisites:
            raise TemplateValidationError(f"Node {node.key} cannot require itself.")
        missing = set(node.prerequisites) - node_keys
        if missing:
            raise TemplateValidationError(f"Node {node.key} references missing prerequisites: {sorted(missing)}.")

    ordered = topological_order(template.nodes)
    positions = {node.key: index for index, node in enumerate(ordered)}
    for node in template.nodes:
        if not node.required and any(
            descendant.required and node.key in _transitive_prerequisites(descendant, nodes_by_key)
            for descendant in template.nodes
        ):
            raise TemplateValidationError(f"Optional node {node.key} is a prerequisite of a required node.")
        if any(positions[prerequisite] >= positions[node.key] for prerequisite in node.prerequisites):
            raise TemplateValidationError(f"Prerequisite order is invalid for {node.key}.")


def _transitive_prerequisites(node: RoadmapTemplateNode, nodes: Mapping[str, RoadmapTemplateNode]) -> set[str]:
    found: set[str] = set()
    pending = list(node.prerequisites)
    while pending:
        key = pending.pop()
        if key in found:
            continue
        found.add(key)
        pending.extend(nodes[key].prerequisites)
    return found


def topological_order(
    nodes: Sequence[RoadmapTemplateNode],
    preferred_order: Sequence[str] | None = None,
) -> tuple[RoadmapTemplateNode, ...]:
    by_key = {node.key: node for node in nodes}
    if len(by_key) != len(nodes):
        raise TemplateValidationError("Duplicate node identifiers.")
    preference = list(preferred_order or [node.key for node in nodes])
    if len(set(preference)) != len(preference) or set(preference) - set(by_key):
        raise TemplateValidationError("Preferred order contains duplicate or unknown node identifiers.")
    rank = {key: index for index, key in enumerate(preference)}
    for index, node in enumerate(nodes):
        rank.setdefault(node.key, len(rank) + index)

    incoming = {key: set(node.prerequisites) for key, node in by_key.items()}
    for key, prerequisites in incoming.items():
        missing = prerequisites - by_key.keys()
        if missing:
            raise TemplateValidationError(f"Node {key} references missing prerequisites: {sorted(missing)}.")
    ready = [(rank[key], key) for key, prerequisites in incoming.items() if not prerequisites]
    heapq.heapify(ready)
    result: list[RoadmapTemplateNode] = []
    while ready:
        _, key = heapq.heappop(ready)
        result.append(by_key[key])
        for candidate, prerequisites in incoming.items():
            if key in prerequisites:
                prerequisites.remove(key)
                if not prerequisites:
                    heapq.heappush(ready, (rank[candidate], candidate))
    if len(result) != len(nodes):
        raise TemplateValidationError("Template prerequisite graph contains a cycle.")
    return tuple(result)


def get_template(template_key: str) -> RoadmapTemplate:
    try:
        template = TEMPLATES[template_key]
    except KeyError as exc:
        raise TemplateValidationError(f"Unknown roadmap template: {template_key}.") from exc
    validate_template(template)
    return template


def select_template(goal: str | None, language: str | None = None) -> RoadmapTemplate:
    normalized_goal = (goal or "").casefold()
    normalized_language = (language or "").casefold()
    python_profile = not normalized_language or normalized_language in {"python", "py", "پایتون"}
    if "django" in normalized_goal or "django" in normalized_language:
        key = "django_backend"
    elif any(term in normalized_goal for term in ("backend", "back-end", "بک‌اند", "بک اند")):
        key = "python_backend" if python_profile else "general_backend"
    elif python_profile:
        key = "python_general"
    else:
        key = "general_developer"
    return get_template(key)


def validate_all_templates() -> None:
    for template in TEMPLATES.values():
        validate_template(template)


validate_all_templates()
