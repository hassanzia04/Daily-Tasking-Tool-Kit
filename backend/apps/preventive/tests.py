import io
import re
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import URLResolver, get_resolver
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from apps.core.models import Department, UserProfile
from apps.fleet.models import Vehicle, VehicleConfig, VehicleMake
from apps.operations.models import Workshop

from . import sync
from .importer import import_sheet
from .models import (
    OdometerReading, OneOffJob, OneOffJobStatus, PreventiveSettings, ServicePlan,
    ServiceRecord, ServiceReminderSent, TelematicsBackfill, TelematicsReading, TelematicsUnit, TruckSettings,
)
from .plan import build_plan, estimate_km, next_service, pm_trucks, status_for
from .telematics import IvmsVehicle
from .telematics import configured_providers
from .telematics.cuetrans import CueTransProvider
from .telematics.mix import MixProvider, trip_odometer_is_start

TODAY = date.today()


class PlanFixtures(TestCase):
    """General Transport runs the plan; a documents-only OPAL department doesn't."""

    def setUp(self):
        self.gt = Department.objects.get(name='General Transport')
        self.gt.preventive_maintenance = True
        self.gt.save()
        self.other = Department.objects.create(name='OPAL Project', opal_only=True)

        self.volvo = VehicleMake.objects.create(name='Volvo', vehicle_type='truck')
        self.config = VehicleConfig.objects.create(name='6x4', vehicle_type='truck')
        self.plan = ServicePlan.objects.get(make__isnull=True)   # seeded 5k / 20k / hub greasing

        self.al_noor = Workshop.objects.create(name='Al Noor Garage')
        self.other_ws = Workshop.objects.create(name='Other Garage')

        self.hod = self._user('hod', 'hod')
        self.ops = self._user('ops', 'operations')
        self.mgmt = self._user('mgmt', 'management')
        self.garage = self._user('garage', 'workshop', workshop=self.al_noor)

    def _user(self, username, role, workshop=None):
        user = User.objects.create_user(username, password='pw')
        UserProfile.objects.create(user=user, role=role, all_departments=True, workshop=workshop)
        return user

    def truck(self, reg_no, department=None, make=None, workshop=None):
        truck = Vehicle.objects.create(
            reg_no=reg_no, make=make or self.volvo, type='truck', config=self.config,
            year=2025, department=department or self.gt)
        if workshop:
            TruckSettings.objects.create(vehicle=truck, workshop=workshop)
        return truck

    def service(self, truck, milestone, day, km, **kw):
        return ServiceRecord.objects.create(
            vehicle=truck, milestone_km=milestone, service_date=day, odometer_km=km, **kw)

    def unit(self, truck, external_id='101'):
        return TelematicsUnit.objects.create(vehicle=truck, provider='mix', external_id=external_id)

    def ivms(self, truck, day, km, unit_id='101'):
        return TelematicsReading.objects.create(
            vehicle=truck, provider='mix', unit_id=unit_id, reading_date=day, odometer_km=Decimal(km))

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client


class EstimateTests(PlanFixtures):

    def test_dashboard_anchor_plus_ivms_km_since(self):
        truck = self.truck('3734WB')
        self.unit(truck)
        anchor_day = TODAY - timedelta(days=20)
        self.service(truck, 120000, anchor_day, 120313)
        # IVMS odometer runs ~5k below the dashboard — only the difference counts
        self.ivms(truck, anchor_day, '115000.0')
        self.ivms(truck, TODAY - timedelta(days=1), '133000.0')
        est = estimate_km(truck, list(truck.service_records.all()), [])
        self.assertEqual(est['km'], 120313 + 18000)
        self.assertEqual(est['ivms_km_since'], 18000)
        self.assertEqual(est['anchor']['kind'], 'service')

    def test_newer_manual_reading_recalibrates(self):
        truck = self.truck('3734WB')
        self.unit(truck)
        self.service(truck, 120000, TODAY - timedelta(days=30), 120313)
        reading = OdometerReading.objects.create(
            vehicle=truck, reading_date=TODAY - timedelta(days=3), odometer_km=138000)
        self.ivms(truck, TODAY - timedelta(days=30), '100000')
        self.ivms(truck, TODAY - timedelta(days=3), '110000')
        self.ivms(truck, TODAY, '110500')
        est = estimate_km(truck, list(truck.service_records.all()), [reading])
        self.assertEqual(est['km'], 138500)
        self.assertEqual(est['anchor']['kind'], 'reading')

    def test_no_ivms_history_at_anchor_warns_and_keeps_anchor_km(self):
        truck = self.truck('3734WB')
        self.unit(truck)
        self.service(truck, 120000, TODAY - timedelta(days=30), 120313)
        self.ivms(truck, TODAY, '133000')
        est = estimate_km(truck, list(truck.service_records.all()), [])
        self.assertEqual(est['km'], 120313)
        self.assertIn('does not go back', est['warning'])

    def test_ivms_going_backwards_is_ignored(self):
        truck = self.truck('3734WB')
        self.unit(truck)
        self.service(truck, 120000, TODAY - timedelta(days=10), 120313)
        self.ivms(truck, TODAY - timedelta(days=10), '389000')
        self.ivms(truck, TODAY, '1200')
        est = estimate_km(truck, list(truck.service_records.all()), [])
        self.assertEqual(est['km'], 120313)
        self.assertIn('backwards', est['warning'])

    def test_readings_of_a_previous_unit_are_not_mixed_in(self):
        truck = self.truck('8178DK')
        self.unit(truck, external_id='NEW')
        self.service(truck, 100000, TODAY - timedelta(days=10), 100915)
        self.ivms(truck, TODAY - timedelta(days=10), '380000', unit_id='OLD')
        self.ivms(truck, TODAY, '1500', unit_id='NEW')
        est = estimate_km(truck, list(truck.service_records.all()), [])
        self.assertEqual(est['km'], 100915)
        self.assertIn('does not go back', est['warning'])

    def test_ivms_switched_off_for_truck(self):
        truck = self.truck('3734WB')
        self.unit(truck)
        TruckSettings.objects.create(vehicle=truck, use_telematics=False)
        truck = pm_trucks().get(pk=truck.pk)
        self.service(truck, 120000, TODAY - timedelta(days=10), 120313)
        self.ivms(truck, TODAY - timedelta(days=10), '100000')
        self.ivms(truck, TODAY, '105000')
        est = estimate_km(truck, list(truck.service_records.all()), [])
        self.assertEqual(est['km'], 120313)
        self.assertIsNone(est['ivms_provider'])

    def test_raw_ivms_only_when_no_dashboard_km(self):
        truck = self.truck('3734WB')
        self.unit(truck)
        self.ivms(truck, TODAY, '133412.8')
        est = estimate_km(truck, [], [])
        self.assertEqual(est['km'], 133412)
        self.assertIn('raw IVMS', est['warning'])


