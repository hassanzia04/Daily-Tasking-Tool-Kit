from datetime import date as date_type
from decimal import Decimal
import calendar as cal_module
import os

from django.db.models import Sum, Count, Q, F, ExpressionWrapper, DecimalField
from django.db.models.functions import Coalesce
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated

from apps.core.departments import (
    operational_vehicle_ids, operational_driver_ids, operational_days,
)
from apps.core.permissions import OperationsAccess, OPERATIONS_PERMISSIONS
from .driver_status import driver_day_breakdown
from .models import Trip, Maintenance, Workshop, DriverAttendance, Subcontractor, SubcontractorTrip
from .serializers import (
    TripSerializer, MaintenanceSerializer, WorkshopSerializer,
    DriverAttendanceSerializer, SubcontractorSerializer, SubcontractorTripSerializer,
)

# This is using the calculation in the database instead of downstream for performance.
EFFECTIVE_REVENUE = ExpressionWrapper(
    F('revenue') * F('count'), output_field=DecimalField())
EFFECTIVE_KMS = ExpressionWrapper(
    F('route__estimated_distance') * F('count'), output_field=DecimalField())


class WorkshopViewSet(viewsets.ModelViewSet):
    queryset = Workshop.objects.all()
    serializer_class = WorkshopSerializer
    permission_classes = OPERATIONS_PERMISSIONS
# Bulk upload for workshop masters data, it is here becuase this is used exclusively by maintenance and no other cross functionality.

    @action(detail=False, methods=['post'])
    def bulk(self, request):
        rows = request.data
        if not isinstance(rows, list):
            return Response({'error': 'Expected a list'}, status=400)
        created = 0
        errors = []
        for i, row in enumerate(rows):
            ser = WorkshopSerializer(data=row)
            if ser.is_valid():
                ser.save()
                created += 1
            else:
                errors.append({'row': i + 1, 'message': str(ser.errors)})
        return Response({'created': created, 'errors': errors})


class TripViewSet(viewsets.ModelViewSet):
    queryset = Trip.objects.select_related(
        'truck', 'trailer', 'driver', 'project', 'project__customer', 'route', 'logged_by'
    ).all()
    serializer_class = TripSerializer
    permission_classes = OPERATIONS_PERMISSIONS


# Below is authentication of user.


    def perform_create(self, serializer):
        serializer.save(logged_by=self.request.user)

    def get_queryset(self):
        queryset = super().get_queryset()
        params = self.request.query_params

        if params.get('date'):
            date_val = params['date']
            if params.get('include_carry_forward'):
                # Return trips for this date PLUS delivered trips offloaded on this date
                # PLUS loading/enroute trips from earlier dates still in progress
                queryset = queryset.filter(
                    Q(date=date_val) |
                    Q(offloading_date=date_val) |
                    (Q(date__lt=date_val) & Q(
                        status__in=['loading', 'enroute']))
                )
                # Anything not having the above three conditions
            else:
                queryset = queryset.filter(date=date_val)
        if params.get('date_from'):
            queryset = queryset.filter(date__gte=params['date_from'])
        if params.get('date_to'):
            queryset = queryset.filter(date__lte=params['date_to'])
        if params.get('offloading_date'):
            queryset = queryset.filter(
                offloading_date=params['offloading_date'], status='delivery')
        if params.get('driver'):
            queryset = queryset.filter(driver_id=params['driver'])
        if params.get('truck'):
            queryset = queryset.filter(truck_id=params['truck'])
        if params.get('project'):
            queryset = queryset.filter(project_id=params['project'])
        if params.get('status'):
            queryset = queryset.filter(status=params['status'])
            # below is not displayed anywhere yet and is for future updates
        if params.get('assignment_mismatch'):
            queryset = queryset.filter(assignment_mismatch=True)

        return queryset
# To be deplyed in frontend later.

    @action(detail=False, methods=['get'], url_path='pending-review')
    def pending_review(self, request):
        queryset = self.get_queryset().filter(assignment_mismatch=True)
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'count': queryset.count(),
            'results': serializer.data
        })


class MaintenanceViewSet(viewsets.ModelViewSet):
    queryset = Maintenance.objects.select_related('vehicle', 'workshop').all()
    serializer_class = MaintenanceSerializer
    permission_classes = OPERATIONS_PERMISSIONS

    def get_queryset(self):
        from django.db.models import Q
        queryset = super().get_queryset()
        # Filter only vehicles for veiw which are is still active
        if self.request.query_params.get('active_only'):
            queryset = queryset.filter(fix_date__isnull=True)
        date = self.request.query_params.get('date')
        if date:
            queryset = queryset.filter(vor_date__lte=date).filter(
                Q(fix_date__isnull=True) | Q(fix_date__gte=date)
            )
        # Comma-separated YYYY-MM list — matches MaintenanceMonthlyReportView's
        # month filter, used to fetch the full (paginated) record set for that
        # report's "All Records" table.
        months_param = self.request.query_params.get('months')
        if months_param:
            month_filter = Q()
            has_valid_month = False
            for m in months_param.split(','):
                m = m.strip()
                if not m:
                    continue
                try:
                    yr, mo = map(int, m.split('-'))
                    last_day = cal_module.monthrange(yr, mo)[1]
                    month_start = date_type(yr, mo, 1)
                    month_end = date_type(yr, mo, last_day)
                    month_filter |= (
                        Q(vor_date__lte=month_end) &
                        (Q(fix_date__isnull=True) | Q(fix_date__gte=month_start))
                    )
                    has_valid_month = True
                except (ValueError, AttributeError):
                    pass
            if has_valid_month:
                queryset = queryset.filter(month_filter)
        return queryset


