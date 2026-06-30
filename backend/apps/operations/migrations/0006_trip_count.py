from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('operations', '0005_driverattendance'),
    ]

    operations = [
        migrations.AddField(
            model_name='trip',
            name='count',
            field=models.PositiveIntegerField(
                default=1,
                help_text='Number of trips completed (default 1; use >1 for short multi-run trips)',
            ),
        ),
    ]
