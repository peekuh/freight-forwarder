import signal
from threading import Event

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from freight import services
from freight.models import World
from orchestration.models import AgentSession
from orchestration.runtime import session_for
from orchestration.worker import run_worker, safe_error


class Command(BaseCommand):
    help = "Run durable concurrent LangGraph enquiry handlers and the allocation orchestrator."

    def add_arguments(self, parser):
        parser.add_argument("--concurrency", type=int, default=getattr(settings, "AGENT_MAX_CONCURRENCY", 4))
        parser.add_argument("--retry-errors", action="store_true", help="Explicitly resume failed native checkpoints, in addition to interrupted/queued work.")

    def handle(self, *args, **options):
        if options["concurrency"] < 2:
            raise CommandError("Use at least two concurrent slots so an enquiry and the orchestrator can run independently.")
        stop = Event()
        previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
        for sig in previous:
            signal.signal(sig, lambda *_: stop.set())
        try:
            if not getattr(settings, "OPENAI_API_KEY", ""):
                raise RuntimeError("OPENAI_API_KEY is not configured. Set it in the project-root .env; no fallback agents are available.")
            self.stdout.write("Starting native LangGraph worker with PostgreSQL checkpoints.")
            run_worker(stop, max_concurrency=options["concurrency"], retry_errors=options["retry_errors"])
        except Exception as error:
            message = safe_error(error)
            # A second process must not overwrite the live process's heartbeat/status.
            if "Another run_agents dispatcher" not in message:
                with transaction.atomic():
                    world = World.objects.select_for_update().filter(pk=1).first()
                    if world:
                        session = session_for(world.run_id)
                        AgentSession.objects.filter(pk=session.pk).update(
                            status="error", last_error=message, heartbeat_at=None, updated_at=timezone.now(),
                        )
                        services.record_progress(run_id=world.run_id, inquiry_id=None, title="Agent worker error", detail=message)
            raise CommandError(message) from None
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
