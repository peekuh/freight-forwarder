from django.db import migrations


def migrate_restrictions(apps, schema_editor):
    alias = schema_editor.connection.alias
    World = apps.get_model("freight", "World")
    Event = apps.get_model("freight", "Event")
    for world in World.objects.using(alias).all():
        previous = world.policy or {}
        restrictions = [
            {key: value for key, value in entry.items() if key in {"inquiryId", "containerId", "action", "reason", "revisitAt"}}
            for entry in previous.get("decisions", [])
            if entry.get("action") in ("wait", "needs_evidence")
        ]
        restrictions.sort(key=lambda entry: (entry["inquiryId"], entry.get("containerId") or ""))
        world.policy = {
            "restrictions": restrictions,
            "reviewedAllocationRevision": previous.get("reviewedAllocationRevision"),
            "summary": previous.get("summary", ""),
        }
        world.revision += 1
        world.allocation_revision += 1
        world.save(using=alias, update_fields=["policy", "revision", "allocation_revision"])
        Event.objects.using(alias).create(
            run_id=world.run_id,
            kind="world.policy_migrated",
            payload={
                "source": "sparse-restrictions migration",
                "revision": world.revision,
                "allocationRevision": world.allocation_revision,
                "at": world.now.isoformat(),
                "restrictionCount": len(restrictions),
            },
        )


class Migration(migrations.Migration):
    dependencies = [("freight", "0002_data_driven_lanes")]

    operations = [
        migrations.RunPython(migrate_restrictions, migrations.RunPython.noop),
        migrations.RemoveField(model_name="world", name="review_required"),
    ]
