"""Idempotent learning rewards, achievements, and privacy-aware leaderboards."""

from datetime import datetime, time
from typing import Any

from django.db import transaction
from django.db.models import Count, IntegerField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from bot.models import (
    BotUser,
    ChallengeAttempt,
    CodeFeedback,
    LearningPointEvent,
    LearningRoadmap,
    ProjectMilestone,
    RoadmapNode,
    SkillAssessmentRun,
    SkillReviewRun,
    StandaloneCodeReview,
    UserAchievement,
    UserProject,
)


EVENT_POINTS = {
    "challenge_completed": 10,
    "skill_assessment_completed": 15,
    "skill_review_answered": 2,
    "roadmap_node_completed": 10,
    "project_milestone_completed": 10,
    "project_completed": 25,
    "standalone_code_review": 3,
    "challenge_code_review": 3,
}

ACHIEVEMENTS = (
    {
        "key": "first_challenge",
        "title": "اولین قدم",
        "description": "اولین چالش برنامه‌نویسی‌ات را تکمیل کردی.",
        "icon": "🌱",
        "metric": "challenges",
        "threshold": 1,
    },
    {
        "key": "challenge_10",
        "title": "ده قدم رو به جلو",
        "description": "۱۰ چالش را با موفقیت تکمیل کردی.",
        "icon": "🎯",
        "metric": "challenges",
        "threshold": 10,
    },
    {
        "key": "challenge_50",
        "title": "متعهد به تمرین",
        "description": "۵۰ چالش را با موفقیت تکمیل کردی.",
        "icon": "🏅",
        "metric": "challenges",
        "threshold": 50,
    },
    {
        "key": "streak_3",
        "title": "شروع پیوسته",
        "description": "سه روز پیاپی تمرین را ادامه دادی.",
        "icon": "🔥",
        "metric": "longest_streak",
        "threshold": 3,
    },
    {
        "key": "streak_7",
        "title": "هفتهٔ منظم",
        "description": "هفت روز پیاپی تمرین کردی.",
        "icon": "🗓",
        "metric": "longest_streak",
        "threshold": 7,
    },
    {
        "key": "streak_30",
        "title": "عادت ماندگار",
        "description": "۳۰ روز پیاپی به یادگیری ادامه دادی.",
        "icon": "💎",
        "metric": "longest_streak",
        "threshold": 30,
    },
    {
        "key": "first_assessment",
        "title": "شناخت توانایی‌ها",
        "description": "اولین سنجش مهارتت را کامل کردی.",
        "icon": "🧠",
        "metric": "assessments",
        "threshold": 1,
    },
    {
        "key": "assessment_5",
        "title": "یادگیرندهٔ کنجکاو",
        "description": "پنج سنجش مهارت را به پایان رساندی.",
        "icon": "🔍",
        "metric": "assessments",
        "threshold": 5,
    },
    {
        "key": "first_spaced_review",
        "title": "مرور اول",
        "description": "اولین جلسهٔ مرور فاصله‌دار را کامل کردی.",
        "icon": "🔁",
        "metric": "review_sessions",
        "threshold": 1,
    },
    {
        "key": "review_10",
        "title": "حافظهٔ آماده",
        "description": "۱۰ جلسهٔ مرور فاصله‌دار را کامل کردی.",
        "icon": "📚",
        "metric": "review_sessions",
        "threshold": 10,
    },
    {
        "key": "first_roadmap_step",
        "title": "در مسیر",
        "description": "اولین مرحله از مسیر یادگیری‌ات را تکمیل کردی.",
        "icon": "🧭",
        "metric": "roadmap_nodes",
        "threshold": 1,
    },
    {
        "key": "roadmap_10",
        "title": "مسیرساز",
        "description": "۱۰ مرحله از مسیرهای یادگیری را تکمیل کردی.",
        "icon": "🗺",
        "metric": "roadmap_nodes",
        "threshold": 10,
    },
    {
        "key": "first_project_milestone",
        "title": "سازنده",
        "description": "اولین مرحلهٔ یک پروژهٔ عملی را با مدرک تکمیل کردی.",
        "icon": "🧱",
        "metric": "project_milestones",
        "threshold": 1,
    },
    {
        "key": "first_project_completed",
        "title": "از ایده تا اجرا",
        "description": "اولین پروژهٔ عملی‌ات را کامل کردی.",
        "icon": "🚀",
        "metric": "completed_projects",
        "threshold": 1,
    },
    {
        "key": "first_code_review",
        "title": "بازخوردپذیر",
        "description": "اولین بازبینی کد را دریافت کردی.",
        "icon": "🧪",
        "metric": "code_reviews",
        "threshold": 1,
    },
)

