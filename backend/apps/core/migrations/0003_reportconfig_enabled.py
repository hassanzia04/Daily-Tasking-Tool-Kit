from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0002_reportconfig'),
    ]

    operations = [
        migrations.AddField(
            model_name='reportconfig',
            name='enabled',
            field=models.BooleanField(default=True, help_text='Whether the automated daily report cron job should send emails'),
        ),
    ]
