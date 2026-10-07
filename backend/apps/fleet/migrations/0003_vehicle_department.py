from django.db import migrations, models
import django.db.models.deletion


def assign_general_transport(apps, schema_editor):
    """Every existing vehicle starts in General Transport with an open-ended
    history row (no start date), so past reports are unchanged."""
    Department = apps.get_model('core', 'Department')
    Vehicle = apps.get_model('fleet', 'Vehicle')
    Assignment = apps.get_model('fleet', 'VehicleDepartmentAssignment')

    general = Department.objects.get(name='General Transport')
    Vehicle.objects.update(department=general)
    Assignment.objects.bulk_create([
        Assignment(vehicle_id=vid, department=general)
        for vid in Vehicle.objects.values_list('id', flat=True)
    ])


class Migration(migrations.Migration):

    dependencies = [
        ('auth', '0012_alter_user_first_name_max_length'),
        ('core', '0004_departments_and_profiles'),
        ('fleet', '0002_alter_vehiclemake_options_vehiclemake_vehicle_type_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='vehicle',
            name='department',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='vehicles', to='core.department'),
        ),
        migrations.CreateModel(
            name='VehicleDepartmentAssignment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('start_date', models.DateField(blank=True, help_text='Blank = since before department tracking began', null=True)),
                ('end_date', models.DateField(blank=True, help_text='Blank = current department', null=True)),
                ('remarks', models.TextField(blank=True, default='')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('department', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='vehicle_assignments', to='core.department')),
                ('transferred_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='auth.user')),
                ('vehicle', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='department_assignments', to='fleet.vehicle')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.RunPython(assign_general_transport, migrations.RunPython.noop),
    ]