class DriverAttendanceViewSet(viewsets.ModelViewSet):
    queryset = DriverAttendance.objects.select_related(
        'driver', 'logged_by').all()
    serializer_class = DriverAttendanceSerializer
    permission_classes = OPERATIONS_PERMISSIONS

    def perform_create(self, serializer):
        serializer.save(logged_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(logged_by=self.request.user)

    def get_queryset(self):
        queryset = super().get_queryset()
        date = self.request.query_params.get('date')
        if date:
            queryset = queryset.filter(date=date)
        driver = self.request.query_params.get('driver')
        if driver:
            queryset = queryset.filter(driver_id=driver)
        return queryset

# Same logic is AMLS trips log


class SubcontractorViewSet(viewsets.ModelViewSet):
    queryset = Subcontractor.objects.all()
    serializer_class = SubcontractorSerializer
    permission_classes = OPERATIONS_PERMISSIONS


class SubcontractorTripViewSet(viewsets.ModelViewSet):
    queryset = SubcontractorTrip.objects.select_related(
        'subcontractor', 'project', 'project__customer', 'route', 'logged_by'
    ).all()
    serializer_class = SubcontractorTripSerializer
    permission_classes = OPERATIONS_PERMISSIONS

    def perform_create(self, serializer):
        serializer.save(logged_by=self.request.user)

    def get_queryset(self):
        queryset = super().get_queryset()
        params = self.request.query_params
        date = params.get('date')
        if date:
            if params.get('include_carry_forward'):
                queryset = queryset.filter(
                    Q(date=date) |
                    Q(offloading_date=date) |
                    (Q(date__lt=date) & Q(status__in=['loading', 'enroute']))
                )
            else:
                queryset = queryset.filter(date=date)
        if params.get('date_from'):
            queryset = queryset.filter(date__gte=params['date_from'])
        if params.get('date_to'):
            queryset = queryset.filter(date__lte=params['date_to'])
        if params.get('offloading_date'):
            queryset = queryset.filter(
                offloading_date=params['offloading_date'], status='delivery')
        if params.get('status'):
            queryset = queryset.filter(status=params['status'])
        return queryset


# ── Report helpers function for trucks in maintenance ──────────────────────────────────────────────

def _vor_ids_on_date(vehicle_type, report_date):
    return set(
        Maintenance.objects.filter(
            vehicle__type=vehicle_type,
            vor_date__lte=report_date,
        ).filter(
            Q(fix_date__isnull=True) | Q(fix_date__gte=report_date)
        ).values_list('vehicle_id', flat=True).distinct()
    )


# ── Daily Operations Report ───────────────────────────────────────────────────
# Notice now we use API view for customizatoin and gicing the calls for what we need.
class DailyReportView(APIView):
    permission_classes = [IsAuthenticated, OperationsAccess]

    def get(self, request):
        from apps.fleet.models import Vehicle
        from apps.drivers.models import Driver

        date_str = request.query_params.get('date', str(date_type.today()))
        try:
            report_date = date_type.fromisoformat(date_str)
        except ValueError:
            return Response({'error': 'Invalid date'}, status=400)

        mtd_start = report_date.replace(day=1)

        # ── AMLS trips ────────────────────────────────────────────────────────
        # Trips loaded on this date (for loading counts)
        trips = Trip.objects.filter(date=report_date)
        trip_counts = trips.aggregate(
            loaded=Coalesce(Sum('count', filter=Q(status='loading')), 0),
        )
        amls_loaded = trip_counts['loaded']

        # All active trips for this date — same-day + carry-forward loading/enroute + delivered today
        active_trips = Trip.objects.filter(
            Q(date=report_date) |
            (Q(date__lt=report_date) & Q(status__in=['loading', 'enroute'])) |
            Q(offloading_date=report_date, status='delivery')
        )
        amls_trucks_on_trip = active_trips.values(
            'truck_id').distinct().count()

        # Trips offloaded on this date (for delivered count, revenue, KMs)
        trips_offloaded = Trip.objects.filter(
            offloading_date=report_date, status='delivery')
        delivery_agg = trips_offloaded.aggregate(
            revenue=Coalesce(Sum(EFFECTIVE_REVENUE), Decimal('0')),
            kms=Coalesce(Sum(EFFECTIVE_KMS), Decimal('0')),
            delivered=Coalesce(Sum('count'), 0),
        )
        amls_revenue = delivery_agg['revenue']
        amls_kms = delivery_agg['kms']
        amls_delivered = delivery_agg['delivered']

        # ── Subcon trips ──────────────────────────────────────────────────────
        # Today's trips — used for loading counts (same-day logs only)
        subcon_trips = SubcontractorTrip.objects.filter(date=report_date)
        subcon_loaded = subcon_trips.aggregate(
            loaded=Coalesce(Sum('count', filter=Q(status='loading')), 0),
        )['loaded']

        # Active subcon trips: same-day + carry-forward loading/enroute + delivered today
        active_subcon = SubcontractorTrip.objects.filter(
            Q(date=report_date) |
            (Q(date__lt=report_date) & Q(status__in=['loading', 'enroute'])) |
            Q(offloading_date=report_date, status='delivery')
        )
        subcon_on_trip = active_subcon.aggregate(
            total=Coalesce(Sum('count'), 0))['total']

        sc_offloaded = SubcontractorTrip.objects.filter(
            offloading_date=report_date, status='delivery')
        subcon_revenue = sc_offloaded.aggregate(revenue=Coalesce(
            Sum(EFFECTIVE_REVENUE), Decimal('0')))['revenue']
        subcon_delivered = sc_offloaded.aggregate(
            delivered=Coalesce(Sum('count'), 0))['delivered']

        revenue_per_km = float(amls_revenue) / \
            float(amls_kms) if amls_kms else 0

        # ── Fleet ─────────────────────────────────────────────────────────────
        # Only vehicles in a department that logs operations on this date
        op_vehicle_ids = operational_vehicle_ids(report_date)
        op_vehicles = Vehicle.objects.filter(id__in=op_vehicle_ids)
        total_trucks = op_vehicles.filter(type='truck').count()
        total_trailers = op_vehicles.filter(type='trailer').count()

        vor_truck_ids = _vor_ids_on_date('truck', report_date) & op_vehicle_ids
        vor_trailer_ids = _vor_ids_on_date('trailer', report_date) & op_vehicle_ids
        truck_ids_on_trip = set(
            active_trips.values_list('truck_id', flat=True))
        trailer_ids_on_trip = set(active_trips.filter(
            trailer_id__isnull=False).values_list('trailer_id', flat=True))

        vor_trucks = len(vor_truck_ids)
        idle_trucks = max(0, total_trucks -
                          len(truck_ids_on_trip) - vor_trucks)

        # ── Drivers ───────────────────────────────────────────────────────────
        # On trip / leave / unavailable / idle — no attendance entry counts as idle
        from apps.drivers.models import DriverLeave
        op_driver_ids = operational_driver_ids(report_date)
        driver_ids_on_trip = set(
            active_trips.values_list('driver_id', flat=True))
        breakdown = driver_day_breakdown(report_date, op_driver_ids, driver_ids_on_trip)
        counts = breakdown['counts']
        total_drivers = breakdown['total']
        unavailable_breakdown = [
            {'driver': u['name'], 'status': u['status'], 'remarks': u['remarks']}
            for u in breakdown['unavailable_list']
        ]
        local, expat = breakdown['by_category']['local'], breakdown['by_category']['expat']

        # ── MTD (offloading_date based — counts what was actually delivered MTD) ──
        mtd_trips = Trip.objects.filter(
            offloading_date__gte=mtd_start, offloading_date__lte=report_date, status='delivery')
        mtd_sc = SubcontractorTrip.objects.filter(
            offloading_date__gte=mtd_start, offloading_date__lte=report_date, status='delivery')

        mtd_amls = mtd_trips.aggregate(
            trips=Coalesce(Sum('count'), 0),
            revenue=Coalesce(Sum(EFFECTIVE_REVENUE), Decimal('0')),
        )
        mtd_subcon = mtd_sc.aggregate(
            trips=Coalesce(Sum('count'), 0),
            revenue=Coalesce(Sum(EFFECTIVE_REVENUE), Decimal('0')),
        )

        mtd_att = DriverAttendance.objects.filter(
            date__gte=mtd_start, date__lte=report_date, driver__status='active'
        )
        dates_so_far = max(1, (report_date - mtd_start).days + 1)
        avg_unavailable_mtd = round(
            mtd_att.exclude(
                status__in=['idle', 'annual_leave']).count() / dates_so_far, 1
        )
        # Average operational headcount per day (= plain count when nobody transferred)
        mtd_member_days = operational_days('driver', mtd_start, report_date)
        active_ids = set(Driver.objects.filter(
            status__in=['active', 'on_leave']).values_list('id', flat=True))
        total_active_drivers_mtd = sum(
            len(d) for did, d in mtd_member_days.items() if did in active_ids
        ) / dates_so_far
        mtd_driver_trip_days = sum(
            d['cnt'] for d in
            Trip.objects.filter(date__gte=mtd_start, date__lte=report_date)
            .values('date').annotate(cnt=Count('driver_id', distinct=True))
        )
        mtd_leave_days = 0
        for lv in DriverLeave.objects.filter(start_date__lte=report_date, end_date__gte=mtd_start):
            member = mtd_member_days.get(lv.driver_id, set())
            mtd_leave_days += sum(
                1 for d in member if lv.start_date <= d <= lv.end_date)
        avg_annual_leave_mtd = mtd_leave_days / dates_so_far
        avg_idle_mtd = round(
            max(0.0, total_active_drivers_mtd - mtd_driver_trip_days /
                dates_so_far - avg_unavailable_mtd - avg_annual_leave_mtd), 1
        )

        # ── Top customers MTD (offloading_date based) ─────────────────────────
        amls_mtd_cust = {
            r['project__customer__name']: {'revenue': float(r['revenue'] or 0), 'trips': r['trips'] or 0}
            for r in mtd_trips.values('project__customer__name').annotate(revenue=Sum(EFFECTIVE_REVENUE), trips=Sum('count'))
        }
        sc_mtd_cust = {
            r['project__customer__name']: {'revenue': float(r['revenue'] or 0), 'trips': r['trips'] or 0}
            for r in mtd_sc.values('project__customer__name').annotate(revenue=Sum(EFFECTIVE_REVENUE), trips=Sum('count'))
        }
        all_mtd_custs = set(amls_mtd_cust.keys()) | set(sc_mtd_cust.keys())
        top_customers = sorted([
            {
                'project__customer__name': c,
                'revenue': amls_mtd_cust.get(c, {}).get('revenue', 0) + sc_mtd_cust.get(c, {}).get('revenue', 0),
                'trips':   amls_mtd_cust.get(c, {}).get('trips', 0) + sc_mtd_cust.get(c, {}).get('trips', 0),
            }
            for c in all_mtd_custs
        ], key=lambda x: x['revenue'], reverse=True)[:3]

        # ── Top drivers MTD (offloading_date based) ───────────────────────────
        top_drivers = list(
            mtd_trips
            .values('driver__full_name')
            .annotate(trips=Sum('count'), revenue=Sum(EFFECTIVE_REVENUE))
            .order_by('-trips', '-revenue')[:3]
        )

        # ── Truck make breakdown ──────────────────────────────────────────────
        truck_breakdown = []
        for m in op_vehicles.filter(type='truck').values('make__name').annotate(total=Count('id')):
            make_ids = list(op_vehicles.filter(
                type='truck', make__name=m['make__name']).values_list('id', flat=True))
            total = m['total']
            on_trip = len(set(truck_ids_on_trip) & set(make_ids))
            vor = len(set(vor_truck_ids) & set(make_ids))
            idle = max(0, total - on_trip - vor)
            truck_breakdown.append({
                'make': m['make__name'], 'total': total,
                'on_trip': on_trip, 'idle': idle, 'vor': vor,
                'pct_idle': round(idle / total * 100) if total else 0,
            })

        # ── Trailer sub-type breakdown ────────────────────────────────────────
        trailer_breakdown = []
        for s in op_vehicles.filter(type='trailer').values('sub_type__name').annotate(total=Count('id')):
            sub_ids = list(op_vehicles.filter(
                type='trailer', sub_type__name=s['sub_type__name']).values_list('id', flat=True))
            total = s['total']
            on_trip = len(set(trailer_ids_on_trip) & set(sub_ids))
            vor = len(set(vor_trailer_ids) & set(sub_ids))
            idle = max(0, total - on_trip - vor)
            trailer_breakdown.append({
                'sub_type': s['sub_type__name'] or 'Unclassified', 'total': total,
                'on_trip': on_trip, 'idle': idle, 'vor': vor,
                'pct_idle': round(idle / total * 100) if total else 0,
            })

        # ── Customer breakdown for the day ────────────────────────────────────
        # Loaded: by date; Delivered: by offloading_date
        cust_ids = {}
        for t in trips.values('project__customer_id', 'project__customer__name'):
            cust_ids[t['project__customer_id']] = t['project__customer__name']
        for t in subcon_trips.values('project__customer_id', 'project__customer__name'):
            cust_ids[t['project__customer_id']] = t['project__customer__name']
        for t in trips_offloaded.values('project__customer_id', 'project__customer__name'):
            cust_ids[t['project__customer_id']] = t['project__customer__name']
        for t in sc_offloaded.values('project__customer_id', 'project__customer__name'):
            cust_ids[t['project__customer_id']] = t['project__customer__name']

        customer_breakdown = []
        for cid, cname in sorted(cust_ids.items(), key=lambda x: x[1]):
            c_t = trips.filter(project__customer_id=cid)
            c_sc = subcon_trips.filter(project__customer_id=cid)
            c_t_off = trips_offloaded.filter(project__customer_id=cid)
            c_sc_off = sc_offloaded.filter(project__customer_id=cid)
            customer_breakdown.append({
                'customer':         cname,
                'amls_loaded':      c_t.filter(status='loading').aggregate(t=Coalesce(Sum('count'), 0))['t'],
                'amls_delivered':   c_t_off.aggregate(t=Coalesce(Sum('count'), 0))['t'],
                'subcon_loaded':    c_sc.filter(status='loading').aggregate(t=Coalesce(Sum('count'), 0))['t'],
                'subcon_delivered': c_sc_off.aggregate(t=Coalesce(Sum('count'), 0))['t'],
            })

        # ── Subcontractor breakdown for the day ───────────────────────────────
        subcon_name_map = {}
        for t in subcon_trips.values('subcontractor_id', 'subcontractor__name'):
            subcon_name_map[t['subcontractor_id']] = t['subcontractor__name']
        for t in sc_offloaded.values('subcontractor_id', 'subcontractor__name'):
            subcon_name_map[t['subcontractor_id']] = t['subcontractor__name']

        subcon_breakdown = []
        for sid, sname in sorted(subcon_name_map.items(), key=lambda x: x[1]):
            sc_today = subcon_trips.filter(subcontractor_id=sid)
            sc_off = sc_offloaded.filter(subcontractor_id=sid)
            subcon_breakdown.append({
                'name':      sname,
                'loaded':    sc_today.filter(status='loading').aggregate(t=Coalesce(Sum('count'), 0))['t'],
                'delivered': sc_off.aggregate(t=Coalesce(Sum('count'), 0))['t'],
                'revenue':   float(sc_off.aggregate(r=Coalesce(Sum(EFFECTIVE_REVENUE), Decimal('0')))['r']),
            })

        return Response({
            'date': date_str,
            'trips': {
                'amls_on_trip':    amls_trucks_on_trip,
                'subcon_on_trip':  subcon_on_trip,
                'amls_revenue':    float(amls_revenue),
                'subcon_revenue':  float(subcon_revenue),
                'total_kms':       float(amls_kms),
                'revenue_per_km':  round(revenue_per_km, 3),
                'amls_loaded':     amls_loaded,
                'amls_delivered':  amls_delivered,
                'subcon_loaded':   subcon_loaded,
                'subcon_delivered': subcon_delivered,
            },
            'fleet': {
                'total_trucks': total_trucks, 'vor_trucks': vor_trucks,
                'idle_trucks': idle_trucks, 'total_trailers': total_trailers,
            },
            'drivers': {
                'total_active': total_drivers, 'on_trip': counts['on_trip'],
                'idle': counts['idle'], 'annual_leave': counts['annual_leave'],
                'unavailable': counts['unavailable'],
                'local_total': local['total'], 'local_on_trip': local['on_trip'], 'local_idle': local['idle'],
                'expat_total': expat['total'], 'expat_on_trip': expat['on_trip'], 'expat_idle': expat['idle'],
                'unavailable_breakdown': unavailable_breakdown,
            },
            'mtd': {
                'amls_trips':    mtd_amls['trips'],
                'subcon_trips':  mtd_subcon['trips'],
                'amls_revenue':  float(mtd_amls['revenue']),
                'subcon_revenue': float(mtd_subcon['revenue']),
                'avg_idle_drivers':      avg_idle_mtd,
                'avg_unavailable_drivers': avg_unavailable_mtd,
            },
            'top_customers_mtd': [
                {'name': r['project__customer__name'], 'revenue': float(
                    r['revenue'] or 0), 'trips': r['trips'] or 0}
                for r in top_customers
            ],
            'top_drivers_mtd': [
                {'name': r['driver__full_name'], 'trips': r['trips']
                    or 0, 'revenue': float(r['revenue'] or 0)}
                for r in top_drivers
            ],
            'truck_breakdown':    truck_breakdown,
            'trailer_breakdown':  trailer_breakdown,
            'customer_breakdown': customer_breakdown,
            'subcon_breakdown':   subcon_breakdown,
        })


# ── Monthly Operations Report ─────────────────────────────────────────────────

class MonthlyReportView(APIView):
    permission_classes = [IsAuthenticated, OperationsAccess]

    def get(self, request):
        from apps.fleet.models import Vehicle
        from apps.drivers.models import Driver

        month_str = request.query_params.get(
            'month', date_type.today().strftime('%Y-%m'))
        try:
            year, month = map(int, month_str.split('-'))
        except (ValueError, AttributeError):
            return Response({'error': 'Invalid month. Use YYYY-MM'}, status=400)

        opal_filter = request.query_params.get(
            'opal')  # 'opal' | 'non_opal' | None

        last_day = cal_module.monthrange(year, month)[1]
        month_start = date_type(year, month, 1)
        month_end = date_type(year, month, last_day)
        today = date_type.today()
        # Use days elapsed MTD for current month; full month for completed months
        if year == today.year and month == today.month:
            days_elapsed = today.day
        else:
            days_elapsed = last_day
        total_days = max(1, days_elapsed)

        # ── AMLS trips ────────────────────────────────────────────────────────
        # All trips in month by loading date — used for fleet/idle averages only
        trips = Trip.objects.filter(date__gte=month_start, date__lte=month_end)

        # Delivered trips by offloading date — used for revenue, KMs, trip counts
        trips_delivered = Trip.objects.filter(
            offloading_date__gte=month_start, offloading_date__lte=month_end, status='delivery'
        )
        if opal_filter == 'opal':
            trips_delivered = trips_delivered.filter(
                project__opal_requirement='opal_only')
        elif opal_filter == 'non_opal':
            trips_delivered = trips_delivered.filter(
                project__opal_requirement='non_opal_only')

        trip_agg = trips_delivered.aggregate(
            amls_trips=Coalesce(Sum('count'), 0),
        )
        delivered_agg = trips_delivered.aggregate(
            amls_revenue=Coalesce(Sum(EFFECTIVE_REVENUE), Decimal('0')),
            total_kms=Coalesce(Sum(EFFECTIVE_KMS), Decimal('0')),
        )
        total_kms = delivered_agg['total_kms']
        amls_revenue = delivered_agg['amls_revenue']
        revenue_per_km = float(amls_revenue) / \
            float(total_kms) if total_kms else 0

        # ── Subcon trips ──────────────────────────────────────────────────────
        sc_trips_delivered = SubcontractorTrip.objects.filter(
            offloading_date__gte=month_start, offloading_date__lte=month_end, status='delivery'
        )
        sc_agg = sc_trips_delivered.aggregate(
            subcon_trips=Coalesce(Sum('count'), 0),
            subcon_revenue=Coalesce(Sum(EFFECTIVE_REVENUE), Decimal('0')),
        )

        # ── Fleet averages ────────────────────────────────────────────────────
        # Headcounts are averaged over the days each truck/driver spent in a
        # department that logs operations — equals the plain count when nobody
        # transferred this month. total_* shows the headcount on the last day.
        elapsed_end = date_type(year, month, days_elapsed)
        truck_ids = set(Vehicle.objects.filter(
            type='truck').values_list('id', flat=True))
        truck_member_days = {
            vid: days for vid, days in
            operational_days('vehicle', month_start, month_end).items()
            if vid in truck_ids
        }
        total_trucks = sum(
            1 for days in truck_member_days.values() if elapsed_end in days)
        avg_member_trucks = sum(
            sum(1 for d in days if d <= elapsed_end)
            for days in truck_member_days.values()
        ) / total_days

        vor_records = Maintenance.objects.filter(
            vehicle__type='truck', vor_date__lte=month_end,
            vehicle_id__in=truck_member_days.keys(),
        ).filter(Q(fix_date__isnull=True) | Q(fix_date__gte=month_start))
        count_up_to = min(today, month_end)
        total_vor_days = sum(
            (min(m.fix_date or count_up_to, count_up_to) -
             max(m.vor_date, month_start)).days + 1
            for m in vor_records
            if max(m.vor_date, month_start) <= min(m.fix_date or count_up_to, count_up_to)
        )
        avg_vor_per_day = round(total_vor_days / total_days, 1)

        month_trip_spans = list(Trip.objects.filter(
            Q(date__gte=month_start, date__lte=month_end) |
            Q(date__lt=month_start, status__in=['loading', 'enroute'])
        ).values('truck_id', 'driver_id', 'date', 'offloading_date'))
        truck_trip_days = 0
        for day_num in range(1, days_elapsed + 1):
            day_date = date_type(year, month, day_num)
            truck_trip_days += len(set(
                t['truck_id'] for t in month_trip_spans
                if t['date'] <= day_date and (t['offloading_date'] is None or t['offloading_date'] >= day_date)
            ))
        avg_idle_trucks = round(max(0.0, avg_member_trucks - truck_trip_days / total_days - avg_vor_per_day), 1)

        # ── Driver averages ───────────────────────────────────────────────────
        from apps.drivers.models import DriverLeave as _DriverLeave
        active_driver_ids = set(Driver.objects.filter(
            status__in=['active', 'on_leave']).values_list('id', flat=True))
        driver_member_days = operational_days('driver', month_start, month_end)
        total_drivers = sum(
            1 for did, days in driver_member_days.items()
            if did in active_driver_ids and elapsed_end in days)
        avg_member_drivers = sum(
            sum(1 for d in days if d <= elapsed_end)
            for did, days in driver_member_days.items() if did in active_driver_ids
        ) / total_days

        monthly_att = DriverAttendance.objects.filter(
            date__gte=month_start, date__lte=month_end, driver__status='active'
        )
        # unavailable = any status except idle and annual_leave
        unav_by_date = monthly_att.exclude(status__in=['idle', 'annual_leave']).values(
            'date').annotate(count=Count('id'))
        total_unav_days = sum(d['count'] for d in unav_by_date)
        avg_unavailable = round(total_unav_days / total_days, 1)

        monthly_driver_trip_days = 0
        for day_num in range(1, days_elapsed + 1):
            day_date = date_type(year, month, day_num)
            monthly_driver_trip_days += len(set(
                t['driver_id'] for t in month_trip_spans
                if t['date'] <= day_date and (t['offloading_date'] is None or t['offloading_date'] >= day_date)
            ))
        avg_on_trip_drivers = monthly_driver_trip_days / total_days
        monthly_leave_days = 0
        for lv in _DriverLeave.objects.filter(start_date__lte=month_end, end_date__gte=month_start):
            member = driver_member_days.get(lv.driver_id, set())
            monthly_leave_days += sum(
                1 for d in member if lv.start_date <= d <= lv.end_date)
        avg_leave_drivers = monthly_leave_days / total_days
        avg_idle_drivers = round(max(
            0.0, avg_member_drivers - avg_on_trip_drivers - avg_unavailable - avg_leave_drivers), 1)

        # ── Customer breakdown (delivered trips by offloading_date) ─────────────
        amls_by_cust = {
            r['project__customer__name']: {
                'revenue': float(r['revenue'] or 0),
                'trips':   r['trips'] or 0,
                'kms':     float(r['kms'] or 0),
            }
            for r in trips_delivered
            .values('project__customer__name')
            .annotate(revenue=Sum(EFFECTIVE_REVENUE), trips=Sum('count'), kms=Sum(EFFECTIVE_KMS))
        }
        sc_by_cust = {
            r['project__customer__name']: {
                'revenue': float(r['revenue'] or 0),
                'trips':   r['trips'] or 0,
            }
            for r in sc_trips_delivered
            .values('project__customer__name')
            .annotate(revenue=Sum(EFFECTIVE_REVENUE), trips=Sum('count'))
        }
        all_custs = set(amls_by_cust.keys()) | set(sc_by_cust.keys())
        customer_breakdown = sorted([
            {
                'customer': c,
                'revenue':  (amls_by_cust.get(c, {}).get('revenue', 0) + sc_by_cust.get(c, {}).get('revenue', 0)),
                'trips':    (amls_by_cust.get(c, {}).get('trips', 0) + sc_by_cust.get(c, {}).get('trips', 0)),
                'kms':      amls_by_cust.get(c, {}).get('kms', 0),
            }
            for c in all_custs
        ], key=lambda x: x['revenue'], reverse=True)

        # ── Subcontractor breakdown (delivered subcon trips by offloading_date) ─
        subcon_breakdown = [
            {
                'name':    r['subcontractor__name'],
                'revenue': float(r['revenue'] or 0),
                'trips':   r['trips'] or 0,
            }
            for r in sc_trips_delivered
            .values('subcontractor__name')
            .annotate(
                revenue=Sum(EFFECTIVE_REVENUE),
                trips=Sum('count'),
            )
            .order_by('-revenue')
        ]

        avg_on_trip_trucks = round(
            max(0.0, avg_member_trucks - avg_idle_trucks - avg_vor_per_day), 1)
        avg_on_trip_drivers = round(
            max(0.0, avg_member_drivers - avg_idle_drivers - avg_unavailable), 1)

        # ── Previous month comparison ─────────────────────────────────────────
        prev_month_num = month - 1 if month > 1 else 12
        prev_year_num = year if month > 1 else year - 1
        prev_last_day = cal_module.monthrange(prev_year_num, prev_month_num)[1]
        prev_start = date_type(prev_year_num, prev_month_num, 1)
        # For current (partial) month compare same number of days; for completed months compare full month
        prev_compare_day = min(days_elapsed, prev_last_day)
        prev_end = date_type(prev_year_num, prev_month_num, prev_compare_day)
        prev_days = max(1, prev_compare_day)
        prev_label = (
            f"{prev_start.strftime('%b')} 1–{prev_compare_day}"
            if days_elapsed < last_day
            else prev_start.strftime('%b %Y')
        )

        prev_delivered = Trip.objects.filter(
            offloading_date__gte=prev_start, offloading_date__lte=prev_end, status='delivery'
        )
        if opal_filter == 'opal':
            prev_delivered = prev_delivered.filter(
                project__opal_requirement='opal_only')
        elif opal_filter == 'non_opal':
            prev_delivered = prev_delivered.filter(
                project__opal_requirement='non_opal_only')

        prev_sc_delivered = SubcontractorTrip.objects.filter(
            offloading_date__gte=prev_start, offloading_date__lte=prev_end, status='delivery'
        )
        prev_agg = prev_delivered.aggregate(
            amls_trips=Coalesce(Sum('count'), 0),
            amls_revenue=Coalesce(Sum(EFFECTIVE_REVENUE), Decimal('0')),
            total_kms=Coalesce(Sum(EFFECTIVE_KMS), Decimal('0')),
        )
        prev_sc_agg = prev_sc_delivered.aggregate(
            subcon_trips=Coalesce(Sum('count'), 0),
            subcon_revenue=Coalesce(Sum(EFFECTIVE_REVENUE), Decimal('0')),
        )
        prev_trip_spans = list(Trip.objects.filter(
            Q(date__gte=prev_start, date__lte=prev_end) |
            Q(date__lt=prev_start, status__in=['loading', 'enroute'])
        ).values('truck_id', 'date', 'offloading_date'))
        prev_truck_trip_days = 0
        for day_num in range(1, prev_compare_day + 1):
            day_date = date_type(prev_year_num, prev_month_num, day_num)
            prev_truck_trip_days += len(set(
                t['truck_id'] for t in prev_trip_spans
                if t['date'] <= day_date and (t['offloading_date'] is None or t['offloading_date'] >= day_date)
            ))
        prev_avg_on_trip_trucks = round(prev_truck_trip_days / prev_days, 1)

        return Response({
            'month': month_str,
            'summary': {
                'amls_trips':              trip_agg['amls_trips'],
                'subcon_trips':            sc_agg['subcon_trips'],
                'amls_revenue':            float(amls_revenue),
                'subcon_revenue':          float(sc_agg['subcon_revenue']),
                'total_kms':               float(total_kms),
                'revenue_per_km':          round(revenue_per_km, 3),
                'total_trucks':            total_trucks,
                'avg_on_trip_trucks':      avg_on_trip_trucks,
                'avg_idle_trucks':         avg_idle_trucks,
                'avg_vor_trucks':          avg_vor_per_day,
                'total_drivers':           total_drivers,
                'avg_on_trip_drivers':     avg_on_trip_drivers,
                'avg_idle_drivers':        avg_idle_drivers,
                'avg_unavailable_drivers': avg_unavailable,
            },
            'customer_breakdown': customer_breakdown,
            'subcon_breakdown':   subcon_breakdown,
            'prev_month': {
                'label':              prev_label,
                'amls_trips':         prev_agg['amls_trips'],
                'subcon_trips':       prev_sc_agg['subcon_trips'],
                'amls_revenue':       float(prev_agg['amls_revenue']),
                'subcon_revenue':     float(prev_sc_agg['subcon_revenue']),
                'total_kms':          float(prev_agg['total_kms']),
                'avg_on_trip_trucks': prev_avg_on_trip_trucks,
            },
        })


# ── Manual "Send Now" trigger for the daily email report ─────────────────────

class SendDailyReportEmailView(APIView):
    permission_classes = [IsAuthenticated, OperationsAccess]

    def post(self, request):
        from django.core.mail import send_mail
        from django.conf import settings
        from apps.core.models import ReportConfig
        from apps.operations.management.commands.send_daily_report import (
            build_report_data, get_ai_summary, build_html_email,
        )

        date_str = request.data.get('date', str(date_type.today()))
        try:
            report_date = date_type.fromisoformat(date_str)
        except ValueError:
            return Response({'error': 'Invalid date'}, status=400)

        recipient_list = ReportConfig.get().recipient_list()
        if not recipient_list:
            return Response(
                {'error': 'No recipients configured. Set them in Admin > Daily Email Report.'},
                status=400,
            )

        app_url = os.environ.get('APP_URL', 'http://localhost')
        data = build_report_data(report_date)
        ai_summary = get_ai_summary(data)
        html = build_html_email(data, ai_summary, app_url)
        subject = f'Transport Daily Operations Report — {report_date.strftime("%d %b %Y")}'

        send_mail(
            subject=subject,
            message='Please view this email in an HTML-capable email client.',
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=recipient_list,
            html_message=html,
            fail_silently=False,
        )

        return Response({'detail': f'Report sent to {len(recipient_list)} recipient(s).', 'recipients': recipient_list})


# ── AI Summary ────────────────────────────────────────────────────────────────

class AISummaryView(APIView):
    permission_classes = [IsAuthenticated, OperationsAccess]

    def post(self, request):
        import anthropic

        api_key = os.environ.get('ANTHROPIC_API_KEY')
        if not api_key:
            return Response({'error': 'AI summary not configured.'}, status=503)

        report_type = request.data.get('type')   # 'daily' or 'monthly'
        # the full report JSON from the frontend
        report_data = request.data.get('data')

        if not report_type or not report_data:
            return Response({'error': 'type and data are required.'}, status=400)

        if report_type == 'daily':
            date_label = report_data.get('date', '')
            t = report_data.get('trips', {})
            f = report_data.get('fleet', {})
            d = report_data.get('drivers', {})
            m = report_data.get('mtd', {})
            top_c = report_data.get('top_customers_mtd', [])
            top_d = report_data.get('top_drivers_mtd', [])

            top_c_str = ', '.join('{} (OMR {:.0f})'.format(
                c['name'], c['revenue'] or 0) for c in top_c) or 'None'
            top_d_str = ', '.join('{} ({} trips)'.format(
                dr['name'], dr['trips']) for dr in top_d) or 'None'
            context = (
                f"Daily Operations Report — {date_label}\n\n"
                f"FLEET:\n"
                f"- Trucks on trip: AMLS {t.get('amls_on_trip', 0)}, Subcon {t.get('subcon_on_trip', 0)}\n"
                f"- Trucks idle: {f.get('idle_trucks', 0)} | VOR (off-road): {f.get('vor_trucks', 0)} of {f.get('total_trucks', 0)} total\n\n"
                f"REVENUE (today):\n"
                f"- AMLS: OMR {t.get('amls_revenue') or 0:.3f} | Subcon: OMR {t.get('subcon_revenue') or 0:.3f}\n"
                f"- KMs covered: {t.get('total_kms') or 0:.0f} km | Revenue per KM: OMR {t.get('revenue_per_km') or 0:.3f}\n\n"
                f"DRIVERS:\n"
                f"- Total active: {d.get('total_active', 0)} | On trip: {d.get('on_trip', 0)} | Idle: {d.get('idle', 0)} | Unavailable: {d.get('unavailable', 0)}\n\n"
                f"MONTH-TO-DATE:\n"
                f"- AMLS trips: {m.get('amls_trips', 0)} | Subcon trips: {m.get('subcon_trips', 0)}\n"
                f"- AMLS revenue: OMR {m.get('amls_revenue') or 0:.3f} | Subcon revenue: OMR {m.get('subcon_revenue') or 0:.3f}\n"
                f"- Avg unavailable drivers/day: {m.get('avg_unavailable_drivers', 0)}\n\n"
                f"TOP CUSTOMERS MTD: {top_c_str}\n"
                f"TOP DRIVERS MTD: {top_d_str}"
            )

            prompt = (
                "You are an operations analyst for a trucking company in Oman. "
                "Write a concise executive summary (2-3 sentences) of today's operations for the Head of Department. "
                "Highlight what is going well, how is the customer's wise performance comparing MTD and today flag any concerns (high idle/VOR(Vehicle Off road) counts, low revenue), "
                "and comment briefly on the MTD trend. Be direct and professional — no bullet points, just paragraphs.\n\n"
                f"Data:\n{context}"
            )

        elif report_type == 'monthly':
            month_label = report_data.get('month', '')
            s = report_data.get('summary', {})
            cust = report_data.get('customer_breakdown', [])
            top3 = cust[:3]

            top3_str = ', '.join('{} (OMR {:.0f}, {} trips)'.format(
                c['customer'], c['revenue'] or 0, c['trips']) for c in top3) or 'None'
            context = (
                f"Monthly Operations Report — {month_label}\n\n"
                f"TRIPS: AMLS {s.get('amls_trips', 0)} | Subcon {s.get('subcon_trips', 0)} | Total {(s.get('amls_trips') or 0) + (s.get('subcon_trips') or 0)}\n"
                f"REVENUE: AMLS OMR {s.get('amls_revenue') or 0:.3f} | Subcon OMR {s.get('subcon_revenue') or 0:.3f}\n"
                f"KMS: {s.get('total_kms') or 0:.0f} km | Revenue/KM: OMR {s.get('revenue_per_km') or 0:.3f}\n"
                f"AVG IDLE TRUCKS/DAY: {s.get('avg_idle_trucks', 0)} | AVG VOR/DAY: {s.get('avg_vor_trucks', 0)}\n"
                f"AVG IDLE DRIVERS/DAY: {s.get('avg_idle_drivers', 0)} | AVG UNAVAILABLE/DAY: {s.get('avg_unavailable_drivers', 0)}\n"
                f"TOP CUSTOMERS: {top3_str}"
            )

            prompt = (
                "You are an operations analyst for a trucking company in Oman. "
                "Write a concise monthly performance summary (2–3 sentences) for senior management. "
                "Cover overall trip and revenue performance, fleet utilisation efficiency (idle/VOR (Vehicle Off road) rates), "
                "driver availability, and top customer contributions. "
                "Note any concerning trends or strong results. Professional tone, no bullet points.\n\n"
                f"Data:\n{context}"
            )

        else:
            return Response({'error': 'Invalid type. Use daily or monthly.'}, status=400)

        try:
            client = anthropic.Anthropic(api_key=api_key)
            message = client.messages.create(
                model='claude-haiku-4-5-20251001',
                max_tokens=400,
                messages=[{'role': 'user', 'content': prompt}],
            )
            summary = message.content[0].text
            return Response({'summary': summary})
        except Exception as e:
            return Response({'error': f'AI request failed: {str(e)}'}, status=502)


# ── Monthly Utilization Report ────────────────────────────────────────────────

class UtilizationReportView(APIView):
    permission_classes = [IsAuthenticated, OperationsAccess]

    def get(self, request):
        from apps.fleet.models import Vehicle
        from apps.drivers.models import Driver

        month_str = request.query_params.get(
            'month', date_type.today().strftime('%Y-%m'))
        try:
            year, month = map(int, month_str.split('-'))
        except (ValueError, AttributeError):
            return Response({'error': 'Invalid month. Use YYYY-MM'}, status=400)

        last_day = cal_module.monthrange(year, month)[1]
        month_start = date_type(year, month, 1)
        month_end = date_type(year, month, last_day)
        today = date_type.today()
        days = list(range(1, last_day + 1))

        # ── TRUCKS ───────────────────────────────────────────────────────────
        # Days outside a department that logs operations show blank, like future days
        vehicle_member_days = operational_days('vehicle', month_start, month_end)
        trucks = list(Vehicle.objects.filter(
            type='truck', id__in=vehicle_member_days.keys()
        ).order_by('reg_no').values('id', 'reg_no'))

        # Trip days per truck (loading date through offloading date, inclusive)
        trip_qs = list(Trip.objects.filter(
            Q(date__gte=month_start, date__lte=month_end) |
            Q(date__lt=month_start, status__in=['loading', 'enroute'])
        ).values('truck_id', 'date', 'offloading_date'))
        truck_trip_days = set()
        for t in trip_qs:
            for day in days:
                day_date = date_type(year, month, day)
                if t['date'] <= day_date and (t['offloading_date'] is None or t['offloading_date'] >= day_date):
                    truck_trip_days.add((t['truck_id'], day))

        # Maintenance days per truck (expand date ranges)
        maint_qs = list(Maintenance.objects.filter(
            vehicle__type='truck',
            vor_date__lte=month_end,
        ).filter(
            Q(fix_date__isnull=True) | Q(fix_date__gte=month_start)
        ).values('vehicle_id', 'vor_date', 'fix_date'))

        truck_maint_days = set()
        for m in maint_qs:
            for day in days:
                cur = date_type(year, month, day)
                if m['vor_date'] <= cur and (m['fix_date'] is None or m['fix_date'] >= cur):
                    truck_maint_days.add((m['vehicle_id'], day))

        truck_rows = []
        truck_daily_totals = {
            d: {'working': 0, 'breakdown': 0, 'idle': 0} for d in days}
        total_w = total_b = total_s = 0

        for t in trucks:
            tid = t['id']
            day_status = {}
            w = b = s = 0
            member = vehicle_member_days[tid]
            for day in days:
                day_date = date_type(year, month, day)
                if day_date > today or day_date not in member:
                    day_status[str(day)] = ''
                    continue
                if (tid, day) in truck_trip_days:
                    day_status[str(day)] = 'W'
                    w += 1
                    truck_daily_totals[day]['working'] += 1
                elif (tid, day) in truck_maint_days:
                    day_status[str(day)] = 'B'
                    b += 1
                    truck_daily_totals[day]['breakdown'] += 1
                else:
                    day_status[str(day)] = 'S'
                    s += 1
                    truck_daily_totals[day]['idle'] += 1
            total_w += w
            total_b += b
            total_s += s
            truck_rows.append(
                {'reg_no': t['reg_no'], 'days': day_status, 'working': w, 'breakdown': b, 'idle': s})

        total_truck_days = total_w + total_b + total_s
        truck_summary = {
            'total_working': total_w, 'total_breakdown': total_b, 'total_idle': total_s,
            'working_pct':   round(total_w / total_truck_days * 100) if total_truck_days else 0,
            'breakdown_pct': round(total_b / total_truck_days * 100) if total_truck_days else 0,
            'idle_pct':      round(total_s / total_truck_days * 100) if total_truck_days else 0,
        }

        # ── DRIVERS (include on_leave — their leave days count as Unavailable) ─
        from apps.drivers.models import DriverLeave
        driver_member_days = operational_days('driver', month_start, month_end)
        all_drivers = list(
            Driver.objects.filter(
                status__in=['active', 'on_leave'], id__in=driver_member_days.keys()
            ).order_by('full_name').values('id', 'full_name')
        )

        # Driver trip days (loading date through offloading date, inclusive)
        driver_trip_qs = list(Trip.objects.filter(
            Q(date__gte=month_start, date__lte=month_end) |
            Q(date__lt=month_start, status__in=['loading', 'enroute'])
        ).values('driver_id', 'date', 'offloading_date'))
        driver_trip_days = set()
        for t in driver_trip_qs:
            for day in days:
                day_date = date_type(year, month, day)
                if t['date'] <= day_date and (t['offloading_date'] is None or t['offloading_date'] >= day_date):
                    driver_trip_days.add((t['driver_id'], day))

        att_qs = DriverAttendance.objects.filter(
            date__gte=month_start, date__lte=month_end
        ).values('driver_id', 'date', 'status')
        driver_unavail_days = set(
            (r['driver_id'], r['date'].day)
            for r in att_qs if r['status'] != 'idle'
        )

        # Annual leave days: {(driver_id, day)} within this month
        driver_leave_days = set()
        for lv in DriverLeave.objects.filter(
            start_date__lte=month_end, end_date__gte=month_start
        ).values('driver_id', 'start_date', 'end_date'):
            for day in days:
                day_date = date_type(year, month, day)
                if lv['start_date'] <= day_date <= lv['end_date']:
                    driver_leave_days.add((lv['driver_id'], day))

        driver_rows = []
        driver_daily_totals = {
            d: {'trips': 0, 'unavailable': 0, 'idle': 0} for d in days}
        total_t = total_u = total_i = 0

        for d in all_drivers:
            did = d['id']
            day_status = {}
            t_cnt = u = i = 0
            member = driver_member_days[did]
            for day in days:
                day_date = date_type(year, month, day)
                if day_date > today or day_date not in member:
                    day_status[str(day)] = ''
                    continue
                if (did, day) in driver_trip_days:
                    day_status[str(day)] = 'T'
                    t_cnt += 1
                    driver_daily_totals[day]['trips'] += 1
                elif (did, day) in driver_leave_days or (did, day) in driver_unavail_days:
                    day_status[str(day)] = 'U'
                    u += 1
                    driver_daily_totals[day]['unavailable'] += 1
                else:
                    day_status[str(day)] = 'I'
                    i += 1
                    driver_daily_totals[day]['idle'] += 1
            total_t += t_cnt
            total_u += u
            total_i += i
            driver_rows.append(
                {'name': d['full_name'], 'days': day_status, 'trips': t_cnt, 'unavailable': u, 'idle': i})

        total_driver_days = total_t + total_u + total_i
        driver_summary = {
            'total_trips': total_t, 'total_unavailable': total_u, 'total_idle': total_i,
            'trips_pct':       round(total_t / total_driver_days * 100) if total_driver_days else 0,
            'unavailable_pct': round(total_u / total_driver_days * 100) if total_driver_days else 0,
            'idle_pct':        round(total_i / total_driver_days * 100) if total_driver_days else 0,
        }

        return Response({
            'month': month_str,
            'days': days,
            'trucks': truck_rows,
            'truck_daily_totals': {str(d): truck_daily_totals[d] for d in days},
            'truck_summary': truck_summary,
            'drivers': driver_rows,
            'driver_daily_totals': {str(d): driver_daily_totals[d] for d in days},
            'driver_summary': driver_summary,
        })


# ── Daily Attendance Report ───────────────────────────────────────────────────

class DailyAttendanceReportView(APIView):
    permission_classes = [IsAuthenticated, OperationsAccess]

    STATUS_CODE = {
        'on_trip':      'T',
        'idle':         'I',
        'annual_leave': 'L',
        'absent':       'A',
        'sick_leave':   'S',
        'unfit':        'U',
        'night_duty':   'N',
        'shift_change': 'C',
        'training':     'R',
        'other':        'O',
        'resigned':     'O',
        'terminated':   'O',
    }

    STATUS_LABEL = {
        'on_trip':      'On Trip',
        'idle':         'Idle',
        'annual_leave': 'Annual Leave',
        'absent':       'Absent',
        'sick_leave':   'Sick Leave',
        'unfit':        'Unfit',
        'night_duty':   'Night Duty',
        'shift_change': 'Shift Change',
        'training':     'Training',
        'other':        'Other',
        'resigned':     'Other',
        'terminated':   'Other',
    }

    def get(self, request):
        from apps.drivers.models import Driver

        date_str = request.query_params.get('date', str(date_type.today()))
        try:
            report_date = date_type.fromisoformat(date_str)
        except ValueError:
            return Response({'error': 'Invalid date'}, status=400)

        from apps.drivers.models import DriverLeave
        on_leave_ids_for_date = set(DriverLeave.objects.filter(
            start_date__lte=report_date, end_date__gte=report_date
        ).values_list('driver_id', flat=True))

        drivers = list(
            Driver.objects.filter(
                status__in=['active', 'on_leave'],
                id__in=operational_driver_ids(report_date),
            )
            .order_by('full_name')
            .values('id', 'full_name', 'status')
        )

        trip_driver_ids = set(
            Trip.objects.filter(
                Q(date=report_date) |
                (Q(date__lt=report_date) & Q(status__in=['loading', 'enroute'])) |
                Q(offloading_date=report_date, status='delivery')
            ).values_list('driver_id', flat=True)
        )

        att_map = {
            r['driver_id']: r
            for r in DriverAttendance.objects.filter(date=report_date)
            .values('driver_id', 'status', 'remarks')
        }

        driver_rows = []
        counts = {}

        for drv in drivers:
            did = drv['id']
            att = att_map.get(did)

            if did in trip_driver_ids:
                raw = 'on_trip'
            elif did in on_leave_ids_for_date:
                raw = 'annual_leave'
            elif att:
                raw = att['status']
            else:
                raw = 'idle'

            counts[raw] = counts.get(raw, 0) + 1
            driver_rows.append({
                'name':    drv['full_name'],
                'status':  raw,
                'code':    self.STATUS_CODE.get(raw, 'O'),
                'label':   self.STATUS_LABEL.get(raw, raw),
                'remarks': att['remarks'] if att else '',
            })

        total = len(driver_rows) or 1
        return Response({
            'date':    date_str,
            'drivers': driver_rows,
            'summary': {
                'total_drivers':  len(driver_rows),
                'on_trip':        counts.get('on_trip', 0),
                'idle':           counts.get('idle', 0),
                'annual_leave':   counts.get('annual_leave', 0),
                'absent':         counts.get('absent', 0),
                'sick_leave':     counts.get('sick_leave', 0),
                'unfit':          counts.get('unfit', 0),
                'night_duty':     counts.get('night_duty', 0),
                'shift_change':   counts.get('shift_change', 0),
                'training':       counts.get('training', 0),
                'other':          counts.get('other', 0) + counts.get('resigned', 0) + counts.get('terminated', 0),
                'on_trip_pct':    round(counts.get('on_trip', 0) / total * 100),
                'idle_pct':       round(counts.get('idle', 0) / total * 100),
                'leave_pct':      round(counts.get('annual_leave', 0) / total * 100),
                'unavailable_pct': round((total - counts.get('on_trip', 0) - counts.get('idle', 0) - counts.get('annual_leave', 0)) / total * 100),
            },
            'counts': counts,
        })


# ── Monthly Attendance Report ─────────────────────────────────────────────────

class MonthlyAttendanceReportView(APIView):
    permission_classes = [IsAuthenticated, OperationsAccess]

    STATUS_CODE = {
        'on_trip':      'T',
        'idle':         'I',
        'annual_leave': 'L',
        'absent':       'A',
        'sick_leave':   'S',
        'unfit':        'U',
        'night_duty':   'N',
        'shift_change': 'C',
        'training':     'R',
        'other':        'O',
        'resigned':     'O',
        'terminated':   'O',
    }

    STATUS_LABEL = {
        'on_trip':      'On Trip',
        'idle':         'Idle',
        'annual_leave': 'Annual Leave',
        'absent':       'Absent',
        'sick_leave':   'Sick Leave',
        'unfit':        'Unfit',
        'night_duty':   'Night Duty',
        'shift_change': 'Shift Change',
        'training':     'Training',
        'other':        'Other',
    }

    def get(self, request):
        from apps.drivers.models import Driver

        month_str = request.query_params.get(
            'month', date_type.today().strftime('%Y-%m'))
        try:
            year, month = map(int, month_str.split('-'))
        except (ValueError, AttributeError):
            return Response({'error': 'Invalid month. Use YYYY-MM'}, status=400)

        last_day = cal_module.monthrange(year, month)[1]
        month_start = date_type(year, month, 1)
        month_end = date_type(year, month, last_day)
        today = date_type.today()
        days_elapsed = max(1, today.day if (
            year == today.year and month == today.month) else last_day)
        days = list(range(1, last_day + 1))

        # Active + on_leave drivers that spent any day of the month in operations
        from apps.drivers.models import DriverLeave
        driver_member_days = operational_days('driver', month_start, month_end)
        drivers = list(
            Driver.objects.filter(
                status__in=['active', 'on_leave'], id__in=driver_member_days.keys()
            )
            .order_by('full_name')
            .values('id', 'full_name', 'status')
        )

        # Build per-driver set of days on leave within this month
        leave_days_map = {}
        for leave in DriverLeave.objects.filter(
            start_date__lte=month_end, end_date__gte=month_start
        ):
            for day in days:
                day_date = date_type(year, month, day)
                if leave.start_date <= day_date <= leave.end_date:
                    leave_days_map.setdefault(leave.driver_id, set()).add(day)

        # Trip days: {(driver_id, day)} — includes carry-forward trips spanning into this month
        all_month_trips = list(Trip.objects.filter(
            Q(date__gte=month_start, date__lte=month_end) |
            Q(date__lt=month_start, status__in=['loading', 'enroute'])
        ).values('driver_id', 'date', 'offloading_date'))

        trip_days = set()
        for t in all_month_trips:
            for day in days:
                day_date = date_type(year, month, day)
                if t['date'] <= day_date and (t['offloading_date'] is None or t['offloading_date'] >= day_date):
                    trip_days.add((t['driver_id'], day))

        # Attendance records: {(driver_id, day): status}
        att_map = {
            (r['driver_id'], r['date'].day): r['status']
            for r in DriverAttendance.objects.filter(
                date__gte=month_start, date__lte=month_end
            ).values('driver_id', 'date', 'status')
        }

        driver_rows = []
        daily_totals = {d: {} for d in days}
        monthly_totals = {}

        for drv in drivers:
            did = drv['id']
            day_status = {}
            driver_counts = {}

            member = driver_member_days[did]
            for day in days:
                day_date = date_type(year, month, day)
                if day_date > today or day_date not in member:
                    day_status[str(day)] = ''
                    continue

                if (did, day) in trip_days:
                    raw = 'on_trip'
                elif day in leave_days_map.get(did, set()):
                    raw = 'annual_leave'
                elif (did, day) in att_map:
                    raw = att_map[(did, day)]
                else:
                    raw = 'idle'

                day_status[str(day)] = self.STATUS_CODE.get(raw, 'O')
                driver_counts[raw] = driver_counts.get(raw, 0) + 1
                daily_totals[day][raw] = daily_totals[day].get(raw, 0) + 1
                monthly_totals[raw] = monthly_totals.get(raw, 0) + 1

            driver_rows.append({
                'name':          drv['full_name'],
                'driver_status': drv['status'],
                'days':          day_status,
                'counts':        driver_counts,
            })

        total_days_all = sum(monthly_totals.values()) or 1

        # Group into headline buckets for summary cards
        on_trip_days = monthly_totals.get('on_trip', 0)
        idle_days = monthly_totals.get('idle', 0)
        leave_days = monthly_totals.get('annual_leave', 0)
        absent_days = monthly_totals.get('absent', 0)
        sick_days = monthly_totals.get('sick_leave', 0)
        other_days = sum(v for k, v in monthly_totals.items()
                         if k not in ('on_trip', 'idle', 'annual_leave', 'absent', 'sick_leave'))

        active_count = sum(1 for d in drivers if d['status'] == 'active')
        leave_count = sum(1 for d in drivers if d['status'] == 'on_leave')

        return Response({
            'month':  month_str,
            'days':   days,
            'drivers': driver_rows,
            'daily_totals': {str(d): daily_totals[d] for d in days},
            'summary': {
                'total_drivers':    len(drivers),
                'active_drivers':   active_count,
                'on_leave_drivers': leave_count,
                'on_trip_days':     on_trip_days,
                'idle_days':        idle_days,
                'leave_days':       leave_days,
                'absent_days':      absent_days,
                'sick_days':        sick_days,
                'other_days':       other_days,
                'avg_on_trip':  round(on_trip_days / max(1, days_elapsed), 1),
                'avg_idle':     round(idle_days / max(1, days_elapsed), 1),
                'avg_leave':    round(leave_days / max(1, days_elapsed), 1),
                'on_trip_pct':  round(on_trip_days / total_days_all * 100, 1),
                'idle_pct':     round(idle_days / total_days_all * 100, 1),
                'leave_pct':    round(leave_days / total_days_all * 100, 1),
                'absent_pct':   round(absent_days / total_days_all * 100, 1),
                'sick_pct':     round(sick_days / total_days_all * 100, 1),
            },
            'monthly_totals': monthly_totals,
        })


# ── Maintenance Reports ───────────────────────────────────────────────────────

class MaintenanceDailyReportView(APIView):
    permission_classes = [IsAuthenticated, OperationsAccess]

    def get(self, request):
        date_str = request.query_params.get('date', str(date_type.today()))
        try:
            report_date = date_type.fromisoformat(date_str)
        except ValueError:
            return Response({'error': 'Invalid date'}, status=400)

        type_labels = dict(Maintenance.TYPE_CHOICES)

        op_vehicle_ids = operational_vehicle_ids(report_date)
        active = Maintenance.objects.filter(
            vor_date__lte=report_date, vehicle_id__in=op_vehicle_ids
        ).filter(
            Q(fix_date__isnull=True) | Q(fix_date__gte=report_date)
        ).select_related('vehicle', 'vehicle__make', 'workshop')

        new_today = Maintenance.objects.filter(
            vor_date=report_date, vehicle_id__in=op_vehicle_ids).count()
        fixed_today = Maintenance.objects.filter(
            fix_date=report_date, vehicle_id__in=op_vehicle_ids).count()

        total_vor = active.count()
        trucks_vor = active.filter(vehicle__type='truck').count()
        trailers_vor = active.filter(vehicle__type='trailer').count()

        type_counts = {r['type']: r['count']
                       for r in active.values('type').annotate(count=Count('id'))}

        records = [
            {
                'repair_id':    m.repair_id,
                'vehicle':      m.vehicle.reg_no,
                'vehicle_type': m.vehicle.type,
                'make':         m.vehicle.make.name,
                'type':         m.type,
                'type_label':   type_labels.get(m.type, m.type),
                'description':  m.description,
                'remarks':      m.remarks,
                'workshop':     m.workshop.name if m.workshop else None,
                'vor_date':     str(m.vor_date),
                'fix_date':     str(m.fix_date) if m.fix_date else None,
                'days':         m.days_in_maintenance,
            }
            for m in active.order_by('-vor_date')
        ]

        return Response({
            'date': date_str,
            'summary': {
                'total_vor':    total_vor,
                'trucks_vor':   trucks_vor,
                'trailers_vor': trailers_vor,
                'new_today':    new_today,
                'fixed_today':  fixed_today,
            },
            'type_breakdown': [
                {'type': t, 'label': type_labels[t],
                    'count': type_counts.get(t, 0)}
                for t in ['electrical', 'mechanical', 'reefer', 'tires', 'others']
            ],
            'records': records,
        })


class MaintenanceMonthlyReportView(APIView):
    permission_classes = [IsAuthenticated, OperationsAccess]

    def get(self, request):
        from django.db.models.functions import TruncMonth
        months_param = request.query_params.get('months', '')
        month_list = [m.strip() for m in months_param.split(',') if m.strip()]
        type_labels = dict(Maintenance.TYPE_CHOICES)

        qs = Maintenance.objects.select_related(
            'vehicle', 'vehicle__make', 'workshop').all()

        if month_list:
            month_filter = Q()
            for m in month_list:
                try:
                    yr, mo = map(int, m.split('-'))
                    last_day = cal_module.monthrange(yr, mo)[1]
                    month_start = date_type(yr, mo, 1)
                    month_end = date_type(yr, mo, last_day)
                    month_filter |= (
                        Q(vor_date__lte=month_end) &
                        (Q(fix_date__isnull=True) | Q(fix_date__gte=month_start))
                    )
                except (ValueError, AttributeError):
                    pass
            qs = qs.filter(month_filter)

        total = qs.count()

        type_counts = qs.values('type').annotate(
            count=Count('id')).order_by('-count')
        type_breakdown = [
            {
                'type':  r['type'],
                'label': type_labels.get(r['type'], r['type']),
                'count': r['count'],
                'pct':   round(r['count'] / total * 100, 1) if total else 0,
            }
            for r in type_counts
        ]

        trend = (
            qs.annotate(month=TruncMonth('vor_date'))
            .values('month')
            .annotate(count=Count('id'))
            .order_by('month')
        )
        monthly_trend = [
            {'month': r['month'].strftime(
                '%Y-%m'), 'label': r['month'].strftime('%b %Y'), 'count': r['count']}
            for r in trend
        ]

        # All available months in the dataset (for the selector)
        all_months = list(
            Maintenance.objects.annotate(month=TruncMonth('vor_date'))
            .values('month').distinct().order_by('month')
        )
        available_months = [
            {'value': r['month'].strftime(
                '%Y-%m'), 'label': r['month'].strftime('%b %Y')}
            for r in all_months
        ]

        # Row-level records live at /operations/maintenance/?months=... (a
        # normal paginated ModelViewSet endpoint) — the frontend walks all
        # pages via fetchAllPages. This view only returns aggregate stats,
        # which are cheap SQL aggregations regardless of table size.
        return Response({
            'total':            total,
            'type_breakdown':   type_breakdown,
            'monthly_trend':    monthly_trend,
            'available_months': available_months,
        })
