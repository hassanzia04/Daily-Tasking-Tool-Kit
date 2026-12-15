from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from apps.core.models import Department, UserProfile
from apps.drivers.models import Driver, Nationality
from apps.fleet.models import Vehicle, VehicleConfig, VehicleMake
from apps.operations.models import Subcontractor, SubcontractorTrip, Trip
from apps.projects.models import Customer, Project, Route

TODAY = date.today()
LOADED = TODAY - timedelta(days=3)


class RouteSnapshotTests(TestCase):
    """Revenue and KMs follow the route until delivery, then stay fixed."""

    def setUp(self):
        self.gt = Department.objects.get(name='General Transport')
        self.gt.logs_operations = True
        self.gt.save()
        self.user = User.objects.create_user('hod', password='pw')
        UserProfile.objects.create(user=self.user, role='hod', all_departments=True)
        nat = Nationality.objects.create(name='Omani', category='local')
        make = VehicleMake.objects.create(name='Volvo', vehicle_type='truck')
        config = VehicleConfig.objects.create(name='6x4', vehicle_type='truck')
        customer = Customer.objects.create(name='PDO', onboarding_date=date(2024, 1, 1))
        self.project = Project.objects.create(customer=customer, name='Haulage',
                                              opal_requirement='non_opal_only', kickoff_date=date(2024, 1, 1))
        self.route = Route.objects.create(project=self.project, name='Sur - Bahla', estimated_distance=700, revenue=0)
        self.other = Route.objects.create(project=self.project, name='Sur - Ibri', estimated_distance=950, revenue=187)
        self.truck = Vehicle.objects.create(reg_no='1111 AA', make=make, type='truck', config=config,
                                            year=2025, department=self.gt)
        self.driver = Driver.objects.create(civil_id='11223344', full_name='Some Driver',
                                            date_of_birth=date(1980, 1, 1), nationality=nat,
                                            date_of_hire=date(2020, 1, 1), department=self.gt)
        self.subcon = Subcontractor.objects.create(name='Subcon', onboarding_date=date(2024, 1, 1))
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def log_trip(self, status='loading'):
        res = self.client.post('/api/operations/trips/', {
            'date': str(LOADED), 'truck': self.truck.id, 'driver': self.driver.id,
            'project': self.project.id, 'route': self.route.id, 'status': status, 'count': 1,
        }, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        return Trip.objects.get(pk=res.data['id'])

    def patch(self, trip, data):
        res = self.client.patch(f'/api/operations/trips/{trip.pk}/', data, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        trip.refresh_from_db()
        return trip

    def set_route(self, revenue=None, distance=None):
        if revenue is not None:
            self.route.revenue = revenue
        if distance is not None:
            self.route.estimated_distance = distance
        self.route.save()

    def report(self, day):
        res = self.client.get('/api/operations/reports/daily/', {'date': str(day)})
        self.assertEqual(res.status_code, 200, res.data)
        return res.data['trips']

    def test_price_corrected_while_on_the_road_is_picked_up_on_delivery(self):
        trip = self.log_trip()
        self.patch(trip, {'status': 'enroute', 'offloading_date': None})
        self.set_route(revenue=144)
        trip = self.patch(trip, {'status': 'delivery', 'offloading_date': str(TODAY)})
        self.assertEqual(trip.revenue, Decimal('144'))
        self.assertEqual(trip.distance, Decimal('700'))
        self.assertEqual(self.report(TODAY)['amls_revenue'], 144.0)
        self.assertEqual(self.report(TODAY)['total_kms'], 700.0)

    def test_route_edits_after_delivery_do_not_change_the_trip(self):
        self.set_route(revenue=144)
        trip = self.patch(self.log_trip(), {'status': 'delivery', 'offloading_date': str(TODAY)})
        self.set_route(revenue=200, distance=800)
        trip = self.patch(trip, {'job_no': 'J-1', 'offloading_date': str(TODAY - timedelta(days=1))})
        self.assertEqual((trip.revenue, trip.distance), (Decimal('144'), Decimal('700')))
        report = self.report(TODAY - timedelta(days=1))
        self.assertEqual((report['amls_revenue'], report['total_kms']), (144.0, 700.0))

    def test_zero_priced_route_stays_zero(self):
        trip = self.patch(self.log_trip(), {'status': 'delivery', 'offloading_date': str(TODAY)})
        self.assertEqual(trip.revenue, Decimal('0'))
        self.assertEqual(self.report(TODAY)['total_kms'], 700.0)

    def test_changing_the_route_takes_the_new_routes_price(self):
        trip = self.patch(self.log_trip(), {'status': 'delivery', 'offloading_date': str(TODAY)})
        trip = self.patch(trip, {'route': self.other.id})
        self.assertEqual((trip.revenue, trip.distance), (Decimal('187'), Decimal('950')))

    def test_delivered_again_after_going_back_takes_a_fresh_snapshot(self):
        trip = self.patch(self.log_trip(), {'status': 'delivery', 'offloading_date': str(TODAY)})
        trip = self.patch(trip, {'status': 'loading', 'offloading_date': None})
        self.assertIsNone(trip.distance)
        self.set_route(revenue=150, distance=720)
        trip = self.patch(trip, {'status': 'delivery', 'offloading_date': str(TODAY)})
        self.assertEqual((trip.revenue, trip.distance), (Decimal('150'), Decimal('720')))

    def test_trips_delivered_before_the_change_keep_using_the_route_distance(self):
        # An old delivered trip: no distance recorded, revenue left exactly as it was
        trip = self.patch(self.log_trip(), {'status': 'delivery', 'offloading_date': str(TODAY)})
        Trip.objects.filter(pk=trip.pk).update(distance=None)
        self.set_route(revenue=144)
        trip = self.patch(trip, {'job_no': 'J-2'})
        self.assertEqual(trip.revenue, Decimal('0'))
        self.assertIsNone(trip.distance)
        self.assertEqual(self.report(TODAY)['total_kms'], 700.0)

    def test_logged_as_delivered_takes_the_snapshot_straight_away(self):
        self.set_route(revenue=144)
        trip = self.log_trip(status='delivery')
        self.assertEqual((trip.revenue, trip.distance), (Decimal('144'), Decimal('700')))

    def test_days_between_loading_and_delivery_still_show_the_trip(self):
        trip = self.log_trip()
        self.patch(trip, {'status': 'enroute', 'offloading_date': None})
        self.patch(trip, {'status': 'delivery', 'offloading_date': str(TODAY)})
        SubcontractorTrip.objects.create(
            date=LOADED, subcontractor=self.subcon, department=self.gt, project=self.project,
            route=self.route, status='delivery', offloading_date=TODAY, logged_by=self.user)
        for day in (LOADED, LOADED + timedelta(days=1), TODAY):
            report = self.report(day)
            self.assertEqual(report['amls_on_trip'], 1, day)
            self.assertEqual(report['subcon_on_trip'], 1, day)
            res = self.client.get('/api/operations/trips/', {'date': str(day), 'include_carry_forward': 'true'})
            self.assertEqual([t['id'] for t in res.data['results']], [trip.pk], day)
            res = self.client.get('/api/operations/subcon-trips/', {'date': str(day), 'include_carry_forward': 'true'})
            self.assertEqual(len(res.data['results']), 1, day)
        # Not on the road before it was loaded; delivered only on the delivery date
        self.assertEqual(self.report(TODAY - timedelta(days=4))['amls_on_trip'], 0)
        self.assertEqual(self.report(LOADED + timedelta(days=1))['amls_delivered'], 0)
        self.assertEqual(self.report(TODAY)['amls_delivered'], 1)

    def test_loaded_figure_stays_the_same_after_trips_move_on(self):
        moving = self.log_trip()
        self.assertEqual(self.report(LOADED)['amls_loaded'], 1)
        self.patch(moving, {'status': 'enroute', 'offloading_date': None})
        self.assertEqual(self.report(LOADED)['amls_loaded'], 1)
        self.patch(moving, {'status': 'delivery', 'offloading_date': str(TODAY)})
        report = self.client.get('/api/operations/reports/daily/', {'date': str(LOADED)}).data
        self.assertEqual(report['trips']['amls_loaded'], 1)
        self.assertEqual(report['customer_breakdown'][0]['amls_loaded'], 1)
        # Loaded and delivered the same day counts as delivered, not loaded
        self.patch(moving, {'offloading_date': str(LOADED)})
        report = self.report(LOADED)
        self.assertEqual((report['amls_loaded'], report['amls_delivered']), (0, 1))

    def test_subcon_loaded_figure_stays_the_same(self):
        trip = SubcontractorTrip.objects.create(
            date=LOADED, subcontractor=self.subcon, department=self.gt, project=self.project,
            route=self.route, status='enroute', logged_by=self.user)
        report = self.client.get('/api/operations/reports/daily/', {'date': str(LOADED)}).data
        self.assertEqual(report['trips']['subcon_loaded'], 1)
        self.assertEqual(report['subcon_breakdown'][0]['loaded'], 1)
        trip.status, trip.offloading_date = 'delivery', TODAY
        trip.save()
        self.assertEqual(self.report(LOADED)['subcon_loaded'], 1)

    def _month_report(self, url, day):
        res = self.client.get(url, {'month': day.strftime('%Y-%m')})
        self.assertEqual(res.status_code, 200, res.data)
        return res.data

    def _days(self, url, day, rows_key):
        """{day number: code} for the one truck/driver in the fixture."""
        return {int(k): v for k, v in self._month_report(url, day)[rows_key][0]['days'].items() if v}

    def test_utilization_and_attendance_follow_a_multi_day_trip(self):
        if TODAY.day < 6:
            self.skipTest('needs a few days of the current month behind us')
        start, end = TODAY.replace(day=2), TODAY.replace(day=4)
        res = self.client.post('/api/operations/trips/', {
            'date': str(start), 'truck': self.truck.id, 'driver': self.driver.id,
            'project': self.project.id, 'route': self.route.id, 'status': 'loading'}, format='json')
        trip = Trip.objects.get(pk=res.data['id'])
        self.patch(trip, {'status': 'enroute', 'offloading_date': None})
        self.patch(trip, {'status': 'delivery', 'offloading_date': str(end)})

        trucks = self._days('/api/operations/reports/utilization/', TODAY, 'trucks')
        drivers = self._days('/api/operations/reports/utilization/', TODAY, 'drivers')
        attendance = self._days('/api/operations/reports/attendance/monthly/', TODAY, 'drivers')
        for d in (1, 5):
            self.assertEqual((trucks[d], drivers[d], attendance[d]), ('S', 'I', 'I'), d)
        for d in (2, 3, 4):  # loading day, day on the road, delivery day
            self.assertEqual((trucks[d], drivers[d], attendance[d]), ('W', 'T', 'T'), d)
            daily = self.client.get('/api/operations/reports/attendance/daily/',
                                    {'date': str(TODAY.replace(day=d))}).data
            self.assertEqual(daily['summary']['on_trip'], 1, d)
            self.assertEqual(self.report(TODAY.replace(day=d))['amls_on_trip'], 1, d)

    def test_trip_crossing_into_this_month_counts_on_its_days_here(self):
        if TODAY.day < 4:
            self.skipTest('needs a few days of the current month behind us')
        loaded = TODAY.replace(day=1) - timedelta(days=1)
        res = self.client.post('/api/operations/trips/', {
            'date': str(loaded), 'truck': self.truck.id, 'driver': self.driver.id,
            'project': self.project.id, 'route': self.route.id, 'status': 'loading'}, format='json')
        self.patch(Trip.objects.get(pk=res.data['id']),
                   {'status': 'delivery', 'offloading_date': str(TODAY.replace(day=2))})
        trucks = self._days('/api/operations/reports/utilization/', TODAY, 'trucks')
        attendance = self._days('/api/operations/reports/attendance/monthly/', TODAY, 'drivers')
        self.assertEqual([trucks[d] for d in (1, 2, 3)], ['W', 'W', 'S'])
        self.assertEqual([attendance[d] for d in (1, 2, 3)], ['T', 'T', 'I'])
        # Previous month: on the road on its last day
        self.assertEqual(self._days('/api/operations/reports/utilization/', loaded, 'trucks')[loaded.day], 'W')

    def test_subcontractor_trip_revenue_fixed_on_delivery(self):
        trip = SubcontractorTrip.objects.create(
            date=LOADED, subcontractor=self.subcon, department=self.gt, project=self.project,
            route=self.route, status='loading', logged_by=self.user)
        self.set_route(revenue=144)
        trip.status, trip.offloading_date = 'delivery', TODAY
        trip.save()
        self.set_route(revenue=200)
        trip.count = 2
        trip.save()
        trip.refresh_from_db()
        self.assertEqual(trip.revenue, Decimal('144'))
