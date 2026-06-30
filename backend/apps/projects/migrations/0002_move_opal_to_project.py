from django.db import migrations, models

OPAL_CHOICES = [('opal_only', 'OPAL Only'), ('non_opal_only', 'Non-OPAL Only')]


def copy_opal_to_projects(apps, schema_editor):
    Project = apps.get_model('projects', 'Project')
    for project in Project.objects.select_related('customer').all():
        val = project.customer.opal_requirement
        # 'both' no longer valid — default to opal_only
        project.opal_requirement = val if val in ('opal_only', 'non_opal_only') else 'opal_only'
        project.save()


class Migration(migrations.Migration):

    dependencies = [
        ('projects', '0001_initial'),
    ]

    operations = [
        # Add field to Project as nullable first so existing rows are unaffected
        migrations.AddField(
            model_name='project',
            name='opal_requirement',
            field=models.CharField(choices=OPAL_CHOICES, max_length=20, null=True),
        ),
        # Populate from each project's customer (converts 'both' → 'opal_only')
        migrations.RunPython(copy_opal_to_projects, migrations.RunPython.noop),
        # Make non-nullable now that all rows have a value
        migrations.AlterField(
            model_name='project',
            name='opal_requirement',
            field=models.CharField(choices=OPAL_CHOICES, max_length=20),
        ),
        # Remove from Customer
        migrations.RemoveField(
            model_name='customer',
            name='opal_requirement',
        ),
    ]
