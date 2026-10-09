import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0005_scheduled_emails'),
        ('operations', '0002_workshop_maintenance_remarks_alter_maintenance_type_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='department',
            name='preventive_maintenance',
            field=models.BooleanField(default=False, help_text='Trucks in this department appear in the preventive maintenance plan'),
        ),
        migrations.AlterField(
            model_name='userprofile',
            name='role',
            field=models.CharField(choices=[('hod', 'HOD'), ('management', 'Management'), ('operations', 'Operations'), ('workshop', 'Outsourced Maintenance')], default='operations', max_length=20),
        ),
        migrations.AddField(
            model_name='userprofile',
            name='workshop',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='users', to='operations.workshop'),
        ),
    ]
