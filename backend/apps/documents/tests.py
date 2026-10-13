import io
import shutil
import tempfile
from datetime import date, timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from PIL import Image, ImageDraw
from pypdf import PdfReader
from rest_framework.test import APIClient

from apps.core.models import Department, UserProfile
from apps.drivers.models import Driver, Nationality
from apps.fleet.models import Vehicle, VehicleConfig, VehicleMake

from .compliance import asset_compliance, calculated_expiry
from .matching import normalize_plate
from .models import Document, DocumentType, SourceFile
from .services import claim_next_source, process_source

TODAY = date.today()


def sample_pdf(pages=2, blank_last=False):
    """A scan-like PDF: dark 'cards' on white pages, optionally a blank separator."""
    images = []
    for i in range(pages):
        im = Image.new('RGB', (850, 1100), 'white')
        if not (blank_last and i == pages - 1):
            ImageDraw.Draw(im).rectangle([100, 100, 500, 350], fill='black')
            ImageDraw.Draw(im).rectangle([100, 500, 500, 750], fill='gray')
        images.append(im)
    out = io.BytesIO()
    images[0].save(out, 'PDF', save_all=True, append_images=images[1:])
    return out.getvalue()


def ai_answer(pages=2):
    """What the reader returns for a truck Mulkiya + an Arabic-plate trailer card + a driver DDP."""
    return {
        'pages': [{'page': n, 'blank': False} for n in range(1, pages + 1)],
        'documents': [
            {'document_type': 'Mulkiya', 'title_as_printed': 'Motor Vehicle Licence', 'subject': 'vehicle',
             'plates': [{'as_printed': '154/ح ك', 'latin': '154 HK'}], 'civil_ids': [], 'person_name': '',
             'number': '4363308', 'issue_date': '2026-01-29', 'expiry_date': '2027-02-17',
             'expiry_printed': True, 'endorsements': [],
             'parts': [{'page': 1, 'box': [100, 90, 600, 330], 'rotation': 0},
                       {'page': 2, 'box': [100, 450, 600, 690], 'rotation': 0}],
             'confidence': 'high', 'notes': ''},
            {'document_type': 'Mulkiya', 'title_as_printed': 'Motor Vehicle Licence', 'subject': 'vehicle',
             'plates': [{'as_printed': '1916/م د', 'latin': ''}], 'civil_ids': [], 'person_name': '',
             'number': '4345341', 'issue_date': '', 'expiry_date': '2027-02-01',
             'expiry_printed': True, 'endorsements': [],
             'parts': [{'page': 1, 'box': [100, 450, 600, 690], 'rotation': 0},
                       {'page': 2, 'box': [600, 450, 900, 690], 'rotation': 0}],
             'confidence': 'high', 'notes': ''},
            {'document_type': 'OPAL DDP', 'title_as_printed': 'Defensive Driving Permits', 'subject': 'driver',
             'plates': [], 'civil_ids': ['624999501', '62499501'], 'person_name': 'ABID HUSSAIN',
             'number': 'LCUjMTe409', 'issue_date': '2026-07-30', 'expiry_date': '2029-07-29', 'expiry_printed': True,
             'endorsements': [{'name': 'Heavy Vehicle - Rigid', 'expiry_date': '2029-07-29'},
                              {'name': 'Heavy Vehicle - Professional', 'expiry_date': '2029-07-30'}],
             'parts': [{'page': 1, 'box': [100, 450, 600, 690], 'rotation': 0},
                       {'page': 2, 'box': [100, 90, 600, 330], 'rotation': 0}],
             'confidence': 'medium', 'notes': ''},
        ],
    }


