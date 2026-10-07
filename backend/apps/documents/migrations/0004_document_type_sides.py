from django.db import migrations, models

# Cards with a front and a back — agreed starting values, editable by HOD.
TWO_SIDED = ['Mulkiya', 'Civil ID / Resident Card', 'ROP Driving Licence', 'OPAL DDP', 'H2S']
SINGLE = ['RAS Inspection', 'IVMS Certificate', 'DFMS Certificate', 'Speed Limiter Certificate',
          'Fifth Wheel MPI', 'King Pin MPI', 'Headboard MPI']


def set_sides(apps, schema_editor):
    DocumentType = apps.get_model('documents', 'DocumentType')
    DocumentType.objects.filter(name__in=TWO_SIDED).update(sides=2)
    DocumentType.objects.filter(name__in=SINGLE).update(sides=1)


class Migration(migrations.Migration):

    dependencies = [
        ('documents', '0003_trip_compliance'),
    ]

    operations = [
        migrations.AddField(
            model_name='documenttype',
            name='sides',
            field=models.PositiveSmallIntegerField(
                blank=True, null=True,
                help_text='Cards with a front and back: 2. Blank = any number of pages. '
                          'A document cannot be filed until every side is added.'),
        ),
        migrations.RunPython(set_sides, migrations.RunPython.noop),
    ]
