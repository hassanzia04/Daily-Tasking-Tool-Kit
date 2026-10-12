"""KPI report — company-wide monthly targets against the tracker and the real
figures. Sensitive: only HOD and the users HOD picks can open it, and never a
user limited to some departments (see access.can_view_kpis)."""
import calendar
from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib.auth.models import User
from django.db.models import Sum
from django.db.models.functions import Coalesce, ExtractMonth
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.access import can_view_kpis, get_profile, is_hod, is_workshop, scoped_department_ids
from apps.core.permissions import KpiAccess, KpiManageAccess
from apps.core.scoping import Scope
from apps.operations.views import EFFECTIVE_REVENUE

from .models import KPI_KEYS, KPIS, KpiMonth

MAX_AMOUNT = Decimal('99999999999.999')


def _parse_month(value):
    try:
        year, month = map(int, (value or '').split('-'))
        date(year, month, 1)
        return year, month
    except (ValueError, TypeError):
        return None


def _parse_year(value):
    try:
        year = int(value)
        return year if 2000 <= year <= 2100 else None
    except (ValueError, TypeError):
        return None


def _parse_amount(value):
    """None/'' clears; otherwise a non-negative amount with 3 decimals. Raises ValueError."""
    if value is None or value == '':
        return None
    try:
        amount = Decimal(str(value)).quantize(Decimal('0.001'))
    except (InvalidOperation, ValueError):
        raise ValueError('must be a number')
    if amount < 0:
        raise ValueError('cannot be negative')
    if amount > MAX_AMOUNT:
        raise ValueError('is too large')
    return amount


def _num(value):
    return None if value is None else float(value)


def _who(user):
    if user is None:
        return None
    return f'{user.first_name} {user.last_name}'.strip() or user.username


def _estimates(user, year, month):
    """Revenue as the tracker has it — delivered trips by offloading date, the
    same figures as the Monthly Operations Report."""
    start = date(year, month, 1)
    end = date(year, month, calendar.monthrange(year, month)[1])
    sc = Scope(user)
    delivered = dict(offloading_date__gte=start, offloading_date__lte=end, status='delivery')
    total = Coalesce(Sum(EFFECTIVE_REVENUE), Decimal('0'))
    own = sc.trips().filter(**delivered).aggregate(r=total)['r']
    outsourced = sc.subcon_trips().filter(**delivered).aggregate(r=total)['r']
    return {
        'own_revenue': own,
        'outsourced_revenue': outsourced,
        'total_revenue': own + outsourced,
    }


def _report(user, year, month):
    today = date.today()
    row = KpiMonth.objects.filter(year=year, month=month).first()
    estimates = _estimates(user, year, month)
    return {
        'month': f'{year}-{month:02d}',
        'is_current_month': (year, month) == (today.year, today.month),
        'is_future_month': (year, month) > (today.year, today.month),
        'kpis': [{
            'key': key,
            'label': label,
            'kind': kind,
            'has_estimate': has_estimate,
            'target': _num(getattr(row, f'{key}_target', None)),
            'estimated': _num(estimates[key]) if has_estimate else None,
            'actual': _num(getattr(row, f'{key}_actual', None)),
        } for key, label, kind, has_estimate in KPIS],
        'actuals_updated_by': _who(row.actuals_updated_by) if row else None,
        'actuals_updated_at': row.actuals_updated_at if row else None,
        'targets_updated_by': _who(row.targets_updated_by) if row else None,
        'targets_updated_at': row.targets_updated_at if row else None,
    }


class KpiReportView(APIView):
    permission_classes = [IsAuthenticated, KpiAccess]

    def get(self, request):
        parsed = _parse_month(request.query_params.get('month', date.today().strftime('%Y-%m')))
        if not parsed:
            return Response({'error': 'Invalid month. Use YYYY-MM'}, status=400)
        return Response(_report(request.user, *parsed))


