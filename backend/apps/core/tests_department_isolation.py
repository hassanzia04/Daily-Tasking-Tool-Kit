"""Department isolation: a user restricted to some departments never sees, or
changes, another department's data — lists, records by id, reports, dashboards
and downloads alike.

Department Bravo's data carries unique markers (truck 9999 ZZ, driver "Bravo
Onlyone", revenue 4321.5 …). Every endpoint the app serves is called as a user
of department Alpha only, and no marker may appear in any response. New
endpoints fail EndpointInventoryTests until they are classified below.
"""
import io
import shutil
import tempfile
import zipfile
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import resolve
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from apps.core.models import Department, UserProfile
from apps.documents.models import ComplianceOverride, Document, DocumentType, SourceFile
from apps.drivers.models import Driver, DriverLeave, DriverProjectAssignment, Nationality
from apps.fleet.models import TruckTrailerPairing, Vehicle, VehicleConfig, VehicleMake
from apps.operations.models import (
    DriverAttendance, Maintenance, Subcontractor, SubcontractorTrip, Trip, Workshop,
)
from apps.preventive.models import (
    OdometerReading, OneOffJob, OneOffJobStatus, ServiceRecord, TelematicsUnit, TruckSettings,
)
from apps.preventive.tests import api_paths
from apps.projects.models import Customer, Project, Route

TODAY = date.today()

# Strings that only exist in department Bravo's data
MARKERS = [
    '9999 ZZ', '8888 ZY', 'Bravo Onlyone', '99887766', 'Bravo Ops', '4321.5', '5555.5',
    'Bravo gearbox', 'Bravo sick note', 'Bravo leave', 'Bravo override reason', 'DOCB-777',
    'bravo-scan', 'Bravo plan comment', 'Bravo service note', 'Bravo reading note', 'Bravo IVMS unit',
    'Bravo Owner Co', '7711 9922',
]

PDF = (b'%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>'
       b'endobj 3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 10 10]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF')


def response_text(res):
    """Everything a response reveals, as text — JSON, Excel, PDF and ZIP alike."""
    body = b''.join(res.streaming_content) if getattr(res, 'streaming', False) else res.content
    ctype = res.get('Content-Type', '')
    if 'spreadsheetml' in ctype:
        wb = load_workbook(io.BytesIO(body))
        return ' '.join(str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value is not None)
    if 'pdf' in ctype:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(body))
        outline = str(reader.outline) if reader.outline else ''
        return ' '.join(page.extract_text() or '' for page in reader.pages) + outline
    if 'zip' in ctype:
        with zipfile.ZipFile(io.BytesIO(body)) as zf:
            return ' '.join(zf.namelist())
    return body.decode('utf-8', 'ignore')


