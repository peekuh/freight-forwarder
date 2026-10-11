from copy import deepcopy
from datetime import timedelta
from decimal import Decimal

from django.db import migrations, models


LEGACY_ORIGIN = "Singapore"
LEGACY_DESTINATION = "Rotterdam"


def backfill_lanes(apps, schema_editor):
    alias = schema_editor.connection.alias
    World = apps.get_model("freight", "World")
    Container = apps.get_model("freight", "ContainerDeparture")
    Inquiry = apps.get_model("freight", "Inquiry")
    Quote = apps.get_model("freight", "Quote")
    Booking = apps.get_model("freight", "Booking")
    Receipt = apps.get_model("freight", "CommandReceipt")
    Event = apps.get_model("freight", "Event")
    # This migration enriches existing facts; never reset the live clock, run or ledger.
    worlds = list(World.objects.using(alias).select_for_update())
    Container.objects.using(alias).filter(route="R1").update(origin=LEGACY_ORIGIN, destination=LEGACY_DESTINATION)
    Inquiry.objects.using(alias).filter(route="R1").update(origin=LEGACY_ORIGIN, destination=LEGACY_DESTINATION)
    for quote in Quote.objects.using(alias).select_related("container").iterator():
        terms = deepcopy(quote.terms)
        if terms.get("route") == "R1":
            origin, destination = LEGACY_ORIGIN, LEGACY_DESTINATION
        else:
            origin, destination = quote.container.origin, quote.container.destination
        terms.setdefault("origin", origin)
        terms.setdefault("destination", destination)
        quote.terms = terms
        quote.save(using=alias, update_fields=["terms"])
        for booking in Booking.objects.using(alias).filter(quote_id=quote.id):
            provenance = deepcopy(booking.provenance)
            if "terms" in provenance:
                historical_terms = provenance["terms"]
                historical_terms.setdefault("origin", terms["origin"])
                historical_terms.setdefault("destination", terms["destination"])
                booking.provenance = provenance
                booking.save(using=alias, update_fields=["provenance"])
        for receipt in Receipt.objects.using(alias).filter(operation="quote.send", result__id=quote.id):
            result = deepcopy(receipt.result)
            result["origin"] = terms["origin"]
            result["destination"] = terms["destination"]
            result["terms"] = terms
            receipt.result = result
            receipt.save(using=alias, update_fields=["result"])
    for world in worlds:
        base = world.now.replace(hour=9, minute=0, second=0, microsecond=0)
        if world.now >= base.replace(hour=16):
            base += timedelta(days=1)
        original = Container.objects.using(alias).filter(run_id=world.run_id, id="C1").first()
        if original:
            base = max(base, original.cutoff_at.replace(hour=9, minute=0, second=0, microsecond=0))
        added = []
        for container_id, route, origin, destination in (
            ("C3", "R2", "Mumbai", "Dubai"),
            ("C4", "R3", "Shanghai", "Hamburg"),
        ):
            _, created = Container.objects.using(alias).get_or_create(
                id=container_id,
                defaults={
                    "run_id": world.run_id, "route": route, "origin": origin, "destination": destination,
                    "capacity": Decimal("30"), "cutoff_at": base.replace(hour=16),
                    "departure_at": (base + timedelta(days=1)).replace(hour=6),
                    "arrival_at": (base + timedelta(days=6)).replace(hour=12),
                    "committed_transport_minor": 150000,
                },
            )
            if created:
                added.append(container_id)
        config = deepcopy(world.provider_config)
        legacy_profile = config.pop("demandProfile", {})
        legacy_profile.pop("route", None)
        profiles = config.setdefault("demandProfiles", {})
        if legacy_profile:
            profiles.setdefault("R1", legacy_profile)
        for route in ("R2", "R3"):
            profiles.setdefault(route, {
                "eligibleEnquiriesPerHour": 2, "typicalVolume": 4,
                "typicalContributionRangeMinor": [15000, 35000], "historicalConversionRate": 0.65,
                "asOf": (world.now - timedelta(days=1)).isoformat(),
                "source": "seeded generic historical demand estimate for this lane; not scripted future arrivals",
            })
        world.provider_config = config
        world.revision += 1
        world.allocation_revision += 1
        world.review_required = True
        world.save(using=alias, update_fields=["provider_config", "revision", "allocation_revision", "review_required"])
        Event.objects.using(alias).create(
            run_id=world.run_id, kind="world.routes_updated",
            payload={"containerIds": added, "source": "data-preserving lane migration"},
        )


class Migration(migrations.Migration):
    dependencies = [("freight", "0001_initial")]

    operations = [
        migrations.AddField(model_name="inquiry", name="origin", field=models.CharField(blank=True, default="", max_length=120), preserve_default=False),
        migrations.AddField(model_name="inquiry", name="destination", field=models.CharField(blank=True, default="", max_length=120), preserve_default=False),
        migrations.AddField(model_name="containerdeparture", name="origin", field=models.CharField(default="", max_length=120), preserve_default=False),
        migrations.AddField(model_name="containerdeparture", name="destination", field=models.CharField(default="", max_length=120), preserve_default=False),
        migrations.AlterField(model_name="containerdeparture", name="route", field=models.CharField(max_length=120)),
        migrations.RunPython(backfill_lanes, migrations.RunPython.noop),
        migrations.RemoveField(model_name="inquiry", name="route"),
    ]
