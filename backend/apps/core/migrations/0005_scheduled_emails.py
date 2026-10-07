from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0004_departments_and_profiles'),
    ]

    operations = [
        migrations.AddField(model_name='reportconfig', name='last_sent_on',
                            field=models.DateField(blank=True, null=True)),
        migrations.AddField(model_name='reportconfig', name='last_attempt_at',
                            field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='reportconfig', name='last_error',
                            field=models.TextField(blank=True, default='')),
        migrations.AddField(model_name='reportconfig', name='digest_enabled',
                            field=models.BooleanField(default=True)),
        migrations.AddField(model_name='reportconfig', name='digest_hour',
                            field=models.PositiveSmallIntegerField(default=10)),
        migrations.AddField(model_name='reportconfig', name='digest_minute',
                            field=models.PositiveSmallIntegerField(default=0)),
        migrations.AddField(model_name='reportconfig', name='digest_last_sent_on',
                            field=models.DateField(blank=True, null=True)),
        migrations.AddField(model_name='reportconfig', name='digest_last_attempt_at',
                            field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='reportconfig', name='digest_last_error',
                            field=models.TextField(blank=True, default='')),
    ]
