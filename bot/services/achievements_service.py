"""Curated achievement awards and privacy-first learning leaderboards."""

from dataclasses import dataclass
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Count, F, IntegerField, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from bot.models import (
    BotUser,
    ChallengeAttempt,
    LearningRoadmap,
    ProcessedSubmissionEvent,
    ProjectMilestone,
    RoadmapNode,
    SkillReviewRun,
    UserAchievement,
    UserProject,
    UserSkillProgress,
)


@dataclass(frozen=True)
class AchievementDefinition:
    key: str
    title: str
    description: str
    icon: str
    metric: str
    threshold: int
    category: str


ACHIEVEMENTS = (
    AchievementDefinition(
        "first_challenge", "اولین قدم", "اولین چالش روزانه‌ات را با موفقیت تکمیل کردی.",
        "🌱", "completed_challenges", 1, "practice",
    ),
    AchievementDefinition(
        "challenges_10", "حل‌کنندهٔ پرتلاش", "۱۰ چالش روزانه را با موفقیت تکمیل کردی.",
        "🎯", "completed_challenges", 10, "practice",
    ),
    AchievementDefinition(
        "challenges_25", "حل‌کنندهٔ باتجربه", "۲۵ چالش روزانه را با موفقیت تکمیل کردی.",
        "🧩", "completed_challenges", 25, "practice",
    ),
    AchievementDefinition(
        "challenges_50", "استاد تمرین", "۵۰ چالش روزانه را با موفقیت تکمیل کردی.",
        "🏅", "completed_challenges", 50, "practice",
    ),
    AchievementDefinition(
        "streak_3", "شروع پیوسته", "سه روز پیاپی چالش روزانه را تکمیل کردی.",
        "🔥", "best_streak", 3, "consistency",
    ),
    AchievementDefinition(
        "streak_7", "یک هفته منظم", "هفت روز پیاپی چالش روزانه را تکمیل کردی.",
        "📅", "best_streak", 7, "consistency",
    ),
    AchievementDefinition(
        "streak_30", "ماه متعهد", "۳۰ روز پیاپی چالش روزانه را تکمیل کردی.",
        "🏆", "best_streak", 30, "consistency",
    ),
    AchievementDefinition(
        "accepted_10", "راه‌حل‌های پذیرفته‌شده", "۱۰ ارسال موفق توسط ارزیاب چالش ثبت شده است.",
        "✅", "accepted_submissions", 10, "practice",
    ),
    AchievementDefinition(
        "skills_3", "کاوشگر مهارت", "برای سه مهارت مختلف شواهد ارزیابی ثبت کرده‌ای.",
        "🧠", "assessed_skills", 3, "skills",
    ),
    AchievementDefinition(
        "skills_6", "یادگیرندهٔ چندمهارته", "برای شش مهارت مختلف شواهد ارزیابی ثبت کرده‌ای.",
        "📚", "assessed_skills", 6, "skills",
    ),
    AchievementDefinition(
        "skills_12", "نقشهٔ گستردهٔ مهارت‌ها", "برای دوازده مهارت مختلف شواهد ارزیابی ثبت کرده‌ای.",
        "🗺️", "assessed_skills", 12, "skills",
    ),
    AchievementDefinition(
        "roadmap_3", "پیشروی در مسیر", "سه مرحله از مسیرهای یادگیری‌ات را تکمیل کرده‌ای.",
        "🧭", "completed_roadmap_nodes", 3, "roadmap",
    ),
    AchievementDefinition(
        "project_1", "سازندهٔ پروژه", "اولین پروژهٔ عملی را طبق گردش کار بات تکمیل کرده‌ای.",
        "🛠️", "completed_projects", 1, "projects",
    ),
    AchievementDefinition(
        "recall_10", "حافظهٔ فعال", "۱۰ پاسخ درست در مرور فاصله‌دار ثبت کرده‌ای.",
        "🔁", "correct_review_answers", 10, "recall",
    ),
    AchievementDefinition(
        "recall_25", "یادآوری قدرتمند", "۲۵ پاسخ درست در مرور فاصله‌دار ثبت کرده‌ای.",
        "🧠", "correct_review_answers", 25, "recall",
    ),
)

