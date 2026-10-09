import django.db.models.deletion
from django.db import migrations, models


def assign_existing(apps, schema_editor):
    """Every subcontractor trip so far was logged for the department that runs
    operations today — the default one, or else the first that logs operations."""
    Department = apps.get_model('core', 'Department')
    SubcontractorTrip = apps.get_model('operations', 'SubcontractorTrip')
    if not SubcontractorTrip.objects.exists():
        return
    department = (Department.objects.filter(is_default=True, logs_operations=True).first()
                  or Department.objects.filter(logs_operations=True).order_by('id').first()
                  or Department.objects.order_by('id').first())
    SubcontractorTrip.objects.filter(department__isnull=True).update(department=department)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0006_preventive_maintenance_access'),
        ('operations', '0014_trip_compliance_fields'),
    ]

    operations = [
        migrations.AddField(
            model_name='subcontractortrip',
            name='department',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name='subcon_trips', to='core.department'),
        ),
        migrations.RunPython(assign_existing, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='subcontractortrip',
            name='department',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                    related_name='subcon_trips', to='core.department'),
        ),
    ]
