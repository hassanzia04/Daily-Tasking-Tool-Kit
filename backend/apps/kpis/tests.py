from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from apps.core.models import Department, UserProfile
from apps.drivers.models import Driver, Nationality
from apps.fleet.models import Vehicle, VehicleConfig, VehicleMake
from apps.operations.models import Subcontractor, SubcontractorTrip, Trip, Workshop
from apps.projects.models import Customer, Project, Route

from .models import KpiMonth

TODAY = date.today()
MONTH = TODAY.strftime('%Y-%m')


class KpiFixtures(TestCase):

    def setUp(self):
        self.gt = Department.objects.get(name='General Transport')
        self.gt.logs_operations = True
        self.gt.save()
        self.other = Department.objects.create(name='Other Ops', logs_operations=True)

        self.hod = self._user('hod', 'hod')
        self.picked = self._user('picked', 'management', kpi_access=True)
        self.ops = self._user('ops', 'operations')
        self.restricted = self._user('restricted', 'operations', kpi_access=True, departments=[self.gt])
        self.garage = self._user('garage', 'workshop', kpi_access=True,
                                 workshop=Workshop.objects.create(name='Garage'))

        nat = Nationality.objects.create(name='Omani', category='local')
        make = VehicleMake.objects.create(name='Volvo', vehicle_type='truck')
        config = VehicleConfig.objects.create(name='6x4', vehicle_type='truck')
        customer = Customer.objects.create(name='PDO', onboarding_date=date(2024, 1, 1))
        project = Project.objects.create(customer=customer, name='Haulage',
                                         opal_requirement='non_opal_only', kickoff_date=date(2024, 1, 1))
        route = Route.objects.create(project=project, name='Muscat - Nizwa', estimated_distance=160, revenue=100)
        truck = Vehicle.objects.create(reg_no='1111 AA', make=make, type='truck', config=config,
                                       year=2025, department=self.gt)
        driver = Driver.objects.create(civil_id='11223344', full_name='Some Driver', date_of_birth=date(1980, 1, 1),
                                       nationality=nat, date_of_hire=date(2020, 1, 1), department=self.gt)
        subcon = Subcontractor.objects.create(name='Subcon', onboarding_date=date(2024, 1, 1))

        def trip(**kw):
            return Trip.objects.create(truck=truck, driver=driver, project=project, route=route,
                                       logged_by=self.hod, **kw)

        # Delivered this month: 2 runs × 100 → 200 own revenue
        trip(date=TODAY, offloading_date=TODAY, status='delivery', count=2)
        # Not delivered yet, and delivered in another month — neither counts
        trip(date=TODAY, status='enroute')
        last_month = TODAY.replace(day=1) - timedelta(days=1)
        trip(date=last_month, offloading_date=last_month, status='delivery')
        # Outsourced: 100 in each department (both count — the report is company-wide)
        for dept in (self.gt, self.other):
            SubcontractorTrip.objects.create(
                date=TODAY, offloading_date=TODAY, subcontractor=subcon, department=dept,
                project=project, route=route, status='delivery', logged_by=self.hod)

    def _user(self, username, role, kpi_access=False, departments=None, workshop=None):
        user = User.objects.create_user(username, password='pw')
        profile = UserProfile.objects.create(user=user, role=role, kpi_access=kpi_access,
                                             all_departments=departments is None, workshop=workshop)
        if departments:
            profile.departments.set(departments)
        return user

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def kpi(self, data, key):
        return next(k for k in data['kpis'] if k['key'] == key)


