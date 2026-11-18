import io
from datetime import date, timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from apps.core.models import Department, UserProfile
from apps.drivers.models import Driver, DriverDepartmentAssignment, DriverLeave, Nationality
from apps.fleet.models import Vehicle, VehicleConfig, VehicleDepartmentAssignment, VehicleMake
from apps.operations.models import DriverAttendance, Trip
from apps.projects.models import Customer, Project, Route


class DepartmentFixtures(TestCase):
    """General Transport (seeded by migration, logs operations) plus a
    documents-only OPAL project department."""

    def setUp(self):
        self.today = date.today()
        self.gt = Department.objects.get(name='General Transport')
        self.project_dept = Department.objects.create(
            name='OPAL Project', opal_only=True)

        self.nationality = Nationality.objects.create(name='Indian', category='expat')
        self.make = VehicleMake.objects.create(name='Shacman', vehicle_type='truck')
        self.config = VehicleConfig.objects.create(name='6x4', vehicle_type='truck')

        customer = Customer.objects.create(name='PDO', onboarding_date=date(2024, 1, 1))
        self.project = Project.objects.create(
            customer=customer, name='Haulage', opal_requirement='non_opal_only',
            kickoff_date=date(2024, 1, 1))
        self.route = Route.objects.create(
            project=self.project, name='Muscat → Nizwa',
            estimated_distance=160, revenue=120)

        self.hod = self._user('hod', 'hod')
        self.ops = self._user('ops', 'operations')
        self.mgmt = self._user('mgmt', 'management')
        self.project_user = self._user('proj', 'operations', departments=[self.project_dept])
        self.admin = User.objects.create_superuser('admin', 'a@x.com', 'pw')

    def _user(self, username, role, departments=None):
        user = User.objects.create_user(username, password='pw')
        profile = UserProfile.objects.create(
            user=user, role=role, all_departments=departments is None)
        if departments:
            profile.departments.set(departments)
        return user

    def truck(self, reg_no, department=None):
        return Vehicle.objects.create(
            reg_no=reg_no, make=self.make, type='truck', config=self.config,
            year=2025, department=department or self.gt)

    def driver(self, civil_id, name, department=None):
        return Driver.objects.create(
            civil_id=civil_id, full_name=name, date_of_birth=date(1980, 1, 1),
            nationality=self.nationality, date_of_hire=date(2020, 1, 1),
            department=department or self.gt)

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client