@override_settings(OCI_NAMESPACE='')
class TwoDepartments(TestCase):
    """Alpha and Bravo both log operations and run the maintenance plan."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.media = override_settings(PRIVATE_MEDIA_ROOT=self.tmp)
        self.media.enable()

        self.alpha = Department.objects.create(name='Alpha Ops', logs_operations=True, preventive_maintenance=True,
                                               owner_details=True)
        self.bravo = Department.objects.create(name='Bravo Ops', logs_operations=True, preventive_maintenance=True,
                                               owner_details=True)

        self.hod = User.objects.create_user('hod', password='pw')
        UserProfile.objects.create(user=self.hod, role='hod')
        self.alpha_user = User.objects.create_user('alpha', password='pw')
        # kpi_access is set so the KPI report is proven closed by department scope alone
        profile = UserProfile.objects.create(
            user=self.alpha_user, role='operations', all_departments=False, kpi_access=True)
        profile.departments.set([self.alpha])
        self.alpha_mgmt = User.objects.create_user('alpha_mgmt', password='pw')
        profile = UserProfile.objects.create(
            user=self.alpha_mgmt, role='management', all_departments=False, kpi_access=True)
        profile.departments.set([self.alpha])

        # Shared master data
        nat = Nationality.objects.create(name='Omani', category='local')
        tmake = VehicleMake.objects.create(name='Shacman', vehicle_type='truck')
        rmake = VehicleMake.objects.create(name='Local', vehicle_type='trailer')
        tcfg = VehicleConfig.objects.create(name='6x4', vehicle_type='truck')
        rcfg = VehicleConfig.objects.create(name='3 axle', vehicle_type='trailer')
        customer = Customer.objects.create(name='PDO', onboarding_date=date(2024, 1, 1))
        self.project = Project.objects.create(customer=customer, name='Haulage',
                                              opal_requirement='non_opal_only', kickoff_date=date(2024, 1, 1))
        self.route = Route.objects.create(project=self.project, name='Muscat - Nizwa',
                                          estimated_distance=160, revenue=100)
        self.workshop = Workshop.objects.create(name='Shared Garage')
        self.subcon = Subcontractor.objects.create(name='Shared Subcon', onboarding_date=date(2024, 1, 1))

        def truck(reg, dept):
            return Vehicle.objects.create(reg_no=reg, make=tmake, type='truck', config=tcfg, year=2025, department=dept)

        def trailer(reg, dept):
            return Vehicle.objects.create(reg_no=reg, make=rmake, type='trailer', config=rcfg, year=2025, department=dept)

        def driver(name, civil_id, dept):
            return Driver.objects.create(civil_id=civil_id, full_name=name, date_of_birth=date(1980, 1, 1),
                                         nationality=nat, date_of_hire=date(2020, 1, 1), department=dept)

        self.a_truck, self.a_trailer = truck('1111 AA', self.alpha), trailer('2222 AB', self.alpha)
        self.a_driver = driver('Alpha Person', '11223344', self.alpha)
        self.b_truck, self.b_trailer = truck('9999 ZZ', self.bravo), trailer('8888 ZY', self.bravo)
        self.b_truck.owner_name, self.b_truck.owner_phone = 'Bravo Owner Co', '+968 7711 9922'
        self.b_truck.save()
        self.b_driver = driver('Bravo Onlyone', '99887766', self.bravo)

        # Alpha's own records — the positive control
        self.a_trip = Trip.objects.create(
            date=TODAY, offloading_date=TODAY, truck=self.a_truck, trailer=self.a_trailer, driver=self.a_driver,
            project=self.project, route=self.route, status='delivery', logged_by=self.hod)
        DriverAttendance.objects.create(driver=self.a_driver, date=TODAY, status='idle', logged_by=self.hod)

        # Bravo's records — none of this may ever reach an Alpha user
        b = {}
        b['trip'] = Trip.objects.create(
            date=TODAY, offloading_date=TODAY, truck=self.b_truck, trailer=self.b_trailer, driver=self.b_driver,
            project=self.project, route=self.route, status='delivery', logged_by=self.hod)
        Trip.objects.filter(pk=b['trip'].pk).update(revenue=Decimal('4321.50'))
        b['subcon_trip'] = SubcontractorTrip.objects.create(
            date=TODAY, offloading_date=TODAY, subcontractor=self.subcon, department=self.bravo,
            project=self.project, route=self.route, status='delivery', logged_by=self.hod)
        SubcontractorTrip.objects.filter(pk=b['subcon_trip'].pk).update(revenue=Decimal('5555.50'))
        b['maintenance'] = Maintenance.objects.create(
            vehicle=self.b_truck, type='mechanical', description='Bravo gearbox',
            workshop=self.workshop, vor_date=TODAY - timedelta(days=2))
        b['attendance'] = DriverAttendance.objects.create(
            driver=self.b_driver, date=TODAY - timedelta(days=1), status='sick_leave',
            remarks='Bravo sick note', logged_by=self.hod)
        b['leave'] = DriverLeave.objects.create(
            driver=self.b_driver, start_date=TODAY + timedelta(days=10),
            end_date=TODAY + timedelta(days=12), reason='Bravo leave')
        b['assignment'] = DriverProjectAssignment.objects.create(
            driver=self.b_driver, project=self.project, assigned_date=TODAY - timedelta(days=30))
        b['pairing'] = TruckTrailerPairing.objects.create(
            truck=self.b_truck, trailer=self.b_trailer, paired_date=TODAY - timedelta(days=30))
        b['override'] = ComplianceOverride.objects.create(
            date=TODAY, driver=self.b_driver, truck=self.b_truck, project=self.project,
            reason='Bravo override reason', requested_by=self.hod)
        doc_type = DocumentType.objects.filter(applies_to='truck').first()
        b['document'] = Document.objects.create(
            document_type=doc_type, vehicle=self.b_truck, number='DOCB-777',
            expiry_date=TODAY + timedelta(days=200), file=ContentFile(PDF, name='b.pdf'), created_by=self.hod)
        b['source'] = SourceFile.objects.create(
            file=ContentFile(PDF, name='bravo-scan.pdf'), original_name='bravo-scan.pdf', page_count=1,
            status='review', department=self.bravo, uploaded_by=self.hod)
        TruckSettings.objects.create(vehicle=self.b_truck, comments='Bravo plan comment', workshop=self.workshop)
        b['service'] = ServiceRecord.objects.create(
            vehicle=self.b_truck, milestone_km=20000, service_date=TODAY - timedelta(days=5),
            odometer_km=20100, remarks='Bravo service note')
        b['reading'] = OdometerReading.objects.create(
            vehicle=self.b_truck, reading_date=TODAY, odometer_km=21000, note='Bravo reading note')
        TelematicsUnit.objects.create(vehicle=self.b_truck, provider='mix', external_id='B1',
                                      external_name='Bravo IVMS unit')
        self.job = OneOffJob.objects.create(name='Cruise Control Deactivation')
        OneOffJobStatus.objects.create(job=self.job, vehicle=self.b_truck, done=True)
        b['truck'] = self.b_truck
        b['driver'] = self.b_driver
        b['department'] = self.bravo
        self.b = b

    def tearDown(self):
        self.media.disable()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def assertNoMarkers(self, res, where):
        text = response_text(res)
        leaked = [m for m in MARKERS if m in text]
        self.assertEqual(leaked, [], f'{where} showed department Bravo data to an Alpha user')


# ── Endpoint inventory ────────────────────────────────────────────────────────
# Every endpoint is classified. A new endpoint fails test_every_endpoint_is_classified
# until it is added here — think about which department its data belongs to first.

SHARED = 'shared'                  # master data / settings with no department data
ADMIN = 'admin'                    # Django superuser only (Admin page)
ALL_DEPARTMENTS = 'all_departments'  # company-wide: refused to restricted users
ACCOUNT = 'account'                # the user's own login/password


def scoped(*param_sets):
    """Lists, reports, dashboards, downloads: GET (with each set of params) must
    show nothing of department Bravo."""
    return ('scoped', param_sets or ({},))


def bravo_record(key):
    """A detail URL: with Bravo's record id in it, every method must 403/404."""
    return ('record', key)


