from django.db import migrations

# Starting catalog agreed with the transport team. All of it is editable from
# Masters → Document Types; this only runs once.
MULKIYA_HINT = ('Royal Oman Police "Motor Vehicle Licence" card (رخصة مركبة), front and back. '
                'Expiry is the "إلى" date after "صلاحية الرخصة من". Prime movers read "رأس تريلة", '
                'trailers "مقطورة". The number is the one printed under the barcode. Insurance on the '
                'back is part of the Mulkiya.')
RAS_HINT = ('OPAL "RAS Vehicle Inspection" sticker/card. Expiry is the "Next Inspection Date". '
            'The multi-page OPAL "Road Safety Standard – Heavy Vehicle" checklist and the RAS '
            'sticker inspection report are NOT this — file them as Other.')
MPI_HINT = 'Magnetic particle inspection (MPI/NDT) report. Expiry is the "Date of next inspection".'

TYPES = [
    # (name, applies_to, opal_only, expiry_rule, validity_months, accepted_endorsements, hints, order)
    ('Mulkiya', 'truck', False, 'printed', None, '', MULKIYA_HINT, 10),
    ('RAS Inspection', 'truck', True, 'printed', None, '', RAS_HINT, 20),
    ('IVMS Certificate', 'truck', True, 'printed', None, '',
     'OPAL "IVMS Device Installation Certificate". Expiry Date is printed.', 30),
    ('DFMS Certificate', 'truck', True, 'printed', None, '',
     'OPAL "DFMS Device Installation Certificate" (driver fatigue monitoring), or a vendor letter '
     'confirming fatigue cameras are installed — such a letter may list several vehicles.', 40),
    ('Speed Limiter Certificate', 'truck', True, 'printed', 12, '',
     'Speed limiter installation/inspection certificate. Expiry is the expiry date or "Date of next '
     'inspection"; some only say "valid one year from the date" — give the issue date then.', 50),
    ('Fifth Wheel MPI', 'truck', True, 'printed', None, '',
     'Fifth wheel inspection report/certificate for a prime mover. ' + MPI_HINT, 60),

    ('Mulkiya', 'trailer', False, 'printed', None, '', MULKIYA_HINT, 10),
    ('RAS Inspection', 'trailer', True, 'printed', None, '', RAS_HINT, 20),
    ('King Pin MPI', 'trailer', True, 'printed', 12, '',
     'King pin MPI report for a trailer. ' + MPI_HINT + ' Some say "valid for 1 year from the date of inspection".', 30),
    ('Headboard MPI', 'trailer', True, 'printed', 12, '',
     'Head board / front board MPI report for a trailer. ' + MPI_HINT +
     ' Some say "valid for 1 year from the date of inspection".', 40),

    ('Civil ID / Resident Card', 'driver', False, 'printed', None, '',
     'Sultanate of Oman resident card or national ID card. Expiry Date printed; the civil number is the number.', 10),
    ('ROP Driving Licence', 'driver', False, 'printed', None, '',
     'Royal Oman Police "Vehicle Driving Licence" (رخصة سياقة). Expiry Date on the front; licence '
     'number = civil ID. The back shows licence class.', 20),
    ('OPAL DDP', 'driver', True, 'printed', None,
     'Heavy Vehicle - Articulated, Heavy Vehicle - Professional',
     'OPAL "Defensive Driving Permits" card. The back lists categories (e.g. Heavy Vehicle - Rigid, '
     'Heavy Vehicle - Professional) each with its own expiry date.', 30),
    ('H2S', 'driver', True, 'printed', None, 'H2S',
     'OPAL "Unified HSE Passport" card. The back lists HSE Induction, H2S, Environmental Awareness '
     'with expiry dates — file the card as H2S with every row as a category.', 40),
    ('PDO Fitness to Work', 'driver', True, 'validity', 24, '',
     'PDO "Fitness to Work Certificate" and the medical report that comes with it (examination '
     'forms, lab results, audiometry, spirometry, ECG, sleep questionnaire). All medical pages are '
     'ONE document. Issue date is the certificate date.', 50),
]


def seed(apps, schema_editor):
    DocumentType = apps.get_model('documents', 'DocumentType')
    for name, applies_to, opal, rule, months, accepted, hints, order in TYPES:
        DocumentType.objects.get_or_create(name=name, applies_to=applies_to, defaults={
            'opal_only': opal, 'expiry_rule': rule, 'validity_months': months,
            'accepted_endorsements': accepted, 'ai_hints': hints, 'sort_order': order,
        })


class Migration(migrations.Migration):

    dependencies = [
        ('documents', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
