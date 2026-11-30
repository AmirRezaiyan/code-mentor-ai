from datetime import datetime, timedelta
from typing import Iterable


DIFFICULTY_LEVELS = ("easy", "medium", "hard")


def score_challenge_result(solved: bool, evaluated_submissions: int) -> float:
    """Score a challenge outcome, discounting successes that needed retries."""
    if not solved:
        return 0.0
    return 1.0 / max(1, evaluated_submissions)


def choose_difficulty_adjustment(
    current: str,
    recent_scores: Iterable[float],
    *,
    window_size: int,
    minimum_evaluations: int,
    increase_threshold: float,
    decrease_threshold: float,
) -> str | None:
    """Return the next level when recent evidence justifies a single-step change."""
    if current not in DIFFICULTY_LEVELS:
        current = "medium"

    scores = list(recent_scores)[:window_size]
    if window_size < 1 or minimum_evaluations < 1 or len(scores) < minimum_evaluations:
        return None

    average = sum(scores) / len(scores)
    level_index = DIFFICULTY_LEVELS.index(current)
    if average >= increase_threshold and level_index < len(DIFFICULTY_LEVELS) - 1:
        return DIFFICULTY_LEVELS[level_index + 1]
    if average <= decrease_threshold and level_index > 0:
        return DIFFICULTY_LEVELS[level_index - 1]
    return None


def adjustment_cooldown_elapsed(
    last_adjusted_at: datetime | None,
    now: datetime,
    cooldown_days: int,
) -> bool:
    if last_adjusted_at is None:
        return True
    return now - last_adjusted_at >= timedelta(days=cooldown_days)


def get_recent_evaluation_scores(user_id: int, difficulty: str, now: datetime | None = None) -> list[float]:
    from django.conf import settings
    from django.utils import timezone

    from bot.models import DailyChallenge

    now = now or timezone.now()
    return list(
        DailyChallenge.objects.filter(
            user_id=user_id,
            difficulty=difficulty,
            adaptive_evaluated_at__gte=now - timedelta(days=settings.ADAPTIVE_DIFFICULTY_HISTORY_DAYS),
            adaptive_score__isnull=False,
            adaptive_score__gte=0,
            adaptive_score__lte=1,
        )
        .order_by("-adaptive_evaluated_at", "-id")
        .values_list("adaptive_score", flat=True)[: settings.ADAPTIVE_DIFFICULTY_WINDOW]
    )


def apply_challenge_evaluation(
    user_id: int,
    challenge,
    *,
    solved: bool,
    evaluated_submissions: int,
    now: datetime | None = None,
) -> str | None:
    """Persist one challenge evaluation and apply any justified level change.

    The caller must run this inside the transaction that finalizes the outcome.
    """
    from django.conf import settings
    from django.utils import timezone

    from bot.models import BotUser

    now = now or timezone.now()
    if challenge.adaptive_evaluated_at is not None:
        if solved and challenge.adaptive_score != score_challenge_result(solved, evaluated_submissions):
            challenge.adaptive_score = score_challenge_result(solved, evaluated_submissions)
            challenge.adaptive_evaluated_at = now
            challenge.save(update_fields=("adaptive_score", "adaptive_evaluated_at"))
        return None

    challenge.adaptive_score = score_challenge_result(solved, evaluated_submissions)
    challenge.adaptive_evaluated_at = now
    challenge.save(update_fields=("adaptive_score", "adaptive_evaluated_at"))

    user = BotUser.objects.select_for_update().get(pk=user_id)
    if challenge.difficulty != user.adaptive_difficulty:
        return None

    recent_scores = get_recent_evaluation_scores(user_id, challenge.difficulty, now)
    if not adjustment_cooldown_elapsed(
        user.adaptive_difficulty_updated_at,
        now,
        settings.ADAPTIVE_DIFFICULTY_COOLDOWN_DAYS,
    ):
        return None

    next_difficulty = choose_difficulty_adjustment(
        user.adaptive_difficulty,
        recent_scores,
        window_size=settings.ADAPTIVE_DIFFICULTY_WINDOW,
        minimum_evaluations=settings.ADAPTIVE_DIFFICULTY_MIN_EVALUATIONS,
        increase_threshold=settings.ADAPTIVE_DIFFICULTY_INCREASE_THRESHOLD,
        decrease_threshold=settings.ADAPTIVE_DIFFICULTY_DECREASE_THRESHOLD,
    )
    if next_difficulty is None:
        return None

    previous_difficulty = user.adaptive_difficulty
    user.adaptive_difficulty = next_difficulty
    user.adaptive_difficulty_updated_at = now
    user.save(update_fields=("adaptive_difficulty", "adaptive_difficulty_updated_at", "updated_at"))
    return "increased" if DIFFICULTY_LEVELS.index(next_difficulty) > DIFFICULTY_LEVELS.index(previous_difficulty) else "decreased"