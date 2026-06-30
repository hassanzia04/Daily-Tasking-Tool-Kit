from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('operations', '0010_alter_driverattendance_status'),
    ]

    operations = [
        migrations.AddField(
            model_name='trip',
            name='offloading_date',
            field=models.DateField(blank=True, help_text='Date the trip was marked as delivered', null=True),
        ),
        migrations.AddField(
            model_name='subcontractortrip',
            name='offloading_date',
            field=models.DateField(blank=True, help_text='Date the trip was marked as delivered', null=True),
        ),
    ]