class KpiActualsView(APIView):
    """Everyone who can see the report fills in the actual figures."""
    permission_classes = [IsAuthenticated, KpiAccess]

    def put(self, request):
        parsed = _parse_month(request.data.get('month'))
        if not parsed:
            return Response({'error': 'Invalid month. Use YYYY-MM'}, status=400)
        year, month = parsed
        today = date.today()
        if (year, month) > (today.year, today.month):
            return Response({'error': 'Actuals can only be entered for this month or earlier.'}, status=400)
        labels = {k: l for k, l, *_ in KPIS}
        values = {}
        for key in KPI_KEYS:
            if key in request.data:
                try:
                    values[f'{key}_actual'] = _parse_amount(request.data[key])
                except ValueError as e:
                    return Response({'error': f'{labels[key]} {e}.'}, status=400)
        if not values:
            return Response({'error': 'Nothing to save.'}, status=400)
        row, _ = KpiMonth.objects.get_or_create(year=year, month=month)
        for field, value in values.items():
            setattr(row, field, value)
        row.actuals_updated_by = request.user
        row.actuals_updated_at = timezone.now()
        row.save()
        return Response(_report(request.user, year, month))


def _year_estimates(user, year):
    """Tracker revenue for every month of the year: {key: {month: Decimal}}."""
    sc = Scope(user)

    def by_month(queryset):
        rows = (queryset.filter(offloading_date__year=year, status='delivery')
                .order_by()                      # model ordering would split the GROUP BY
                .annotate(m=ExtractMonth('offloading_date'))
                .values('m').annotate(r=Sum(EFFECTIVE_REVENUE)))
        return {r['m']: r['r'] or Decimal('0') for r in rows}

    own, outsourced = by_month(sc.trips()), by_month(sc.subcon_trips())
    return {
        'own_revenue': own,
        'outsourced_revenue': outsourced,
        'total_revenue': {m: own.get(m, 0) + outsourced.get(m, 0) for m in set(own) | set(outsourced)},
    }


def _sum(values):
    values = [v for v in values if v is not None]
    return sum(values, Decimal('0')) if values else None


class KpiYearView(APIView):
    """The whole year month by month, and the figures accumulated from January
    up to the `through` month (default: the last finished month)."""
    permission_classes = [IsAuthenticated, KpiAccess]

    def get(self, request):
        today = date.today()
        year = _parse_year(request.query_params.get('year', today.year))
        if not year:
            return Response({'error': 'Invalid year.'}, status=400)
        if year < today.year:
            last_month, default_through = 12, 12
        elif year == today.year:
            last_month, default_through = today.month, max(1, today.month - 1)
        else:
            last_month, default_through = 0, 12          # targets only
        try:
            through = int(request.query_params.get('through', default_through))
        except (ValueError, TypeError):
            through = 0
        if not 1 <= through <= 12:
            return Response({'error': 'through must be a month number 1-12.'}, status=400)

        rows = {r.month: r for r in KpiMonth.objects.filter(year=year)}
        estimates = _year_estimates(request.user, year)
        kpis = []
        for key, label, kind, has_estimate in KPIS:
            months = []
            for m in range(1, 13):
                row = rows.get(m)
                started = m <= last_month
                months.append({
                    'month': m,
                    'target': getattr(row, f'{key}_target', None),
                    'estimated': estimates[key].get(m, Decimal('0')) if has_estimate and started else None,
                    'actual': getattr(row, f'{key}_actual', None),
                })
            ytd = [mo for mo in months if mo['month'] <= through]
            kpis.append({
                'key': key,
                'label': label,
                'kind': kind,
                'has_estimate': has_estimate,
                'months': [{k: (_num(v) if k != 'month' else v) for k, v in mo.items()} for mo in months],
                'ytd': {
                    'target': _num(_sum(mo['target'] for mo in ytd)),
                    'estimated': _num(_sum(mo['estimated'] for mo in ytd)) if has_estimate else None,
                    'actual': _num(_sum(mo['actual'] for mo in ytd)),
                    'months_without_target': [mo['month'] for mo in ytd if mo['target'] is None],
                    # Started months with no actual figure yet — the YTD actual leaves them out
                    'months_without_actual': [mo['month'] for mo in ytd
                                              if mo['actual'] is None and mo['month'] <= last_month],
                },
                'annual_target': _num(_sum(mo['target'] for mo in months)),
            })
        return Response({
            'year': year,
            'through': through,
            'default_through': default_through,
            'current_month': today.month if year == today.year else None,
            'kpis': kpis,
        })


