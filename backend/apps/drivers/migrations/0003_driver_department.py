from django.db import migrations, models
import django.db.models.deletion


def assign_general_transport(apps, schema_editor):
    """Every existing driver starts in General Transport with an open-ended
    history row (no start date), so past reports are unchanged."""
    Department = apps.get_model('core', 'Department')
    Driver = apps.get_model('drivers', 'Driver')
    Assignment = apps.get_model('drivers', 'DriverDepartmentAssignment')

    general = Department.objects.get(name='General Transport')
    Driver.objects.update(department=general)
    Assignment.objects.bulk_create([
        Assignment(driver_id=did, department=general)
        for did in Driver.objects.values_list('id', flat=True)
    ])


class Migration(migrations.Migration):

    dependencies = [
        ('auth', '0012_alter_user_first_name_max_length'),
        ('core', '0004_departments_and_profiles'),
        ('drivers', '0002_add_driver_leave'),
    ]

    operations = [
        migrations.AddField(
            model_name='driver',
            name='department',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='drivers', to='core.department'),
        ),
        migrations.CreateModel(
            name='DriverDepartmentAssignment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('start_date', models.DateField(blank=True, help_text='Blank = since before department tracking began', null=True)),
                ('end_date', models.DateField(blank=True, help_text='Blank = current department', null=True)),
                ('remarks', models.TextField(blank=True, default='')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('department', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='driver_assignments', to='core.department')),
                ('driver', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='department_assignments', to='drivers.driver')),
                ('transferred_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='auth.user')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.RunPython(assign_general_transport, migrations.RunPython.noop),
    ]
