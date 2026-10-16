from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, ProtectedError
from rest_framework import viewsets
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated, IsAdminUser

from apps.operations.models import Workshop

from .access import get_profile, scope_queryset, user_access_data
from .models import Department, ReportConfig, ROLE_CHOICES
from .permissions import HODWriteAccess
from .serializers import DepartmentSerializer


class LoginView(ObtainAuthToken):
    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(
            data=request.data,
            context={'request': request}
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        token, _ = Token.objects.get_or_create(user=user)
        return Response({'token': token.key, **_session_user(user)})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        request.user.auth_token.delete()
        return Response({'detail': 'Logged out successfully.'})


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(_session_user(request.user))


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        current = request.data.get('current_password', '')
        new = request.data.get('new_password', '')

        if not current or not new:
            return Response({'error': 'Both fields are required.'}, status=400)
        if not user.check_password(current):
            return Response({'error': 'Current password is incorrect.'}, status=400)
        if len(new) < 8:
            return Response({'error': 'New password must be at least 8 characters.'}, status=400)

        user.set_password(new)
        user.save()
        # Rotate token so other sessions are logged out
        user.auth_token.delete()
        new_token = Token.objects.create(user=user)
        return Response({'detail': 'Password changed.', 'token': new_token.key})


def _session_user(user):
    """Logged-in user as the frontend needs it: identity + role + department access."""
    return {
        'user_id': user.pk,
        'username': user.username,
        'full_name': f"{user.first_name} {user.last_name}".strip() or user.username,
        'is_superuser': user.is_superuser,
        **user_access_data(user),
    }


def _user_data(user):
    profile = get_profile(user)
    return {
        'id': user.pk,
        'username': user.username,
        'full_name': f"{user.first_name} {user.last_name}".strip() or user.username,
        'email': user.email,
        'is_active': user.is_active,
        'is_superuser': user.is_superuser,
        'date_joined': user.date_joined,
        'role': 'hod' if user.is_superuser else profile.role,
        'all_departments': user.is_superuser or profile.all_departments,
        'departments': list(profile.departments.values_list('id', flat=True)),
        'workshop': profile.workshop_id,
    }


def _apply_access(user, data):
    """Role and department scope from the user admin form. Returns an error string or None."""
    profile = get_profile(user)
    if 'role' in data:
        if data['role'] not in dict(ROLE_CHOICES):
            return 'Invalid role.'
        profile.role = data['role']
    if 'all_departments' in data:
        profile.all_departments = bool(data['all_departments'])
    departments = None
    if 'departments' in data:
        ids = data['departments'] or []
        departments = list(Department.objects.filter(id__in=ids))
        if len(departments) != len(set(ids)):
            return 'Unknown department.'
    if 'workshop' in data:
        workshop_id = data['workshop'] or None
        if workshop_id and not Workshop.objects.filter(id=workshop_id).exists():
            return 'Unknown workshop.'
        profile.workshop_id = workshop_id
    if profile.role == 'workshop':
        # Workshop users see their workshop's trucks only — departments don't apply
        if user.is_superuser:
            return 'Admins always have HOD access.'
        if not profile.workshop_id:
            return 'Pick the workshop this Outsourced Maintenance user works for.'
    else:
        profile.workshop_id = None
        selected = departments if departments is not None else list(profile.departments.all())
        if not profile.all_departments and not selected:
            return 'Pick at least one department, or give access to all departments.'
    profile.save()
    if departments is not None:
        profile.departments.set(departments)
    return None


class UserListView(APIView):
    permission_classes = [IsAuthenticated, IsAdminUser]

    def get(self, request):
        users = User.objects.all().order_by('username')
        return Response([_user_data(u) for u in users])

    def post(self, request):
        username = request.data.get('username', '').strip()
        password = request.data.get('password', '')
        email = request.data.get('email', '').strip()
        full_name = request.data.get('full_name', '').strip()

        if not username or not password:
            return Response({'error': 'Username and password are required.'}, status=400)
        if len(password) < 8:
            return Response({'error': 'Password must be at least 8 characters.'}, status=400)
        if User.objects.filter(username=username).exists():
            return Response({'error': 'Username already exists.'}, status=400)

        first, _, last = full_name.partition(' ')
        with transaction.atomic():
            user = User.objects.create_user(
                username=username,
                password=password,
                email=email,
                first_name=first,
                last_name=last,
            )
            error = _apply_access(user, request.data)
            if error:
                transaction.set_rollback(True)
                return Response({'error': error}, status=400)
        return Response(_user_data(user), status=201)


class UserDetailView(APIView):
    permission_classes = [IsAuthenticated, IsAdminUser]

    def _get_user(self, pk):
        try:
            return User.objects.get(pk=pk)
        except User.DoesNotExist:
            return None

    def patch(self, request, pk):
        user = self._get_user(pk)
        if not user:
            return Response({'error': 'User not found.'}, status=404)

        if 'is_active' in request.data:
            if user == request.user:
                return Response({'error': 'You cannot deactivate your own account.'}, status=400)
            user.is_active = bool(request.data['is_active'])

        if 'password' in request.data:
            new_pw = request.data['password']
            if len(new_pw) < 8:
                return Response({'error': 'Password must be at least 8 characters.'}, status=400)
            user.set_password(new_pw)
            # Invalidate existing token
            Token.objects.filter(user=user).delete()

        if 'full_name' in request.data:
            full_name = request.data['full_name'].strip()
            first, _, last = full_name.partition(' ')
            user.first_name = first
            user.last_name = last

        if 'email' in request.data:
            user.email = request.data['email'].strip()

        with transaction.atomic():
            user.save()
            error = _apply_access(user, request.data)
            if error:
                transaction.set_rollback(True)
                return Response({'error': error}, status=400)
        return Response(_user_data(user))

    def delete(self, request, pk):
        user = self._get_user(pk)
        if not user:
            return Response({'error': 'User not found.'}, status=404)
        if user == request.user:
            return Response({'error': 'You cannot delete your own account.'}, status=400)
        user.delete()
        return Response(status=204)


class ReportConfigView(APIView):
    """Daily operations report + document expiry digest. Both are sent by the
    worker at these times (Oman time) — see apps/core/scheduler.py."""
    permission_classes = [IsAuthenticated, IsAdminUser]

    @staticmethod
    def _data(cfg):
        return {
            'enabled': cfg.enabled,
            'recipients': cfg.recipients,
            'send_hour': cfg.send_hour,
            'send_minute': cfg.send_minute,
            'last_sent_on': cfg.last_sent_on,
            'last_error': cfg.last_error,
            'digest_enabled': cfg.digest_enabled,
            'digest_hour': cfg.digest_hour,
            'digest_minute': cfg.digest_minute,
            'digest_last_sent_on': cfg.digest_last_sent_on,
            'digest_last_error': cfg.digest_last_error,
            'service_enabled': cfg.service_enabled,
            'service_recipients': cfg.service_recipients,
            'service_reminder_km': cfg.service_reminder_km,
            'service_hour': cfg.service_hour,
            'service_minute': cfg.service_minute,
            'service_last_sent_on': cfg.service_last_sent_on,
            'service_last_error': cfg.service_last_error,
        }

    def get(self, request):
        return Response(self._data(ReportConfig.get()))

    def patch(self, request):
        cfg = ReportConfig.get()
        for field in ('enabled', 'digest_enabled', 'service_enabled'):
            if field in request.data:
                setattr(cfg, field, bool(request.data[field]))
        if 'recipients' in request.data:
            cfg.recipients = request.data['recipients']
        if 'service_recipients' in request.data:
            cfg.service_recipients = request.data['service_recipients'] or ''
        if 'service_reminder_km' in request.data:
            try:
                km = int(request.data['service_reminder_km'])
            except (TypeError, ValueError):
                km = 0
            if not 1 <= km <= 50000:
                return Response({'error': 'Reminder distance must be 1-50,000 km.'}, status=400)
            cfg.service_reminder_km = km
        for field, top in (('send_hour', 23), ('send_minute', 59), ('digest_hour', 23), ('digest_minute', 59),
                           ('service_hour', 23), ('service_minute', 59)):
            if field in request.data:
                try:
                    value = int(request.data[field])
                except (TypeError, ValueError):
                    value = -1
                if not 0 <= value <= top:
                    return Response({'error': f'{field} must be 0-{top}.'}, status=400)
                setattr(cfg, field, value)
        cfg.save()
        return Response(self._data(cfg))


class ServiceReminderPreviewView(APIView):
    """Today's service reminder email as HTML, without sending or marking anything."""
    permission_classes = [IsAuthenticated, IsAdminUser]

    def get(self, request):
        from django.http import HttpResponse
        from django.utils import timezone
        from apps.preventive import reminders
        cfg = ReportConfig.get()
        today = timezone.localdate()
        data = reminders.collect(today, cfg.service_reminder_km)
        return HttpResponse(reminders.build_html(data, today, cfg.service_reminder_km),
                            content_type='text/html; charset=utf-8')


class DepartmentViewSet(viewsets.ModelViewSet):
    """Departments are configurable — only HOD can add or change them."""
    serializer_class = DepartmentSerializer
    permission_classes = [IsAuthenticated, HODWriteAccess]

    def get_queryset(self):
        queryset = Department.objects.annotate(
            driver_count=Count('drivers', distinct=True),
            vehicle_count=Count('vehicles', distinct=True),
        )
        return scope_queryset(queryset, self.request.user, field='id')

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {'error': 'This department still has drivers, vehicles or history. '
                          'Mark it inactive instead.'},
                status=400,
            )