class DocumentFixtures(TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.settings_override = override_settings(PRIVATE_MEDIA_ROOT=self.tmp)
        self.settings_override.enable()

        self.gt = Department.objects.get(name='General Transport')
        self.project = Department.objects.create(name='OPAL Project', opal_only=True)
        nat = Nationality.objects.create(name='Indian', category='expat')
        make = VehicleMake.objects.create(name='Shacman', vehicle_type='truck')
        tmake = VehicleMake.objects.create(name='Local', vehicle_type='trailer')
        cfg = VehicleConfig.objects.create(name='6x4', vehicle_type='truck')
        tcfg = VehicleConfig.objects.create(name='3 axle', vehicle_type='trailer')
        self.truck = Vehicle.objects.create(reg_no='154 HK', make=make, type='truck', config=cfg,
                                            year=2025, opal_certified=True, department=self.gt)
        self.trailer = Vehicle.objects.create(reg_no='1916-MD', make=tmake, type='trailer', config=tcfg,
                                              year=2025, department=self.project)
        self.driver = Driver.objects.create(civil_id='62499501', full_name='Abid Hussain',
                                            date_of_birth=date(1978, 5, 15), nationality=nat,
                                            date_of_hire=date(2020, 1, 1), department=self.gt)
        self.ops = User.objects.create_user('ops', password='pw')
        UserProfile.objects.create(user=self.ops, role='operations')
        self.mgmt = User.objects.create_user('mgmt', password='pw')
        UserProfile.objects.create(user=self.mgmt, role='management')
        self.proj_user = User.objects.create_user('proj', password='pw')
        p = UserProfile.objects.create(user=self.proj_user, role='operations', all_departments=False)
        p.departments.set([self.project])

    def tearDown(self):
        self.settings_override.disable()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def client_for(self, user):
        c = APIClient()
        c.force_authenticate(user)
        return c

    def upload(self, user=None, pdf=None):
        f = io.BytesIO(pdf or sample_pdf())
        f.name = 'bundle.pdf'
        res = self.client_for(user or self.ops).post('/api/documents/sources/', {'files': [f]}, format='multipart')
        self.assertEqual(res.status_code, 201, res.data)
        return SourceFile.objects.get(id=res.data['created'][0]['id'])

    def process(self, source, answer=None):
        usage = {'input': 1000, 'output': 200, 'model': 'claude-sonnet-5-5'}
        with mock.patch('apps.documents.services.read_pages', return_value=(answer or ai_answer(), usage)):
            return process_source(source)


class UnitTests(TestCase):

    def test_plate_normalisation(self):
        for text in ['154/ح ك', '154-HK', '154 hk', '154HK', '١٥٤/ح ك']:
            self.assertEqual(normalize_plate(text), '154HK')
        self.assertEqual(normalize_plate('1916/م د'), '1916MD')
        self.assertNotEqual(normalize_plate('154 HK'), normalize_plate('154 HW'))

    def test_validity_expiry(self):
        fitness = DocumentType.objects.get(name='PDO Fitness to Work')
        self.assertEqual(calculated_expiry(fitness, date(2026, 7, 19)), date(2028, 7, 18))
        self.assertEqual(calculated_expiry(fitness, date(2024, 2, 29)), date(2026, 2, 27))

    def test_seeded_catalog(self):
        self.assertEqual(DocumentType.objects.filter(applies_to='truck').count(), 6)
        self.assertEqual(DocumentType.objects.filter(applies_to='trailer').count(), 4)
        self.assertEqual(DocumentType.objects.filter(applies_to='driver').count(), 5)
        ddp = DocumentType.objects.get(name='OPAL DDP')
        self.assertTrue(ddp.accepts('Heavy Vehicle - Professional'))
        self.assertTrue(ddp.accepts('HEAVY VEHICLE  PROFESSIONAL'))
        self.assertFalse(ddp.accepts('Heavy Vehicle - Rigid'))


class PipelineTests(DocumentFixtures):

    def test_process_matches_and_suggests(self):
        source = self.process(self.upload())
        self.assertEqual(source.status, 'review')
        self.assertEqual(source.page_count, 2)
        s = {x['number']: x for x in source.suggestions}
        self.assertEqual(s['4363308']['vehicle'], self.truck.id)
        self.assertEqual(s['4363308']['document_type'],
                         DocumentType.objects.get(name='Mulkiya', applies_to='truck').id)
        # Arabic plate → trailer, and the trailer variant of Mulkiya is picked
        self.assertEqual(s['4345341']['vehicle'], self.trailer.id)
        self.assertEqual(s['4345341']['document_type'],
                         DocumentType.objects.get(name='Mulkiya', applies_to='trailer').id)
        # Misprinted civil ID ignored, correct one matches; expiry from accepted endorsement only
        ddp = s['LCUjMTe409']
        self.assertEqual(ddp['driver'], self.driver.id)
        self.assertEqual(ddp['printed_ids'], ['624999501', '62499501'])
        self.assertEqual(ddp['expiry_date'], '2029-07-30')
        self.assertEqual(len(ddp['parts']), 2)

    def test_reader_failure_still_goes_to_review(self):
        from .reader import ReaderError
        source = self.upload()
        with mock.patch('apps.documents.services.read_pages', side_effect=ReaderError('AI reader is not configured')):
            process_source(source)
        source.refresh_from_db()
        self.assertEqual(source.status, 'review')
        self.assertEqual(source.suggestions, [])
        self.assertIn('not configured', source.error)
        # Page images still available for manual filing
        res = self.client_for(self.ops).get(f'/api/documents/sources/{source.id}/pages/1/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res['Content-Type'], 'image/jpeg')

    def test_blank_pages_detected_and_skipped(self):
        source = self.upload(pdf=sample_pdf(pages=3, blank_last=True))
        with mock.patch('apps.documents.services.read_pages', return_value=(ai_answer(), {'input': 1, 'output': 1, 'model': 'm'})) as reader:
            process_source(source)
        self.assertEqual([p['page'] for p in source.pages if p['blank']], [3])
        self.assertEqual([n for n, _ in reader.call_args[0][0]], [1, 2])

    def test_worker_claims_queued_sources(self):
        source = self.upload()
        claimed = claim_next_source()
        self.assertEqual(claimed.id, source.id)
        self.assertEqual(claimed.status, 'processing')
        self.assertIsNone(claim_next_source())

    def test_confirm_creates_document_and_completes(self):
        source = self.process(self.upload())
        client = self.client_for(self.ops)
        for sug in source.suggestions:
            res = client.post(f'/api/documents/sources/{source.id}/confirm/', {
                'suggestion_id': sug['id'], 'document_type': sug['document_type'],
                'driver': sug['driver'], 'vehicle': sug['vehicle'], 'number': sug['number'],
                'issue_date': sug['issue_date'] or None, 'expiry_date': sug['expiry_date'] or None,
                'endorsements': sug['endorsements'], 'parts': sug['parts'],
            }, format='json')
            self.assertEqual(res.status_code, 201, res.data)
        source.refresh_from_db()
        self.assertEqual(source.status, 'completed')
        ddp = Document.objects.get(driver=self.driver)
        self.assertEqual(ddp.endorsements.count(), 2)
        self.assertEqual(len(PdfReader(ddp.file.open('rb')).pages), 1)   # both card sides on one page
        self.assertTrue(ddp.file.name.endswith('.pdf'))

        download = client.get(f'/api/documents/documents/{ddp.id}/file/')
        self.assertEqual(download.status_code, 200)
        self.assertIn('Abid-Hussain_OPAL-DDP_exp-2029-07-30.pdf', download['Content-Disposition'])

    def test_user_overrides_win(self):
        """The reader is never the authority — whatever the user confirms is saved."""
        source = self.process(self.upload())
        sug = next(s for s in source.suggestions if s['number'] == '4363308')
        res = self.client_for(self.ops).post(f'/api/documents/sources/{source.id}/confirm/', {
            'suggestion_id': sug['id'], 'document_type': sug['document_type'], 'vehicle': self.truck.id,
            'number': 'FIXED-1', 'expiry_date': '2027-03-01', 'parts': [{'page': 1, 'box': [], 'rotation': 90}],
        }, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        doc = Document.objects.get(number='FIXED-1')
        self.assertEqual(doc.expiry_date, date(2027, 3, 1))
        self.assertEqual(doc.parts, [{'page': 1, 'box': [], 'rotation': 90}])

    def test_confirm_rejects_wrong_asset_kind(self):
        source = self.process(self.upload())
        res = self.client_for(self.ops).post(f'/api/documents/sources/{source.id}/confirm/', {
            'document_type': DocumentType.objects.get(name='Mulkiya', applies_to='truck').id,
            'vehicle': self.trailer.id, 'expiry_date': '2027-01-01', 'parts': [{'page': 1}],
        }, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('trailer', str(res.data))

    def test_skip_completes_source(self):
        source = self.process(self.upload())
        res = self.client_for(self.ops).post(f'/api/documents/sources/{source.id}/skip/', {
            'suggestion_ids': [s['id'] for s in source.suggestions]}, format='json')
        self.assertEqual(res.data['status'], 'completed')


class ManualReviewTests(DocumentFixtures):
    """Work carries on when the AI reader (API) or the worker is down."""

    def manual(self, source, user=None):
        return self.client_for(user or self.ops).post(f'/api/documents/sources/{source.id}/manual/')

    def file_by_hand(self, source):
        client = self.client_for(self.ops)
        sug = {'id': 'hand-1', 'state': 'pending', 'subject': 'vehicle', 'parts': [{'page': 1, 'box': []}]}
        self.assertEqual(client.patch(f'/api/documents/sources/{source.id}/',
                                      {'suggestions': [sug]}, format='json').status_code, 200)
        return client.post(f'/api/documents/sources/{source.id}/confirm/', {
            'suggestion_id': 'hand-1', 'vehicle': self.truck.id, 'number': '4363308',
            'document_type': DocumentType.objects.get(name='Mulkiya', applies_to='truck').id,
            'expiry_date': '2027-03-01', 'parts': [{'page': 1, 'box': []}],
        }, format='json')

    def test_queued_upload_reviewed_and_filed_by_hand(self):
        source = self.upload()
        with mock.patch('apps.documents.services.read_pages') as reader:
            res = self.manual(source)
            self.assertEqual(res.status_code, 200, res.data)
            self.assertEqual(res.data['status'], 'review')
            self.assertIn('by hand', res.data['error'])
            self.assertIsNone(claim_next_source())          # the worker leaves it alone
            reader.assert_not_called()
        page = self.client_for(self.ops).get(f'/api/documents/sources/{source.id}/pages/2/')
        self.assertEqual(page.status_code, 200)
        self.assertEqual(self.file_by_hand(source).status_code, 201)
        source.refresh_from_db()
        self.assertEqual(source.status, 'completed')
        self.assertEqual(Document.objects.get(vehicle=self.truck).expiry_date, date(2027, 3, 1))

    def test_upload_can_skip_the_reader(self):
        f = io.BytesIO(sample_pdf())
        f.name = 'bundle.pdf'
        with mock.patch('apps.documents.services.read_pages') as reader:
            res = self.client_for(self.ops).post(
                '/api/documents/sources/', {'files': [f], 'read': 'false'}, format='multipart')
            self.assertEqual(res.status_code, 201, res.data)
            self.assertEqual(res.data['created'][0]['status'], 'review')
            self.assertEqual(res.data['created'][0]['page_count'], 2)
            self.assertIsNone(claim_next_source())
            reader.assert_not_called()

    def test_reader_result_dropped_when_opened_by_hand_meanwhile(self):
        source = self.upload()
        claim_next_source()

        def slow_reader(*args, **kwargs):
            self.manual(source)                            # the team gives up waiting
            return ai_answer(), {'input': 1, 'output': 1, 'model': 'm'}
        with mock.patch('apps.documents.services.read_pages', side_effect=slow_reader):
            process_source(SourceFile.objects.get(id=source.id))
        source.refresh_from_db()
        self.assertEqual(source.status, 'review')
        self.assertEqual(source.suggestions, [])
        self.assertIn('by hand', source.error)

    def test_worker_skips_upload_opened_by_hand_after_claiming(self):
        source = self.upload()
        claimed = claim_next_source()
        self.manual(source)
        with mock.patch('apps.documents.services.read_pages') as reader:
            process_source(claimed)
            reader.assert_not_called()
        source.refresh_from_db()
        self.assertEqual(source.status, 'review')

    def test_manual_leaves_read_uploads_alone_and_management_refused(self):
        source = self.process(self.upload())
        res = self.manual(source)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data['suggestions']), len(source.suggestions))
        self.assertEqual(self.manual(self.upload(), user=self.mgmt).status_code, 403)


class HistoryAndAccessTests(DocumentFixtures):

    def manual(self, user, expiry, number, asset=None, doc_type=None):
        f = io.BytesIO(sample_pdf(2))
        f.name = 'mulkiya.pdf'
        doc_type = doc_type or DocumentType.objects.get(name='Mulkiya', applies_to='truck')
        return self.client_for(user).post('/api/documents/documents/', {
            'document_type': doc_type.id, 'vehicle': (asset or self.truck).id,
            'number': number, 'expiry_date': expiry, 'file': f,
        }, format='multipart')

    def test_renewal_supersedes_and_older_goes_to_history(self):
        self.assertEqual(self.manual(self.ops, '2026-02-17', 'OLD').status_code, 201)
        res = self.manual(self.ops, '2027-02-17', 'NEW')
        self.assertFalse(res.data['filed_as_history'])
        res = self.manual(self.ops, '2025-02-17', 'OLDER')
        self.assertTrue(res.data['filed_as_history'])
        current = Document.objects.filter(vehicle=self.truck, is_current=True)
        self.assertEqual([d.number for d in current], ['NEW'])
        self.assertEqual(Document.objects.get(number='OLD').superseded_by.number, 'NEW')

        # Deleting the current one brings back the one it replaced
        new = Document.objects.get(number='NEW')
        self.client_for(self.ops).delete(f'/api/documents/documents/{new.id}/')
        self.assertTrue(Document.objects.get(number='OLD').is_current)

    def test_management_cannot_upload_or_confirm(self):
        self.assertEqual(self.manual(self.mgmt, '2027-02-17', 'X').status_code, 403)
        f = io.BytesIO(sample_pdf())
        f.name = 'x.pdf'
        res = self.client_for(self.mgmt).post('/api/documents/sources/', {'files': [f]}, format='multipart')
        self.assertEqual(res.status_code, 403)

    def test_department_scoping(self):
        self.manual(self.ops, '2027-02-17', 'GT-DOC')
        trailer_type = DocumentType.objects.get(name='Mulkiya', applies_to='trailer')
        self.assertEqual(self.manual(self.proj_user, '2027-02-01', 'PROJ-DOC',
                                     asset=self.trailer, doc_type=trailer_type).status_code, 201)
        # Project user cannot file against a General Transport truck, nor see its documents
        self.assertEqual(self.manual(self.proj_user, '2027-02-17', 'NOPE').status_code, 400)
        numbers = [d['number'] for d in self.client_for(self.proj_user).get('/api/documents/documents/').data['results']]
        self.assertEqual(numbers, ['PROJ-DOC'])
        gt_doc = Document.objects.get(number='GT-DOC')
        self.assertEqual(self.client_for(self.proj_user).get(
            f'/api/documents/documents/{gt_doc.id}/file/').status_code, 404)

    def test_compliance_and_pack(self):
        self.manual(self.ops, (TODAY + timedelta(days=10)).isoformat(), 'SOON')
        rows = {r['type'].name: r['status'] for r in asset_compliance(self.truck)}
        self.assertEqual(rows['Mulkiya'], 'expiring')
        self.assertEqual(rows['IVMS Certificate'], 'missing')   # truck is OPAL certified
        # Trailer is in an OPAL-only department → OPAL documents required too
        trailer_rows = {r['type'].name for r in asset_compliance(self.trailer)}
        self.assertIn('King Pin MPI', trailer_rows)

        res = self.client_for(self.mgmt).get(f'/api/documents/pack/?vehicles={self.truck.id}')
        self.assertEqual(res.status_code, 200)
        pack = PdfReader(io.BytesIO(res.content))
        self.assertEqual([o.title for o in pack.outline], ['Cover sheet', '154 HK (Truck) — Mulkiya'])

        doc = Document.objects.get(number='SOON')
        bundle = self.client_for(self.mgmt).post('/api/documents/documents/bundle/',
                                                 {'ids': [doc.id], 'format': 'zip'}, format='json')
        self.assertEqual(bundle['Content-Type'], 'application/zip')

    def test_type_permissions(self):
        t = DocumentType.objects.get(name='H2S')
        ops, admin = self.client_for(self.ops), self.client_for(User.objects.create_superuser('admin', 'a@x.com', 'pw'))
        # Operations edit and add types; Management can't
        self.assertEqual(ops.patch(f'/api/documents/types/{t.id}/', {'warning_days': 45}, format='json').status_code, 200)
        self.assertEqual(self.client_for(self.mgmt).patch(
            f'/api/documents/types/{t.id}/', {'warning_days': 50}, format='json').status_code, 403)
        res = ops.post('/api/documents/types/', {'name': 'Tachograph', 'applies_to': 'truck', 'blocks_trips': True},
                       format='json')
        self.assertEqual(res.status_code, 201, res.data)
        self.assertFalse(res.data['blocks_trips'])                       # HOD switches it on
        # "Blocks trips" and deleting stay with HOD
        self.assertEqual(ops.patch(f'/api/documents/types/{t.id}/', {'blocks_trips': False},
                                   format='json').status_code, 400)
        self.assertEqual(ops.delete(f'/api/documents/types/{res.data["id"]}/').status_code, 403)
        self.assertEqual(admin.patch(f'/api/documents/types/{res.data["id"]}/', {'blocks_trips': True},
                                     format='json').data['blocks_trips'], True)
        self.assertEqual(admin.delete(f'/api/documents/types/{res.data["id"]}/').status_code, 204)


class ComplianceDashboardAndDigestTests(DocumentFixtures):

    def file(self, asset, type_name, expiry, applies_to=None, endorsements=()):
        from .services import save_document
        t = DocumentType.objects.get(name=type_name, applies_to=applies_to or (
            'driver' if hasattr(asset, 'civil_id') else asset.type))
        return save_document(doc_type=t, asset=asset, user=self.ops, pdf_bytes=sample_pdf(1),
                             number=f'N-{type_name}', expiry_date=expiry, endorsements=endorsements)

    def test_dashboard_matrix(self):
        self.file(self.truck, 'Mulkiya', TODAY + timedelta(days=200))
        self.file(self.truck, 'RAS Inspection', TODAY - timedelta(days=3))
        self.file(self.truck, 'IVMS Certificate', TODAY + timedelta(days=5))
        res = self.client_for(self.mgmt).get('/api/documents/dashboard/?kind=truck')
        self.assertEqual(res.status_code, 200)
        names = {t['id']: t['name'] for t in res.data['types']}
        row = res.data['rows'][0]
        status = {names[int(k)]: v['status'] for k, v in row['cells'].items()}
        self.assertEqual(status['Mulkiya'], 'valid')
        self.assertEqual(status['RAS Inspection'], 'expired')
        self.assertEqual(status['IVMS Certificate'], 'expiring')
        self.assertEqual(status['DFMS Certificate'], 'missing')
        self.assertEqual(res.data['summary']['compliant'], 0)
        self.assertEqual(res.data['summary']['expired'], 1)

    def test_non_opal_asset_marks_opal_types_na(self):
        self.truck.opal_certified = False
        self.truck.save()
        res = self.client_for(self.ops).get('/api/documents/dashboard/?kind=truck')
        names = {t['id']: t['name'] for t in res.data['types']}
        status = {names[int(k)]: v['status'] for k, v in res.data['rows'][0]['cells'].items()}
        self.assertEqual(status['IVMS Certificate'], 'na')
        self.assertEqual(status['Mulkiya'], 'missing')

    def test_dashboard_department_scope(self):
        res = self.client_for(self.proj_user).get('/api/documents/dashboard/?kind=trailer')
        self.assertEqual([r['label'] for r in res.data['rows']], ['1916-MD'])
        self.assertEqual(self.client_for(self.proj_user).get(
            f'/api/documents/dashboard/?kind=truck&department={self.gt.id}').status_code, 400)

    def test_digest_buckets(self):
        from . import digest
        self.file(self.truck, 'Mulkiya', TODAY - timedelta(days=1))
        self.file(self.truck, 'RAS Inspection', TODAY + timedelta(days=4))
        self.file(self.truck, 'IVMS Certificate', TODAY + timedelta(days=20))
        self.file(self.truck, 'DFMS Certificate', TODAY + timedelta(days=200))
        # DDP with only the Rigid category → counts as expired (no accepted category)
        self.file(self.driver, 'OPAL DDP', None,
                  endorsements=[{'name': 'Heavy Vehicle - Rigid', 'expiry_date': TODAY + timedelta(days=900)}])
        self.driver.opal_certified = True
        self.driver.save()
        data = digest.collect(self.gt)
        self.assertEqual([i['type'] for i in data['expired']], ['OPAL DDP', 'Mulkiya'])
        self.assertEqual([i['type'] for i in data['due_7']], ['RAS Inspection'])
        self.assertEqual([i['type'] for i in data['due_30']], ['IVMS Certificate'])
        truck_missing = dict((m[0], m[2]) for m in data['missing'])['154 HK']
        self.assertIn('Speed Limiter Certificate', truck_missing)
        self.assertNotIn('DFMS Certificate', truck_missing)
        html = digest.build_html(self.gt, data)
        self.assertIn('Document Expiry Digest', html)
        self.assertIn('154 HK', html)

    def test_digest_command_sends_per_department(self):
        from django.core import mail
        from django.core.management import call_command
        self.gt.alert_recipients = 'hod@example.com, ops@example.com'
        self.gt.save()
        self.file(self.truck, 'Mulkiya', TODAY - timedelta(days=1))
        out = io.StringIO()
        call_command('send_expiry_digest', stdout=out)
        self.assertEqual(len(mail.outbox), 1)          # project dept has no recipients
        self.assertEqual(mail.outbox[0].to, ['hod@example.com', 'ops@example.com'])
        self.assertIn('General Transport', mail.outbox[0].subject)
        self.assertIn('1 expired', mail.outbox[0].subject)
        self.assertIn('no alert recipients', out.getvalue())

    def test_send_now_is_hod_only(self):
        self.gt.alert_recipients = 'hod@example.com'
        self.gt.save()
        self.assertEqual(self.client_for(self.ops).post(
            '/api/documents/digest/', {'department': self.gt.id}, format='json').status_code, 403)
        admin = User.objects.create_superuser('admin', 'a@x.com', 'pw')
        res = self.client_for(admin).post('/api/documents/digest/', {'department': self.gt.id}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        preview = self.client_for(self.mgmt).get(f'/api/documents/digest/?department={self.gt.id}')
        self.assertContains(preview, 'General Transport')


class TripBlockingTests(DocumentFixtures):
    """Phase 4: documents gate trip logging (warn → block with per-trip HOD override)."""

    def setUp(self):
        super().setUp()
        from apps.projects.models import Customer, Project, Route
        from .models import ComplianceSettings
        customer = Customer.objects.create(name='PDO', onboarding_date=date(2024, 1, 1))
        self.project = Project.objects.create(customer=customer, name='Haulage',
                                              opal_requirement='non_opal_only', kickoff_date=date(2024, 1, 1))
        self.route = Route.objects.create(project=self.project, name='A to B', estimated_distance=10, revenue=100)
        self.truck.opal_certified = False
        self.truck.save()
        self.settings = ComplianceSettings.get()
        self.hod = User.objects.create_user('hod', password='pw')
        UserProfile.objects.create(user=self.hod, role='hod')

    def mode(self, value):
        self.settings.trip_check = value
        self.settings.save()

    def file(self, asset, type_name, expiry, issue=None, endorsements=()):
        from .services import save_document
        kind = 'driver' if hasattr(asset, 'civil_id') else asset.type
        return save_document(doc_type=DocumentType.objects.get(name=type_name, applies_to=kind), asset=asset,
                             user=self.ops, pdf_bytes=sample_pdf(1), number='X', expiry_date=expiry,
                             issue_date=issue, endorsements=endorsements)

    def all_in_date(self):
        far = TODAY + timedelta(days=300)
        self.file(self.truck, 'Mulkiya', far)
        self.file(self.driver, 'Civil ID / Resident Card', far)
        self.file(self.driver, 'ROP Driving Licence', far)

    def log(self, user=None, **extra):
        payload = {'date': str(TODAY), 'truck': self.truck.id, 'driver': self.driver.id,
                   'project': self.project.id, 'route': self.route.id, 'status': 'loading', **extra}
        return self.client_for(user or self.ops).post('/api/operations/trips/', payload, format='json')

    def request_override(self, user=None, **extra):
        body = {'date': str(TODAY), 'driver': self.driver.id, 'truck': self.truck.id,
                'project': self.project.id, 'reason': 'Renewal at ROP today, urgent load', **extra}
        return self.client_for(user or self.ops).post('/api/documents/overrides/', body, format='json')

    def test_warn_mode_saves_with_warnings(self):
        self.assertEqual(self.settings.trip_check, 'warn')       # the go-live default
        res = self.log()
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual({w['document_type'] for w in res.data['compliance_warnings']},
                         {'Mulkiya', 'Civil ID / Resident Card', 'ROP Driving Licence'})

    def test_off_mode_skips_check(self):
        self.mode('off')
        res = self.log()
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['compliance_warnings'], [])

    def test_block_mode_blocks_and_clean_trip_passes(self):
        self.mode('block')
        res = self.log()
        self.assertEqual(res.status_code, 400)
        self.assertIn('154 HK: Mulkiya not on file', res.data['compliance'])
        self.assertEqual(res.data['compliance_can_override'], ['False'])
        self.all_in_date()
        res = self.log()
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data['compliance_warnings'], [])

    def test_opal_project_requires_opal_documents(self):
        self.mode('block')
        self.all_in_date()
        self.project.opal_requirement = 'opal_only'
        self.project.save()
        res = self.log()
        self.assertEqual(res.status_code, 400)
        self.assertTrue(any('IVMS Certificate' in m for m in res.data['compliance']))

    def test_judged_on_trip_date(self):
        self.mode('block')
        self.all_in_date()
        # Mulkiya ran out 10 days ago; the renewal was issued 3 days ago
        Document.objects.filter(vehicle=self.truck).delete()
        self.file(self.truck, 'Mulkiya', TODAY - timedelta(days=10))
        self.file(self.truck, 'Mulkiya', TODAY + timedelta(days=365), issue=TODAY - timedelta(days=3))
        self.assertEqual(self.log().status_code, 201)
        res = self.log(date=str(TODAY - timedelta(days=5)))          # backdated into the gap
        self.assertEqual(res.status_code, 400)
        self.assertTrue(any('Mulkiya expired' in m for m in res.data['compliance']))

    def test_ddp_rigid_only_blocks_opal_driver(self):
        self.mode('block')
        self.all_in_date()
        self.driver.opal_certified = True
        self.driver.save()
        far = TODAY + timedelta(days=300)
        self.file(self.driver, 'H2S', None, endorsements=[{'name': 'H2S', 'expiry_date': far}])
        self.file(self.driver, 'PDO Fitness to Work', None, issue=TODAY - timedelta(days=30))
        self.file(self.driver, 'OPAL DDP', None, endorsements=[{'name': 'Heavy Vehicle - Rigid', 'expiry_date': far}])
        res = self.log()
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data['compliance'], ['Abid Hussain: OPAL DDP no accepted category'])
        self.file(self.driver, 'OPAL DDP', None, endorsements=[
            {'name': 'Heavy Vehicle - Professional', 'expiry_date': far}])
        self.assertEqual(self.log().status_code, 201)

    def test_override_request_approve_and_single_use(self):
        self.mode('block')
        res = self.request_override()
        self.assertEqual(res.status_code, 201, res.data)
        oid = res.data['id']
        self.assertEqual(len(res.data['issues']), 3)
        # Still blocked while pending; ops cannot approve
        self.assertEqual(self.log().status_code, 400)
        self.assertEqual(self.client_for(self.ops).post(f'/api/documents/overrides/{oid}/approve/').status_code, 403)
        self.assertEqual(self.client_for(self.hod).post(f'/api/documents/overrides/{oid}/approve/').status_code, 200)

        first = self.log()
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(first.data['compliance_override'], oid)
        self.assertEqual(len(first.data['compliance_warnings']), 3)
        detail = self.client_for(self.hod).get(f'/api/documents/overrides/{oid}/').data
        self.assertEqual((detail['status'], detail['trip_no']), ('used', first.data['trip_no']))
        # One trip only — a second trip the same day is blocked again
        from apps.operations.models import Trip
        Trip.objects.filter(pk=first.data['id']).update(status='delivery')
        self.assertEqual(self.log().status_code, 400)

    def test_reject_needs_note(self):
        self.mode('block')
        oid = self.request_override().data['id']
        self.assertEqual(self.client_for(self.hod).post(f'/api/documents/overrides/{oid}/reject/').status_code, 400)
        res = self.client_for(self.hod).post(f'/api/documents/overrides/{oid}/reject/',
                                             {'note': 'Renew first'}, format='json')
        self.assertEqual(res.data['status'], 'rejected')
        self.assertEqual(self.log().status_code, 400)

    def test_duplicate_request_refused(self):
        self.mode('block')
        self.assertEqual(self.request_override().status_code, 201)
        self.assertEqual(self.request_override().status_code, 400)

    def test_hod_overrides_while_logging(self):
        self.mode('block')
        res = self.log(user=self.hod)
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data['compliance_can_override'], ['True'])
        self.assertEqual(self.log(override_reason='Approved by HOD on site').status_code, 400)  # not for ops
        res = self.log(user=self.hod, override_reason='Approved by HOD on site')
        self.assertEqual(res.status_code, 201, res.data)
        from .models import ComplianceOverride
        o = ComplianceOverride.objects.get(pk=res.data['compliance_override'])
        self.assertEqual((o.status, o.decided_by, o.reason), ('used', self.hod, 'Approved by HOD on site'))

    def test_status_update_never_blocked(self):
        res = self.log()                       # warn mode: saved
        self.mode('block')
        upd = self.client_for(self.ops).patch(f'/api/operations/trips/{res.data["id"]}/', {
            'status': 'delivery', 'offloading_date': str(TODAY)}, format='json')
        self.assertEqual(upd.status_code, 200, upd.data)

    def test_no_override_when_documents_fine(self):
        self.all_in_date()
        self.assertEqual(self.request_override().status_code, 400)

    def test_only_hod_changes_mode(self):
        self.assertEqual(self.client_for(self.ops).patch(
            '/api/documents/settings/', {'trip_check': 'block'}, format='json').status_code, 403)
        res = self.client_for(self.hod).patch('/api/documents/settings/', {'trip_check': 'block'}, format='json')
        self.assertEqual(res.data['trip_check'], 'block')


