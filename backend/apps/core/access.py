"""Who can see and change what.

Role decides write access (Management is read-only). Department scope decides
which drivers/vehicles a user sees. Superusers are always HOD with every department.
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


def is_hod(user):
    return user_role(user) == 'hod'


def scoped_department_ids(user):
    """None means every department; otherwise the set of department ids the user may see."""
    if user.is_superuser:
        return None
    profile = get_profile(user)
    if profile.all_departments:
        return None
    return set(profile.departments.values_list('id', flat=True))


def can_access_operations(user):
    ids = scoped_department_ids(user)
    if ids is None:
        return True
    return Department.objects.filter(id__in=ids, logs_operations=True).exists()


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
    departments = (
        Department.objects.all() if scoped_department_ids(user) is None
        else profile.departments.all()
    )
    return {
        'role': user_role(user),
        'all_departments': user.is_superuser or profile.all_departments,
        'departments': [{'id': d.id, 'name': d.name} for d in departments],
        'can_edit': can_edit(user),
        'is_hod': is_hod(user),
        'can_access_operations': can_access_operations(user),
    }
