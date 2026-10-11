from django.core.management.base import BaseCommand

from freight.seed import seed_demo
from freight.services import SCENARIOS


class Command(BaseCommand):
    help = "Initialize/reset the historical freight ledger, without synthetic agent replies."

    def add_arguments(self, parser):
        parser.add_argument("--scenario", choices=SCENARIOS, default="competition")
        parser.add_argument("--if-empty", action="store_true", help="Keep an existing demo run unchanged.")

    def handle(self, *args, **options):
        world, changed = seed_demo(options["scenario"], options["if_empty"])
        action = "Seeded" if changed else "Preserved"
        self.stdout.write(self.style.SUCCESS(f"{action} {world.scenario_id}; run {world.run_id}; simulation time {world.now.isoformat()}."))
