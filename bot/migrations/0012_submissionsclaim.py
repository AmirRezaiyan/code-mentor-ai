import django.db.models.deletion
import django.utils.timezone
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bot", "0011_botuser_debug_mode_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="SubmissionClaim",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("date", models.DateField()),
                ("claim_token", models.UUIDField(default=uuid.uuid4, editable=False)),
                ("claimed_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="bot.botuser")),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(fields=("user", "date"), name="unique_submission_claim_per_user_date"),
                ],
            },
        ),
    ]
