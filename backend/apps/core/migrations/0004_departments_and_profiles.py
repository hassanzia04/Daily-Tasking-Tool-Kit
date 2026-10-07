from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def seed(apps, schema_editor):
    """General Transport owns everything that exists today. Superusers become
    HOD, everyone else Operations — all with every department, so nothing
    changes for current users."""
    Department = apps.get_model('core', 'Department')
    UserProfile = apps.get_model('core', 'UserProfile')
    User = apps.get_model(*settings.AUTH_USER_MODEL.split('.'))

    Department.objects.get_or_create(
        name='General Transport',
        defaults={'logs_operations': True, 'is_default': True},
    )
    for user in User.objects.all():
        UserProfile.objects.get_or_create(
            user=user,
            defaults={
                'role': 'hod' if user.is_superuser else 'operations',
                'all_departments': True,
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('core', '0003_reportconfig_enabled'),
    ]

    operations = [
        migrations.CreateModel(
            name='Department',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=100, unique=True)),
                ('logs_operations', models.BooleanField(default=False, help_text='Drivers and vehicles appear in trips, attendance, maintenance and operations reports')),
                ('opal_only', models.BooleanField(default=False, help_text='Hold every driver and vehicle in this department to the OPAL document set')),
                ('is_default', models.BooleanField(default=False, help_text='Used for new drivers/vehicles when no department is given (e.g. CSV uploads)')),
                ('alert_recipients', models.TextField(blank=True, default='', help_text="Comma-separated emails for this department's document expiry digest")),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'ordering': ['name'],
            },
        ),
        migrations.CreateModel(
            name='UserProfile',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('role', models.CharField(choices=[('hod', 'HOD'), ('management', 'Management'), ('operations', 'Operations')], default='operations', max_length=20)),
                ('all_departments', models.BooleanField(default=True, help_text='Sees every department; otherwise only the ones listed')),
                ('departments', models.ManyToManyField(blank=True, related_name='users', to='core.department')),
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='profile', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