class NextServiceTests(PlanFixtures):

    def test_next_after_last_done(self):
        self.assertEqual(next_service(self.plan, {0: 1, 20000: 1, 120000: 1}, 138000), 140000)

    def test_skipped_milestone_is_not_chased(self):
        self.assertEqual(next_service(self.plan, {20000: 1, 60000: 1}, 70000), 80000)

    def test_first_free_service_for_new_truck(self):
        self.assertEqual(next_service(self.plan, {}, 2000), 0)
        self.assertEqual(self.plan.target_km(0), 5000)

    def test_no_history_starts_ahead_of_the_truck(self):
        self.assertEqual(next_service(self.plan, {}, 150000), 160000)

    def test_nothing_known_gives_no_next_service(self):
        self.assertIsNone(next_service(self.plan, {}, None))
        self.truck('7639 HW')
        row = build_plan(pm_trucks(), TODAY)['trucks'][0]
        self.assertIsNone(row['next_service'])
        self.assertEqual(row['status'], 'unknown')

    def test_status_thresholds(self):
        self.assertEqual(status_for(-1, 3000), 'overdue')
        self.assertEqual(status_for(0, 3000), 'due_soon')
        self.assertEqual(status_for(3000, 3000), 'due_soon')
        self.assertEqual(status_for(3001, 3000), 'ok')
        self.assertEqual(status_for(None, 3000), 'unknown')

    def test_make_plan_overrides_default(self):
        shacman = VehicleMake.objects.create(name='Shacman', vehicle_type='truck')
        ServicePlan.objects.create(make=shacman, first_service_km=None, interval_km=10000)
        truck = self.truck('624RA', make=shacman)
        self.service(truck, 30000, TODAY - timedelta(days=5), 30100)
        OdometerReading.objects.create(vehicle=truck, reading_date=TODAY, odometer_km=38000)
        row = build_plan(pm_trucks(), TODAY)['trucks'][0]
        self.assertEqual(row['next_service']['milestone_km'], 40000)
        self.assertEqual(row['next_service']['remaining_km'], 2000)
        self.assertEqual(row['status'], 'due_soon')

    def test_build_plan_columns_and_tasks(self):
        truck = self.truck('2895DK')
        self.service(truck, 0, date(2025, 3, 16), 4176)
        self.service(truck, 100000, date(2026, 1, 4), 98415, tasks_done=['Hub Greasing'])
        OdometerReading.objects.create(vehicle=truck, reading_date=TODAY, odometer_km=118000)
        data = build_plan(pm_trucks(), TODAY)
        labels = [c['label'] for c in data['columns']]
        self.assertEqual(labels, ['1st Free Service', '100K Service', '120K Service'])
        self.assertEqual(data['columns'][1]['tasks'], ['Hub Greasing'])
        row = data['trucks'][0]
        self.assertEqual(row['next_service']['label'], '120K Service')
        self.assertEqual(row['status'], 'due_soon')


