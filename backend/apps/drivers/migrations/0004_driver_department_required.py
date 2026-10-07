from django.db import migrations, models
import django.db.models.deletion


# Separate from 0003_driver_department so Postgres applies NOT NULL in its own
# transaction, after the data update has committed.
class Migration(migrations.Migration):

    dependencies = [
        ('drivers', '0003_driver_department'),
    ]

    operations = [
        migrations.AlterField(
            model_name='driver',
            name='department',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='drivers', to='core.department'),
        ),
    ]