ACHIEVEMENT_BY_KEY = {item["key"]: item for item in ACHIEVEMENTS}
ACHIEVEMENT_KEYS = tuple(ACHIEVEMENT_BY_KEY)


def _longest_challenge_streak(user_id: int) -> int:
    dates = ChallengeAttempt.objects.filter(user_id=user_id).order_by("date").values_list("date", flat=True)
    longest = current = 0
    previous = None
    for attempt_date in dates.iterator(chunk_size=500):
        if previous is not None and (attempt_date - previous).days == 1:
            current += 1
        else:
            current = 1
        longest = max(longest, current)
        previous = attempt_date
    return longest


def _achievement_metrics(user_id: int) -> dict[str, int]:
    return {
        "challenges": ChallengeAttempt.objects.filter(user_id=user_id).count(),
        "longest_streak": _longest_challenge_streak(user_id),
        "assessments": SkillAssessmentRun.objects.filter(user_id=user_id, status="completed").count(),
        "review_sessions": SkillReviewRun.objects.filter(user_id=user_id, status="completed").count(),
        "roadmap_nodes": RoadmapNode.objects.filter(
            roadmap__user_id=user_id,
            status="completed",
        ).count(),
        "project_milestones": ProjectMilestone.objects.filter(
            project__user_id=user_id,
            status="completed",
        ).count(),
        "completed_projects": UserProject.objects.filter(user_id=user_id, status="completed").count(),
        "code_reviews": (
            StandaloneCodeReview.objects.filter(user_id=user_id).count()
            + CodeFeedback.objects.filter(user_id=user_id).count()
        ),
    }


def _unlock_achievements_sync(user_id: int) -> list[str]:
    metrics = _achievement_metrics(user_id)
    unlocked_now = []
    for definition in ACHIEVEMENTS:
        value = metrics[definition["metric"]]
        if value < definition["threshold"]:
            continue
        _, created = UserAchievement.objects.get_or_create(
            user_id=user_id,
            achievement_key=definition["key"],
            defaults={
                "progress_snapshot": {
                    "metric": definition["metric"],
                    "value": value,
                    "threshold": definition["threshold"],
                }
            },
        )
        if created:
            unlocked_now.append(definition["key"])
    return unlocked_now


@transaction.atomic
def record_learning_event_sync(user_id: int, event_type: str, source_key: str) -> dict:
    """Record a trusted server-side event once and evaluate new achievements."""
    points = EVENT_POINTS.get(event_type)
    if points is None:
        raise ValueError("Unsupported learning reward event.")
    if not isinstance(source_key, str) or not source_key or len(source_key) > 120:
        raise ValueError("Learning reward source key must contain 1 to 120 characters.")
    if not BotUser.objects.filter(pk=user_id).exists():
        return {"created": False, "points": 0, "unlocked": []}

    _, created = LearningPointEvent.objects.get_or_create(
        user_id=user_id,
        event_type=event_type,
        source_key=source_key,
        defaults={"points": points},
    )
    unlocked = _unlock_achievements_sync(user_id)
    return {
        "created": created,
        "points": points if created else 0,
        "unlocked": unlocked,
    }