class AccessTests(PlanFixtures):

    def test_only_departments_with_the_plan(self):
        self.truck('154HK')
        self.truck('999ZZ', department=self.other)
        regs = [r['reg_no'] for r in self.client_for(self.ops).get('/api/preventive/plan/').data['trucks']]
        self.assertEqual(regs, ['154HK'])

    def test_workshop_user_sees_only_their_trucks(self):
        self.truck('154HK', workshop=self.al_noor)
        self.truck('247DK', workshop=self.other_ws)
        self.truck('867BA')
        res = self.client_for(self.garage).get('/api/preventive/plan/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual([r['reg_no'] for r in res.data['trucks']], ['154HK'])
        self.assertFalse(res.data['can_configure'])

    def test_workshop_user_is_shut_out_of_everything_else(self):
        client = self.client_for(self.garage)
        for url in ['/api/fleet/vehicles/', '/api/drivers/drivers/', '/api/operations/trips/',
                    '/api/operations/maintenance/', '/api/documents/documents/',
                    '/api/documents/compliance/', '/api/preventive/settings/',
                    '/api/preventive/service-plans/']:
            self.assertEqual(client.get(url).status_code, 403, url)
        self.assertEqual(client.get('/api/core/departments/').status_code, 403)

    def test_me_reports_workshop_access(self):
        data = self.client_for(self.garage).get('/api/auth/me/').data
        self.assertEqual(data['role'], 'workshop')
        self.assertTrue(data['is_workshop'])
        self.assertTrue(data['can_access_preventive'])
        self.assertFalse(data['can_access_operations'])
        self.assertEqual(data['workshop']['name'], 'Al Noor Garage')
        self.assertTrue(self.client_for(self.ops).get('/api/auth/me/').data['can_access_preventive'])

    def test_workshop_user_records_service_for_own_truck_only(self):
        mine = self.truck('154HK', workshop=self.al_noor)
        theirs = self.truck('247DK', workshop=self.other_ws)
        client = self.client_for(self.garage)
        body = {'milestone_km': 20000, 'service_date': str(TODAY), 'odometer_km': 20100,
                'workshop': self.other_ws.id, 'tasks_done': []}
        res = client.post('/api/preventive/services/', {**body, 'vehicle': mine.id}, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        record = ServiceRecord.objects.get(pk=res.data['id'])
        self.assertEqual(record.workshop, self.al_noor)      # always their own workshop
        self.assertEqual(record.created_by, self.garage)
        res = client.post('/api/preventive/services/', {**body, 'vehicle': theirs.id}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_workshop_user_can_only_change_comments(self):
        mine = self.truck('154HK', workshop=self.al_noor)
        client = self.client_for(self.garage)
        url = f'/api/preventive/trucks/{mine.id}/settings/'
        self.assertEqual(client.patch(url, {'comments': 'Brake pads next visit'}, format='json').status_code, 200)
        self.assertEqual(client.patch(url, {'workshop': None}, format='json').status_code, 403)
        mine.pm_settings.refresh_from_db()
        self.assertEqual(mine.pm_settings.workshop, self.al_noor)

    def test_management_reads_only(self):
        truck = self.truck('154HK')
        client = self.client_for(self.mgmt)
        self.assertEqual(client.get('/api/preventive/plan/').status_code, 200)
        res = client.post('/api/preventive/readings/', {
            'vehicle': truck.id, 'reading_date': str(TODAY), 'odometer_km': 1000}, format='json')
        self.assertEqual(res.status_code, 403)

    def test_operations_and_workshop_enter_manual_km(self):
        truck = self.truck('154HK', workshop=self.al_noor)
        for user in (self.ops, self.garage):
            res = self.client_for(user).post('/api/preventive/readings/', {
                'vehicle': truck.id, 'reading_date': str(TODAY), 'odometer_km': 119500}, format='json')
            self.assertEqual(res.status_code, 201, res.data)

    def test_user_admin_requires_workshop_for_workshop_role(self):
        admin = User.objects.create_superuser('admin', 'a@x.com', 'pw')
        client = self.client_for(admin)
        res = client.post('/api/admin/users/', {
            'username': 'garage2', 'password': 'longpassword', 'role': 'workshop'}, format='json')
        self.assertEqual(res.status_code, 400)
        res = client.post('/api/admin/users/', {
            'username': 'garage2', 'password': 'longpassword', 'role': 'workshop',
            'workshop': self.al_noor.id}, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data['workshop'], self.al_noor.id)

    def test_no_plan_department_means_no_access(self):
        self.gt.preventive_maintenance = False
        self.gt.save()
        self.assertEqual(self.client_for(self.ops).get('/api/preventive/plan/').status_code, 403)


def api_paths():
    """Every URL the app serves, with ids filled in (pk=1 etc.)."""
    def walk(patterns, prefix):
        for p in patterns:
            route = prefix + str(p.pattern)
            if isinstance(p, URLResolver):
                yield from walk(p.url_patterns, route)
            else:
                yield route
    for route in walk(get_resolver().url_patterns, ''):
        if 'format>' in route:
            continue                                         # .json suffix twins of the same views
        path = re.sub(r'\(\?P<\w+>[^)]*\)', '1', route)      # router (?P<pk>[^/.]+)
        path = re.sub(r'<(?:\w+:)?\w+>', '1', path)          # path('…/<int:pk>/')
        path = path.replace('^', '').replace('$', '').replace('\\', '')
        yield '/' + path


class WorkshopLockdownTests(PlanFixtures):
    """An Outsourced Maintenance user gets nothing outside the maintenance plan —
    checked on every endpoint the app has, so new screens are covered automatically."""

    ALLOWED = ('/api/preventive/', '/api/auth/')     # the plan, and login/logout/me/password

    def test_every_other_endpoint_refuses_every_method(self):
        client = self.client_for(self.garage)
        checked, leaks = 0, []
        for path in sorted(set(api_paths())):
            if not path.startswith('/api/') or path.startswith(self.ALLOWED):
                continue
            for method in ('get', 'post', 'put', 'patch', 'delete'):
                status = getattr(client, method)(path, {}, format='json').status_code
                checked += 1
                if status not in (401, 403):
                    leaks.append(f'{method.upper()} {path} -> {status}')
        self.assertGreater(checked, 200, 'the URL sweep found suspiciously few endpoints')
        self.assertEqual(leaks, [], 'Outsourced Maintenance user reached:\n' + '\n'.join(leaks))

    def test_django_admin_is_closed(self):
        res = self.client_for(self.garage).get('/admin/')
        self.assertEqual(res.status_code, 302)               # non-staff → admin login page
        self.assertIn('/admin/login/', res['Location'])

    def test_account_endpoints_only_touch_own_account(self):
        from rest_framework.authtoken.models import Token
        other_token = Token.objects.create(user=self.ops)
        client = APIClient()
        res = client.post('/api/auth/login/', {'username': 'garage', 'password': 'pw'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['username'], 'garage')
        self.assertEqual(res.data['departments'], [])
        self.assertEqual(res.data['workshop']['name'], 'Al Noor Garage')
        client.credentials(HTTP_AUTHORIZATION=f"Token {res.data['token']}")
        res = client.post('/api/auth/change-password/', {
            'current_password': 'pw', 'new_password': 'a-new-password', 'username': 'ops'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(User.objects.get(username='garage').check_password('a-new-password'))
        self.assertTrue(User.objects.get(username='ops').check_password('pw'))
        client.credentials(HTTP_AUTHORIZATION=f"Token {res.data['token']}")
        self.assertEqual(client.post('/api/auth/logout/').status_code, 200)
        self.assertTrue(Token.objects.filter(key=other_token.key).exists())

    def test_me_shows_no_departments(self):
        data = self.client_for(self.garage).get('/api/auth/me/').data
        self.assertEqual(data['departments'], [])
        self.assertFalse(data['all_departments'])
        self.assertFalse(data['can_access_operations'])

    def test_workshop_user_without_a_workshop_sees_nothing(self):
        lost = self._user('lost', 'workshop')
        self.truck('154HK', workshop=self.al_noor)
        self.assertEqual(self.client_for(lost).get('/api/preventive/plan/').status_code, 403)
        self.assertEqual(pm_trucks(lost).count(), 0)


class WorkshopIsolationTests(PlanFixtures):
    """Workshop A never sees or touches workshop B's trucks, and the other way round."""

    def setUp(self):
        super().setUp()
        self.garage_b = self._user('garage_b', 'workshop', workshop=self.other_ws)
        self.a1 = self.truck('154HK', workshop=self.al_noor)
        self.b1 = self.truck('247DK', workshop=self.other_ws)
        self.unassigned = self.truck('867BA')
        self.off_plan = self.truck('999ZZ', department=self.other, workshop=self.al_noor)
        day = TODAY - timedelta(days=5)
        self.a_service = self.service(self.a1, 20000, day, 20100, workshop=self.al_noor)
        self.b_service = self.service(self.b1, 20000, day, 20200, workshop=self.other_ws)
        self.a_reading = OdometerReading.objects.create(vehicle=self.a1, reading_date=TODAY, odometer_km=21000)
        self.b_reading = OdometerReading.objects.create(vehicle=self.b1, reading_date=TODAY, odometer_km=22000)
        self.job = OneOffJob.objects.create(name='Cruise Control Deactivation')

    def regs(self, user, **params):
        res = self.client_for(user).get('/api/preventive/plan/', params)
        self.assertEqual(res.status_code, 200)
        return [t['reg_no'] for t in res.data['trucks']]

    def test_plan_shows_only_own_trucks_both_ways(self):
        self.assertEqual(self.regs(self.garage), ['154HK'])
        self.assertEqual(self.regs(self.garage_b), ['247DK'])

    def test_filters_cannot_widen_the_view(self):
        self.assertEqual(self.regs(self.garage, workshop=self.other_ws.id), [])
        self.assertEqual(self.regs(self.garage, search='247'), [])
        self.assertEqual(self.regs(self.garage, department=self.other.id), [])
        self.assertEqual(self.regs(self.garage, status='ok,due_soon,overdue,unknown,no_plan'), ['154HK'])

    def test_plan_reveals_no_other_workshop_names(self):
        data = self.client_for(self.garage).get('/api/preventive/plan/').data
        self.assertEqual(data['workshops'], [{'id': self.al_noor.id, 'name': 'Al Noor Garage'}])
        self.assertEqual(data['departments'], [])
        self.assertEqual(data['last_sync_error'], '')
        self.assertNotIn('Other Garage', str(data))
        self.assertNotIn('247DK', str(data))

    def test_excel_export_has_only_own_trucks(self):
        res = self.client_for(self.garage).get('/api/preventive/plan/export/')
        ws = load_workbook(io.BytesIO(res.content)).active
        regs = [ws.cell(row=r, column=2).value for r in range(5, ws.max_row + 1)]
        self.assertEqual(regs, ['154HK'])
        everything = ' '.join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)
        self.assertNotIn('247DK', everything)
        self.assertNotIn('Other Garage', everything)

    def test_service_entries_isolated(self):
        client = self.client_for(self.garage)
        listed = client.get('/api/preventive/services/').data
        self.assertEqual([r['id'] for r in listed['results']], [self.a_service.id])
        self.assertEqual(client.get('/api/preventive/services/', {'vehicle': self.b1.id}).data['count'], 0)
        url = f'/api/preventive/services/{self.b_service.id}/'
        self.assertEqual(client.get(url).status_code, 404)
        self.assertEqual(client.patch(url, {'odometer_km': 1}, format='json').status_code, 404)
        self.assertEqual(client.put(url, {}, format='json').status_code, 404)
        self.assertEqual(client.delete(url).status_code, 404)
        for truck in (self.b1, self.unassigned, self.off_plan):
            res = client.post('/api/preventive/services/', {
                'vehicle': truck.id, 'milestone_km': 40000, 'service_date': str(TODAY),
                'odometer_km': 40000}, format='json')
            self.assertEqual(res.status_code, 400, truck.reg_no)
        # Moving their own entry onto someone else's truck is refused too
        res = client.patch(f'/api/preventive/services/{self.a_service.id}/', {'vehicle': self.b1.id}, format='json')
        self.assertEqual(res.status_code, 400)
        self.b_service.refresh_from_db()
        self.assertEqual(self.b_service.odometer_km, 20200)
        self.assertEqual(ServiceRecord.objects.filter(vehicle=self.b1).count(), 1)

    def test_km_readings_isolated(self):
        client = self.client_for(self.garage)
        listed = client.get('/api/preventive/readings/').data
        self.assertEqual([r['id'] for r in listed['results']], [self.a_reading.id])
        url = f'/api/preventive/readings/{self.b_reading.id}/'
        self.assertEqual(client.get(url).status_code, 404)
        self.assertEqual(client.delete(url).status_code, 404)
        res = client.post('/api/preventive/readings/', {
            'vehicle': self.b1.id, 'reading_date': str(TODAY), 'odometer_km': 30000}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(OdometerReading.objects.filter(vehicle=self.b1).count(), 1)

    def test_jobs_and_comments_isolated(self):
        client = self.client_for(self.garage)
        res = client.post('/api/preventive/job-status/', {
            'job': self.job.id, 'vehicle': self.b1.id, 'done': True}, format='json')
        self.assertEqual(res.status_code, 400)
        res = client.patch(f'/api/preventive/trucks/{self.b1.id}/settings/', {'comments': 'x'}, format='json')
        self.assertEqual(res.status_code, 404)
        self.assertFalse(OneOffJobStatus.objects.filter(vehicle=self.b1).exists())
        self.assertEqual(TruckSettings.objects.get(vehicle=self.b1).comments, '')

    def test_reassigning_a_truck_moves_access_immediately(self):
        res = self.client_for(self.ops).post('/api/preventive/trucks/assign-workshop/', {
            'vehicles': [self.a1.id], 'workshop': self.other_ws.id}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.regs(self.garage), [])
        self.assertEqual(sorted(self.regs(self.garage_b)), ['154HK', '247DK'])
        client = self.client_for(self.garage)
        self.assertEqual(client.get(f'/api/preventive/services/{self.a_service.id}/').status_code, 404)
        self.assertEqual(client.get(f'/api/preventive/readings/{self.a_reading.id}/').status_code, 404)

    def test_operations_still_see_every_workshop(self):
        self.assertEqual(sorted(self.regs(self.ops)), ['154HK', '247DK', '867BA'])
        self.assertEqual(len(self.client_for(self.ops).get('/api/preventive/plan/').data['workshops']), 2)


REFUSED = 'refused'


class WorkshopEndpointInventoryTests(PlanFixtures):
    """Guard rail for new endpoints. Every URL an Outsourced Maintenance user is let
    near (/api/preventive/, /api/auth/) must be listed below, either as REFUSED
    (checked here: every method must be refused) or with the tests that prove it
    only shows and changes their own workshop's trucks. Adding an endpoint without
    classifying it here fails the build. Every other URL is covered by
    WorkshopLockdownTests, which needs no list."""

    WORKSHOP_PREFIXES = ('/api/preventive/', '/api/auth/')
    # Outside /api/: Django admin (staff only), DRF's login page, uploaded media
    NON_API_PREFIXES = ('/admin/', '/api-auth/', '/media/')

    ENDPOINTS = {
        # Day-to-day plan work — open to workshop users, scoped to their trucks
        '/api/preventive/plan/': [
            'WorkshopIsolationTests.test_plan_shows_only_own_trucks_both_ways',
            'WorkshopIsolationTests.test_filters_cannot_widen_the_view',
            'WorkshopIsolationTests.test_plan_reveals_no_other_workshop_names',
        ],
        '/api/preventive/plan/export/': ['WorkshopIsolationTests.test_excel_export_has_only_own_trucks'],
        '/api/preventive/services/': ['WorkshopIsolationTests.test_service_entries_isolated'],
        '/api/preventive/services/1/': [
            'WorkshopIsolationTests.test_service_entries_isolated',
            'WorkshopIsolationTests.test_reassigning_a_truck_moves_access_immediately',
        ],
        '/api/preventive/readings/': ['WorkshopIsolationTests.test_km_readings_isolated'],
        '/api/preventive/readings/1/': [
            'WorkshopIsolationTests.test_km_readings_isolated',
            'WorkshopIsolationTests.test_reassigning_a_truck_moves_access_immediately',
        ],
        '/api/preventive/job-status/': ['WorkshopIsolationTests.test_jobs_and_comments_isolated'],
        '/api/preventive/trucks/1/settings/': [
            'WorkshopIsolationTests.test_jobs_and_comments_isolated',
            'AccessTests.test_workshop_user_can_only_change_comments',
        ],
        # Own account only
        '/api/auth/login/': ['WorkshopLockdownTests.test_account_endpoints_only_touch_own_account'],
        '/api/auth/logout/': ['WorkshopLockdownTests.test_account_endpoints_only_touch_own_account'],
        '/api/auth/change-password/': ['WorkshopLockdownTests.test_account_endpoints_only_touch_own_account'],
        '/api/auth/me/': ['WorkshopLockdownTests.test_me_shows_no_departments'],
        # Plan configuration — HOD / Operations only
        '/api/preventive/': REFUSED,
        '/api/preventive/settings/': REFUSED,
        '/api/preventive/settings/sync-now/': REFUSED,
        '/api/preventive/import/': REFUSED,
        '/api/preventive/truck-makes/': REFUSED,
        '/api/preventive/trucks/assign-workshop/': REFUSED,
        '/api/preventive/jobs/': REFUSED,
        '/api/preventive/jobs/1/': REFUSED,
        '/api/preventive/service-plans/': REFUSED,
        '/api/preventive/service-plans/1/': REFUSED,
    }

    def test_every_workshop_reachable_endpoint_is_classified(self):
        found = {p for p in api_paths() if p.startswith(self.WORKSHOP_PREFIXES)}
        new = sorted(found - set(self.ENDPOINTS))
        self.assertEqual(new, [], (
            'New endpoint(s) an Outsourced Maintenance user may reach:\n  ' + '\n  '.join(new) +
            '\nAdd each to WorkshopEndpointInventoryTests.ENDPOINTS — REFUSED if workshop users must not '
            'use it, otherwise the names of tests proving workshop A cannot see or change workshop B\'s data.'))
        gone = sorted(set(self.ENDPOINTS) - found)
        self.assertEqual(gone, [], 'Listed endpoints that no longer exist — remove them: ' + ', '.join(gone))

    def test_no_unexpected_urls_outside_the_api(self):
        stray = sorted(p for p in set(api_paths())
                       if not p.startswith('/api/') and not p.startswith(self.NON_API_PREFIXES))
        self.assertEqual(stray, [], 'URLs outside /api/ that no isolation test covers: ' + ', '.join(stray))

    def test_refused_endpoints_refuse_every_method(self):
        client = self.client_for(self.garage)
        for path, cover in self.ENDPOINTS.items():
            if cover != REFUSED:
                continue
            for method in ('get', 'post', 'put', 'patch', 'delete'):
                status = getattr(client, method)(path, {}, format='json').status_code
                self.assertIn(status, (401, 403), f'{method.upper()} {path} -> {status}')

    def test_listed_tests_exist(self):
        for path, cover in self.ENDPOINTS.items():
            if cover == REFUSED:
                continue
            self.assertTrue(cover, f'{path} lists no tests')
            for name in cover:
                cls_name, _, method = name.partition('.')
                cls = globals().get(cls_name)
                self.assertTrue(cls is not None and hasattr(cls, method),
                                f'{path}: test {name} does not exist')


class ValidationTests(PlanFixtures):

    def post(self, user, **body):
        return self.client_for(user).post('/api/preventive/services/', body, format='json')

    def test_duplicate_milestone(self):
        truck = self.truck('154HK')
        self.service(truck, 20000, TODAY - timedelta(days=10), 20100)
        res = self.post(self.ops, vehicle=truck.id, milestone_km=20000,
                        service_date=str(TODAY), odometer_km=20500)
        self.assertEqual(res.status_code, 400)
        self.assertIn('already recorded', str(res.data))

    def test_services_must_be_in_order(self):
        truck = self.truck('154HK')
        self.service(truck, 40000, TODAY - timedelta(days=10), 40100)
        res = self.post(self.ops, vehicle=truck.id, milestone_km=60000,
                        service_date=str(TODAY), odometer_km=39000)
        self.assertEqual(res.status_code, 400)
        self.assertIn('must come after', str(res.data))

    def test_future_date(self):
        truck = self.truck('154HK')
        res = self.post(self.ops, vehicle=truck.id, milestone_km=20000,
                        service_date=str(TODAY + timedelta(days=1)), odometer_km=20000)
        self.assertEqual(res.status_code, 400)

    def test_manual_reading_below_a_service(self):
        truck = self.truck('154HK')
        self.service(truck, 120000, TODAY - timedelta(days=10), 119865)
        res = self.client_for(self.ops).post('/api/preventive/readings/', {
            'vehicle': truck.id, 'reading_date': str(TODAY), 'odometer_km': 11986}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('check the reading', str(res.data))


class CueTransDirectKmTests(PlanFixtures):
    """CueTrans: its odometer is the current km, compared with the last service.
    MiX keeps counting km driven since the last recorded km."""

    def cue(self, truck):
        return TelematicsUnit.objects.create(vehicle=truck, provider='cuetrans', external_id='124_1')

    def cue_km(self, truck, day, km):
        return TelematicsReading.objects.create(
            vehicle=truck, provider='cuetrans', unit_id='124_1', reading_date=day, odometer_km=Decimal(km))

    def est(self, truck):
        truck = pm_trucks().get(pk=truck.pk)
        return estimate_km(truck, list(truck.service_records.all()), list(truck.odometer_readings.all()))

    def test_old_service_compared_with_cuetrans_odometer(self):
        truck = self.truck('7961MR')
        self.cue(truck)
        self.service(truck, 160000, TODAY - timedelta(days=60), 159800)
        self.cue_km(truck, TODAY, 181200)          # first CueTrans reading is today
        est = self.est(truck)
        self.assertEqual((est['km'], est['as_of'], est['warning']), (181200, TODAY, ''))
        self.assertTrue(est['ivms_direct'])
        self.assertEqual(est['ivms_km_since'], 181200 - 159800)
        row = build_plan(pm_trucks().filter(pk=truck.pk), TODAY)['trucks'][0]
        self.assertEqual(row['next_service']['milestone_km'], 180000)
        self.assertEqual(row['status'], 'overdue')

    def test_no_service_uses_odometer_without_warning(self):
        truck = self.truck('7961MR')
        self.cue(truck)
        self.cue_km(truck, TODAY, 166963)
        est = self.est(truck)
        self.assertEqual((est['km'], est['warning']), (166963, ''))

    def test_odometer_below_last_service_keeps_service_km(self):
        truck = self.truck('7961MR')
        self.cue(truck)
        self.service(truck, 160000, TODAY - timedelta(days=10), 159800)
        self.cue_km(truck, TODAY, 150000)
        est = self.est(truck)
        self.assertEqual(est['km'], 159800)
        self.assertIn('below the last recorded km', est['warning'])

    def test_manual_reading_overrides_and_counts_on(self):
        truck = self.truck('7961MR')
        self.cue(truck)
        self.service(truck, 160000, TODAY - timedelta(days=60), 159800)
        self.cue_km(truck, TODAY - timedelta(days=5), 175000)
        OdometerReading.objects.create(vehicle=truck, reading_date=TODAY - timedelta(days=5),
                                       odometer_km=172000, entered_by=self.ops)
        self.cue_km(truck, TODAY, 175900)
        est = self.est(truck)
        self.assertEqual(est['km'], 172000 + 900)
        self.assertFalse(est['ivms_direct'])

    def test_newer_service_than_last_report(self):
        truck = self.truck('3034DK')
        self.cue(truck)
        self.cue_km(truck, TODAY - timedelta(days=150), 198763)   # unit silent since
        self.service(truck, 200000, TODAY - timedelta(days=3), 200100)
        est = self.est(truck)
        self.assertEqual((est['km'], est['as_of']), (200100, TODAY - timedelta(days=3)))

    def test_mix_unchanged(self):
        truck = self.truck('4451MS')
        self.unit(truck)
        self.service(truck, 120000, TODAY - timedelta(days=20), 120313)
        self.ivms(truck, TODAY - timedelta(days=20), 389000)
        self.ivms(truck, TODAY, 390500)
        est = self.est(truck)
        self.assertEqual(est['km'], 120313 + 1500)
        self.assertFalse(est['ivms_direct'])


class MatchingTests(PlanFixtures):

    def provider(self):
        p = mock.Mock()
        p.code, p.name = 'mix', 'MiX Telematics'
        return p

    def iv(self, external_id, registration, description='', active=True, last=None, km=100.0):
        return IvmsVehicle(external_id, registration, description, active, km,
                           last or timezone.now())

    def test_registration_written_any_way_matches(self):
        trucks = [self.truck(r) for r in ('4451MS', '5865 BK', '2627RH', '154/HK')]
        linked, unmatched = sync.link_units(self.provider(), [
            self.iv('1', '4451 MS'), self.iv('2', '5865-BK'), self.iv('3', '2627/rh'), self.iv('4', '154HK'),
            self.iv('5', '9999 ZZ'),
        ])
        self.assertEqual({t.id for t in trucks}, set(linked))
        self.assertEqual([u['name'] for u in unmatched], ['9999 ZZ'])

    def test_same_plate_written_twice_links_the_plan_truck(self):
        old = self.truck('6589DS', department=self.other)      # left behind, plan off
        plan_truck = self.truck('6589 DS')                      # in the plan
        linked, _ = sync.link_units(self.provider(), [self.iv('77', '6589DS')])
        self.assertIn(plan_truck.id, linked)
        self.assertNotIn(old.id, linked)

    def test_plate_in_description(self):
        truck = self.truck('8042DS')
        linked, _ = sync.link_units(self.provider(), [
            self.iv('7', '', 'OTO - 8042 DS - Volvo Prime Mover')])
        self.assertIn(truck.id, linked)
        self.assertEqual(truck.telematics_unit.external_id, '7')

    def test_prefers_active_most_recent_unit(self):
        truck = self.truck('4451MS')
        old = timezone.now() - timedelta(days=90)
        sync.link_units(self.provider(), [
            self.iv('old', '4451MS', active=False, last=old), self.iv('new', '4451 MS')])
        self.assertEqual(TelematicsUnit.objects.get(vehicle=truck).external_id, 'new')

    def test_unit_moving_to_another_truck(self):
        a, b = self.truck('4451MS'), self.truck('2627RH')
        sync.link_units(self.provider(), [self.iv('U1', '4451MS')])
        sync.link_units(self.provider(), [self.iv('U1', '2627RH')])
        self.assertFalse(TelematicsUnit.objects.filter(vehicle=a).exists())
        self.assertEqual(TelematicsUnit.objects.get(vehicle=b).external_id, 'U1')


class SyncTests(PlanFixtures):

    def fake_provider(self):
        provider = mock.Mock()
        provider.code, provider.name = 'mix', 'MiX Telematics'
        last_trip = timezone.make_aware(datetime.combine(TODAY, datetime.min.time())) + timedelta(hours=8)
        provider.fetch_vehicles.return_value = [
            IvmsVehicle('101', '3734 WB', '', True, 133412.8, last_trip)]
        anchor = TODAY - timedelta(days=20)
        provider.fetch_daily_odometers.return_value = {
            '101': {anchor - timedelta(days=2): 114000.0, anchor: 115000.0}}
        return provider

    def test_sync_stores_latest_and_backfills_anchor_day(self):
        truck = self.truck('3734WB')
        self.service(truck, 120000, TODAY - timedelta(days=20), 120313)
        provider = self.fake_provider()
        with mock.patch.object(sync, 'configured_providers', return_value=[provider]):
            summary, unmatched = sync.sync_all(TODAY)
        self.assertIn('1 trucks linked', summary)
        provider.fetch_daily_odometers.assert_called_once_with(
            TODAY - timedelta(days=26), TODAY - timedelta(days=20))
        est = estimate_km(pm_trucks().get(pk=truck.pk), list(truck.service_records.all()), [])
        self.assertEqual(est['km'], 120313 + 18413)

        # Second refresh never asks for the same history again
        with mock.patch.object(sync, 'configured_providers', return_value=[provider]):
            sync.sync_all(TODAY)
        self.assertEqual(provider.fetch_daily_odometers.call_count, 1)
        self.assertEqual(TelematicsBackfill.objects.count(), 1)

    def test_run_due_sync_once_a_day_after_the_hour(self):
        cfg = PreventiveSettings.get()
        cfg.sync_hour = 5
        cfg.save()
        early = timezone.make_aware(datetime.combine(TODAY, datetime.min.time())) + timedelta(hours=4)
        later = early + timedelta(hours=2)
        with mock.patch.object(sync, 'sync_all', return_value=('ok', [])) as run:
            self.assertIsNone(sync.run_due_sync(early))
            self.assertEqual(sync.run_due_sync(later), 'ok')
            self.assertIsNone(sync.run_due_sync(later + timedelta(hours=1)))
            self.assertEqual(run.call_count, 1)
            # "Refresh now" runs again the same day
            PreventiveSettings.objects.filter(pk=1).update(sync_requested_at=timezone.now())
            self.assertEqual(sync.run_due_sync(later + timedelta(hours=2)), 'ok')
            self.assertEqual(run.call_count, 2)

    def test_sync_without_provider_is_skipped(self):
        with mock.patch.object(sync, 'configured_providers', return_value=[]):
            summary, _ = sync.sync_all(TODAY)
        self.assertIn('skipped', summary)


VEHICLES_XML = """<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>
<GetVehiclesListResponse xmlns="http://www.omnibridge.com/SDKWebServices/AssetData"><GetVehiclesListResult>
<Vehicle><ID>11</ID><RegistrationNumber>4451 MS</RegistrationNumber><Description>Al Madina - 4451 MS</Description>
<Active>true</Active><LastOdometer>128891.1</LastOdometer><LastTrip>2026-10-09T04:29:04</LastTrip></Vehicle>
<Vehicle><ID>12</ID><RegistrationNumber></RegistrationNumber><Description>Spare</Description>
<Active>false</Active><LastOdometer>0</LastOdometer><LastTrip>1753-01-01T00:00:00</LastTrip></Vehicle>
</GetVehiclesListResult></GetVehiclesListResponse></soap:Body></soap:Envelope>"""

LOGIN_XML = """<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>
<LoginResponse xmlns="http://www.omnibridge.com/SDKWebServices/Core"><LoginResult>
<Indicator>Success</Indicator><Token>abc</Token></LoginResult></LoginResponse></soap:Body></soap:Envelope>"""


def trips_xml(trips):
    body = ''.join(
        f'<TripWithTotals><Trip><VehicleID>{v}</VehicleID><TripStart>{s}</TripStart><TripEnd>{e}</TripEnd></Trip>'
        f'<TripDistance>{d}</TripDistance><Odometer>{o}</Odometer></TripWithTotals>'
        for v, s, e, d, o in trips)
    return ('<?xml version="1.0" encoding="utf-8"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
            '<soap:Body><GetTripsWithTotalsForDateRangeResponse xmlns="http://www.omnibridge.com/SDKWebServices/AssetData">'
            f'<GetTripsWithTotalsForDateRangeResult>{body}</GetTripsWithTotalsForDateRangeResult>'
            '</GetTripsWithTotalsForDateRangeResponse></soap:Body></soap:Envelope>')


class MixProviderTests(TestCase):

    def provider(self, *replies):
        p = MixProvider('https://mix.example/WebServices', 'user', 'pw', '302', 'UTC')
        p.session = mock.Mock()
        p.session.post.side_effect = [mock.Mock(status_code=200, content=r.encode()) for r in replies]
        return p

    def test_vehicles(self):
        p = self.provider(LOGIN_XML, VEHICLES_XML)
        vehicles = p.fetch_vehicles()
        self.assertEqual(len(vehicles), 2)
        self.assertEqual(vehicles[0].registration, '4451 MS')
        self.assertEqual(vehicles[0].odometer_km, 128891.1)
        self.assertEqual(vehicles[0].last_trip_at, datetime(2026, 10, 9, 4, 29, 4, tzinfo=dt_timezone.utc))
        self.assertIsNone(vehicles[1].last_trip_at)
        self.assertIsNone(vehicles[1].odometer_km)

    def test_login_failure(self):
        bad = LOGIN_XML.replace('Success', 'InvalidCredentials')
        p = self.provider(bad)
        with self.assertRaisesMessage(Exception, 'login failed'):
            p.fetch_vehicles()

    def test_daily_odometers_take_last_trip_of_each_oman_day(self):
        trips = [
            # UTC times; Oman is UTC+4, so 21:00 UTC on the 7th is the 8th locally
            ('11', '2026-10-07T05:00:00', '2026-10-07T07:00:00', 100, '1100'),
            ('11', '2026-10-07T20:00:00', '2026-10-07T21:00:00', 50, '1150'),
            ('11', '2026-10-08T06:00:00', '2026-10-08T09:00:00', 200, '1350'),
        ]
        p = self.provider(LOGIN_XML, trips_xml(trips))
        days = p.fetch_daily_odometers(date(2026, 10, 7), date(2026, 10, 8))
        self.assertEqual(days['11'], {date(2026, 10, 7): 1100.0, date(2026, 10, 8): 1350.0})

    def test_detects_start_odometers(self):
        t = lambda h: datetime(2026, 10, 7, h, tzinfo=dt_timezone.utc)
        end_readings = [('1', t(1), t(2), 100.0, 1100.0), ('1', t(3), t(4), 40.0, 1140.0),
                        ('1', t(5), t(6), 300.0, 1440.0)]
        start_readings = [('1', t(1), t(2), 100.0, 1000.0), ('1', t(3), t(4), 40.0, 1100.0),
                          ('1', t(5), t(6), 300.0, 1140.0)]
        self.assertFalse(trip_odometer_is_start(end_readings))
        self.assertTrue(trip_odometer_is_start(start_readings))

    @override_settings(MIX_USERNAME='', MIX_PASSWORD='', MIX_ORGANISATION_ID='')
    def test_not_configured(self):
        self.assertIsNone(MixProvider.from_settings())


CUETRANS_LIVE = {
    'error': None, 'isError': False,
    'data': [
        {'ownerId': 'NA', 'ownerName': 'Al Madina Logistics', 'driverCivilId': 'NA', 'driverName': 'NoResource',
         'vehicleId': '124_103', 'vehiclePlateNo': '7963 MR', 'vehicleChassisNo': 'JHDSH1EF391S11364',
         'vehicleType': 'HCV, HINO, GH8JLSA 4X2', 'status': 'ON', 'speed': 0, 'heading': 174.0,
         'lastUpdate': 1783961100000, 'odometer': 51800, 'location': '23.6711998, 57.9726361'},
        {'vehicleId': '124_104', 'vehiclePlateNo': '3034 DK', 'vehicleType': 'HCV, HINO', 'status': 'OFF',
         'lastUpdate': None, 'odometer': 0},
        {'vehicleId': 'NA', 'vehiclePlateNo': '1111 XX', 'odometer': 5},
    ],
}


class CueTransProviderTests(TestCase):

    def provider(self, *replies):
        p = CueTransProvider('https://cue.example/ivms.api/', 'KEY', 'hse@example.com', 'pw')
        p.session = mock.Mock()
        p.session.post.side_effect = [mock.Mock(status_code=200, json=mock.Mock(return_value=r))
                                      for r in replies]
        return p

    def test_vehicles(self):
        p = self.provider({'loginToken': 'TOKEN'}, CUETRANS_LIVE)
        vehicles = p.fetch_vehicles()
        self.assertEqual([v.external_id for v in vehicles], ['124_103', '124_104'])
        first, second = vehicles
        self.assertEqual(first.registration, '7963 MR')
        self.assertEqual(first.odometer_km, 51800.0)
        self.assertEqual(first.last_trip_at, datetime.fromtimestamp(1783961100, tz=dt_timezone.utc))
        self.assertIsNone(second.odometer_km)
        self.assertIsNone(second.last_trip_at)

        login, live = p.session.post.call_args_list
        self.assertEqual(login.args[0], 'https://cue.example/ivms.api/getIVMSLoginToken')
        self.assertEqual(login.kwargs['params'], {'api_key': 'KEY'})
        self.assertEqual(login.kwargs['json'], {'userName': 'hse@example.com', 'password': 'pw'})
        self.assertEqual(live.args[0], 'https://cue.example/ivms.api/getIVMSLiveStatus')
        self.assertEqual(live.kwargs['json'], {'loginToken': 'TOKEN'})

    def test_login_failure(self):
        p = self.provider({'loginToken': None})
        with self.assertRaisesMessage(Exception, 'login failed'):
            p.fetch_vehicles()

    def test_api_error(self):
        p = self.provider({'loginToken': 'TOKEN'}, {'isError': True, 'error': 'Invalid token', 'data': None})
        with self.assertRaisesMessage(Exception, 'Invalid token'):
            p.fetch_vehicles()

    def test_gateway_error_object(self):
        # What the live gateway returns (HTTP 403) for a missing or wrong api_key
        p = CueTransProvider('https://cue.example/ivms.api', 'KEY', 'u', 'pw')
        p.session = mock.Mock()
        p.session.post.return_value = mock.Mock(status_code=403, json=mock.Mock(return_value={
            'error': {'code': 'API_KEY_MISSING', 'message': 'No api_key was supplied.'}}))
        with self.assertRaisesMessage(Exception, 'CueTrans getIVMSLoginToken: No api_key was supplied.'):
            p.fetch_vehicles()

    def test_network_error_hides_api_key(self):
        import requests
        p = CueTransProvider('https://cue.example/ivms.api', 'SECRETKEY', 'u', 'pw')
        p.session = mock.Mock()
        p.session.post.side_effect = requests.ConnectionError('https://cue.example/?api_key=SECRETKEY')
        with self.assertRaises(Exception) as ctx:
            p.fetch_vehicles()
        self.assertNotIn('SECRETKEY', str(ctx.exception))

    @override_settings(CUETRANS_API_KEY='', CUETRANS_USERNAME='', CUETRANS_PASSWORD='')
    def test_not_configured(self):
        self.assertIsNone(CueTransProvider.from_settings())

    @override_settings(MIX_USERNAME='u', MIX_PASSWORD='p', MIX_ORGANISATION_ID='1',
                       CUETRANS_API_KEY='k', CUETRANS_USERNAME='u', CUETRANS_PASSWORD='p')
    def test_mix_comes_first(self):
        self.assertEqual([p.code for p in configured_providers()], ['mix', 'cuetrans'])


class MultiProviderSyncTests(PlanFixtures):
    """A truck listed by MiX and CueTrans goes to the one that reported most recently."""

    def make_provider(self, code, name, vehicles, has_history=True):
        p = mock.Mock()
        p.code, p.name, p.has_history = code, name, has_history
        p.fetch_vehicles.return_value = vehicles
        p.fetch_daily_odometers.return_value = {}
        return p

    def run_sync(self, mix_vehicles, cue_vehicles):
        mix = self.make_provider('mix', 'MiX Telematics', mix_vehicles)
        cue = self.make_provider('cuetrans', 'CueTrans IVMS', cue_vehicles, has_history=False)
        with mock.patch.object(sync, 'configured_providers', return_value=[mix, cue]):
            return sync.sync_all(TODAY)

    def test_moved_from_mix_to_cuetrans(self):
        truck = self.truck('4451MS')
        now = timezone.now()
        stale_mix = [IvmsVehicle('M1', '4451 MS', '', True, 1000.0, now - timedelta(days=120))]
        summary, unmatched = self.run_sync(stale_mix, [IvmsVehicle('124_1', '4451MS', '', True, 9000.0, now)])
        unit = TelematicsUnit.objects.get(vehicle=truck)
        self.assertEqual((unit.provider, unit.external_id), ('cuetrans', '124_1'))
        self.assertEqual(unmatched, [])
        self.assertIn('MiX Telematics: 0 trucks linked', summary)
        self.assertIn('CueTrans IVMS: 1 trucks linked', summary)
        self.assertFalse(TelematicsReading.objects.filter(vehicle=truck, provider='mix').exists())

    def test_moved_from_cuetrans_to_mix_later(self):
        truck = self.truck('7963MR')
        now = timezone.now()
        self.run_sync([], [IvmsVehicle('124_103', '7963 MR', '', True, 51800.0, now - timedelta(days=60))])
        self.assertEqual(TelematicsUnit.objects.get(vehicle=truck).provider, 'cuetrans')
        # Months later the truck has MiX; CueTrans still lists its old, silent unit
        self.run_sync([IvmsVehicle('M9', '7963MR', '', True, 60000.0, now)],
                      [IvmsVehicle('124_103', '7963 MR', '', True, 51800.0, now - timedelta(days=60))])
        unit = TelematicsUnit.objects.get(vehicle=truck)
        self.assertEqual((unit.provider, unit.external_id), ('mix', 'M9'))

    def test_live_on_both_does_not_flip(self):
        truck = self.truck('4451MS')
        now = timezone.now()
        self.run_sync([IvmsVehicle('M1', '4451 MS', '', True, 1000.0, now)],
                      [IvmsVehicle('124_1', '4451MS', '', True, 9000.0, now - timedelta(hours=3))])
        self.assertEqual(TelematicsUnit.objects.get(vehicle=truck).provider, 'mix')
        # Next day CueTrans reported a few hours later than MiX — not enough to switch
        self.run_sync([IvmsVehicle('M1', '4451 MS', '', True, 1100.0, now)],
                      [IvmsVehicle('124_1', '4451MS', '', True, 9100.0, now + timedelta(hours=5))])
        self.assertEqual(TelematicsUnit.objects.get(vehicle=truck).provider, 'mix')

    def test_inactive_unit_gives_way(self):
        truck = self.truck('4451MS')
        now = timezone.now()
        self.run_sync([IvmsVehicle('M1', '4451 MS', '', True, 1000.0, now)], [])
        self.run_sync([IvmsVehicle('M1', '4451 MS', '', False, 1000.0, now)],
                      [IvmsVehicle('124_1', '4451MS', '', True, 9000.0, now - timedelta(days=2))])
        self.assertEqual(TelematicsUnit.objects.get(vehicle=truck).provider, 'cuetrans')

    def test_no_backfill_without_history(self):
        truck = self.truck('7963MR')
        self.service(truck, 20000, TODAY - timedelta(days=20), 20100)
        cue = self.make_provider('cuetrans', 'CueTrans IVMS', [
            IvmsVehicle('124_103', '7963 MR', '', True, 51800.0, timezone.now())], has_history=False)
        with mock.patch.object(sync, 'configured_providers', return_value=[cue]):
            sync.sync_all(TODAY)
        cue.fetch_daily_odometers.assert_not_called()
        self.assertFalse(TelematicsBackfill.objects.exists())


def tracking_sheet():
    """The Services Tracking Sheet layout (rows 3-4 headers, merged groups)."""
    wb = Workbook()
    ws = wb.active
    ws['A1'] = 'MAINTENANCE & SERVIES TRACKING SHEET'
    heads = {'A3': 'Sl No', 'B3': 'Truck No. ', 'C3': 'Trailer No. ', 'D3': 'Current Reading 06.10.2026',
             'E3': 'Cruise Control Deactivation', 'F3': 'PLAN/COMMENTS', 'G3': '1st Free Service',
             'I3': '20K Service', 'K3': '100K Service', 'N3': '120K SERVICE'}
    for cell, value in heads.items():
        ws[cell] = value
    for col in 'ABCDEF':
        ws.merge_cells(f'{col}3:{col}4')
    for rng in ('G3:H3', 'I3:J3', 'K3:M3', 'N3:O3'):
        ws.merge_cells(rng)
    for cell, value in {'G4': 'Date', 'H4': 'KM', 'I4': 'Date', 'J4': 'KM', 'K4': 'Date', 'L4': 'KM',
                        'M4': 'Hub-Gressing ', 'N4': 'Date', 'O4': 'KM'}.items():
        ws[cell] = value
    rows = [
        [1, '3734WB', '3389 DA', 138085, 'Done', None, '16.03.2025', 4557, '11.06.2025', 19827,
         '08.04.2026', 101031, 'Done', '12.08.2026', 120313],
        [2, '9305ML', '8221 HW', None, 'PENDING', 'Service Due but Vehicle under repair after accident ',
         '17.03.2025', 3372, None, None, datetime(2026, 2, 12), 101076, 'Done', None, None],
        [3, '1111XX', '', 5000, 'Done', None, None, None, None, None, None, None, None, None, None],
    ]
    for r, values in enumerate(rows, start=5):
        for c, value in enumerate(values, start=1):
            ws.cell(row=r, column=c, value=value)
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return out


class ServiceReminderTests(PlanFixtures):
    """Due within 1,000 km → listed once. Overdue → listed every day until serviced."""

    def setUp(self):
        super().setUp()
        from apps.core.models import ReportConfig
        self.cfg = ReportConfig.get()
        self.cfg.service_recipients = 'workshop@example.com, hod@example.com'
        self.cfg.save()
        served = TODAY - timedelta(days=10)
        self.due = self.truck('154HK', workshop=self.al_noor)       # 800 km to 140K
        self.service(self.due, 120000, served, 119865)
        OdometerReading.objects.create(vehicle=self.due, reading_date=TODAY, odometer_km=139200)
        self.late = self.truck('247DK')                             # 500 km past 140K
        self.service(self.late, 120000, served, 120100)
        OdometerReading.objects.create(vehicle=self.late, reading_date=TODAY, odometer_km=140500)
        self.fine = self.truck('867BA')                             # 10,000 km to go
        self.service(self.fine, 120000, served, 120050)
        OdometerReading.objects.create(vehicle=self.fine, reading_date=TODAY, odometer_km=130000)

    def send(self, day=TODAY):
        from .reminders import send
        return send(day, self.cfg.service_recipient_list(), self.cfg.service_reminder_km)

    def test_collect(self):
        from .reminders import collect
        data = collect(TODAY, 1000)
        self.assertEqual([r['reg_no'] for r in data['due']], ['154HK'])
        self.assertEqual([r['reg_no'] for r in data['overdue']], ['247DK'])
        self.assertEqual([r['reg_no'] for r in collect(TODAY, 15000)['due']], ['154HK', '867BA'])

    def test_reminder_once_overdue_every_day(self):
        from django.core import mail
        note = self.send()
        self.assertIn('1 overdue, 1 due soon', note)
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ['workshop@example.com', 'hod@example.com'])
        self.assertIn('1 overdue, 1 due within 1,000 km', email.subject)
        html = email.alternatives[0][0]
        self.assertIn('154HK', html)
        self.assertIn('Al Noor Garage', html)
        self.assertIn('800 km to go', html)
        self.assertIn('500 km over', html)
        self.assertNotIn('867BA', html)

        # Next day: the overdue truck again, the reminded one not
        self.send(TODAY + timedelta(days=1))
        html = mail.outbox[1].alternatives[0][0]
        self.assertIn('247DK', html)
        self.assertNotIn('154HK', html)

    def test_servicing_stops_the_warning_and_next_service_reminds_again(self):
        from django.core import mail
        self.send()
        self.service(self.late, 140000, TODAY, 140500)
        self.assertEqual(self.send(TODAY + timedelta(days=1)), 'nothing to report')
        self.assertEqual(len(mail.outbox), 1)
        # 154HK now gets serviced too and later nears 160K — a fresh reminder
        self.service(self.due, 140000, TODAY, 139900)
        OdometerReading.objects.create(vehicle=self.due, reading_date=TODAY, odometer_km=159500)
        self.send(TODAY + timedelta(days=2))
        self.assertIn('154HK', mail.outbox[-1].alternatives[0][0])

    def test_failed_send_is_retried_with_the_same_trucks(self):
        from django.core import mail
        with mock.patch('apps.preventive.reminders.send_mail', side_effect=OSError('SMTP down')):
            with self.assertRaises(OSError):
                self.send()
        self.send()
        self.assertIn('154HK', mail.outbox[0].alternatives[0][0])

    def test_no_recipients_or_nothing_due(self):
        from django.core import mail
        from .reminders import send
        self.assertIn('no recipients', send(TODAY, [], 1000))
        OdometerReading.objects.filter(vehicle__in=[self.due, self.late]).delete()
        self.assertEqual(self.send(), 'nothing to report')
        self.assertEqual(len(mail.outbox), 0)

    def test_worker_sends_it_at_the_set_time(self):
        from django.core import mail
        from apps.core.scheduler import run_due_jobs
        self.cfg.service_hour, self.cfg.enabled, self.cfg.digest_enabled = 6, False, False
        self.cfg.save()
        early = timezone.make_aware(datetime.combine(TODAY, datetime.min.time())) + timedelta(hours=5)
        self.assertNotIn('service_reminders', run_due_jobs(early))
        outcome = run_due_jobs(early + timedelta(hours=2))
        self.assertIn('sent to 2 recipient(s)', outcome['service_reminders'])
        self.assertNotIn('service_reminders', run_due_jobs(early + timedelta(hours=3)))
        self.assertEqual(len(mail.outbox), 1)

    def test_settings_and_preview_are_admin_only(self):
        admin = User.objects.create_superuser('admin', 'a@x.com', 'pw')
        client = self.client_for(admin)
        res = client.patch('/api/admin/report-config/', {
            'service_recipients': 'a@x.com', 'service_reminder_km': 1500, 'service_hour': 7}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.data['service_reminder_km'], res.data['service_hour']), (1500, 7))
        self.assertEqual(client.patch('/api/admin/report-config/', {'service_reminder_km': 0},
                                      format='json').status_code, 400)
        res = client.get('/api/admin/service-reminders/preview/')
        self.assertEqual(res.status_code, 200)
        self.assertIn('247DK', res.content.decode())
        self.assertFalse(ServiceReminderSent.objects.exists())        # preview marks nothing
        for user in (self.hod, self.ops, self.garage):
            self.assertEqual(self.client_for(user).get('/api/admin/service-reminders/preview/').status_code, 403)
            self.assertEqual(self.client_for(user).patch('/api/admin/report-config/', {
                'service_recipients': 'me@x.com'}, format='json').status_code, 403)


class ImportExportTests(PlanFixtures):

    def test_import_sheet(self):
        a = self.truck('3734 WB')
        b = self.truck('9305ML')
        preview = import_sheet(tracking_sheet(), user=self.ops, dry_run=True)
        self.assertEqual(preview['services_created'], 6)
        self.assertEqual(ServiceRecord.objects.count(), 0)          # dry run saves nothing

        summary = import_sheet(tracking_sheet(), user=self.ops)
        self.assertEqual(summary['trucks'], 2)
        self.assertEqual(summary['unmatched'], ['1111XX'])
        self.assertEqual(summary['services_created'], 6)
        self.assertEqual(summary['readings_created'], 1)
        self.assertEqual(summary['jobs_created'], ['Cruise Control Deactivation'])

        hundred = ServiceRecord.objects.get(vehicle=a, milestone_km=100000)
        self.assertEqual(hundred.service_date, date(2026, 4, 8))
        self.assertEqual(hundred.tasks_done, ['Hub Greasing'])
        self.assertEqual(ServiceRecord.objects.get(vehicle=b, milestone_km=100000).service_date, date(2026, 2, 12))
        self.assertEqual(ServiceRecord.objects.get(vehicle=a, milestone_km=0).odometer_km, 4557)
        reading = OdometerReading.objects.get(vehicle=a)
        self.assertEqual((reading.reading_date, reading.odometer_km), (date(2026, 10, 6), 138085))
        job = OneOffJob.objects.get()
        self.assertTrue(OneOffJobStatus.objects.get(job=job, vehicle=a).done)
        self.assertFalse(OneOffJobStatus.objects.get(job=job, vehicle=b).done)
        self.assertIn('under repair', TruckSettings.objects.get(vehicle=b).comments)

        again = import_sheet(tracking_sheet(), user=self.ops)
        self.assertEqual(again['services_created'], 0)
        self.assertEqual(again['services_skipped'], 6)

    def test_import_endpoint_is_for_ops_not_workshop(self):
        self.truck('3734WB')
        upload = tracking_sheet()
        upload.name = 'Maintenance Plan.xlsx'
        res = self.client_for(self.garage).post('/api/preventive/import/', {'file': upload}, format='multipart')
        self.assertEqual(res.status_code, 403)
        upload = tracking_sheet()
        upload.name = 'Maintenance Plan.xlsx'
        res = self.client_for(self.ops).post(
            '/api/preventive/import/', {'file': upload, 'dry_run': 'true'}, format='multipart')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertTrue(res.data['dry_run'])

    def test_export_layout(self):
        truck = self.truck('3734WB')
        job = OneOffJob.objects.create(name='Cruise Control Deactivation')
        OneOffJobStatus.objects.create(job=job, vehicle=truck, done=True)
        self.service(truck, 0, date(2025, 3, 16), 4557)
        self.service(truck, 100000, date(2026, 4, 8), 101031, tasks_done=['Hub Greasing'])
        OdometerReading.objects.create(vehicle=truck, reading_date=TODAY, odometer_km=118500)
        res = self.client_for(self.ops).get('/api/preventive/plan/export/')
        self.assertEqual(res.status_code, 200)
        ws = load_workbook(io.BytesIO(res.content)).active
        headers = [c.value for c in ws[3] if c.value]
        self.assertEqual(headers[:4], ['Sl No', 'Truck No.', f'Current Reading {TODAY:%d.%m.%Y}',
                                       'Cruise Control Deactivation'])
        self.assertIn('100K SERVICE', headers)
        self.assertIn('Hub Greasing', [c.value for c in ws[4]])
        row = [c.value for c in ws[5]]
        self.assertEqual(row[:4], [1, '3734WB', 118500, 'Done'])
        self.assertIn('16.03.2025', row)
        self.assertIn('120K Service', row)
