from django.contrib.auth.models import User
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated, IsAdminUser

from .models import ReportConfig


class LoginView(ObtainAuthToken):
    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(
            data=request.data,
            context={'request': request}
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        token, _ = Token.objects.get_or_create(user=user)
        return Response({
            'token': token.key,
            'user_id': user.pk,
            'username': user.username,
            'full_name': f"{user.first_name} {user.last_name}".strip() or user.username,
            'is_superuser': user.is_superuser,
        })


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        request.user.auth_token.delete()
        return Response({'detail': 'Logged out successfully.'})


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        return Response({
            'user_id': user.pk,
            'username': user.username,
            'full_name': f"{user.first_name} {user.last_name}".strip() or user.username,
            'is_superuser': user.is_superuser,
        })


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


def _user_data(user):
    return {
        'id': user.pk,
        'username': user.username,
        'full_name': f"{user.first_name} {user.last_name}".strip() or user.username,
        'email': user.email,
        'is_active': user.is_active,
        'is_superuser': user.is_superuser,
        'date_joined': user.date_joined,
    }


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
        user = User.objects.create_user(
            username=username,
            password=password,
            email=email,
            first_name=first,
            last_name=last,
        )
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

        user.save()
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
    permission_classes = [IsAuthenticated, IsAdminUser]

    def get(self, request):
        cfg = ReportConfig.get()
        return Response({
            'enabled': cfg.enabled,
            'recipients': cfg.recipients,
            'send_hour': cfg.send_hour,
            'send_minute': cfg.send_minute,
        })

    def patch(self, request):
        cfg = ReportConfig.get()

        if 'enabled' in request.data:
            cfg.enabled = bool(request.data['enabled'])
        if 'recipients' in request.data:
            cfg.recipients = request.data['recipients']
        if 'send_hour' in request.data:
            hour = int(request.data['send_hour'])
            if not 0 <= hour <= 23:
                return Response({'error': 'send_hour must be 0-23.'}, status=400)
            cfg.send_hour = hour
        if 'send_minute' in request.data:
            minute = int(request.data['send_minute'])
            if not 0 <= minute <= 59:
                return Response({'error': 'send_minute must be 0-59.'}, status=400)
            cfg.send_minute = minute

        cfg.save()
        return Response({
            'enabled': cfg.enabled,
            'recipients': cfg.recipients,
            'send_hour': cfg.send_hour,
            'send_minute': cfg.send_minute,
        })
