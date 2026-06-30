from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('operations', '0012_trip_job_no'),
    ]

    operations = [
        # Trip indexes
        migrations.AddIndex(
            model_name='trip',
            index=models.Index(fields=['date'], name='trip_date_idx'),
        ),
        migrations.AddIndex(
            model_name='trip',
            index=models.Index(fields=['offloading_date'], name='trip_offloading_idx'),
        ),
        migrations.AddIndex(
            model_name='trip',
            index=models.Index(fields=['status'], name='trip_status_idx'),
        ),
        # SubcontractorTrip indexes
        migrations.AddIndex(
            model_name='subcontractortrip',
            index=models.Index(fields=['date'], name='subcontrip_date_idx'),
        ),
        migrations.AddIndex(
            model_name='subcontractortrip',
            index=models.Index(fields=['offloading_date'], name='subcontrip_offloading_idx'),
        ),
        migrations.AddIndex(
            model_name='subcontractortrip',
            index=models.Index(fields=['status'], name='subcontrip_status_idx'),
        ),
        # DriverAttendance indexes
        migrations.AddIndex(
            model_name='driverattendance',
            index=models.Index(fields=['date'], name='attendance_date_idx'),
        ),
        migrations.AddIndex(
            model_name='driverattendance',
            index=models.Index(fields=['status'], name='attendance_status_idx'),
        ),
    ]
