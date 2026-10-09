from django.db import migrations


def seed(apps, schema_editor):
    """The plan from the Services Tracking Sheet as the default for every make:
    1st free service at 5,000 km, then every 20,000 km, hub greasing every
    100,000 km. Editable per make in the plan settings."""
    ServicePlan = apps.get_model('preventive', 'ServicePlan')
    ServiceTask = apps.get_model('preventive', 'ServiceTask')
    PreventiveSettings = apps.get_model('preventive', 'PreventiveSettings')

    PreventiveSettings.objects.get_or_create(pk=1)
    if not ServicePlan.objects.filter(make__isnull=True).exists():
        plan = ServicePlan.objects.create(first_service_km=5000, interval_km=20000)
        ServiceTask.objects.create(plan=plan, name='Hub Greasing', at_km=100000, repeat=True)


class Migration(migrations.Migration):

    dependencies = [
        ('preventive', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
