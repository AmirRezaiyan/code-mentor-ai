from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify
import uuid

DIFFICULTY_CHOICES = [
    ("easy", "Easy"),
    ("medium", "Medium"),
    ("hard", "Hard"),
]


class BotUser(models.Model):
    telegram_id = models.BigIntegerField(unique=True)
    username = models.CharField(max_length=150, null=True, blank=True)

    primary_language = models.CharField(max_length=100, null=True, blank=True)
    EXPERIENCE_CHOICES = [
        ("junior", "Junior"),
        ("mid", "Mid"),
        ("senior", "Senior"),
    ]
    experience_level = models.CharField(max_length=10, choices=EXPERIENCE_CHOICES, null=True, blank=True)
    goal = models.CharField(max_length=300, null=True, blank=True)
    adaptive_difficulty = models.CharField(max_length=10, choices=DIFFICULTY_CHOICES, default="medium")
    adaptive_difficulty_updated_at = models.DateTimeField(null=True, blank=True)

    debug_mode = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.telegram_id} ({self.username})"


class ChallengeAttempt(models.Model):
    user = models.ForeignKey(BotUser, on_delete=models.CASCADE)
    score = models.IntegerField(null=True)
    ai_feedback = models.JSONField(null=True)
    challenge_key = models.CharField(max_length=100, null=True, blank=True)
    date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ("user", "date") 

    def streak_count(self):
        from datetime import timedelta
        count = 1
        current_date = self.date
        while ChallengeAttempt.objects.filter(user=self.user, date=current_date - timedelta(days=1)).exists():
            count += 1
            current_date -= timedelta(days=1)
        return count
    
    
    
class SubmissionClaim(models.Model):
    user = models.ForeignKey(BotUser, on_delete=models.CASCADE)
    date = models.DateField()
    claim_token = models.UUIDField(default=uuid.uuid4, editable=False)
    claimed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("user", "date"), name="unique_submission_claim_per_user_date"),
        ]


class DailyChallenge(models.Model):
    user = models.ForeignKey("bot.BotUser", on_delete=models.CASCADE, related_name="daily_challenges")
    challenge_key = models.CharField(max_length=255, null=True, blank=True, db_index=True)
    title = models.CharField(max_length=400)
    description = models.TextField(null=True, blank=True)
    hint = models.CharField(max_length=500, null=True, blank=True)
    difficulty = models.CharField(max_length=10, choices=DIFFICULTY_CHOICES, default="medium")
    failed_submission_count = models.PositiveIntegerField(default=0)
    adaptive_score = models.FloatField(null=True, blank=True)
    adaptive_evaluated_at = models.DateTimeField(null=True, blank=True)

    date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "date")
        indexes = [
            models.Index(fields=["user", "date"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(adaptive_score__isnull=True, adaptive_evaluated_at__isnull=True)
                    | Q(adaptive_score__isnull=False, adaptive_evaluated_at__isnull=False)
                ),
                name="dailychallenge_adaptive_eval_complete",
            ),
        ]


class ProcessedSubmissionEvent(models.Model):
    challenge = models.ForeignKey(DailyChallenge, on_delete=models.CASCADE, related_name="submission_events")
    chat_id = models.BigIntegerField()
    message_id = models.BigIntegerField()
    was_successful = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("chat_id", "message_id"),
                name="uniq_telegram_chat_message",
            ),
        ]
        
        
class CodeFeedback(models.Model):
    user = models.ForeignKey(BotUser, on_delete=models.CASCADE)
    challenge = models.ForeignKey(DailyChallenge, on_delete=models.CASCADE)
    score = models.FloatField(null=True, blank=True)
    strengths = models.TextField(blank=True)
    weaknesses = models.TextField(blank=True)
    suggestions = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)