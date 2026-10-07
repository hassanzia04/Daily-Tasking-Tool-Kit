from django.db import migrations, models
import django.db.models.deletion


# Separate from 0003_vehicle_department so Postgres applies NOT NULL in its own
# transaction, after the data update has committed.
class Migration(migrations.Migration):

    dependencies = [
        ('fleet', '0003_vehicle_department'),
    ]

    operations = [
        migrations.AlterField(
            model_name='vehicle',
            name='department',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='vehicles', to='core.department'),
        ),
    ]
