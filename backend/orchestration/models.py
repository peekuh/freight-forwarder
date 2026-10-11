from django.db import models
from django.db.models import Q

from core.models import TimestampedModel


class AgentSession(TimestampedModel):
    class Kind(models.TextChoices):
        INQUIRY = "inquiry", "Enquiry handler"
        ORCHESTRATOR = "orchestrator", "Allocator"

    class Status(models.TextChoices):
        IDLE = "idle", "Idle"
        WORKING = "working", "Working"
        WAITING = "waiting", "Waiting for evidence or an event"
        ERROR = "error", "Error"
        CANCELLED = "cancelled", "Previous run"

    run_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    inquiry_id = models.CharField(max_length=100, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.IDLE)
    waiting_reason = models.TextField(blank=True)
    last_error = models.TextField(blank=True)
    heartbeat_at = models.DateTimeField(null=True, blank=True)

    @property
    def thread_id(self):
        return f"{self.run_id}:{self.kind}:{self.inquiry_id or 'global'}"

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["run_id", "inquiry_id"], condition=Q(kind="inquiry"), name="unique_inquiry_session"),
            models.UniqueConstraint(fields=["run_id"], condition=Q(kind="orchestrator"), name="unique_allocator_session"),
            models.CheckConstraint(condition=(Q(kind="inquiry", inquiry_id__isnull=False) | Q(kind="orchestrator", inquiry_id__isnull=True)), name="valid_session_identity"),
        ]


class WorkItem(TimestampedModel):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        DONE = "done", "Delivered"
        ERROR = "error", "Failed"
        CANCELLED = "cancelled", "Previous run"

    session = models.ForeignKey(AgentSession, on_delete=models.CASCADE, related_name="work_items")
    event_id = models.BigIntegerField(null=True, blank=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED, db_index=True)
    deduplication_key = models.CharField(max_length=255, unique=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["session", "status", "id"], name="runtime_inbox_idx")]
