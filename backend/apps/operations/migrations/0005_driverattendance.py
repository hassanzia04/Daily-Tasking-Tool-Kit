from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('drivers', '0001_initial'),
        ('operations', '0004_alter_trip_trailer_nullable'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='DriverAttendance',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('date', models.DateField()),
                ('status', models.CharField(
                    choices=[
                        ('absent', 'Absent'),
                        ('sick_leave', 'Sick Leave'),
                        ('unfit', 'Unfit for Work'),
                        ('resigned', 'Resigned'),
                        ('terminated', 'Terminated'),
                        ('night_duty', 'Night Duty'),
                        ('shift_change', 'Shift Change'),
                        ('training', 'Training'),
                        ('other', 'Other'),
                    ],
                    max_length=20,
                )),
                ('remarks', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('driver', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='attendance_records',
                    to='drivers.driver',
                )),
                ('logged_by', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='attendance_logged',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                'verbose_name_plural': 'Driver Attendance Records',
                'ordering': ['date', 'driver__full_name'],
            },
        ),
        migrations.AddConstraint(
            model_name='driverattendance',
            constraint=models.UniqueConstraint(fields=['driver', 'date'], name='unique_driver_date_attendance'),
        ),
    ]