@transaction.atomic
def evaluate_achievements_sync(user_id: int) -> list[str]:
    """Unlock achievements from authoritative history, including pre-feature history."""
    if not BotUser.objects.filter(pk=user_id).exists():
        return []
    return _unlock_achievements_sync(user_id)


def _points_for_user(user_id: int, since=None) -> int:
    query = LearningPointEvent.objects.filter(user_id=user_id)
    if since is not None:
        query = query.filter(created_at__gte=since)
    value = query.aggregate(total=Sum("points"))["total"]
    return int(value or 0)


def get_achievement_overview_sync(telegram_id: int) -> dict | None:
    user = BotUser.objects.filter(telegram_id=telegram_id).first()
    if user is None:
        return None

    _unlock_achievements_sync(user.pk)
    earned = {
        item.achievement_key: item
        for item in UserAchievement.objects.filter(user_id=user.pk)
    }
    metrics = _achievement_metrics(user.pk)
    achievements = []
    for definition in ACHIEVEMENTS:
        earned_item = earned.get(definition["key"])
        achievements.append({
            **definition,
            "unlocked": earned_item is not None,
            "unlocked_at": earned_item.unlocked_at if earned_item else None,
            "progress": min(metrics[definition["metric"]], definition["threshold"]),
        })

    return {
        "points": _points_for_user(user.pk),
        "unlocked_count": len(earned),
        "total_count": len(ACHIEVEMENTS),
        "achievements": achievements,
    }


def _month_start(now=None):
    local_now = timezone.localtime(now or timezone.now())
    return timezone.make_aware(datetime.combine(local_now.date().replace(day=1), time.min))


def get_leaderboard_sync(telegram_id: int, period: str = "monthly", limit: int = 10) -> dict | None:
    if period not in {"monthly", "all_time"}:
        raise ValueError("Leaderboard period must be monthly or all_time.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise ValueError("Leaderboard limit must be between 1 and 20.")

    user = BotUser.objects.filter(telegram_id=telegram_id).first()
    if user is None:
        return None
    _unlock_achievements_sync(user.pk)

    month_start = _month_start() if period == "monthly" else None
    event_filter = Q(learning_point_events__created_at__gte=month_start) if month_start else Q()
    leaderboard = (
        BotUser.objects.filter(leaderboard_public=True)
        .annotate(
            score=Coalesce(
                Sum("learning_point_events__points", filter=event_filter),
                Value(0),
                output_field=IntegerField(),
            )
        )
        .filter(score__gt=0)
        .order_by("-score", "id")
    )

    entries = []
    for rank, item in enumerate(leaderboard[:limit], start=1):
        name = f"@{item.username}" if item.username else "یادگیرندهٔ ناشناس"
        entries.append({
            "rank": rank,
            "name": name,
            "points": int(item.score),
            "is_self": item.pk == user.pk,
        })

    my_points = _points_for_user(user.pk, since=month_start)
    my_rank = None
    if user.leaderboard_public and my_points > 0:
        my_rank = leaderboard.filter(
            Q(score__gt=my_points) | Q(score=my_points, id__lt=user.pk)
        ).count() + 1

    return {
        "period": period,
        "period_label": "این ماه" if period == "monthly" else "همهٔ زمان‌ها",
        "entries": entries,
        "my_points": my_points,
        "my_rank": my_rank,
        "leaderboard_public": user.leaderboard_public,
        "total_public": leaderboard.count(),
    }


@transaction.atomic
def set_leaderboard_visibility_sync(telegram_id: int, enabled: bool) -> bool | None:
    if not isinstance(enabled, bool):
        raise ValueError("Leaderboard visibility must be a boolean.")
    updated = BotUser.objects.filter(telegram_id=telegram_id).update(
        leaderboard_public=enabled,
        updated_at=timezone.now(),
    )
    if not updated:
        return None
    return enabled