ACHIEVEMENTS_BY_KEY = {item.key: item for item in ACHIEVEMENTS}
LEADERBOARD_POINTS_PER_CHALLENGE = 10
LEADERBOARD_PERIODS = frozenset({"all", "30d"})
LEADERBOARD_PAGE_SIZE = 10


def _best_and_current_streaks(dates, today):
    ordered = sorted(set(dates))
    best = 0
    run = 0
    previous = None
    for value in ordered:
        run = run + 1 if previous is not None and value == previous + timedelta(days=1) else 1
        best = max(best, run)
        previous = value

    current = 0
    if ordered and ordered[-1] >= today - timedelta(days=1):
        expected = ordered[-1]
        for value in reversed(ordered):
            if value != expected:
                break
            current += 1
            expected -= timedelta(days=1)
    return best, current


def _learning_metrics(user: BotUser, *, today=None) -> dict:
    today = today or timezone.localdate()
    challenge_dates = list(
        ChallengeAttempt.objects.filter(user_id=user.pk, date__lte=today)
        .order_by("date")
        .values_list("date", flat=True)
    )
    best_streak, current_streak = _best_and_current_streaks(challenge_dates, today)

    accepted_submissions = ProcessedSubmissionEvent.objects.filter(
        challenge__user_id=user.pk,
        was_successful=True,
    ).count()
    assessed_skills = UserSkillProgress.objects.filter(
        user_id=user.pk,
        assessment_count__gt=0,
    ).count()
    completed_roadmap_nodes = RoadmapNode.objects.filter(
        roadmap__user_id=user.pk,
        status="completed",
    ).count()
    completed_projects = UserProject.objects.filter(
        user_id=user.pk,
        status="completed",
    ).count()

    correct_review_answers = 0
    review_runs = SkillReviewRun.objects.filter(
        user_id=user.pk,
        status="completed",
    ).values_list("answers", flat=True)
    for answers in review_runs.iterator():
        if not isinstance(answers, dict):
            continue
        correct_review_answers += sum(
            1
            for value in answers.values()
            if isinstance(value, dict) and value.get("correct") is True
        )

    return {
        "completed_challenges": len(challenge_dates),
        "best_streak": best_streak,
        "current_streak": current_streak,
        "accepted_submissions": accepted_submissions,
        "assessed_skills": assessed_skills,
        "completed_roadmap_nodes": completed_roadmap_nodes,
        "completed_projects": completed_projects,
        "correct_review_answers": correct_review_answers,
    }


@transaction.atomic
def synchronize_achievements_sync(telegram_id: int) -> dict | None:
    """Persist newly met achievements once and return the learner's full award state.

    Existing history is evaluated on first access, so users keep credit for
    achievements earned before this feature was introduced. Awards are permanent:
    later changes to progress do not revoke an already earned record.
    """
    user = (
        BotUser.objects.select_for_update()
        .filter(telegram_id=telegram_id)
        .first()
    )
    if user is None:
        return None

    metrics = _learning_metrics(user)
    newly_unlocked = []
    for definition in ACHIEVEMENTS:
        current_value = metrics[definition.metric]
        if current_value < definition.threshold:
            continue
        _, created = UserAchievement.objects.get_or_create(
            user=user,
            achievement_key=definition.key,
            defaults={
                "progress_snapshot": {
                    "metric": definition.metric,
                    "value": current_value,
                    "threshold": definition.threshold,
                }
            },
        )
        if created:
            newly_unlocked.append(definition.key)

    earned = {
        row.achievement_key: row
        for row in UserAchievement.objects.filter(user=user)
    }
    items = []
    total_unlocked = 0
    for definition in ACHIEVEMENTS:
        row = earned.get(definition.key)
        value = metrics[definition.metric]
        unlocked = row is not None
        total_unlocked += int(unlocked)
        items.append({
            "key": definition.key,
            "title": definition.title,
            "description": definition.description,
            "icon": definition.icon,
            "category": definition.category,
            "current": value,
            "target": definition.threshold,
            "progress_percent": min(100, int(value * 100 / definition.threshold)),
            "unlocked": unlocked,
            "earned_at": row.earned_at if row else None,
            "newly_unlocked": definition.key in newly_unlocked,
        })

    return {
        "items": items,
        "newly_unlocked": newly_unlocked,
        "unlocked_count": total_unlocked,
        "total_count": len(ACHIEVEMENTS),
        "metrics": metrics,
    }


