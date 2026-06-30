from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='ReportConfig',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('recipients', models.TextField(blank=True, default='', help_text='Comma-separated list of recipient email addresses')),
                ('send_hour', models.PositiveSmallIntegerField(default=7, help_text='Hour (0-23, server local time) to send the daily report')),
                ('send_minute', models.PositiveSmallIntegerField(default=0, help_text='Minute (0-59) to send the daily report')),
            ],
            options={
                'verbose_name': 'Report Configuration',
            },
        ),
    ]