def tested(*names):
    """Covered by the named tests in this module (writes, uploads, POST-only)."""
    return ('tested', names)


def _month():
    return TODAY.strftime('%Y-%m')


def _ENDPOINTS(t):
    """Built per test so Bravo's ids can go into query parameters."""
    b_truck, b_driver, bravo = t.b['truck'].id, t.b['driver'].id, t.bravo.id
    day = {'date': str(TODAY)}
    return {
        # Login and own account
        '/api/auth/login/': ACCOUNT, '/api/auth/logout/': ACCOUNT,
        '/api/auth/me/': scoped(), '/api/auth/change-password/': ACCOUNT,
        # Admin page (superusers)
        '/api/admin/users/': ADMIN, '/api/admin/users/1/': ADMIN, '/api/admin/report-config/': ADMIN,
        '/api/admin/service-reminders/preview/': ADMIN,     # every department's trucks — admins only
        # API index pages — only list URLs
        '/api/core/': SHARED, '/api/documents/': SHARED, '/api/drivers/': SHARED, '/api/fleet/': SHARED,
        '/api/operations/': SHARED, '/api/preventive/': SHARED, '/api/projects/': SHARED,
        # Departments
        '/api/core/departments/': scoped(), '/api/core/departments/1/': bravo_record('department'),
        # Drivers and vehicles
        '/api/drivers/drivers/': scoped({}, {'department': bravo}, {'operational': 'true'}),
        '/api/drivers/drivers/1/': bravo_record('driver'),
        '/api/drivers/drivers/1/department-history/': bravo_record('driver'),
        '/api/drivers/drivers/1/reinstate/': bravo_record('driver'),
        '/api/drivers/drivers/1/retire/': bravo_record('driver'),
        '/api/drivers/drivers/1/transfer/': bravo_record('driver'),
        '/api/drivers/drivers/bulk/': tested('test_writes_into_bravo_are_refused'),
        '/api/fleet/vehicles/': scoped({}, {'department': bravo}, {'type': 'truck'}),
        '/api/fleet/vehicles/1/': bravo_record('truck'),
        '/api/fleet/vehicles/1/department-history/': bravo_record('truck'),
        '/api/fleet/vehicles/1/reinstate/': bravo_record('truck'),
        '/api/fleet/vehicles/1/retire/': bravo_record('truck'),
        '/api/fleet/vehicles/1/transfer/': bravo_record('truck'),
        '/api/fleet/vehicles/bulk/': tested('test_writes_into_bravo_are_refused'),
        '/api/fleet/pairings/': scoped({}, {'active_only': 'true'}),
        '/api/fleet/pairings/1/': bravo_record('pairing'),
        '/api/drivers/leaves/': scoped({}, {'driver': b_driver}),
        '/api/drivers/leaves/1/': bravo_record('leave'),
        '/api/drivers/assignments/': scoped({}, {'active_only': 'true'}, {'driver': b_driver}),
        '/api/drivers/assignments/1/': bravo_record('assignment'),
        # Shared master data
        '/api/drivers/nationalities/': SHARED, '/api/drivers/nationalities/1/': SHARED,
        '/api/drivers/nationalities/bulk/': SHARED,
        '/api/fleet/makes/': SHARED, '/api/fleet/makes/1/': SHARED,
        '/api/fleet/configs/': SHARED, '/api/fleet/configs/1/': SHARED,
        '/api/fleet/subtypes/': SHARED, '/api/fleet/subtypes/1/': SHARED,
        '/api/projects/customers/': SHARED, '/api/projects/customers/1/': SHARED,
        '/api/projects/customers/bulk/': SHARED,
        '/api/projects/projects/': SHARED, '/api/projects/projects/1/': SHARED,
        '/api/projects/projects/bulk/': SHARED,
        '/api/projects/routes/': SHARED, '/api/projects/routes/1/': SHARED, '/api/projects/routes/bulk/': SHARED,
        '/api/operations/workshops/': SHARED, '/api/operations/workshops/1/': SHARED,
        '/api/operations/workshops/bulk/': SHARED,
        '/api/operations/subcontractors/': SHARED, '/api/operations/subcontractors/1/': SHARED,
        '/api/documents/types/': SHARED, '/api/documents/types/1/': SHARED,
        '/api/documents/settings/': SHARED,
        # Operations
        '/api/operations/trips/': scoped(
            {}, day, {'date': str(TODAY), 'include_carry_forward': '1'}, {'truck': b_truck},
            {'driver': b_driver}, {'offloading_date': str(TODAY)}),
        '/api/operations/trips/1/': bravo_record('trip'),
        '/api/operations/trips/pending-review/': scoped(),
        '/api/operations/subcon-trips/': scoped({}, day, {'date': str(TODAY), 'include_carry_forward': '1'}),
        '/api/operations/subcon-trips/1/': bravo_record('subcon_trip'),
        '/api/operations/maintenance/': scoped({}, day, {'active_only': '1'}, {'months': _month()}),
        '/api/operations/maintenance/1/': bravo_record('maintenance'),
        '/api/operations/attendance/': scoped({}, {'date': str(TODAY - timedelta(days=1))}, {'driver': b_driver}),
        '/api/operations/attendance/1/': bravo_record('attendance'),
        # Reports
        '/api/operations/reports/daily/': scoped({}, day),
        '/api/operations/reports/monthly/': scoped({}, {'month': _month()}),
        '/api/operations/reports/utilization/': scoped({}, {'month': _month()}),
        '/api/operations/reports/attendance/daily/': scoped({}, day, {'date': str(TODAY - timedelta(days=1))}),
        '/api/operations/reports/attendance/monthly/': scoped({}, {'month': _month()}),
        '/api/operations/reports/maintenance/daily/': scoped({}, day),
        '/api/operations/reports/maintenance/monthly/': scoped({}, {'months': _month()}, {'month': _month()}),
        '/api/operations/reports/daily/send-email/': tested('test_send_report_goes_only_to_configured_recipients'),
        '/api/operations/reports/ai-summary/': SHARED,       # summarises figures the page already has
        # Documents
        '/api/documents/documents/': scoped({}, {'vehicle': b_truck}, {'current': 'true'}),
        '/api/documents/documents/1/': bravo_record('document'),
        '/api/documents/documents/1/file/': bravo_record('document'),
        '/api/documents/documents/bundle/': tested('test_document_bundle_ignores_bravo'),
        '/api/documents/sources/': scoped({}, {'status': 'open'}),
        '/api/documents/sources/1/': bravo_record('source'),
        '/api/documents/sources/1/confirm/': bravo_record('source'),
        '/api/documents/sources/1/manual/': bravo_record('source'),
        '/api/documents/sources/1/original/': bravo_record('source'),
        '/api/documents/sources/1/pages/1/': bravo_record('source'),
        '/api/documents/sources/1/preview/': bravo_record('source'),
        '/api/documents/sources/1/reprocess/': bravo_record('source'),
        '/api/documents/sources/1/skip/': bravo_record('source'),
        '/api/documents/overrides/': scoped({}, {'status': 'pending'}),
        '/api/documents/overrides/1/': bravo_record('override'),
        '/api/documents/overrides/1/approve/': bravo_record('override'),
        '/api/documents/overrides/1/reject/': bravo_record('override'),
        '/api/documents/compliance/': scoped({'vehicles': b_truck, 'drivers': b_driver}),
        '/api/documents/pack/': scoped({'vehicles': b_truck, 'drivers': b_driver}),
        '/api/documents/dashboard/': scoped({}, {'department': bravo}, {'kind': 'driver'},
                                            {'kind': 'driver', 'department': bravo}),
        '/api/documents/digest/': scoped({'department': bravo}),
        # Maintenance plan
        '/api/preventive/plan/': scoped({}, {'department': bravo}, {'search': '9999'}),
        '/api/preventive/plan/export/': scoped({}, {'department': bravo}),
        '/api/preventive/services/': scoped({}, {'vehicle': b_truck}),
        '/api/preventive/services/1/': bravo_record('service'),
        '/api/preventive/readings/': scoped({}, {'vehicle': b_truck}),
        '/api/preventive/readings/1/': bravo_record('reading'),
        '/api/preventive/trucks/1/settings/': bravo_record('truck'),
        '/api/preventive/settings/': scoped(),
        '/api/preventive/settings/sync-now/': SHARED,         # asks for a refresh, returns no data
        '/api/preventive/service-plans/': tested('test_plan_config_counts_only_own_trucks'),
        '/api/preventive/service-plans/1/': SHARED,
        '/api/preventive/jobs/': tested('test_plan_config_counts_only_own_trucks'),
        '/api/preventive/jobs/1/': SHARED,
        '/api/preventive/truck-makes/': tested('test_plan_config_counts_only_own_trucks'),
        '/api/preventive/job-status/': tested('test_writes_into_bravo_are_refused'),
        '/api/preventive/trucks/assign-workshop/': tested('test_writes_into_bravo_are_refused'),
        '/api/preventive/import/': tested('test_sheet_import_ignores_bravo_trucks'),
        # KPI report — company-wide revenue, refused even when HOD ticked the user
        '/api/kpis/report/': ALL_DEPARTMENTS, '/api/kpis/actuals/': ALL_DEPARTMENTS,
        '/api/kpis/targets/': ALL_DEPARTMENTS, '/api/kpis/access/': ALL_DEPARTMENTS,
        '/api/kpis/year/': ALL_DEPARTMENTS,
    }


