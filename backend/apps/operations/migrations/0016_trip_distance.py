from django.db import migrations, models


class Migration(migrations.Migration):
    """Adds the distance fixed on delivery. Existing trips are left blank on
    purpose: reports keep using their route's distance, so nothing changes."""

    dependencies = [
        ('operations', '0015_subcontractortrip_department'),
    ]

    operations = [
        migrations.AddField(
            model_name='trip',
            name='distance',
            field=models.DecimalField(
                blank=True, decimal_places=2, max_digits=8, null=True,
                help_text='Route distance (km), fixed when the trip is delivered. '
                          'Blank on trips delivered before this was recorded — reports use the route distance.'),
        ),
        migrations.AlterField(
            model_name='trip',
            name='revenue',
            field=models.DecimalField(
                decimal_places=2, max_digits=10,
                help_text='Route revenue, fixed when the trip is delivered'),
        ),
        migrations.AlterField(
            model_name='subcontractortrip',
            name='revenue',
            field=models.DecimalField(
                decimal_places=2, max_digits=10,
                help_text='Route revenue, fixed when the trip is delivered'),
        ),
    ]