def set_leaderboard_opt_in_sync(telegram_id: int, opted_in: bool) -> bool | None:
    """Change leaderboard visibility only after an explicit boolean user action."""
    if type(opted_in) is not bool:
        raise ValueError("Leaderboard visibility must be a boolean.")
    updated = BotUser.objects.filter(telegram_id=telegram_id).update(
        leaderboard_opt_in=opted_in,
    )
    if not updated:
        return None
    return opted_in


def _leaderboard_queryset(period: str, today):
    if period not in LEADERBOARD_PERIODS:
        raise ValueError("Unsupported leaderboard period.")

    attempts = ChallengeAttempt.objects.filter(user_id=OuterRef("pk"), date__lte=today)
    if period == "30d":
        start_date = today - timedelta(days=29)
        attempts = attempts.filter(date__gte=start_date, date__lte=today)

    challenge_counts = (
        attempts.order_by()
        .values("user_id")
        .annotate(total=Count("pk"))
        .values("total")[:1]
    )
    return (
        BotUser.objects.filter(leaderboard_opt_in=True)
        .annotate(
            completed_challenges=Coalesce(
                Subquery(challenge_counts, output_field=IntegerField()),
                Value(0),
            )
        )
        .annotate(
            points=F("completed_challenges") * Value(LEADERBOARD_POINTS_PER_CHALLENGE)
        )
    )


def get_leaderboard_sync(
    telegram_id: int,
    *,
    period: str = "all",
    today=None,
) -> dict | None:
    """Return a top-ten board containing only users who explicitly opted in.

    Scores are deterministic: one accepted daily challenge earns ten points.
    A unique (user, date) ChallengeAttempt prevents repeated same-day farming.
    """
    user = BotUser.objects.filter(telegram_id=telegram_id).first()
    if user is None:
        return None
    today = today or timezone.localdate()
    rankings = _leaderboard_queryset(period, today)
    ordered = rankings.order_by("-points", "pk")

    entries = []
    for index, row in enumerate(
        ordered.values("username", "points", "completed_challenges")[:LEADERBOARD_PAGE_SIZE],
        start=1,
    ):
        entries.append({
            "rank": index,
            "username": row["username"] or "",
            "points": row["points"] or 0,
            "completed_challenges": row["completed_challenges"] or 0,
        })

    my_rank = None
    my_points = None
    my_completed_challenges = None
    if user.leaderboard_opt_in:
        own_row = rankings.filter(pk=user.pk).values(
            "points", "completed_challenges"
        ).first()
        if own_row is not None:
            my_points = own_row["points"] or 0
            my_completed_challenges = own_row["completed_challenges"] or 0
            my_rank = (
                rankings.filter(points__gt=my_points).count()
                + rankings.filter(points=my_points, pk__lt=user.pk).count()
                + 1
            )

    return {
        "period": period,
        "period_days": 30 if period == "30d" else None,
        "is_opted_in": user.leaderboard_opt_in,
        "entries": entries,
        "participant_count": rankings.count(),
        "my_rank": my_rank,
        "my_points": my_points,
        "my_completed_challenges": my_completed_challenges,
    }
