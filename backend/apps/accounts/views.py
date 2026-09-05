from django.contrib.auth import authenticate
from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.core.cache import cache
from django.http import JsonResponse
from django.middleware.csrf import get_token
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.serializers import (
    LoginSerializer,
    PreferenceUpdateSerializer,
    serialize_me,
    serialize_preferences,
)
from apps.core.models import AuditLog

RATE_LIMIT_WINDOW_SECONDS = 15 * 60
RATE_LIMIT_MAX_FAILURES = 5


def csrf_view(request):
    get_token(request)
    return JsonResponse({"detail": "CSRF cookie set"})


def _rate_limit_key(prefix, value):
    return f"loginfail:{prefix}:{value}"


def _failure_count(key):
    return cache.get(key, 0)


def _record_failure(key):
    cache.add(key, 0, timeout=RATE_LIMIT_WINDOW_SECONDS)
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=RATE_LIMIT_WINDOW_SECONDS)


def _resolve_username(identifier):
    if "@" in identifier:
        user = User.objects.filter(email__iexact=identifier).first()
        if user is not None:
            return user.username
    return identifier


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        SessionAuthentication().enforce_csrf(request)

        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data["username"]
        password = serializer.validated_data["password"]

        ip = request.META.get("REMOTE_ADDR", "")
        user_key = _rate_limit_key("user", identifier)
        ip_key = _rate_limit_key("ip", ip)

        if _failure_count(user_key) >= RATE_LIMIT_MAX_FAILURES or (
            ip and _failure_count(ip_key) >= RATE_LIMIT_MAX_FAILURES
        ):
            return Response(
                {"detail": "Too many failed login attempts. Try again later."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        username = _resolve_username(identifier)
        user = authenticate(request, username=username, password=password)

        if user is None or not user.is_active:
            _record_failure(user_key)
            if ip:
                _record_failure(ip_key)
            AuditLog.objects.create(
                actor=None,
                action="login_failed",
                model_label="accounts.user",
                object_id=identifier,
                reason="invalid credentials",
                ip=ip or None,
                user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
            )
            return Response(
                {"detail": "Invalid credentials."}, status=status.HTTP_400_BAD_REQUEST
            )

        django_login(request, user)
        return Response(serialize_me(user))


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        django_logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(serialize_me(request.user))


class PreferencesView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request):
        pref = request.user.preference
        serializer = PreferenceUpdateSerializer(instance=pref, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(pref, field, value)
        pref.save()
        return Response(serialize_preferences(pref))