class TwoSidedDocumentTests(DocumentFixtures):
    """A front-and-back card cannot be filed until its back side is added."""

    def confirm(self, source, sug, parts):
        return self.client_for(self.ops).post(f'/api/documents/sources/{source.id}/confirm/', {
            'suggestion_id': sug['id'], 'document_type': sug['document_type'], 'vehicle': sug['vehicle'],
            'number': sug['number'], 'expiry_date': sug['expiry_date'], 'parts': parts,
        }, format='json')

    def test_confirm_blocked_until_back_side_added(self):
        source = self.process(self.upload())
        sug = next(s for s in source.suggestions if s['number'] == '4363308')
        front = [{'page': 1, 'box': [100, 90, 600, 330], 'rotation': 0}]
        res = self.confirm(source, sug, front)
        self.assertEqual(res.status_code, 400)
        self.assertIn('2 sides', str(res.data['parts']))
        source.refresh_from_db()
        self.assertEqual(next(s for s in source.suggestions if s['id'] == sug['id'])['state'], 'pending')
        back = front + [{'page': 2, 'box': [100, 450, 600, 690], 'rotation': 0}]
        self.assertEqual(self.confirm(source, sug, back).status_code, 201)

    def test_whole_page_counts_as_both_sides(self):
        source = self.process(self.upload())
        sug = next(s for s in source.suggestions if s['number'] == '4363308')
        self.assertEqual(self.confirm(source, sug, [{'page': 1, 'box': [], 'rotation': 0}]).status_code, 201)

    def test_single_sided_types_unaffected(self):
        ras = DocumentType.objects.get(name='RAS Inspection', applies_to='truck')
        self.assertTrue(ras.sides_complete([{'page': 1, 'box': [1, 1, 50, 50]}]))

    def manual(self, pages, **extra):
        f = io.BytesIO(sample_pdf(pages))
        f.name = 'card.pdf'
        return self.client_for(self.ops).post('/api/documents/documents/', {
            'document_type': DocumentType.objects.get(name='Mulkiya', applies_to='truck').id,
            'vehicle': self.truck.id, 'expiry_date': '2027-02-17', 'file': f, **extra,
        }, format='multipart')

    def test_manual_upload_needs_both_sides(self):
        res = self.manual(1)
        self.assertEqual(res.status_code, 400)
        self.assertIn('Both sides are on this page', str(res.data['file']))
        self.assertEqual(self.manual(1, all_sides='true').status_code, 201)
        self.assertEqual(self.manual(2).status_code, 201)


