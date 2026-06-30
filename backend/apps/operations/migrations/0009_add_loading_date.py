from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('operations', '0008_remove_driverattendance_unique_driver_date_attendance_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='trip',
            name='loading_date',
            field=models.DateField(blank=True, help_text='Date this trip first entered loading status', null=True),
        ),
        migrations.AddField(
            model_name='subcontractortrip',
            name='loading_date',
            field=models.DateField(blank=True, help_text='Date this trip first entered loading status', null=True),
        ),
    ]
