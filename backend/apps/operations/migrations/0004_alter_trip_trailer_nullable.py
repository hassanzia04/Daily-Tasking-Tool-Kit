from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('fleet', '__first__'),
        ('operations', '0003_alter_maintenance_fix_date_alter_maintenance_remarks_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='trip',
            name='trailer',
            field=models.ForeignKey(
                blank=True,
                limit_choices_to={'type': 'trailer'},
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='trips_as_trailer',
                to='fleet.vehicle',
            ),
        ),
    ]
