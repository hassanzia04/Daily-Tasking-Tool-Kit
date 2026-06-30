from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('operations', '0006_trip_count'),
        ('projects', '__first__'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Subcontractor',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('subcontractor_id', models.CharField(blank=True, max_length=50, unique=True)),
                ('name', models.CharField(max_length=200, unique=True)),
                ('onboarding_date', models.DateField()),
                ('opal_certified', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'ordering': ['name'],
            },
        ),
        migrations.CreateModel(
            name='SubcontractorTrip',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('trip_no', models.CharField(editable=False, max_length=30, unique=True)),
                ('date', models.DateField()),
                ('revenue', models.DecimalField(
                    decimal_places=2,
                    help_text='Snapshot of route revenue at time of logging',
                    max_digits=10,
                )),
                ('count', models.PositiveIntegerField(default=1)),
                ('status', models.CharField(
                    choices=[
                        ('enroute', 'Enroute'),
                        ('loading', 'Loading'),
                        ('delivery', 'Delivery'),
                    ],
                    max_length=20,
                )),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('subcontractor', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='trips',
                    to='operations.subcontractor',
                )),
                ('project', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='subcon_trips',
                    to='projects.project',
                )),
                ('route', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='subcon_trips',
                    to='projects.route',
                )),
                ('logged_by', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='subcon_trips_logged',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                'ordering': ['-date', 'trip_no'],
            },
        ),
    ]
