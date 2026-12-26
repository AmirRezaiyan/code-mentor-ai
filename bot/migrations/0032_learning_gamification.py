from django.db import migrations, models
from django.db.models import Q
import django.db.models.deletion
from django.utils import timezone


def backfill_learning_points(apps, schema_editor):
    alias = schema_editor.connection.alias
    Event = apps.get_model("bot", "LearningPointEvent")

    def flush(buffer):
        if buffer:
            Event.objects.using(alias).bulk_create(
                buffer,
                batch_size=500,
                ignore_conflicts=True,
            )
            buffer.clear()

    buffer = []

    def add(user_id, event_type, source_key, points, created_at):
        buffer.append(Event(
            user_id=user_id,
            event_type=event_type,
            source_key=str(source_key)[:120],
            points=points,
            created_at=created_at or timezone.now(),
        ))
        if len(buffer) >= 500:
            flush(buffer)

    ChallengeAttempt = apps.get_model("bot", "ChallengeAttempt")
    for item in ChallengeAttempt.objects.using(alias).only("id", "user_id", "created_at").iterator(chunk_size=500):
        add(item.user_id, "challenge_completed", item.pk, 10, item.created_at)

    SkillAssessmentRun = apps.get_model("bot", "SkillAssessmentRun")
    for item in SkillAssessmentRun.objects.using(alias).filter(status="completed").only(
        "id", "user_id", "completed_at"
    ).iterator(chunk_size=500):
        add(item.user_id, "skill_assessment_completed", item.pk, 15, item.completed_at)

    SkillReviewRun = apps.get_model("bot", "SkillReviewRun")
    for item in SkillReviewRun.objects.using(alias).only(
        "id", "user_id", "answers", "updated_at"
    ).iterator(chunk_size=200):
        answers = item.answers if isinstance(item.answers, dict) else {}
        for position, answer in answers.items():
            if (
                isinstance(answer, dict)
                and isinstance(answer.get("skill_key"), str)
                and isinstance(answer.get("question_id"), str)
                and isinstance(answer.get("answer"), str)
            ):
                add(item.user_id, "skill_review_answered", f"{item.pk}:{position}", 2, item.updated_at)

    RoadmapNode = apps.get_model("bot", "RoadmapNode")
    for item in RoadmapNode.objects.using(alias).filter(status="completed").only(
        "id", "roadmap__user_id", "completed_at"
    ).iterator(chunk_size=500):
        add(item.roadmap.user_id, "roadmap_node_completed", item.pk, 10, item.completed_at)

    ProjectMilestone = apps.get_model("bot", "ProjectMilestone")
    for item in ProjectMilestone.objects.using(alias).filter(status="completed").only(
        "id", "project__user_id", "completed_at"
    ).iterator(chunk_size=500):
        add(item.project.user_id, "project_milestone_completed", item.pk, 10, item.completed_at)

    UserProject = apps.get_model("bot", "UserProject")
    for item in UserProject.objects.using(alias).filter(status="completed").only(
        "id", "user_id", "completed_at"
    ).iterator(chunk_size=500):
        add(item.user_id, "project_completed", item.pk, 25, item.completed_at)

    CodeFeedback = apps.get_model("bot", "CodeFeedback")
    for item in CodeFeedback.objects.using(alias).only(
        "id", "user_id", "created_at"
    ).iterator(chunk_size=500):
        add(item.user_id, "challenge_code_review", item.pk, 3, item.created_at)

    StandaloneCodeReview = apps.get_model("bot", "StandaloneCodeReview")
    for item in StandaloneCodeReview.objects.using(alias).only(
        "id", "user_id", "created_at"
    ).iterator(chunk_size=500):
        add(item.user_id, "standalone_code_review", item.pk, 3, item.created_at)

    flush(buffer)


class Migration(migrations.Migration):
    dependencies = [
        ("bot", "0031_project_evidence_types"),
    ]

    operations = [
        migrations.AddField(
            model_name="botuser",
            name="leaderboard_public",
            field=models.BooleanField(db_index=True, default=False),
        ),
        migrations.CreateModel(
            name="LearningPointEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(max_length=40)),
                ("source_key", models.CharField(max_length=120)),
                ("points", models.PositiveIntegerField()),
                ("created_at", models.DateTimeField(default=timezone.now, editable=False)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="learning_point_events", to="bot.botuser")),
            ],
            options={
                "ordering": ("-created_at", "-id"),
            },
        ),
        migrations.AddConstraint(
            model_name="learningpointevent",
            constraint=models.UniqueConstraint(fields=("user", "event_type", "source_key"), name="unique_user_learning_point_event"),
        ),
        migrations.AddConstraint(
            model_name="learningpointevent",
            constraint=models.CheckConstraint(condition=Q(("points__gt", 0)), name="learning_point_event_positive"),
        ),
        migrations.AddIndex(
            model_name="learningpointevent",
            index=models.Index(fields=["user", "-created_at"], name="bot_point_user_date"),
        ),
        migrations.AddIndex(
            model_name="learningpointevent",
            index=models.Index(fields=["-created_at", "event_type"], name="bot_point_date_type"),
        ),
        migrations.CreateModel(
            name="UserAchievement",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("achievement_key", models.CharField(max_length=64)),
                ("progress_snapshot", models.JSONField(blank=True, default=dict)),
                ("unlocked_at", models.DateTimeField(default=timezone.now)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="achievements", to="bot.botuser")),
            ],
            options={
                "ordering": ("-unlocked_at", "achievement_key"),
            },
        ),
        migrations.AddConstraint(
            model_name="userachievement",
            constraint=models.UniqueConstraint(fields=("user", "achievement_key"), name="unique_user_achievement"),
        ),
        migrations.AddIndex(
            model_name="userachievement",
            index=models.Index(fields=["user", "-unlocked_at"], name="bot_achievement_user_date"),
        ),
        migrations.RunPython(backfill_learning_points, migrations.RunPython.noop),
    ]