class EndpointInventoryTests(TwoDepartments):

    def test_every_endpoint_is_classified(self):
        listed = set(_ENDPOINTS(self))
        found = {p for p in api_paths() if p.startswith('/api/')}
        new = sorted(found - listed)
        self.assertEqual(new, [], (
            'New endpoint(s) not yet checked for department isolation:\n  ' + '\n  '.join(new) +
            '\nAdd each to _ENDPOINTS in apps/core/tests_department_isolation.py: scoped(...) if it '
            'returns department data, bravo_record(...) for a record by id, tested(...) with a test '
            'for writes, or SHARED / ADMIN / ALL_DEPARTMENTS.'))
        self.assertEqual(sorted(listed - found), [], 'Listed endpoints that no longer exist')

    def test_listed_tests_exist(self):
        for path, spec in _ENDPOINTS(self).items():
            if isinstance(spec, tuple) and spec[0] == 'tested':
                for name in spec[1]:
                    self.assertTrue(any(hasattr(cls, name) for cls in (
                        WriteIsolationTests, ReadIsolationTests)), f'{path}: {name} does not exist')

    def test_scoped_reads_show_nothing_of_bravo(self):
        for user in (self.alpha_user, self.alpha_mgmt):
            client = self.client_for(user)
            for path, spec in _ENDPOINTS(self).items():
                if not (isinstance(spec, tuple) and spec[0] == 'scoped'):
                    continue
                for params in spec[1]:
                    res = client.get(path, params)
                    self.assertLess(res.status_code, 500, f'GET {path} {params}')
                    self.assertNoMarkers(res, f'GET {path} {params} as {user.username}')

    def test_bravo_records_by_id_are_not_found(self):
        client = self.client_for(self.alpha_user)
        before = {k: type(v).objects.filter(pk=v.pk).values().first() for k, v in self.b.items()}
        for path, spec in _ENDPOINTS(self).items():
            if not (isinstance(spec, tuple) and spec[0] == 'record'):
                continue
            obj = self.b[spec[1]]
            url = path.replace('/1/', f'/{obj.pk}/', 1)
            for method in ('get', 'post', 'put', 'patch', 'delete'):
                res = getattr(client, method)(url, {}, format='json')
                self.assertIn(res.status_code, (403, 404, 405), f'{method.upper()} {url} -> {res.status_code}')
                self.assertNoMarkers(res, f'{method.upper()} {url}')
        after = {k: type(v).objects.filter(pk=v.pk).values().first() for k, v in self.b.items()}
        self.assertEqual(before, after, 'an Alpha user changed department Bravo records')

    def test_restricted_users_cannot_use_company_wide_endpoints(self):
        client = self.client_for(self.alpha_user)
        for path, spec in _ENDPOINTS(self).items():
            if spec in (ADMIN, ALL_DEPARTMENTS):
                for method in ('get', 'post'):
                    status = getattr(client, method)(path, {}, format='json').status_code
                    self.assertIn(status, (403, 405), f'{method.upper()} {path} -> {status}')

    def test_hod_sees_both_departments(self):
        """Positive control — the markers are real and do show up for HOD."""
        client = self.client_for(self.hod)
        expected = {
            '/api/operations/trips/': ['9999 ZZ', '1111 AA', '4321.5'],
            '/api/operations/subcon-trips/': ['5555.5'],
            '/api/operations/reports/daily/': ['4421.5', '5555.5'],
            '/api/fleet/vehicles/': ['9999 ZZ', '1111 AA'],
            '/api/drivers/drivers/': ['Bravo Onlyone', 'Alpha Person'],
            '/api/preventive/plan/': ['9999 ZZ', '1111 AA', 'Bravo plan comment'],
            '/api/operations/maintenance/': ['Bravo gearbox'],
            '/api/documents/documents/': ['DOCB-777'],
        }
        for path, markers in expected.items():
            text = response_text(client.get(path))
            for marker in markers:
                self.assertIn(marker, text, path)