class KpiTargetsView(APIView):
    """Targets for a whole year: anyone who sees the report can read them, only HOD sets them."""
    permission_classes = [IsAuthenticated, KpiAccess]

    def get_permissions(self):
        if self.request.method == 'GET':
            return super().get_permissions()
        return [IsAuthenticated(), KpiManageAccess()]

    def _year_data(self, year):
        rows = {r.month: r for r in KpiMonth.objects.filter(year=year)}
        return {
            'year': year,
            'kpis': [{'key': k, 'label': l, 'kind': kind} for k, l, kind, _ in KPIS],
            'months': [{
                'month': m,
                **{key: _num(getattr(rows.get(m), f'{key}_target', None)) for key in KPI_KEYS},
            } for m in range(1, 13)],
        }

    def get(self, request):
        year = _parse_year(request.query_params.get('year', date.today().year))
        if not year:
            return Response({'error': 'Invalid year.'}, status=400)
        return Response(self._year_data(year))

    def put(self, request):
        year = _parse_year(request.data.get('year'))
        if not year:
            return Response({'error': 'Invalid year.'}, status=400)
        months = request.data.get('months')
        if not isinstance(months, list):
            return Response({'error': 'months must be a list.'}, status=400)
        labels = {k: l for k, l, *_ in KPIS}
        updates = {}
        for entry in months:
            month = entry.get('month') if isinstance(entry, dict) else None
            if not isinstance(month, int) or not 1 <= month <= 12:
                return Response({'error': 'Each month needs a month number 1-12.'}, status=400)
            values = {}
            for key in KPI_KEYS:
                if key in entry:
                    try:
                        values[f'{key}_target'] = _parse_amount(entry[key])
                    except ValueError as e:
                        name = calendar.month_abbr[month]
                        return Response({'error': f'{labels[key]} target for {name} {e}.'}, status=400)
            updates[month] = values
        now = timezone.now()
        for month, values in updates.items():
            if not values:
                continue
            row, _ = KpiMonth.objects.get_or_create(year=year, month=month)
            for field, value in values.items():
                setattr(row, field, value)
            row.targets_updated_by = request.user
            row.targets_updated_at = now
            row.save()
        return Response(self._year_data(year))


class KpiAccessView(APIView):
    """HOD picks who sees the KPI report."""
    permission_classes = [IsAuthenticated, KpiManageAccess]

    def _rows(self):
        rows = []
        for user in User.objects.filter(is_active=True).order_by('username'):
            if is_workshop(user):
                continue                     # Outsourced Maintenance: never
            hod = is_hod(user)
            eligible = scoped_department_ids(user) is None
            rows.append({
                'id': user.pk,
                'username': user.username,
                'full_name': _who(user),
                'role': 'hod' if user.is_superuser else get_profile(user).role,
                'is_hod': hod,
                'eligible': eligible,
                'kpi_access': get_profile(user).kpi_access,
                'can_view': can_view_kpis(user),
            })
        return rows

    def get(self, request):
        return Response(self._rows())

    def patch(self, request):
        user = User.objects.filter(pk=request.data.get('user'), is_active=True).first()
        if user is None or is_workshop(user):
            return Response({'error': 'User not found.'}, status=404)
        grant = bool(request.data.get('kpi_access'))
        if is_hod(user):
            return Response({'error': 'HOD always sees the KPI report.'}, status=400)
        if grant and scoped_department_ids(user) is not None:
            return Response({'error': (
                'This user only sees some departments. The KPI report shows every department\'s '
                'revenue, so give them access to all departments first.')}, status=400)
        profile = get_profile(user)
        profile.kpi_access = grant
        profile.save(update_fields=['kpi_access'])
        return Response(self._rows())
