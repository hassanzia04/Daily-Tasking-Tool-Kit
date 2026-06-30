from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('operations', '0011_add_offloading_date'),
    ]

    operations = [
        migrations.AddField(
            model_name='trip',
            name='job_no',
            field=models.CharField(blank=True, default='', help_text='Customer/project job reference number', max_length=50),
        ),
    ]