class ReadIsolationTests(TwoDepartments):

    def test_alpha_still_sees_its_own_data(self):
        client = self.client_for(self.alpha_user)
        for path in ['/api/operations/trips/', '/api/fleet/vehicles/', '/api/drivers/drivers/',
                     '/api/operations/reports/utilization/', '/api/preventive/plan/']:
            text = response_text(client.get(path))
            self.assertIn('1111 AA' if 'drivers' not in path else 'Alpha Person', text, path)

    def test_daily_report_counts_only_alpha(self):
        data = self.client_for(self.alpha_user).get('/api/operations/reports/daily/', {'date': str(TODAY)}).data
        self.assertEqual(data['trips']['amls_revenue'], 100.0)
        self.assertEqual(data['trips']['subcon_revenue'], 0.0)
        self.assertEqual(data['trips']['amls_delivered'], 1)
        self.assertEqual(data['fleet']['total_trucks'], 1)
        self.assertEqual(data['fleet']['total_trailers'], 1)
        self.assertEqual(data['drivers']['total_active'], 1)
        self.assertEqual(data['mtd']['amls_revenue'], 100.0)
        hod = self.client_for(self.hod).get('/api/operations/reports/daily/', {'date': str(TODAY)}).data
        self.assertEqual(hod['trips']['amls_revenue'], 4421.5)
        self.assertEqual(hod['fleet']['total_trucks'], 2)

    def test_monthly_and_maintenance_reports_count_only_alpha(self):
        client = self.client_for(self.alpha_user)
        monthly = client.get('/api/operations/reports/monthly/', {'month': _month()}).data
        self.assertNotIn('4321', str(monthly))
        maint = client.get('/api/operations/reports/maintenance/daily/', {'date': str(TODAY)}).data
        self.assertNotIn('9999 ZZ', str(maint))
        hod_maint = self.client_for(self.hod).get('/api/operations/reports/maintenance/daily/',
                                                   {'date': str(TODAY)}).data
        self.assertIn('9999 ZZ', str(hod_maint))

    def test_send_report_goes_only_to_configured_recipients(self):
        from unittest import mock
        from apps.core.models import ReportConfig
        cfg = ReportConfig.get()
        cfg.recipients = 'hod@example.com, gm@example.com'
        cfg.save()
        self.alpha_user.email = 'alpha@example.com'
        self.alpha_user.save()
        with mock.patch('apps.operations.management.commands.send_daily_report.deliver_daily_report') as send:
            res = self.client_for(self.alpha_user).post(
                '/api/operations/reports/daily/send-email/', {'date': str(TODAY)}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        send.assert_called_once_with(TODAY, ['hod@example.com', 'gm@example.com'])
        self.assertNotIn('alpha@example.com', str(res.data))
        self.assertNoMarkers(res, 'send report')

    def test_document_bundle_ignores_bravo(self):
        res = self.client_for(self.alpha_user).post(
            '/api/documents/documents/bundle/', {'ids': [self.b['document'].id]}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertNoMarkers(res, 'document bundle')

    def test_plan_config_counts_only_own_trucks(self):
        client = self.client_for(self.alpha_user)
        TruckSettings.objects.create(vehicle=self.a_truck)
        plans = client.get('/api/preventive/service-plans/').data
        self.assertEqual([p['truck_count'] for p in plans], [1])          # Alpha's truck only
        jobs = client.get('/api/preventive/jobs/').data
        self.assertEqual(jobs[0]['done_count'], 0)                          # Bravo's tick not counted
        makes = {m['name']: m['plan_trucks'] for m in client.get('/api/preventive/truck-makes/').data}
        self.assertEqual(makes['Shacman'], 1)
        hod_plans = self.client_for(self.hod).get('/api/preventive/service-plans/').data
        self.assertEqual([p['truck_count'] for p in hod_plans], [2])

    def test_sheet_import_ignores_bravo_trucks(self):
        wb = Workbook()
        ws = wb.active
        ws['A3'], ws['B3'], ws['C3'] = 'Sl No', 'Truck No.', '20K Service'
        ws.merge_cells('C3:D3')
        ws['C4'], ws['D4'] = 'Date', 'KM'
        ws.append([1, '9999ZZ', '01.01.2026', 20500])
        ws.append([2, '1111AA', '01.01.2026', 20400])
        out = io.BytesIO()
        wb.save(out)
        out.seek(0)
        out.name = 'plan.xlsx'
        res = self.client_for(self.alpha_user).post('/api/preventive/import/', {'file': out}, format='multipart')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data['unmatched'], ['9999ZZ'])
        self.assertEqual(res.data['services_created'], 1)
        self.assertFalse(ServiceRecord.objects.filter(vehicle=self.b_truck, milestone_km=20000,
                                                      odometer_km=20500).exists())


class WriteIsolationTests(TwoDepartments):

    def post(self, path, body):
        return self.client_for(self.alpha_user).post(path, body, format='json')

    def assertRefused(self, res, field):
        self.assertEqual(res.status_code, 400, res.data)
        self.assertIn('not in your departments', str(res.data.get(field)), res.data)

    def test_writes_into_bravo_are_refused(self):
        trip = {'date': str(TODAY), 'truck': self.a_truck.id, 'trailer': self.a_trailer.id,
                'driver': self.a_driver.id, 'project': self.project.id, 'route': self.route.id,
                'status': 'loading', 'count': 1}
        self.assertRefused(self.post('/api/operations/trips/', {**trip, 'truck': self.b_truck.id}), 'truck')
        self.assertRefused(self.post('/api/operations/trips/', {**trip, 'driver': self.b_driver.id}), 'driver')
        self.assertRefused(self.post('/api/operations/trips/', {**trip, 'trailer': self.b_trailer.id}), 'trailer')
        res = self.client_for(self.alpha_user).patch(
            f'/api/operations/trips/{self.a_trip.id}/', {'truck': self.b_truck.id}, format='json')
        self.assertRefused(res, 'truck')

        self.assertRefused(self.post('/api/operations/maintenance/', {
            'vehicle': self.b_truck.id, 'type': 'mechanical', 'description': 'x',
            'vor_date': str(TODAY)}), 'vehicle')
        self.assertRefused(self.post('/api/operations/attendance/', {
            'driver': self.b_driver.id, 'date': str(TODAY), 'status': 'absent'}), 'driver')
        self.assertRefused(self.post('/api/drivers/leaves/', {
            'driver': self.b_driver.id, 'start_date': str(TODAY), 'end_date': str(TODAY)}), 'driver')
        self.assertRefused(self.post('/api/drivers/assignments/', {
            'driver': self.b_driver.id, 'project': self.project.id, 'assigned_date': str(TODAY)}), 'driver')
        self.assertRefused(self.post('/api/fleet/pairings/', {
            'truck': self.b_truck.id, 'trailer': self.a_trailer.id, 'paired_date': str(TODAY)}), 'truck')
        self.assertRefused(self.post('/api/documents/overrides/', {
            'date': str(TODAY), 'truck': self.b_truck.id, 'driver': self.a_driver.id,
            'project': self.project.id, 'reason': 'Customer needs this load moved today'}), 'truck')

        sub = {'date': str(TODAY), 'subcontractor': self.subcon.id, 'project': self.project.id,
               'route': self.route.id, 'status': 'loading', 'count': 1}
        res = self.post('/api/operations/subcon-trips/', {**sub, 'department': self.bravo.id})
        self.assertEqual(res.status_code, 400, res.data)
        res = self.post('/api/operations/subcon-trips/', sub)
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data['department'], self.alpha.id)     # their only operations department

        res = self.post('/api/fleet/vehicles/bulk/', [{
            'reg_no': '7777 XX', 'make': 'Shacman', 'vehicle_type': 'truck', 'config': '6x4',
            'year': 2025, 'department': 'Bravo Ops'}])
        self.assertFalse(Vehicle.objects.filter(reg_no='7777 XX', department=self.bravo).exists())
        # Owner details of a Bravo truck can't be changed by upload, and the reply reveals nothing of it
        res = self.post('/api/fleet/vehicles/bulk/', [{
            'reg_no': '9999ZZ', 'vehicle_type': 'truck', 'owner_name': 'Hijacker', 'owner_phone': '1'}])
        self.assertEqual(res.data['updated'], 0)
        self.assertNotIn('Bravo Owner Co', str(res.data))
        self.b_truck.refresh_from_db()
        self.assertEqual(self.b_truck.owner_name, 'Bravo Owner Co')
        res = self.post('/api/drivers/drivers/bulk/', [{
            'civil_id': '55555555', 'full_name': 'New Person', 'date_of_birth': '1990-01-01',
            'nationality': 'Omani', 'date_of_hire': '2024-01-01', 'department': 'Bravo Ops'}])
        self.assertFalse(Driver.objects.filter(civil_id='55555555', department=self.bravo).exists())

        res = self.post('/api/preventive/job-status/', {'job': self.job.id, 'vehicle': self.b_truck.id, 'done': False})
        self.assertEqual(res.status_code, 400)
        self.assertTrue(OneOffJobStatus.objects.get(job=self.job, vehicle=self.b_truck).done)
        res = self.post('/api/preventive/trucks/assign-workshop/', {'vehicles': [self.b_truck.id], 'workshop': None})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(TruckSettings.objects.get(vehicle=self.b_truck).workshop, self.workshop)

    def test_alpha_can_still_log_its_own_operations(self):
        res = self.post('/api/operations/attendance/', {
            'driver': self.a_driver.id, 'date': str(TODAY - timedelta(days=3)), 'status': 'absent'})
        self.assertEqual(res.status_code, 201, res.data)
        spare = Vehicle.objects.create(reg_no='3333 AC', make=self.a_truck.make, type='truck',
                                       config=self.a_truck.config, year=2025, department=self.alpha)
        res = self.post('/api/operations/maintenance/', {
            'vehicle': spare.id, 'type': 'mechanical', 'description': 'Brakes',
            'vor_date': str(TODAY)})
        self.assertEqual(res.status_code, 201, res.data)

    def test_transferred_truck_history_stays_with_its_department(self):
        """A truck that moves Alpha → Bravo keeps its Alpha trips visible to Alpha,
        and its Bravo trips hidden from Alpha."""
        from apps.core.departments import transfer_department
        moved_on = TODAY - timedelta(days=5)
        old_trip = Trip.objects.create(
            date=TODAY - timedelta(days=10), truck=self.a_truck, driver=self.a_driver,
            project=self.project, route=self.route, status='loading', logged_by=self.hod)
        self.a_trip.delete()
        transfer_department(self.a_truck, self.bravo, moved_on, user=self.hod)
        new_trip = Trip.objects.create(
            date=TODAY, truck=self.a_truck, driver=self.b_driver, project=self.project,
            route=self.route, status='loading', logged_by=self.hod)
        ids = [t['id'] for t in self.client_for(self.alpha_user).get('/api/operations/trips/').data['results']]
        self.assertIn(old_trip.id, ids)
        self.assertNotIn(new_trip.id, ids)
