"""Who can see and change what.

Role decides write access (Management is read-only). Department scope decides
which drivers/vehicles a user sees. Superusers are always HOD with every department.
Outsourced Maintenance users see nothing but the preventive maintenance plan for
the trucks assigned to their workshop.
"""
from .models import Department, UserProfile


def get_profile(user):
    profile = getattr(user, '_cached_profile', None)
    if profile is None:
        profile, _ = UserProfile.objects.get_or_create(
            user=user,
            defaults={'role': 'hod' if user.is_superuser else 'operations'},
        )
        user._cached_profile = profile
    return profile


def user_role(user):
    if user.is_superuser:
        return 'hod'
    return get_profile(user).role


def can_edit(user):
    return user_role(user) != 'management'


def is_workshop(user):
    return user_role(user) == 'workshop'


def user_workshop_id(user):
    return get_profile(user).workshop_id if is_workshop(user) else None


def is_hod(user):
    return user_role(user) == 'hod'


def scoped_department_ids(user):
    """None means every department; otherwise the set of department ids the user may see."""
    if user.is_superuser:
        return None
    profile = get_profile(user)
    if profile.role == 'workshop':
        return set()
    if profile.all_departments:
        return None
    return set(profile.departments.values_list('id', flat=True))


def can_access_operations(user):
    if is_workshop(user):
        return False
    ids = scoped_department_ids(user)
    if ids is None:
        return True
    return Department.objects.filter(id__in=ids, logs_operations=True).exists()


def can_access_preventive(user):
    """Preventive maintenance plan: workshop users always (their own trucks),
    others when one of their departments runs the plan."""
    if is_workshop(user):
        return get_profile(user).workshop_id is not None
    departments = Department.objects.filter(preventive_maintenance=True, is_active=True)
    ids = scoped_department_ids(user)
    if ids is not None:
        departments = departments.filter(id__in=ids)
    return departments.exists()


def can_view_kpis(user):
    """KPI report: company-wide revenue and cost — HOD, plus the users HOD picked.
    Never for users limited to some departments (they'd see the others' revenue)."""
    if is_workshop(user) or scoped_department_ids(user) is not None:
        return False
    return is_hod(user) or get_profile(user).kpi_access


def can_manage_kpis(user):
    """Set the yearly targets and choose who sees the KPI report."""
    return is_hod(user) and scoped_department_ids(user) is None


def in_scope(user, department):
    ids = scoped_department_ids(user)
    return ids is None or (department is not None and department.id in ids)


def scope_queryset(queryset, user, field='department'):
    ids = scoped_department_ids(user)
    if ids is None:
        return queryset
    return queryset.filter(**{f'{field}__in': ids})


def default_department_for(user):
    """Department used when a new driver/vehicle arrives without one."""
    ids = scoped_department_ids(user)
    if ids is not None and len(ids) == 1:
        return Department.objects.get(id=next(iter(ids)))
    default = Department.get_default()
    if default and in_scope(user, default):
        return default
    return None


def user_access_data(user):
    profile = get_profile(user)
    ids = scoped_department_ids(user)
    departments = (
        Department.objects.all() if ids is None
        else Department.objects.filter(id__in=ids)
    )
    workshop = profile.workshop if is_workshop(user) else None
    return {
        'role': user_role(user),
        'all_departments': ids is None,
        'departments': [{'id': d.id, 'name': d.name, 'logs_operations': d.logs_operations}
                        for d in departments],
        'can_edit': can_edit(user),
        'is_hod': is_hod(user),
        'can_access_operations': can_access_operations(user),
        'can_access_preventive': can_access_preventive(user),
        'can_view_kpis': can_view_kpis(user),
        'can_manage_kpis': can_manage_kpis(user),
        'is_workshop': is_workshop(user),
        'workshop': {'id': workshop.id, 'name': workshop.name} if workshop else None,
    }