class KpiAccessTests(KpiFixtures):

    def test_only_hod_and_picked_users_open_the_report(self):
        for user in (self.hod, self.picked):
            self.assertEqual(self.client_for(user).get('/api/kpis/report/').status_code, 200, user.username)
        # Not picked; picked but limited to one department; workshop user
        for user in (self.ops, self.restricted, self.garage):
            client = self.client_for(user)
            self.assertEqual(client.get('/api/kpis/report/').status_code, 403, user.username)
            self.assertEqual(client.get('/api/kpis/targets/').status_code, 403, user.username)
            self.assertEqual(client.put('/api/kpis/actuals/', {'month': MONTH, 'own_revenue': 1},
                                        format='json').status_code, 403, user.username)
        self.assertFalse(KpiMonth.objects.exists())

    def test_session_tells_the_frontend(self):
        self.assertTrue(self.client_for(self.picked).get('/api/auth/me/').data['can_view_kpis'])
        self.assertFalse(self.client_for(self.picked).get('/api/auth/me/').data['can_manage_kpis'])
        self.assertTrue(self.client_for(self.hod).get('/api/auth/me/').data['can_manage_kpis'])
        self.assertFalse(self.client_for(self.restricted).get('/api/auth/me/').data['can_view_kpis'])

    def test_only_hod_sets_targets_and_access(self):
        for user in (self.picked, self.ops):
            client = self.client_for(user)
            res = client.put('/api/kpis/targets/', {'year': TODAY.year, 'months': [
                {'month': 1, 'own_revenue': 5}]}, format='json')
            self.assertEqual(res.status_code, 403, user.username)
            self.assertEqual(client.get('/api/kpis/access/').status_code, 403, user.username)
            self.assertEqual(client.patch('/api/kpis/access/', {'user': self.ops.id, 'kpi_access': True},
                                          format='json').status_code, 403, user.username)
        self.assertFalse(KpiMonth.objects.exists())
        self.ops.profile.refresh_from_db()
        self.assertFalse(self.ops.profile.kpi_access)

    def test_restricted_hod_is_refused(self):
        hod = self._user('dept_hod', 'hod', departments=[self.gt])
        client = self.client_for(hod)
        self.assertEqual(client.get('/api/kpis/report/').status_code, 403)
        self.assertEqual(client.get('/api/kpis/access/').status_code, 403)

    def test_hod_picks_users(self):
        client = self.client_for(self.hod)
        rows = {r['username']: r for r in client.get('/api/kpis/access/').data}
        self.assertNotIn('garage', rows)                 # Outsourced Maintenance never listed
        self.assertTrue(rows['hod']['can_view'])
        self.assertTrue(rows['picked']['can_view'])
        self.assertFalse(rows['ops']['can_view'])
        self.assertFalse(rows['restricted']['eligible'])
        self.assertFalse(rows['restricted']['can_view'])  # ticked earlier, but limited to one department

        res = client.patch('/api/kpis/access/', {'user': self.ops.id, 'kpi_access': True}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.client_for(self.ops).get('/api/kpis/report/').status_code, 200)

        res = client.patch('/api/kpis/access/', {'user': self.ops.id, 'kpi_access': False}, format='json')
        self.assertEqual(res.status_code, 200)
        ops = User.objects.get(pk=self.ops.pk)          # a fresh request loads the user anew
        self.assertEqual(self.client_for(ops).get('/api/kpis/report/').status_code, 403)

    def test_cannot_grant_restricted_or_workshop_users(self):
        client = self.client_for(self.hod)
        self.restricted.profile.kpi_access = False
        self.restricted.profile.save()
        res = client.patch('/api/kpis/access/', {'user': self.restricted.id, 'kpi_access': True}, format='json')
        self.assertEqual(res.status_code, 400)
        res = client.patch('/api/kpis/access/', {'user': self.garage.id, 'kpi_access': True}, format='json')
        self.assertEqual(res.status_code, 404)
        res = client.patch('/api/kpis/access/', {'user': self.hod.id, 'kpi_access': False}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_losing_all_departments_closes_the_report(self):
        profile = self.picked.profile
        profile.all_departments = False
        profile.save()
        profile.departments.set([self.gt])
        self.assertEqual(self.client_for(self.picked).get('/api/kpis/report/').status_code, 403)


class KpiReportTests(KpiFixtures):

    def test_estimates_match_the_tracker(self):
        data = self.client_for(self.picked).get('/api/kpis/report/', {'month': MONTH}).data
        self.assertEqual(self.kpi(data, 'own_revenue')['estimated'], 200.0)
        self.assertEqual(self.kpi(data, 'outsourced_revenue')['estimated'], 200.0)
        self.assertEqual(self.kpi(data, 'total_revenue')['estimated'], 400.0)
        # Manual-only KPIs have no tracker figure
        self.assertIsNone(self.kpi(data, 'maintenance_cost')['estimated'])
        self.assertIsNone(self.kpi(data, 'yard_revenue')['estimated'])
        self.assertTrue(data['is_current_month'])

    def test_estimates_agree_with_monthly_operations_report(self):
        kpis = self.client_for(self.hod).get('/api/kpis/report/', {'month': MONTH}).data
        monthly = self.client_for(self.hod).get('/api/operations/reports/monthly/', {'month': MONTH}).data
        self.assertEqual(self.kpi(kpis, 'own_revenue')['estimated'], monthly['summary']['amls_revenue'])
        self.assertEqual(self.kpi(kpis, 'outsourced_revenue')['estimated'], monthly['summary']['subcon_revenue'])

    def test_targets_set_for_the_year_show_on_the_report(self):
        client = self.client_for(self.hod)
        res = client.put('/api/kpis/targets/', {'year': TODAY.year, 'months': [
            {'month': m, 'total_revenue': 1000, 'own_revenue': '600.5', 'outsourced_revenue': 400,
             'maintenance_cost': 150, 'yard_revenue': 75} for m in range(1, 13)
        ]}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data['months']), 12)
        self.assertEqual(KpiMonth.objects.filter(year=TODAY.year).count(), 12)

        data = self.client_for(self.picked).get('/api/kpis/report/', {'month': MONTH}).data
        self.assertEqual(self.kpi(data, 'own_revenue')['target'], 600.5)
        self.assertEqual(self.kpi(data, 'maintenance_cost')['target'], 150.0)
        self.assertEqual(data['targets_updated_by'], 'hod')
        # Viewers can read the year's targets
        self.assertEqual(self.client_for(self.picked).get('/api/kpis/targets/', {'year': TODAY.year})
                         .data['months'][0]['yard_revenue'], 75.0)

        # Clearing one month's target leaves the rest alone
        client.put('/api/kpis/targets/', {'year': TODAY.year, 'months': [{'month': 1, 'yard_revenue': None}]},
                   format='json')
        row = KpiMonth.objects.get(year=TODAY.year, month=1)
        self.assertIsNone(row.yard_revenue_target)
        self.assertEqual(row.total_revenue_target, Decimal('1000'))

    def test_viewers_fill_in_actuals(self):
        client = self.client_for(self.picked)          # management role — still allowed here
        res = client.put('/api/kpis/actuals/', {
            'month': MONTH, 'total_revenue': 420, 'own_revenue': 210.125, 'maintenance_cost': 99,
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.kpi(res.data, 'own_revenue')['actual'], 210.125)
        self.assertEqual(self.kpi(res.data, 'own_revenue')['estimated'], 200.0)
        self.assertIsNone(self.kpi(res.data, 'yard_revenue')['actual'])
        self.assertEqual(res.data['actuals_updated_by'], 'picked')

        # Only the fields sent change; null clears
        client.put('/api/kpis/actuals/', {'month': MONTH, 'maintenance_cost': None}, format='json')
        row = KpiMonth.objects.get(year=TODAY.year, month=TODAY.month)
        self.assertIsNone(row.maintenance_cost_actual)
        self.assertEqual(row.total_revenue_actual, Decimal('420'))
        self.assertIsNone(row.total_revenue_target)    # actuals never touch targets

    def test_bad_input_is_refused(self):
        client = self.client_for(self.hod)
        future = (TODAY.replace(day=28) + timedelta(days=10)).strftime('%Y-%m')
        cases = [
            ('/api/kpis/actuals/', {'month': future, 'own_revenue': 1}),
            ('/api/kpis/actuals/', {'month': 'nope', 'own_revenue': 1}),
            ('/api/kpis/actuals/', {'month': MONTH, 'own_revenue': -5}),
            ('/api/kpis/actuals/', {'month': MONTH, 'own_revenue': 'abc'}),
            ('/api/kpis/actuals/', {'month': MONTH}),
            ('/api/kpis/targets/', {'year': TODAY.year, 'months': [{'month': 13, 'own_revenue': 1}]}),
            ('/api/kpis/targets/', {'year': TODAY.year, 'months': [{'month': 2, 'own_revenue': -1}]}),
            ('/api/kpis/targets/', {'year': 'x', 'months': []}),
        ]
        for path, body in cases:
            self.assertEqual(client.put(path, body, format='json').status_code, 400, body)
        self.assertFalse(KpiMonth.objects.exists())
        self.assertEqual(client.get('/api/kpis/report/', {'month': '2026-13'}).status_code, 400)


class KpiYearTests(KpiFixtures):

    def year(self, user=None, **params):
        res = self.client_for(user or self.picked).get('/api/kpis/year/', {'year': TODAY.year, **params})
        self.assertEqual(res.status_code, 200, res.data)
        return res.data

    def test_months_carry_the_tracker_estimate(self):
        data = self.year(through=TODAY.month)
        own = self.kpi(data, 'own_revenue')['months']
        self.assertEqual(own[TODAY.month - 1]['estimated'], 200.0)
        if TODAY.month > 1:
            self.assertEqual(own[TODAY.month - 2]['estimated'], 100.0)   # last month's delivery
        if TODAY.month < 12:
            self.assertIsNone(own[TODAY.month]['estimated'])           # month not started
        self.assertIsNone(self.kpi(data, 'yard_revenue')['months'][0]['estimated'])
        total = self.kpi(data, 'total_revenue')['ytd']['estimated']
        self.assertEqual(total, 400.0 + (100.0 if TODAY.month > 1 else 0))

    def test_year_to_date_adds_up_targets_and_actuals(self):
        for m in range(1, 13):
            KpiMonth.objects.create(year=TODAY.year, month=m, own_revenue_target=Decimal('1000'),
                                    maintenance_cost_target=Decimal('50.5'))
        KpiMonth.objects.filter(year=TODAY.year, month=1).update(own_revenue_actual=Decimal('900.250'))
        data = self.year(through=TODAY.month)
        own = self.kpi(data, 'own_revenue')
        self.assertEqual(own['ytd']['target'], 1000.0 * TODAY.month)
        self.assertEqual(own['annual_target'], 12000.0)
        self.assertEqual(own['ytd']['actual'], 900.25)
        self.assertEqual(own['ytd']['months_without_actual'], list(range(2, TODAY.month + 1)))
        self.assertEqual(own['ytd']['months_without_target'], [])
        cost = self.kpi(data, 'maintenance_cost')
        self.assertEqual(cost['annual_target'], 606.0)
        self.assertIsNone(cost['ytd']['actual'])
        # Nothing set at all → blank, not zero
        self.assertIsNone(self.kpi(data, 'yard_revenue')['ytd']['target'])
        self.assertIsNone(self.kpi(data, 'yard_revenue')['annual_target'])

    def test_through_limits_the_accumulated_months(self):
        for m in range(1, 13):
            KpiMonth.objects.create(year=TODAY.year, month=m, own_revenue_target=Decimal('10'))
        self.assertEqual(self.kpi(self.year(through=3), 'own_revenue')['ytd']['target'], 30.0)
        data = self.year()
        self.assertEqual(data['through'], max(1, TODAY.month - 1))      # last finished month
        self.assertEqual(self.year(year=TODAY.year - 1)['through'], 12)

    def test_future_year_has_targets_only(self):
        KpiMonth.objects.create(year=TODAY.year + 1, month=1, own_revenue_target=Decimal('5'))
        data = self.year(year=TODAY.year + 1)
        own = self.kpi(data, 'own_revenue')
        self.assertTrue(all(m['estimated'] is None for m in own['months']))
        self.assertEqual(own['ytd']['months_without_actual'], [])
        self.assertEqual(own['annual_target'], 5.0)

    def test_refused_and_bad_input(self):
        for user in (self.ops, self.restricted, self.garage):
            self.assertEqual(self.client_for(user).get('/api/kpis/year/').status_code, 403, user.username)
        client = self.client_for(self.hod)
        self.assertEqual(client.get('/api/kpis/year/', {'through': 13}).status_code, 400)
        self.assertEqual(client.get('/api/kpis/year/', {'year': 'x'}).status_code, 400)