class TransferTests(DepartmentFixtures):

    def test_new_vehicle_opens_history_without_start_date(self):
        truck = self.truck('154 HK')
        rows = list(VehicleDepartmentAssignment.objects.filter(vehicle=truck))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].department, self.gt)
        self.assertIsNone(rows[0].start_date)
        self.assertIsNone(rows[0].end_date)

    def test_transfer_closes_old_row_and_opens_new(self):
        truck = self.truck('154 HK')
        moved_on = self.today - timedelta(days=3)
        res = self.client_for(self.ops).post(
            f'/api/fleet/vehicles/{truck.id}/transfer/',
            {'department': self.project_dept.id, 'date': moved_on, 'remarks': 'Sent to project'},
            format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data['department_name'], 'OPAL Project')

        history = self.client_for(self.ops).get(
            f'/api/fleet/vehicles/{truck.id}/department-history/').data
        self.assertEqual([h['department_name'] for h in history], ['General Transport', 'OPAL Project'])
        self.assertEqual(history[0]['end_date'], str(moved_on - timedelta(days=1)))
        self.assertEqual(history[1]['start_date'], str(moved_on))
        self.assertEqual(history[1]['transferred_by'], 'ops')

    def test_transfer_blocked_by_trips_after_the_date(self):
        truck = self.truck('154 HK')
        driver = self.driver('62499501', 'Abid Hussain')
        Trip.objects.create(
            date=self.today - timedelta(days=1), truck=truck, driver=driver,
            project=self.project, route=self.route, revenue=0,
            status='loading', logged_by=self.ops)
        res = self.client_for(self.ops).post(
            f'/api/fleet/vehicles/{truck.id}/transfer/',
            {'department': self.project_dept.id, 'date': self.today - timedelta(days=5)},
            format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('trips', str(res.data['date']))

    def _attendance(self, driver, days_ago, status):
        return DriverAttendance.objects.create(
            driver=driver, date=self.today - timedelta(days=days_ago),
            status=status, logged_by=self.ops)

    def _move_driver(self, driver, days_ago):
        return self.client_for(self.ops).post(
            f'/api/drivers/drivers/{driver.id}/transfer/',
            {'department': self.project_dept.id, 'date': self.today - timedelta(days=days_ago)},
            format='json')

    def test_driver_idle_since_the_date_can_move(self):
        driver = self.driver('62499501', 'Abid Hussain')
        self._attendance(driver, 5, 'sick_leave')      # before the move — irrelevant
        for days_ago in (3, 2, 0):                     # day 1 has no entry = idle
            self._attendance(driver, days_ago, 'idle')
        res = self._move_driver(driver, 3)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data['department_name'], 'OPAL Project')
        # Idle rows from the move on are removed; the earlier sick day stays
        self.assertEqual(list(DriverAttendance.objects.filter(driver=driver).values_list('status', flat=True)),
                         ['sick_leave'])

    def test_driver_with_other_attendance_since_the_date_cannot_move(self):
        driver = self.driver('62499501', 'Abid Hussain')
        self._attendance(driver, 3, 'idle')
        self._attendance(driver, 2, 'absent')
        res = self._move_driver(driver, 3)
        self.assertEqual(res.status_code, 400)
        self.assertIn('Absent', str(res.data['date']))
        driver.refresh_from_db()
        self.assertEqual(driver.department, self.gt)

    def test_driver_with_trip_or_leave_since_the_date_cannot_move(self):
        driver = self.driver('62499501', 'Abid Hussain')
        Trip.objects.create(
            date=self.today - timedelta(days=2), offloading_date=self.today - timedelta(days=1),
            truck=self.truck('154 HK'), driver=driver, project=self.project, route=self.route,
            revenue=0, status='delivery', logged_by=self.ops)
        self.assertIn('trip', str(self._move_driver(driver, 3).data['date']))
        self.assertEqual(self._move_driver(driver, 0).status_code, 200)

        other = self.driver('62499502', 'Salim Khan')
        DriverLeave.objects.create(
            driver=other, start_date=self.today - timedelta(days=2),
            end_date=self.today + timedelta(days=10))
        self.assertIn('leave', str(self._move_driver(other, 3).data['date']))

    def test_backdated_driver_move_is_reflected_in_every_report(self):
        from apps.operations.management.commands.send_daily_report import build_report_data
        moved_on = (self.today.replace(day=1) - timedelta(days=1)).replace(day=15)
        before = moved_on - timedelta(days=1)
        month = f'{moved_on:%Y-%m}'
        self.driver('1', 'Stays In GT')
        mover = self.driver('2', 'Moves Out')
        for day in (before, moved_on, moved_on + timedelta(days=1)):
            DriverAttendance.objects.create(driver=mover, date=day, status='idle', logged_by=self.ops)

        res = self._move_driver(mover, (self.today - moved_on).days)
        self.assertEqual(res.status_code, 200, res.data)
        # Idle days from the move on are removed (and noted); the day before stays
        self.assertEqual(list(DriverAttendance.objects.filter(driver=mover).values_list('date', flat=True)),
                         [before])
        note = DriverDepartmentAssignment.objects.get(driver=mover, end_date__isnull=True).remarks
        self.assertIn('Removed 2 idle attendance entries', note)

        client = self.client_for(self.ops)
        daily = lambda d: client.get(f'/api/operations/reports/daily/?date={d}').data['drivers']
        self.assertEqual(daily(before)['total_active'], 2)
        self.assertEqual(daily(moved_on)['total_active'], 1)

        att = lambda d: [r['name'] for r in client.get(
            f'/api/operations/reports/attendance/daily/?date={d}').data['drivers']]
        self.assertIn('Moves Out', att(before))
        self.assertEqual(att(moved_on), ['Stays In GT'])

        email = lambda d: build_report_data(d)['total_drivers']
        self.assertEqual((email(before), email(moved_on)), (2, 1))

        # Monthly views: present up to the 14th, blank from the 15th
        for url in ('attendance/monthly', 'utilization'):
            rows = client.get(f'/api/operations/reports/{url}/?month={month}').data['drivers']
            row = next(r for r in rows if r['name'] == 'Moves Out')
            self.assertNotEqual(row['days']['14'], '', url)
            self.assertEqual(row['days']['15'], '', url)
            self.assertEqual(row['days']['16'], '', url)
        monthly = client.get(f'/api/operations/reports/monthly/?month={month}').data['summary']
        self.assertEqual(monthly['total_drivers'], 1)   # as of month end

    def test_department_cannot_be_edited_directly(self):
        driver = self.driver('62499501', 'Abid Hussain')
        res = self.client_for(self.ops).patch(
            f'/api/drivers/drivers/{driver.id}/', {'department': self.project_dept.id}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('Transfer', str(res.data['department']))

    def test_api_create_defaults_to_default_department(self):
        res = self.client_for(self.ops).post('/api/drivers/drivers/', {
            'civil_id': '1', 'full_name': 'New Driver', 'date_of_birth': '1990-01-01',
            'nationality': self.nationality.id, 'date_of_hire': '2024-01-01',
        }, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data['department'], self.gt.id)
        self.assertEqual(DriverDepartmentAssignment.objects.filter(driver_id=res.data['id']).count(), 1)

    def test_csv_bulk_accepts_department_name(self):
        res = self.client_for(self.ops).post('/api/drivers/drivers/bulk/', [{
            'civil_id': '2', 'full_name': 'Project Driver', 'date_of_birth': '1990-01-01',
            'nationality': 'Indian', 'date_of_hire': '2024-01-01', 'department': 'opal project',
        }], format='json')
        self.assertEqual(res.data, {'created': 1, 'errors': []})
        self.assertEqual(Driver.objects.get(civil_id='2').department, self.project_dept)


class OperationsScopeTests(DepartmentFixtures):

    def test_trip_rejects_documents_only_driver(self):
        truck = self.truck('154 HK')
        driver = self.driver('62499501', 'Abid Hussain', self.project_dept)
        res = self.client_for(self.ops).post('/api/operations/trips/', {
            'date': str(self.today), 'truck': truck.id, 'driver': driver.id,
            'project': self.project.id, 'route': self.route.id, 'status': 'loading',
        }, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('documents only', str(res.data['driver']))

    def test_operational_filter_hides_documents_only_vehicles(self):
        self.truck('154 HK')
        self.truck('317 RA', self.project_dept)
        res = self.client_for(self.ops).get('/api/fleet/vehicles/?type=truck&operational=true')
        self.assertEqual([v['reg_no'] for v in res.data['results']], ['154 HK'])

    def test_daily_report_counts_only_operational_departments(self):
        self.truck('154 HK')
        self.truck('317 RA', self.project_dept)
        self.driver('1', 'GT Driver')
        self.driver('2', 'Project Driver', self.project_dept)
        data = self.client_for(self.ops).get(
            f'/api/operations/reports/daily/?date={self.today}').data
        self.assertEqual(data['fleet']['total_trucks'], 1)
        self.assertEqual(data['drivers']['total_active'], 1)

    def test_daily_report_uses_department_on_report_date(self):
        truck = self.truck('154 HK')
        moved_on = self.today - timedelta(days=2)
        self.client_for(self.ops).post(
            f'/api/fleet/vehicles/{truck.id}/transfer/',
            {'department': self.project_dept.id, 'date': moved_on}, format='json')
        client = self.client_for(self.ops)
        before = client.get(f'/api/operations/reports/daily/?date={moved_on - timedelta(days=1)}').data
        after = client.get(f'/api/operations/reports/daily/?date={moved_on}').data
        self.assertEqual(before['fleet']['total_trucks'], 1)
        self.assertEqual(after['fleet']['total_trucks'], 0)

    def test_utilization_blanks_days_after_transfer(self):
        last_month_end = self.today.replace(day=1) - timedelta(days=1)
        moved_on = last_month_end.replace(day=15)
        truck = self.truck('154 HK')
        self.client_for(self.ops).post(
            f'/api/fleet/vehicles/{truck.id}/transfer/',
            {'department': self.project_dept.id, 'date': moved_on}, format='json')
        data = self.client_for(self.ops).get(
            f'/api/operations/reports/utilization/?month={moved_on:%Y-%m}').data
        row = data['trucks'][0]
        self.assertEqual(row['days']['14'], 'S')
        self.assertEqual(row['days']['15'], '')
        self.assertEqual(row['idle'], 14)


    def test_all_reports_run_and_exclude_documents_only(self):
        from apps.operations.management.commands.send_daily_report import build_report_data
        gt_truck = self.truck('154 HK')
        self.truck('317 RA', self.project_dept)
        gt_driver = self.driver('1', 'GT Driver')
        self.driver('2', 'Project Driver', self.project_dept)
        Trip.objects.create(
            date=self.today, truck=gt_truck, driver=gt_driver, project=self.project,
            route=self.route, revenue=0, status='loading', logged_by=self.ops)

        client = self.client_for(self.ops)
        month = f'{self.today:%Y-%m}'
        monthly = client.get(f'/api/operations/reports/monthly/?month={month}').data['summary']
        self.assertEqual(monthly['total_trucks'], 1)
        self.assertEqual(monthly['total_drivers'], 1)

        att = client.get(f'/api/operations/reports/attendance/daily/?date={self.today}').data
        self.assertEqual([d['name'] for d in att['drivers']], ['GT Driver'])
        att_m = client.get(f'/api/operations/reports/attendance/monthly/?month={month}').data
        self.assertEqual([d['name'] for d in att_m['drivers']], ['GT Driver'])
        util = client.get(f'/api/operations/reports/utilization/?month={month}').data
        self.assertEqual([t['reg_no'] for t in util['trucks']], ['154 HK'])
        self.assertEqual(client.get(
            f'/api/operations/reports/maintenance/daily/?date={self.today}').status_code, 200)

        email = build_report_data(self.today)
        self.assertEqual(email['total_trucks'], 1)
        self.assertEqual(email['total_drivers'], 1)


class RetireTests(DepartmentFixtures):
    """Sold/scrapped vehicles and departed drivers: admins retire them, records stay."""

    def retire(self, asset, days_ago=0, user=None, reason='Sold'):
        path = 'fleet/vehicles' if hasattr(asset, 'reg_no') else 'drivers/drivers'
        return self.client_for(user or self.admin).post(
            f'/api/{path}/{asset.id}/retire/',
            {'date': self.today - timedelta(days=days_ago), 'reason': reason}, format='json')

    def test_only_admins_can_retire_or_reinstate(self):
        truck = self.truck('154 HK')
        for user in (self.hod, self.ops, self.mgmt):
            self.assertEqual(self.retire(truck, user=user).status_code, 403)
            self.assertEqual(self.client_for(user).post(
                f'/api/fleet/vehicles/{truck.id}/reinstate/', {'date': self.today}, format='json').status_code, 403)
        res = self.retire(truck)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data['retired_on'], str(self.today))
        self.assertEqual(res.data['retired_by_name'], 'admin')
        # Not editable through the normal edit form
        self.client_for(self.ops).patch(f'/api/fleet/vehicles/{truck.id}/', {'retired_on': None}, format='json')
        truck.refresh_from_db()
        self.assertEqual(truck.retired_on, self.today)

    def test_retired_vehicle_leaves_reports_lists_and_plans_from_the_date(self):
        from apps.documents.compliance import tracked_assets
        from apps.preventive.plan import pm_trucks
        self.gt.preventive_maintenance = True
        self.gt.save()
        truck = self.truck('154 HK')
        self.truck('317 RA')
        retired_on = self.today - timedelta(days=2)
        self.assertEqual(self.retire(truck, days_ago=2).status_code, 200)

        client = self.client_for(self.ops)
        daily = lambda d: client.get(f'/api/operations/reports/daily/?date={d}').data['fleet']['total_trucks']
        self.assertEqual(daily(retired_on - timedelta(days=1)), 2)   # history unchanged
        self.assertEqual(daily(retired_on), 1)
        listed = lambda q: [v['reg_no'] for v in client.get(f'/api/fleet/vehicles/?{q}').data['results']]
        self.assertEqual(listed('operational=true'), ['317 RA'])
        self.assertEqual(listed('retired=true'), ['154 HK'])
        self.assertEqual(sorted(listed('')), ['154 HK', '317 RA'])   # still viewable
        self.assertNotIn(truck, tracked_assets()[1])
        self.assertNotIn(truck, pm_trucks())

        driver = self.driver('62499501', 'Abid Hussain')
        res = client.post('/api/operations/trips/', {
            'date': str(self.today), 'truck': truck.id, 'driver': driver.id,
            'project': self.project.id, 'route': self.route.id, 'status': 'loading',
        }, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('retired', str(res.data['truck']))
        res = client.post(f'/api/fleet/vehicles/{truck.id}/transfer/',
                          {'department': self.project_dept.id, 'date': self.today}, format='json')
        self.assertIn('reinstate', str(res.data['department']))

    def test_retire_refused_while_operations_continue(self):
        truck = self.truck('154 HK')
        driver = self.driver('62499501', 'Abid Hussain')
        Trip.objects.create(date=self.today - timedelta(days=1), truck=truck, driver=driver,
                            project=self.project, route=self.route, revenue=0,
                            status='loading', logged_by=self.ops)
        res = self.retire(truck, days_ago=3)
        self.assertEqual(res.status_code, 400)
        self.assertIn('trip', str(res.data['date']))
        self.assertIn('trip', str(self.retire(driver, days_ago=3).data['date']))

    def test_driver_retire_clears_idle_days_and_reinstate_restores(self):
        driver = self.driver('62499501', 'Abid Hussain')
        for days_ago in (2, 1):
            DriverAttendance.objects.create(driver=driver, date=self.today - timedelta(days=days_ago),
                                            status='idle', logged_by=self.ops)
        res = self.retire(driver, days_ago=2, reason='Resigned')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertIn('Resigned. Removed 2 idle attendance entries', res.data['retired_reason'])
        self.assertFalse(DriverAttendance.objects.filter(driver=driver).exists())
        client = self.client_for(self.ops)
        self.assertEqual(client.get(
            f'/api/operations/reports/daily/?date={self.today}').data['drivers']['total_active'], 0)

        self.assertEqual(self.client_for(self.admin).post(
            f'/api/drivers/drivers/{driver.id}/reinstate/', {'date': self.today - timedelta(days=3)},
            format='json').status_code, 400)                      # before the retirement
        res = self.client_for(self.admin).post(
            f'/api/drivers/drivers/{driver.id}/reinstate/', {'date': self.today}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertIsNone(res.data['retired_on'])
        self.assertEqual(client.get(
            f'/api/operations/reports/daily/?date={self.today}').data['drivers']['total_active'], 1)
        self.assertEqual(client.get(
            f'/api/operations/reports/daily/?date={self.today - timedelta(days=1)}').data['drivers']['total_active'], 0)
        history = client.get(f'/api/drivers/drivers/{driver.id}/department-history/').data
        self.assertEqual(len(history), 2)
        self.assertIn('Reinstated', history[1]['remarks'])

    def test_delete_explains_what_blocks_it(self):
        truck = self.truck('154 HK')
        driver = self.driver('62499501', 'Abid Hussain')
        for _ in range(2):
            Trip.objects.create(date=self.today, truck=truck, driver=driver, project=self.project,
                                route=self.route, revenue=0, status='loading', logged_by=self.ops)
        res = self.client_for(self.ops).delete(f'/api/fleet/vehicles/{truck.id}/')
        self.assertEqual(res.status_code, 400)
        self.assertIn("154 HK can't be deleted: it has 2 trips", res.data['error'])
        self.assertIn('Ask an admin to retire it', res.data['error'])
        self.assertTrue(Vehicle.objects.filter(id=truck.id).exists())
        unused = self.truck('317 RA')
        self.assertEqual(self.client_for(self.ops).delete(f'/api/fleet/vehicles/{unused.id}/').status_code, 204)


class AccessTests(DepartmentFixtures):

    def test_management_is_read_only(self):
        client = self.client_for(self.mgmt)
        self.assertEqual(client.get('/api/drivers/drivers/').status_code, 200)
        self.assertEqual(client.get(f'/api/operations/reports/daily/?date={self.today}').status_code, 200)
        res = client.post('/api/drivers/nationalities/', {'name': 'Omani', 'category': 'local'}, format='json')
        self.assertEqual(res.status_code, 403)

    def test_documents_only_user_sees_only_their_department(self):
        self.driver('1', 'GT Driver')
        self.driver('2', 'Project Driver', self.project_dept)
        client = self.client_for(self.project_user)
        names = [d['full_name'] for d in client.get('/api/drivers/drivers/').data['results']]
        self.assertEqual(names, ['Project Driver'])
        self.assertEqual(client.get('/api/operations/trips/').status_code, 403)
        self.assertEqual(client.get(f'/api/operations/reports/daily/?date={self.today}').status_code, 403)
        self.assertEqual(client.get('/api/projects/projects/').status_code, 403)

    def test_documents_only_user_cannot_create_in_other_department(self):
        res = self.client_for(self.project_user).post('/api/drivers/drivers/', {
            'civil_id': '3', 'full_name': 'Sneaky', 'date_of_birth': '1990-01-01',
            'nationality': self.nationality.id, 'date_of_hire': '2024-01-01',
            'department': self.gt.id,
        }, format='json')
        self.assertEqual(res.status_code, 400)

    def test_documents_only_user_defaults_to_their_department(self):
        res = self.client_for(self.project_user).post('/api/drivers/drivers/', {
            'civil_id': '4', 'full_name': 'Project Hire', 'date_of_birth': '1990-01-01',
            'nationality': self.nationality.id, 'date_of_hire': '2024-01-01',
        }, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data['department'], self.project_dept.id)

    def test_only_hod_manages_departments(self):
        payload = {'name': 'Sohar Project', 'logs_operations': False}
        self.assertEqual(self.client_for(self.ops).post('/api/core/departments/', payload).status_code, 403)
        self.assertEqual(self.client_for(self.hod).post('/api/core/departments/', payload).status_code, 201)

    def test_user_admin_sets_role_and_departments(self):
        user = User.objects.create_user('newbie', password='pw')
        res = self.client_for(self.admin).patch(f'/api/admin/users/{user.id}/', {
            'role': 'management', 'all_departments': False,
            'departments': [self.project_dept.id],
        }, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        me = self.client_for(User.objects.get(pk=user.pk)).get('/api/auth/me/').data
        self.assertEqual(me['role'], 'management')
        self.assertFalse(me['can_edit'])
        self.assertFalse(me['can_access_operations'])
        self.assertEqual([d['name'] for d in me['departments']], ['OPAL Project'])

    def test_user_admin_requires_a_department_when_not_all(self):
        user = User.objects.create_user('newbie', password='pw')
        res = self.client_for(self.admin).patch(
            f'/api/admin/users/{user.id}/', {'all_departments': False}, format='json')
        self.assertEqual(res.status_code, 400)


class DriverStatusBreakdownTests(DepartmentFixtures):
    """Daily email + daily report: every driver lands in exactly one bucket."""

    def test_buckets_add_up_and_missing_attendance_is_idle(self):
        from apps.drivers.models import DriverLeave
        from apps.operations.models import DriverAttendance
        from apps.operations.management.commands.send_daily_report import build_report_data
        truck = self.truck('154 HK')
        on_trip = self.driver('1', 'On Trip')
        self.driver('2', 'No Entry')                       # nothing logged → idle
        sick = self.driver('3', 'Sick')
        leave = self.driver('4', 'On Leave')
        logged_idle = self.driver('5', 'Logged Idle')
        Trip.objects.create(date=self.today, truck=truck, driver=on_trip, project=self.project,
                            route=self.route, revenue=0, status='loading', logged_by=self.ops)
        DriverAttendance.objects.create(driver=sick, date=self.today, status='sick_leave', logged_by=self.ops)
        DriverAttendance.objects.create(driver=logged_idle, date=self.today, status='idle', logged_by=self.ops)
        DriverLeave.objects.create(driver=leave, start_date=self.today, end_date=self.today)

        email = build_report_data(self.today)
        self.assertEqual(
            (email['total_drivers'], email['drivers_on_trip'], email['idle_drivers'],
             email['leave_drivers'], email['unavailable_drivers']),
            (5, 1, 2, 1, 1))
        self.assertEqual([u['name'] for u in email['unavailable_list']], ['Sick'])

        web = self.client_for(self.ops).get(f'/api/operations/reports/daily/?date={self.today}').data['drivers']
        self.assertEqual((web['total_active'], web['on_trip'], web['idle'], web['annual_leave'], web['unavailable']),
                         (5, 1, 2, 1, 1))
        self.assertEqual(web['expat_idle'], 2)


class DocumentsOnlyIsolationTests(DepartmentFixtures):
    """A documents-only department must not change ANY operations report or the
    daily email — not a single number. Snapshot everything, add a fully loaded
    documents-only department, snapshot again, compare."""

    def snapshot(self):
        import json
        from apps.operations.management.commands.send_daily_report import build_report_data
        client = self.client_for(self.admin)
        day, month = str(self.today), f'{self.today:%Y-%m}'
        last_month = f'{self.today.replace(day=1) - timedelta(days=1):%Y-%m}'
        urls = [
            f'/api/operations/reports/daily/?date={day}',
            f'/api/operations/reports/monthly/?month={month}',
            f'/api/operations/reports/monthly/?month={last_month}',
            f'/api/operations/reports/utilization/?month={month}',
            f'/api/operations/reports/attendance/daily/?date={day}',
            f'/api/operations/reports/attendance/monthly/?month={month}',
            f'/api/operations/reports/maintenance/daily/?date={day}',
            f'/api/operations/reports/maintenance/monthly/?months={month}',
            '/api/operations/trips/',
            '/api/operations/maintenance/',
            '/api/operations/attendance/',
            '/api/drivers/drivers/?operational=true',
            '/api/fleet/vehicles/?operational=true',
            '/api/fleet/pairings/',
        ]
        snap = {}
        for url in urls:
            res = client.get(url)
            self.assertEqual(res.status_code, 200, url)
            snap[url] = json.loads(json.dumps(res.data, default=str))
        snap['email'] = json.loads(json.dumps(build_report_data(self.today), default=str))
        return snap

    def test_documents_only_department_changes_nothing(self):
        from apps.documents.models import DocumentType
        from apps.documents.services import save_document
        from apps.drivers.models import DriverLeave
        from apps.operations.models import DriverAttendance, Maintenance, Workshop

        # General Transport with real activity: trips, maintenance, attendance, leave
        trucks = [self.truck(f'{n} GT') for n in (100, 101, 102)]
        drivers = [self.driver(str(n), f'GT Driver {n}') for n in (1, 2, 3, 4)]
        Trip.objects.create(date=self.today, truck=trucks[0], driver=drivers[0], project=self.project,
                            route=self.route, revenue=0, status='loading', logged_by=self.ops)
        Trip.objects.create(date=self.today - timedelta(days=1), truck=trucks[1], driver=drivers[1],
                            project=self.project, route=self.route, revenue=0, status='delivery',
                            offloading_date=self.today, logged_by=self.ops)
        Maintenance.objects.create(vehicle=trucks[2], type='mechanical', description='x',
                                   vor_date=self.today, workshop=Workshop.objects.create(name='W'))
        DriverAttendance.objects.create(driver=drivers[2], date=self.today, status='sick_leave', logged_by=self.ops)
        DriverLeave.objects.create(driver=drivers[3], start_date=self.today, end_date=self.today)

        before = self.snapshot()

        # A big documents-only department: vehicles, drivers, documents, leave on file
        from apps.fleet.models import VehicleConfig, VehicleMake
        tmake = VehicleMake.objects.create(name='Trl', vehicle_type='trailer')
        tcfg = VehicleConfig.objects.create(name='3x', vehicle_type='trailer')
        project_trucks = [self.truck(f'{n} PR', self.project_dept) for n in range(200, 225)]
        from apps.fleet.models import Vehicle
        for n in range(300, 305):
            Vehicle.objects.create(reg_no=f'{n} TR', make=tmake, type='trailer', config=tcfg,
                                   year=2024, department=self.project_dept)
        project_drivers = [self.driver(str(900 + n), f'Project Driver {n}', self.project_dept) for n in range(20)]
        mulkiya = DocumentType.objects.get(name='Mulkiya', applies_to='truck')
        for t in project_trucks[:5]:
            save_document(doc_type=mulkiya, asset=t, user=self.ops, pdf_bytes=b'%PDF-1.4\n%%EOF',
                          expiry_date=self.today - timedelta(days=3))
        DriverLeave.objects.create(driver=project_drivers[0], start_date=self.today, end_date=self.today)

        after = self.snapshot()
        for key in before:
            self.assertEqual(before[key], after[key], f'{key} changed after adding a documents-only department')


class ScheduledEmailTests(DepartmentFixtures):
    """The worker sends the daily report and expiry digest once a day at the Admin times."""

    def setUp(self):
        super().setUp()
        from apps.core.models import ReportConfig
        self.cfg = ReportConfig.get()
        self.cfg.recipients = 'boss@example.com'
        self.cfg.send_hour, self.cfg.send_minute = 18, 30
        self.cfg.digest_hour, self.cfg.digest_minute = 10, 0
        self.cfg.service_enabled = False     # service reminders: apps/preventive ServiceReminderTests
        self.cfg.save()
        self.gt.alert_recipients = 'ops@example.com'
        self.gt.save()
        # Something for the digest to report
        from apps.documents.models import DocumentType
        from apps.documents.services import save_document
        save_document(doc_type=DocumentType.objects.get(name='Mulkiya', applies_to='truck'),
                      asset=self.truck('154 HK'), user=self.ops, pdf_bytes=b'%PDF-1.4\n%%EOF',
                      expiry_date=self.today - timedelta(days=2))

    def at(self, hour, minute=0, day=None):
        import datetime as dt
        from django.utils import timezone
        day = day or self.today
        return timezone.make_aware(dt.datetime(day.year, day.month, day.day, hour, minute))

    def tick(self, hour, minute=0, day=None):
        from apps.core.scheduler import run_due_jobs
        with mock.patch('apps.operations.management.commands.send_daily_report.get_ai_summary', return_value=''):
            return run_due_jobs(self.at(hour, minute, day))

    def subjects(self):
        from django.core import mail
        return [m.subject for m in mail.outbox]

    def test_each_email_once_a_day_at_its_time(self):
        self.assertEqual(self.tick(9, 59), {})                       # nothing due yet
        self.assertIn('expiry_digest', self.tick(10, 0))
        self.assertEqual(self.tick(10, 1), {})                       # not twice
        self.assertEqual(len(self.subjects()), 1)
        self.assertIn('Document Expiry', self.subjects()[0])
        self.assertIn('daily_report', self.tick(18, 30))
        self.assertEqual(self.tick(23, 59), {})
        self.assertEqual(len(self.subjects()), 2)
        self.assertIn('Daily Operations Report', self.subjects()[1])
        tomorrow = self.today + timedelta(days=1)
        self.assertEqual(set(self.tick(19, 0, tomorrow)), {'daily_report', 'expiry_digest'})
        self.cfg.refresh_from_db()
        self.assertEqual((self.cfg.last_sent_on, self.cfg.digest_last_sent_on), (tomorrow, tomorrow))

    def test_disabled_not_sent(self):
        self.cfg.enabled = self.cfg.digest_enabled = False
        self.cfg.save()
        self.assertEqual(self.tick(23, 0), {})
        self.assertEqual(self.subjects(), [])

    def test_failure_retried_after_15_minutes_and_recorded(self):
        with mock.patch('apps.operations.management.commands.send_daily_report.send_mail',
                        side_effect=OSError('SMTP down')):
            self.assertIn('failed', self.tick(18, 30)['daily_report'])
        self.cfg.refresh_from_db()
        self.assertIn('SMTP down', self.cfg.last_error)
        self.assertIsNone(self.cfg.last_sent_on)
        self.assertNotIn('daily_report', self.tick(18, 40))         # waits 15 minutes
        self.assertEqual(self.tick(18, 46)['daily_report'], 'sent to 1 recipient(s)')
        self.cfg.refresh_from_db()
        self.assertEqual((self.cfg.last_sent_on, self.cfg.last_error), (self.today, ''))

    def test_old_cron_and_worker_never_double_send(self):
        from django.core.management import call_command
        with mock.patch('apps.operations.management.commands.send_daily_report.get_ai_summary', return_value=''):
            call_command('send_daily_report', stdout=io.StringIO())
            out = io.StringIO()
            call_command('send_daily_report', stdout=out)           # second cron run the same day
        self.assertIn('already sent', out.getvalue())
        self.assertEqual(self.tick(23, 0).get('daily_report'), None)  # worker skips too
        call_command('send_expiry_digest', stdout=io.StringIO())
        self.assertEqual(self.tick(23, 0), {})
        self.assertEqual(len(self.subjects()), 2)

    def test_admin_settings_api(self):
        client = self.client_for(self.admin)
        res = client.patch('/api/admin/report-config/', {'digest_hour': 7, 'digest_minute': 15,
                                                          'digest_enabled': False}, format='json')
        self.assertEqual((res.data['digest_hour'], res.data['digest_minute'], res.data['digest_enabled']),
                         (7, 15, False))
        self.assertEqual(client.patch('/api/admin/report-config/', {'digest_hour': 24},
                                      format='json').status_code, 400)


class OwnerDetailsTests(DepartmentFixtures):
    """Owner/Driver and phone on trucks/trailers, for departments that turn it on."""

    def setUp(self):
        super().setUp()
        self.subcon_dept = Department.objects.create(name='Subcon Fleet', owner_details=True)
        self.url = '/api/fleet/vehicles/bulk/'

    def row(self, reg_no, department='Subcon Fleet', **extra):
        return {'vehicle_type': 'truck', 'reg_no': reg_no, 'make': 'Shacman', 'config': '6x4',
                'year': 2024, 'department': department, **extra}

    def test_upload_creates_with_owner_details_optional(self):
        res = self.client_for(self.hod).post(self.url, [
            self.row('101 AB', owner_name='Al Noor Transport', owner_phone='+968 9123 4567'),
            self.row('102 AB'),
        ], format='json')
        self.assertEqual(res.data, {'created': 2, 'updated': 0, 'errors': []})
        v = Vehicle.objects.get(reg_no='101 AB')
        self.assertEqual((v.owner_name, v.owner_phone), ('Al Noor Transport', '+968 9123 4567'))
        self.assertEqual(Vehicle.objects.get(reg_no='102 AB').owner_name, '')

    def test_upload_refuses_owner_details_where_turned_off(self):
        res = self.client_for(self.hod).post(self.url, [
            self.row('103 AB', department='General Transport', owner_name='Someone')], format='json')
        self.assertEqual(res.data['created'], 0)
        self.assertIn('does not record owner/driver details', res.data['errors'][0]['message'])
        self.assertFalse(Vehicle.objects.filter(reg_no='103 AB').exists())

    def test_upload_updates_existing_vehicle_owner_only(self):
        truck = self.truck('154 HK', self.subcon_dept)
        truck.owner_phone = '+968 9000 0000'
        truck.save()
        # Plate matched however it is written; other columns ignored; blank phone keeps the old one
        res = self.client_for(self.hod).post(self.url, [
            {'reg_no': '154HK', 'vehicle_type': 'truck', 'year': 1999, 'owner_name': 'Ahmed Al Balushi',
             'owner_phone': ''}], format='json')
        self.assertEqual(res.data, {'created': 0, 'updated': 1, 'errors': []})
        truck.refresh_from_db()
        self.assertEqual((truck.owner_name, truck.owner_phone, truck.year),
                         ('Ahmed Al Balushi', '+968 9000 0000', 2025))

    def test_upload_existing_vehicle_without_owner_values_is_an_error(self):
        self.truck('154 HK', self.subcon_dept)
        res = self.client_for(self.hod).post(self.url, [self.row('154 HK')], format='json')
        self.assertEqual(res.data['updated'], 0)
        self.assertIn('already exists', res.data['errors'][0]['message'])

    def test_upload_cannot_touch_another_departments_vehicle(self):
        other = Department.objects.create(name='Other Subcon', owner_details=True)
        truck = self.truck('154 HK', other)
        UserProfile.objects.filter(user=self.project_user).first().departments.add(self.subcon_dept)
        res = self.client_for(self.project_user).post(self.url, [
            self.row('154 HK', owner_name='Hijack')], format='json')
        self.assertEqual(res.data['updated'], 0)
        truck.refresh_from_db()
        self.assertEqual(truck.owner_name, '')

    def test_edit_form_rules(self):
        truck = self.truck('154 HK', self.subcon_dept)
        client = self.client_for(self.hod)
        res = client.patch(f'/api/fleet/vehicles/{truck.id}/', {'owner_name': ' Owner Co ', 'owner_phone': '99'},
                           format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data['owner_name'], 'Owner Co')
        self.assertTrue(res.data['department_owner_details'])
        # Turned off later: data is kept, other edits still work, new owner values are refused
        self.subcon_dept.owner_details = False
        self.subcon_dept.save()
        res = client.patch(f'/api/fleet/vehicles/{truck.id}/', {'year': 2023}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        res = client.patch(f'/api/fleet/vehicles/{truck.id}/', {'owner_name': 'New Owner'}, format='json')
        self.assertEqual(res.status_code, 400)
        truck.refresh_from_db()
        self.assertEqual(truck.owner_name, 'Owner Co')
        # Clearing is always allowed
        res = client.patch(f'/api/fleet/vehicles/{truck.id}/', {'owner_name': ''}, format='json')
        self.assertEqual(res.status_code, 200, res.data)

    def test_compliance_view_shows_owner_columns_only_where_on(self):
        on = self.truck('154 HK', self.subcon_dept)
        on.owner_name, on.owner_phone = 'Owner Co', '+968 9123 4567'
        on.save()
        off = self.truck('155 HK')
        off.owner_name = 'Stored while off'
        off.save()
        client = self.client_for(self.hod)
        data = client.get('/api/documents/dashboard/', {'kind': 'truck'}).data
        self.assertTrue(data['owner_details'])
        rows = {r['label']: r for r in data['rows']}
        self.assertEqual((rows['154 HK']['owner_name'], rows['154 HK']['owner_phone']),
                         ('Owner Co', '+968 9123 4567'))
        self.assertEqual(rows['155 HK']['owner_name'], '')
        data = client.get('/api/documents/dashboard/', {'kind': 'truck', 'department': self.gt.id}).data
        self.assertFalse(data['owner_details'])
        data = client.get('/api/documents/dashboard/', {'kind': 'driver'}).data
        self.assertFalse(data['owner_details'])
