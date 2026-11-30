from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bot", "0012_submissionsclaim"),
    ]

    operations = [
        migrations.AddField(
            model_name="botuser",
            name="adaptive_difficulty",
            field=models.CharField(
                choices=[("easy", "Easy"), ("medium", "Medium"), ("hard", "Hard")],
                default="medium",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="botuser",
            name="adaptive_difficulty_updated_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="dailychallenge",
            name="difficulty",
            field=models.CharField(
                choices=[("easy", "Easy"), ("medium", "Medium"), ("hard", "Hard")],
                default="medium",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="dailychallenge",
            name="failed_submission_count",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="dailychallenge",
            name="adaptive_score",
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="dailychallenge",
            name="adaptive_evaluated_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]