from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="AgentSession",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("run_id", models.UUIDField(db_index=True)),
                ("kind", models.CharField(choices=[("inquiry", "Enquiry handler"), ("orchestrator", "Allocator")], max_length=20)),
                ("inquiry_id", models.CharField(blank=True, max_length=100, null=True)),
                ("status", models.CharField(choices=[("idle", "Idle"), ("working", "Working"), ("waiting", "Waiting for evidence or an event"), ("error", "Error"), ("cancelled", "Previous run")], default="idle", max_length=20)),
                ("waiting_reason", models.TextField(blank=True)),
                ("last_error", models.TextField(blank=True)),
                ("heartbeat_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={"constraints": [
                models.UniqueConstraint(condition=models.Q(kind="inquiry"), fields=("run_id", "inquiry_id"), name="unique_inquiry_session"),
                models.UniqueConstraint(condition=models.Q(kind="orchestrator"), fields=("run_id",), name="unique_allocator_session"),
                models.CheckConstraint(condition=(models.Q(kind="inquiry", inquiry_id__isnull=False) | models.Q(kind="orchestrator", inquiry_id__isnull=True)), name="valid_session_identity"),
            ]},
        ),
        migrations.CreateModel(
            name="WorkItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("event_id", models.BigIntegerField(blank=True, null=True)),
                ("payload", models.JSONField(default=dict)),
                ("status", models.CharField(choices=[("queued", "Queued"), ("running", "Running"), ("done", "Delivered"), ("error", "Failed"), ("cancelled", "Previous run")], db_index=True, default="queued", max_length=20)),
                ("deduplication_key", models.CharField(max_length=255, unique=True)),
                ("session", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="work_items", to="orchestration.agentsession")),
            ],
            options={"ordering": ["id"], "indexes": [models.Index(fields=["session", "status", "id"], name="runtime_inbox_idx")]},
        ),
    ]