class _FakeNotFound(Exception):
    status = 404


class _FakeBucket:
    """In-memory stand-in for oci.object_storage.ObjectStorageClient."""

    def __init__(self):
        self.objects = {}

    def _get(self, object_name):
        if object_name not in self.objects:
            raise _FakeNotFound(object_name)
        return self.objects[object_name]

    def put_object(self, namespace_name, bucket_name, object_name, put_object_body, content_type=None):
        assert (namespace_name, bucket_name) == ('testns', 'transport-documents')
        self.objects[object_name] = put_object_body

    def get_object(self, namespace_name, bucket_name, object_name):
        data = self._get(object_name)
        return mock.Mock(data=mock.Mock(content=data))

    def head_object(self, namespace_name, bucket_name, object_name):
        return mock.Mock(headers={'content-length': str(len(self._get(object_name)))})

    def delete_object(self, namespace_name, bucket_name, object_name):
        self._get(object_name)
        del self.objects[object_name]


@override_settings(OCI_NAMESPACE='testns', OCI_BUCKET_NAME='transport-documents', OCI_OBJECT_PREFIX='')
class OCIStorageTests(DocumentFixtures):
    """With OCI_NAMESPACE set, every document file goes to the bucket — none to local disk."""

    def setUp(self):
        super().setUp()
        self.bucket = _FakeBucket()
        for target, value in [('apps.documents.storage.get_oci_client', lambda: self.bucket),
                              ('apps.documents.storage._is_not_found', lambda e: isinstance(e, _FakeNotFound))]:
            patcher = mock.patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def local_files(self):
        import os
        return [f for _, _, files in os.walk(self.tmp) for f in files]

    def test_full_flow_uses_bucket(self):
        source = self.process(self.upload())
        sug = next(s for s in source.suggestions if s['number'] == '4363308')
        res = self.client_for(self.ops).post(f'/api/documents/sources/{source.id}/confirm/', {
            'suggestion_id': sug['id'], 'document_type': sug['document_type'], 'vehicle': sug['vehicle'],
            'number': sug['number'], 'expiry_date': sug['expiry_date'], 'parts': sug['parts'],
        }, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        doc = Document.objects.get(number='4363308')

        keys = set(self.bucket.objects)
        self.assertIn(source.file.name, keys)                                   # original upload
        self.assertIn(f'sources/pages/{source.id}/p001.jpg', keys)              # review page images
        self.assertIn(doc.file.name, keys)                                      # filed document
        self.assertEqual(self.local_files(), [])                                # nothing on disk

        client = self.client_for(self.mgmt)
        self.assertEqual(client.get(f'/api/documents/sources/{source.id}/pages/1/').status_code, 200)
        download = client.get(f'/api/documents/documents/{doc.id}/file/')
        self.assertEqual(download.status_code, 200)
        self.assertTrue(download.content.startswith(b'%PDF'))
        pack = client.get(f'/api/documents/pack/?vehicles={self.truck.id}')
        self.assertEqual(pack.status_code, 200)

        self.client_for(self.ops).delete(f'/api/documents/documents/{doc.id}/')
        self.assertNotIn(doc.file.name, self.bucket.objects)

    def test_copy_local_files_into_bucket(self):
        from django.core.management import call_command
        with override_settings(OCI_NAMESPACE=''):                   # uploaded while on local disk
            source = self.process(self.upload())
        self.assertTrue(self.local_files())
        self.assertEqual(self.bucket.objects, {})
        out = io.StringIO()
        call_command('document_storage', '--copy-local', stdout=out)
        self.assertIn('Copied 3 file(s)', out.getvalue())                     # PDF + 2 page images
        self.assertIn(source.file.name, self.bucket.objects)
        out = io.StringIO()
        call_command('document_storage', '--copy-local', stdout=out)
        self.assertIn('Copied 0 file(s); 3 already in OCI', out.getvalue())

    def test_local_disk_when_namespace_empty(self):
        with override_settings(OCI_NAMESPACE=''):
            self.upload()
        self.assertEqual(self.bucket.objects, {})
        self.assertTrue(self.local_files())
