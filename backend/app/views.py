import csv
import hashlib
import io
import json
from django.apps import apps
from django.core.cache import cache
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.core import signing
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Sum, Count
from django.db.models.functions import TruncDate
from rest_framework.exceptions import ValidationError
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from openpyxl import Workbook
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

from .models import *
from .serializers import *
from .services import (
    org_for, is_super_admin, has_permission, accessible_warehouses,
    audit, client_ip, post_stock_transaction, reserve_requisition_line, next_number, next_oid,
    encrypt_secret, decrypt_secret, create_system_identifier,
    forecast_demand, detect_slow_stock, detect_anomalies, natural_language_search,
    generate_inventory_summary, warehouse_recommendations, reorder_recommendations,
    check_login_rate_limit, reset_login_rate_limit, check_account_lockout,
    resolve_public_ip, geolocate_ip,
)


def _fmt_qty(val) -> str:
    """Format a Decimal/numeric value without trailing zeros."""
    if val is None:
        return "0"
    d = Decimal(str(val))
    if d == d.to_integral_value():
        return str(d.to_integral_value())
    return str(d.normalize())


class AuthenticatedMixin:
    permission_classes = [IsAuthenticated]


@api_view(['GET'])
@permission_classes([AllowAny])
def health(request):
    return Response({'status': 'ok', 'service': 'smart-inventory-api'})


@api_view(['GET'])
@permission_classes([AllowAny])
def readiness(request):
    from django.db import connection
    checks = {}
    try:
        connection.ensure_connection()
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        checks['database'] = 'ok'
    except Exception as e:
        checks['database'] = f'error: {e}'
    try:
        from django_redis import get_redis_connection
        get_redis_connection().ping()
        checks['redis'] = 'ok'
    except Exception:
        import redis
        try:
            r = redis.Redis(host='redis', port=6379, db=0, socket_timeout=2)
            r.ping()
            checks['redis'] = 'ok'
        except Exception as e:
            checks['redis'] = f'error: {e}'
    status_code = 200 if all(v == 'ok' for v in checks.values()) else 503
    return Response({'status': 'ready' if status_code == 200 else 'degraded', 'checks': checks},
                    status=status_code)


@api_view(['GET'])
@permission_classes([AllowAny])
def csrf(request):
    return JsonResponse({'csrfToken': get_token(request)})


def _login_history_fields(request):
    raw_ip = client_ip(request)
    ip = resolve_public_ip(raw_ip)
    geo = geolocate_ip(ip) if ip else None
    country = ''
    city = ''
    region = ''
    location_source = 'unavailable'
    if request.META.get('HTTP_X_GEO_COUNTRY'):
        country = request.META.get('HTTP_X_GEO_COUNTRY', '')
        city = request.META.get('HTTP_X_GEO_CITY', '')
        location_source = 'proxy-headers'
    elif geo:
        country = geo.get('country', '')
        region = geo.get('region', '')
        city = geo.get('city', '')
        location_source = 'ip-api'
    return {
        'ip_address': ip,
        'user_agent': request.META.get('HTTP_USER_AGENT', '')[:1000],
        'device_type': 'Browser',
        'country': country,
        'city': city,
        'location_source': location_source,
    }


@api_view(['POST'])
@permission_classes([AllowAny])
def login_view(request):
    identifier = str(request.data.get('username', '')).strip()
    password = request.data.get('password', '')
    ip = client_ip(request)
    if not identifier or not password:
        return Response({'detail': 'Username/email and password are required.'}, status=400)
    if check_login_rate_limit(ip, identifier):
        return Response({'detail': 'Too many login attempts. Please try again later.'}, status=429)
    lookup = identifier
    found = None
    if '@' in identifier:
        found = User.objects.filter(email__iexact=identifier).first()
        if found:
            lookup = found.username
    else:
        found = User.objects.filter(username=identifier).first()
    org = org_for(found) if found and found.is_authenticated else Organization.objects.first()
    if found and check_account_lockout(found, ip):
        SecurityEvent.objects.create(
            organization=org,
            user=found, event_type='ACCOUNT_LOCKOUT',
            ip_address=ip, user_agent=request.META.get('HTTP_USER_AGENT', '')[:1000],
            details_json={'reason': 'Too many failed attempts'}, severity='WARNING'
        )
        return Response({'detail': 'Account temporarily locked due to too many failed attempts.'}, status=429)
    user = authenticate(request, username=lookup, password=password)
    if not user or not user.is_active:
        FailedLoginAttempt.objects.create(
            organization=org, username=lookup,
            email=identifier if '@' in identifier else '',
            ip_address=ip, user_agent=request.META.get('HTTP_USER_AGENT', '')[:1000], succeeded=False
        )
        SecurityEvent.objects.create(
            organization=org, user=None, event_type='LOGIN_ATTEMPT',
            ip_address=ip, user_agent=request.META.get('HTTP_USER_AGENT', '')[:1000],
            details_json={'username': lookup, 'result': 'failed'}, severity='WARNING'
        )
        return Response({'detail': 'Invalid credentials or inactive user.'}, status=401)
    reset_login_rate_limit(ip, identifier)
    FailedLoginAttempt.objects.filter(
        username=lookup, ip_address=ip, succeeded=False,
        created_at__gte=timezone.now() - timedelta(minutes=30)
    ).delete()
    login(request, user)
    request.session.save()
    fields = _login_history_fields(request)
    defaults = {**fields, 'status': 'ACTIVE', 'forced_logout': False, 'forced_logout_at': None}
    LoginSession.objects.update_or_create(
        session_key=request.session.session_key,
        defaults={**defaults, 'user': user, 'login_at': timezone.now(), 'logout_at': None}
    )
    audit(user, 'LOGIN', 'User', user.id, request=request)
    return Response(UserSerializer(user).data)


@api_view(['POST'])
def logout_view(request):
    if not request.user.is_authenticated:
        return Response({'ok': True})
    session_key = request.session.session_key
    LoginSession.objects.filter(user=request.user, session_key=session_key, status='ACTIVE').update(
        logout_at=timezone.now(), status='LOGGED_OUT'
    )
    audit(request.user, 'LOGOUT', 'User', request.user.id, request=request)
    logout(request)
    return Response({'ok': True})


class MeView(AuthenticatedMixin, APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        p = getattr(request.user, 'profile', None)
        before = {
            'email': request.user.email,
            'first_name': request.user.first_name,
            'last_name': request.user.last_name,
        }
        for field in ['email', 'first_name', 'last_name']:
            if field in request.data:
                setattr(request.user, field, request.data[field])
        request.user.save()
        if p:
            for field in ['employee_id', 'designation', 'department', 'mobile', 'preferred_language', 'timezone',
                          'theme', 'primary_color', 'background_color', 'text_color', 'dashboard_layout', 'dashboard_filters']:
                if field in request.data:
                    setattr(p, field, request.data[field])
            p.save()
        audit(request.user, 'UPDATE_PROFILE', 'User', request.user.id, request=request, before=before,
              after={'email': request.user.email, 'first_name': request.user.first_name, 'last_name': request.user.last_name})
        return Response(UserSerializer(request.user).data)


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    def post(self, request):
        email = str(request.data.get('email', '')).strip()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        # Do not reveal whether the email exists.
        if user:
            raw = signing.dumps({'uid': user.pk, 'ts': int(timezone.now().timestamp())})
            token_hash = hashlib.sha256(raw.encode()).hexdigest()
            PasswordResetToken.objects.create(
                user=user, token_hash=token_hash, expires_at=timezone.now() + timedelta(hours=1),
                requested_ip=client_ip(request)
            )
            # In test mode this appears in the Django console backend.
            send_mail('Smart Inventory password reset', f'Reset token: {raw}', None, [user.email], fail_silently=True)
        return Response({'ok': True, 'message': 'If the account exists, a reset message has been sent.'})


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    def post(self, request):
        raw = str(request.data.get('token', ''))
        new_password = str(request.data.get('password', ''))
        from .services import validate_password_policy
        policy_errors = validate_password_policy(new_password)
        if policy_errors:
            return Response({'detail': policy_errors[0]}, status=400)
        try:
            payload = signing.loads(raw, max_age=3600)
        except signing.BadSignature:
            return Response({'detail': 'Invalid or expired reset token.'}, status=400)
        user = User.objects.filter(pk=payload.get('uid'), is_active=True).first()
        if not user:
            return Response({'detail': 'Invalid or expired reset token.'}, status=400)
        token_hash = hashlib.sha256(raw.encode()).hexdigest()
        record = PasswordResetToken.objects.filter(user=user, token_hash=token_hash, used_at__isnull=True,
                                                    expires_at__gt=timezone.now()).first()
        if not record:
            return Response({'detail': 'Invalid or expired reset token.'}, status=400)
        user.set_password(new_password)
        user.save(update_fields=['password'])
        record.used_at = timezone.now()
        record.save(update_fields=['used_at', 'updated_at'])
        LoginSession.objects.filter(user=user, status='ACTIVE').update(status='REVOKED', logout_at=timezone.now())
        return Response({'ok': True})


class GenericOrgView(AuthenticatedMixin, APIView):
    model = None
    serializer_class = None
    permission = None
    scope_warehouse_field = None

    def get_queryset(self):
        org = org_for(self.request.user)
        qs = self.model.objects.filter(organization=org)
        return qs

    def get(self, request, pk=None):
        qs = self.get_queryset()
        if pk is not None:
            obj = qs.filter(pk=pk).first()
            if not obj:
                return Response({'detail': 'Not found.'}, status=404)
            return Response(self.serializer_class(obj).data)
        return Response(self.serializer_class(qs, many=True).data)

    def post(self, request, pk=None):
        if pk is not None:
            if self.permission and not has_permission(request.user, self.permission.replace('CREATE', 'EDIT')):
                return Response({'detail': 'Permission denied.'}, status=403)
            qs = self.get_queryset()
            obj = qs.filter(pk=pk).first()
            if not obj:
                return Response({'detail': 'Not found.'}, status=404)
            payload = request.data.copy()
            if hasattr(self.model, 'organization'):
                payload.pop('organization', None)
            ser = self.serializer_class(obj, data=payload, partial=False)
            ser.is_valid(raise_exception=True)
            obj = ser.save()
            audit(request.user, 'UPDATE', self.model.__name__, obj.id, request=request, after=ser.data)
            return Response(self.serializer_class(obj).data)
        if self.permission and not has_permission(request.user, self.permission):
            return Response({'detail': 'Permission denied.'}, status=403)
        payload = request.data.copy()
        if hasattr(self.model, 'organization'):
            payload.pop('organization', None)
        ser = self.serializer_class(data=payload)
        ser.is_valid(raise_exception=True)
        try:
            if hasattr(self.model, 'organization'):
                obj = ser.save(organization=org_for(request.user))
            else:
                obj = ser.save()
        except IntegrityError:
            raise ValidationError({'detail': 'A record with these details already exists.'})
        audit(request.user, 'CREATE', self.model.__name__, obj.id, request=request, after=ser.data)
        return Response(self.serializer_class(obj).data, status=201)

    def patch(self, request, pk=None):
        if self.permission and not has_permission(request.user, self.permission.replace('CREATE', 'EDIT')):
            return Response({'detail': 'Permission denied.'}, status=403)
        qs = self.get_queryset()
        obj = qs.filter(pk=pk).first()
        if not obj:
            return Response({'detail': 'Not found.'}, status=404)
        ser = self.serializer_class(obj, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        obj = ser.save()
        audit(request.user, 'UPDATE', self.model.__name__, obj.id, request=request, after=ser.data)
        return Response(self.serializer_class(obj).data)

    def delete(self, request, pk=None):
        if self.permission and not has_permission(request.user, self.permission.replace('CREATE', 'DELETE')):
            return Response({'detail': 'Permission denied.'}, status=403)
        qs = self.get_queryset()
        obj = qs.filter(pk=pk).first()
        if not obj:
            return Response({'detail': 'Not found.'}, status=404)
        if 'is_active' in [f.name for f in self.model._meta.get_fields()]:
            obj.is_active = False
            obj.save(update_fields=['is_active'])
        elif 'status' in [f.name for f in self.model._meta.fields]:
            obj.status = 'INACTIVE'
            obj.save(update_fields=['status'])
        else:
            obj.delete()
        audit(request.user, 'DELETE', self.model.__name__, obj.id, request=request, before={'pk': str(obj.pk)})
        return Response({'ok': True})



class UserListView(AuthenticatedMixin, APIView):
    def get(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'USER_VIEW'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        users = User.objects.filter(organization_memberships__organization=org).distinct().order_by('username')
        return Response(UserSerializer(users, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'USER_CREATE'):
            return Response({'detail': 'Permission denied.'}, status=403)
        data = request.data
        required = ['username', 'email', 'password']
        missing = [x for x in required if not data.get(x)]
        if missing:
            return Response({'detail': f'Missing: {", ".join(missing)}'}, status=400)
        if User.objects.filter(username__iexact=data['username']).exists():
            return Response({'detail': 'Username already exists.'}, status=400)
        if User.objects.filter(email__iexact=data['email']).exists():
            return Response({'detail': 'Email already exists.'}, status=400)
        org = org_for(request.user)
        with transaction.atomic():
            user = User.objects.create_user(
                username=data['username'], email=data['email'], password=data['password'],
                first_name=data.get('first_name', ''), last_name=data.get('last_name', ''), is_active=data.get('is_active', True)
            )
            UserProfile.objects.create(
                user=user, employee_id=data.get('employee_id', ''), designation=data.get('designation', ''),
                department=data.get('department', ''), mobile=data.get('mobile', ''),
                preferred_language=data.get('preferred_language', 'en'), theme=data.get('theme', 'spectrum')
            )
            OrganizationMembership.objects.create(
                user=user, organization=org, employee_code=data.get('employee_id', ''),
                designation=data.get('designation', ''), department=data.get('department', '')
            )
        audit(request.user, 'CREATE', 'User', user.id, request=request, after={'username': user.username})
        return Response(UserSerializer(user).data, status=201)


class UserDetailView(AuthenticatedMixin, APIView):
    def patch(self, request, pk):
        if not is_super_admin(request.user) and not has_permission(request.user, 'USER_EDIT'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        user = User.objects.filter(pk=pk, organization_memberships__organization=org).first()
        if not user:
            return Response({'detail': 'User not found.'}, status=404)
        before = {'email': user.email, 'is_active': user.is_active, 'username': user.username}
        for field in ['email', 'first_name', 'last_name', 'is_active']:
            if field in request.data:
                setattr(user, field, request.data[field])
        if request.data.get('password'):
            user.set_password(request.data['password'])
            LoginSession.objects.filter(user=user, status='ACTIVE').update(status='REVOKED', logout_at=timezone.now())
        user.save()
        profile = getattr(user, 'profile', None)
        if profile:
            for field in ['employee_id', 'designation', 'department', 'mobile', 'preferred_language', 'timezone', 'theme']:
                if field in request.data:
                    setattr(profile, field, request.data[field])
            profile.save()
        audit(request.user, 'UPDATE', 'User', user.id, request=request, before=before,
            after={'email': user.email, 'is_active': user.is_active, 'username': user.username})
        return Response(UserSerializer(user).data)

    def delete(self, request, pk):
        if not is_super_admin(request.user) and not has_permission(request.user, 'USER_EDIT'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        user = User.objects.filter(pk=pk, organization_memberships__organization=org).first()
        if not user:
            return Response({'detail': 'User not found.'}, status=404)
        if user.is_active:
            user.is_active = False
            user.save(update_fields=['is_active'])
            audit(request.user, 'DELETE', 'User', user.id, request=request, before={'is_active': True})
        return Response({'ok': True})


class UserRoleAssignmentView(AuthenticatedMixin, APIView):
    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'ROLE_EDIT'):
            return Response({'detail':'Permission denied.'}, status=403)
        org = org_for(request.user)
        user = User.objects.filter(pk=request.data.get('user_id'), organization_memberships__organization=org).first()
        role = Role.objects.filter(pk=request.data.get('role_id'), organization=org).first()
        warehouse = Warehouse.objects.filter(pk=request.data.get('warehouse_id'), organization=org).first() if request.data.get('warehouse_id') else None
        if not user or not role:
            return Response({'detail':'User or role not found.'}, status=404)
        if warehouse is not None and not is_super_admin(request.user) and not has_permission(request.user, 'ROLE_EDIT', warehouse):
            return Response({'detail':'Permission denied.'}, status=403)
        obj, _ = UserRoleAssignment.objects.update_or_create(
            user=user, role=role, warehouse=warehouse, defaults={'is_active':True}
        )
        audit(request.user,'ASSIGN_ROLE','UserRoleAssignment',obj.id,request=request,after={'user':user.username,'role':role.code,'warehouse':warehouse.code if warehouse else None})
        return Response({'id':str(obj.id),'ok':True})

    def get(self, request):
        org = org_for(request.user)
        qs = UserRoleAssignment.objects.filter(user__organization_memberships__organization=org, is_active=True).select_related('user','role','warehouse').order_by('user__username','role__code')
        return Response([{'id':str(x.id),'user_id':x.user_id,'user':x.user.username,'role_id':str(x.role_id),'role':x.role.code,'warehouse_id':str(x.warehouse_id) if x.warehouse_id else None,'warehouse':x.warehouse.code if x.warehouse else 'All'} for x in qs])


class PermissionView(AuthenticatedMixin, APIView):
    def get(self, request):
        return Response(PermissionSerializer(PermissionDef.objects.filter(is_active=True).order_by('module', 'code'), many=True).data)


class RoleView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        roles = Role.objects.filter(organization=org).prefetch_related('permissions', 'warehouse_scopes__warehouse').order_by('code')
        return Response(RoleSerializer(roles, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'ROLE_CREATE'):
            return Response({'detail': 'Permission denied.'}, status=403)
        payload = request.data.copy()
        payload['organization'] = str(org_for(request.user).id)
        ser = RoleSerializer(data=payload)
        ser.is_valid(raise_exception=True)
        obj = ser.save()
        audit(request.user, 'CREATE', 'Role', obj.id, request=request, after={'code': obj.code})
        return Response(RoleSerializer(obj).data, status=201)

    def patch(self, request, pk=None):
        if not is_super_admin(request.user) and not has_permission(request.user, 'ROLE_EDIT'):
            return Response({'detail': 'Permission denied.'}, status=403)
        obj = Role.objects.filter(pk=pk, organization=org_for(request.user)).first()
        if not obj:
            return Response({'detail': 'Role not found.'}, status=404)
        ser = RoleSerializer(obj, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        obj = ser.save()
        audit(request.user, 'UPDATE', 'Role', obj.id, request=request, after=RoleSerializer(obj).data)
        return Response(RoleSerializer(obj).data)

    def delete(self, request, pk=None):
        if not is_super_admin(request.user) and not has_permission(request.user, 'ROLE_EDIT'):
            return Response({'detail': 'Permission denied.'}, status=403)
        obj = Role.objects.filter(pk=pk, organization=org_for(request.user)).first()
        if not obj:
            return Response({'detail': 'Role not found.'}, status=404)
        if not obj.is_system_role:
            obj.is_active = False
            obj.save(update_fields=['is_active'])
            audit(request.user, 'DELETE', 'Role', obj.id, request=request, before={'is_active': True})
        return Response({'ok': True})


class WarehouseView(GenericOrgView):
    model = Warehouse
    serializer_class = WarehouseSerializer
    permission = 'WAREHOUSE_CREATE'

    def get_queryset(self):
        return accessible_warehouses(self.request.user)

    def patch(self, request, pk=None):
        obj = Warehouse.objects.filter(pk=pk, organization=org_for(request.user)).first()
        if not obj:
            return Response({'detail': 'Warehouse not found.'}, status=404)
        if not is_super_admin(request.user) and not has_permission(request.user, 'WAREHOUSE_EDIT', obj):
            return Response({'detail': 'Permission denied.'}, status=403)
        before = WarehouseSerializer(obj).data
        payload = request.data.copy()
        payload.pop('organization', None)
        ser = WarehouseSerializer(obj, data=payload, partial=True)
        ser.is_valid(raise_exception=True)
        obj = ser.save()
        audit(request.user, 'UPDATE', 'Warehouse', obj.id, request=request, before=before, after=WarehouseSerializer(obj).data)
        return Response(WarehouseSerializer(obj).data)


class LocationView(AuthenticatedMixin, APIView):
    def get(self, request):
        qs = Location.objects.filter(warehouse__in=accessible_warehouses(request.user)).order_by('warehouse_id','code')
        return Response(LocationSerializer(qs, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'WAREHOUSE_EDIT'):
            return Response({'detail': 'Permission denied.'}, status=403)
        warehouse = Warehouse.objects.filter(pk=request.data.get('warehouse', request.data.get('warehouse_id'))).first()
        if not warehouse or not has_permission(request.user, 'WAREHOUSE_EDIT', warehouse) and not is_super_admin(request.user):
            return Response({'detail': 'Permission denied.'}, status=403)
        ser = LocationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        obj = ser.save()
        audit(request.user, 'CREATE', 'Location', obj.id, request=request, after=ser.data)
        return Response(ser.data, status=201)

    def patch(self, request, pk=None):
        obj = Location.objects.filter(pk=pk, warehouse__in=accessible_warehouses(request.user)).first()
        if not obj:
            return Response({'detail': 'Location not found.'}, status=404)
        if not is_super_admin(request.user) and not has_permission(request.user, 'WAREHOUSE_EDIT', obj.warehouse):
            return Response({'detail': 'Permission denied.'}, status=403)
        ser = LocationSerializer(obj, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        obj = ser.save()
        return Response(LocationSerializer(obj).data)

    def delete(self, request, pk=None):
        obj = Location.objects.filter(pk=pk, warehouse__in=accessible_warehouses(request.user)).first()
        if not obj:
            return Response({'detail': 'Location not found.'}, status=404)
        if not is_super_admin(request.user) and not has_permission(request.user, 'WAREHOUSE_EDIT', obj.warehouse):
            return Response({'detail': 'Permission denied.'}, status=403)
        obj.status = 'INACTIVE'
        obj.save(update_fields=['status'])
        audit(request.user, 'DELETE', 'Location', obj.id, request=request, before={'status': 'INACTIVE'})
        return Response({'ok': True})


def _org_crud(model, serializer_class, perm='ITEM_CREATE'):
    class View(GenericOrgView):
        pass
    View.model = model
    View.serializer_class = serializer_class
    View.permission = perm
    return View


class ItemCustomFieldDefinitionView(AuthenticatedMixin, APIView):
    def get(self, request):
        qs = ItemCustomFieldDefinition.objects.filter(item_type__organization=org_for(request.user), is_active=True)
        item_type_id = request.query_params.get('item_type_id')
        if item_type_id:
            qs = qs.filter(item_type_id=item_type_id)
        return Response(ItemCustomFieldDefinitionSerializer(qs, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'ITEM_EDIT'):
            return Response({'detail': 'Permission denied.'}, status=403)
        itype = ItemType.objects.filter(pk=request.data.get('item_type'), organization=org_for(request.user)).first()
        if not itype:
            return Response({'detail': 'Invalid item type.'}, status=400)
        payload = request.data.copy()
        ser = ItemCustomFieldDefinitionSerializer(data=payload)
        ser.is_valid(raise_exception=True)
        obj = ser.save(organization=org_for(request.user))
        audit(request.user, 'CREATE', 'ItemCustomFieldDefinition', obj.id, request=request, after={'field_key': obj.field_key})
        return Response(ItemCustomFieldDefinitionSerializer(obj).data, status=201)


CategoryView = _org_crud(Category, CategorySerializer)
BrandView = _org_crud(Brand, BrandSerializer)
ManufacturerView = _org_crud(Manufacturer, ManufacturerSerializer)
UOMView = _org_crud(UOM, UOMSerializer)
ItemTypeView = _org_crud(ItemType, ItemTypeSerializer)
SupplierView = _org_crud(Supplier, SupplierSerializer)
UOMConversionView = _org_crud(UOMConversion, UOMConversionSerializer)


class ItemView(GenericOrgView):
    model = Item
    serializer_class = ItemSerializer
    permission = 'ITEM_CREATE'

    def get_queryset(self):
        return Item.objects.filter(organization=org_for(self.request.user), is_active=True).select_related('item_type','category','brand','manufacturer')

    def patch(self, request, pk=None):
        if not is_super_admin(request.user) and not has_permission(request.user, 'ITEM_EDIT'):
            return Response({'detail': 'Permission denied.'}, status=403)
        obj = self.get_queryset().filter(pk=pk).first()
        if not obj:
            return Response({'detail': 'Item not found.'}, status=404)
        payload = request.data.copy(); payload.pop('organization', None)
        ser = ItemSerializer(obj, data=payload, partial=True)
        ser.is_valid(raise_exception=True); obj = ser.save()
        audit(request.user, 'UPDATE', 'Item', obj.id, request=request, after=ItemSerializer(obj).data)
        return Response(ItemSerializer(obj).data)


class InventoryListView(AuthenticatedMixin, APIView):
    def get(self, request):
        qs = InventoryBalance.objects.filter(warehouse__in=accessible_warehouses(request.user)).select_related('item','warehouse','location','lot')
        q = str(request.query_params.get('q', '')).strip()
        if q:
            from django.db.models import Q
            qs = qs.filter(Q(item__sku__icontains=q) | Q(item__name_en__icontains=q) | Q(item__name_bn__icontains=q))
        return Response(InventoryBalanceSerializer(qs.order_by('warehouse__code','item__sku'), many=True).data)


class StockView(AuthenticatedMixin, APIView):
    def get(self, request):
        qs = InventoryTransaction.objects.filter(warehouse__in=accessible_warehouses(request.user)).select_related('warehouse','performed_by','party').order_by('-created_at')[:200]
        return Response(InventoryTransactionSerializer(qs, many=True).data)

    def post(self, request):
        ser = StockOperationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        warehouse = Warehouse.objects.filter(pk=data['warehouse_id'], organization=org_for(request.user)).first()
        item = Item.objects.filter(pk=data['item_id'], organization=org_for(request.user)).select_related('item_type').first()
        location = Location.objects.filter(pk=data.get('location_id')).first() if data.get('location_id') else None
        party = Party.objects.filter(pk=data.get('party_id'), organization=org_for(request.user)).first() if data.get('party_id') else None
        inventory_unit = InventoryUnit.objects.filter(pk=data.get('inventory_unit_id'), organization=org_for(request.user)).first() if data.get('inventory_unit_id') else None
        if not warehouse or not item:
            return Response({'detail': 'Warehouse or item not found.'}, status=404)
        if not is_super_admin(request.user) and not has_permission(request.user, 'STOCK_IN' if data['operation'] in {'RECEIPT','OPENING','RETURN'} else 'STOCK_OUT', warehouse):
            return Response({'detail': 'Permission denied.'}, status=403)
        try:
            tx = post_stock_transaction(
                user=request.user, warehouse=warehouse, operation=data['operation'], item=item,
                quantity=data['quantity'], location=location, unit_cost=data.get('unit_cost', Decimal('0')),
                lot_number=data.get('lot_number',''), party=party, note=data.get('note',''), request=request,
                inventory_unit=inventory_unit, idempotency_key=data.get('idempotency_key')
            )
        except PermissionError as exc:
            return Response({'detail': str(exc)}, status=403)
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=400)
        return Response(InventoryTransactionSerializer(tx).data, status=201)


class InventoryTransactionListView(AuthenticatedMixin, APIView):
    """List inventory transactions with line details, date/time, and user.

    Each transaction is returned as a separate row — no aggregation.
    """
    def get(self, request):
        org = org_for(request.user)
        whs = accessible_warehouses(request.user)
        qs = InventoryTransaction.objects.filter(
            organization=org, warehouse__in=whs
        ).select_related('warehouse', 'performed_by', 'party').order_by('-posted_at', '-created_at')
        status_filter = request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        type_filter = request.query_params.get('transaction_type')
        if type_filter:
            qs = qs.filter(transaction_type=type_filter)
        wh_filter = request.query_params.get('warehouse_id')
        if wh_filter:
            qs = qs.filter(warehouse_id=wh_filter)
        limit = min(int(request.query_params.get('limit', 500)), 1000)
        data = []
        for tx in qs[:limit]:
            for line in tx.lines.select_related('item', 'lot', 'location').all():
                data.append({
                    'transaction_id': str(tx.id),
                    'transaction_number': tx.number,
                    'transaction_type': tx.transaction_type,
                    'status': tx.status,
                    'warehouse': tx.warehouse.code,
                    'warehouse_name': tx.warehouse.name_en,
                    'warehouse_id': str(tx.warehouse.id),
                    'performed_by': tx.performed_by.username if tx.performed_by else None,
                    'performed_by_id': str(tx.performed_by.id) if tx.performed_by else None,
                    'posted_at': tx.posted_at.isoformat() if tx.posted_at else None,
                    'created_at': tx.created_at.isoformat(),
                    'item_id': str(line.item.id),
                    'item_sku': line.item.sku,
                    'item_name': line.item.name_en,
                    'quantity': _fmt_qty(line.quantity),
                    'unit_cost': _fmt_qty(line.unit_cost),
                    'total_cost': _fmt_qty(line.total_cost),
                    'lot_number': line.lot.lot_number if line.lot else None,
                    'location': line.location.code if line.location else None,
                    'location_name': line.location.name_en if line.location else None,
                    'note': tx.note_en,
                })
        return Response(data)


class IdentifierView(AuthenticatedMixin, APIView):
    def get(self, request):
        qs = InventoryIdentifier.objects.filter(organization=org_for(request.user), is_active=True)
        return Response(InventoryIdentifierSerializer(qs.select_related('item','inventory_unit'), many=True).data)

    def post(self, request):
        data = request.data.copy()
        unit = InventoryUnit.objects.filter(pk=data.get('inventory_unit_id'), organization=org_for(request.user)).first() if data.get('inventory_unit_id') else None
        item = Item.objects.filter(pk=data.get('item_id'), organization=org_for(request.user)).first() if data.get('item_id') else None
        if not unit and not item:
            return Response({'detail': 'inventory_unit_id or item_id is required.'}, status=400)
        if unit:
            data['inventory_unit'] = str(unit.id)
        if item:
            data['item'] = str(item.id)
        data['organization'] = str(org_for(request.user).id)
        if data.get('identifier_type') == 'BARCODE' and not data.get('identifier_value'):
            data['identifier_value'] = f'INV{timezone.now().strftime("%Y%m%d%H%M%S%f")[-14:]}'
            data['is_system_generated'] = True
        ser = InventoryIdentifierSerializer(data=data)
        ser.is_valid(raise_exception=True)
        obj = ser.save(organization=org_for(request.user))
        audit(request.user, 'CREATE', 'InventoryIdentifier', obj.id, request=request, after=ser.data)
        return Response(InventoryIdentifierSerializer(obj).data, status=201)


class InventoryUnitTrackingView(AuthenticatedMixin, APIView):
    def get(self, request):
        qs = InventoryUnit.objects.filter(organization=org_for(request.user)).select_related('item','warehouse','current_location')[:500]
        data = [{
            'barcode': u.oid,
            'item': {'id': str(u.item.id), 'name_en': u.item.name_en},
            'status': u.status,
            'warehouse': {'id': str(u.warehouse.id), 'code': u.warehouse.code} if u.warehouse else None,
            'quantity': float(u.quantity),
            'unit_price': float(u.unit_price),
            'location': u.current_location.code if u.current_location else None,
        } for u in qs]
        return Response(data)

class InventoryUnitsView(AuthenticatedMixin, APIView):
    def get(self, request):
        qs = InventoryUnit.objects.filter(organization=org_for(request.user)).select_related('item','current_location')[:500]
        return Response(InventoryUnitSerializer(qs, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'STOCK_IN'):
            return Response({'detail':'Permission denied.'}, status=403)
        item = Item.objects.filter(pk=request.data.get('item_id'), organization=org_for(request.user)).first()
        if not item:
            return Response({'detail':'Item not found.'}, status=404)
        qty = Decimal(str(request.data.get('quantity', 1)))
        if item.item_type.tracking_mode == 'SERIALIZED' and qty != 1:
            return Response({'detail':'Serialized unit quantity must be 1.'}, status=400)
        oid = request.data.get('oid') or next_oid()
        warehouse_id = request.data.get('warehouse_id')
        warehouse = Warehouse.objects.filter(pk=warehouse_id, organization=org_for(request.user)).first() if warehouse_id else None
        unit = InventoryUnit.objects.create(
            organization=org_for(request.user), item=item, warehouse=warehouse, lot_id=request.data.get('lot_id') or None,
            parent_id=request.data.get('parent_id') or None, oid=oid, serial_number=request.data.get('serial_number',''),
            quantity=qty, status=request.data.get('status','AVAILABLE'), condition=request.data.get('condition','GOOD'),
            current_location_id=request.data.get('current_location_id') or None,
            unit_price=request.data.get('unit_price', 0),
            manufacturing_date=request.data.get('manufacturing_date') or None,
            expiry_date=request.data.get('expiry_date') or None,
            note_1=request.data.get('note_1',''), note_2=request.data.get('note_2',''), note_3=request.data.get('note_3','')
        )
        identifier_type = request.data.get('identifier_type')
        if identifier_type:
            value = request.data.get('identifier_value') or (f'INV{timezone.now().strftime("%Y%m%d%H%M%S%f")[-14:]}' if identifier_type == 'BARCODE' else '')
            if value:
                InventoryIdentifier.objects.create(
                    organization=org_for(request.user), inventory_unit=unit, item=item,
                    identifier_type=identifier_type, identifier_value=value,
                    is_system_generated=identifier_type == 'BARCODE', is_primary=True
                )
        audit(request.user, 'CREATE', 'InventoryUnit', unit.id, request=request, after={'oid': unit.oid})
        return Response(InventoryUnitSerializer(unit).data, status=201)


class BarcodeImageView(APIView):
    permission_classes = [AllowAny]
    def get(self, request, identifier):
        import barcode
        from barcode.writer import ImageWriter
        from io import BytesIO
        try:
            code = barcode.get('code128', identifier, writer=ImageWriter())
            img_buf = BytesIO()
            code.write(img_buf, options={'write_text': True})
            img_buf.seek(0)
            response = HttpResponse(img_buf.read(), content_type='image/png')
            response['Content-Disposition'] = f'inline; filename="{identifier}.png"'
            return response
        except Exception:
            return Response({'detail': 'Barcode generation failed.'}, status=400)


class QRImageView(APIView):
    permission_classes = [AllowAny]
    def get(self, request, identifier):
        import qrcode
        from io import BytesIO
        try:
            img = qrcode.make(identifier)
            img_buf = BytesIO()
            img.save(img_buf, format='PNG')
            img_buf.seek(0)
            response = HttpResponse(img_buf.read(), content_type='image/png')
            response['Content-Disposition'] = f'inline; filename="{identifier}.png"'
            return response
        except Exception:
            return Response({'detail': 'QR code generation failed.'}, status=400)


class LabelView(AuthenticatedMixin, APIView):
    def post(self, request):
        format_type = request.data.get('format', 'PNG')
        item_id = request.data.get('item_id')
        unit_id = request.data.get('inventory_unit_id')
        org = org_for(request.user)
        item = Item.objects.filter(pk=item_id, organization=org).first() if item_id else None
        unit = InventoryUnit.objects.filter(pk=unit_id, organization=org).first() if unit_id else None
        if not item and not unit:
            return Response({'detail': 'item_id or inventory_unit_id is required.'}, status=400)
        target = unit or item
        identifiers = target.identifiers.filter(is_active=True)
        if not identifiers.exists():
            primary = create_system_identifier(org, item=item, inventory_unit=unit)
        else:
            primary = identifiers.filter(is_primary=True).first() or identifiers.first()
        label_text = []
        label_text.append(primary.identifier_value)
        if item:
            label_text.append(item.sku)
            label_text.append(item.name_en)
        if unit and unit.oid:
            label_text.append(unit.oid)
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            return Response({'detail': 'PIL not available for label generation.'}, status=400)
        width, height = 300, 150
        img = Image.new('RGB', (width, height), 'white')
        draw = ImageDraw.Draw(img)
        y = 10
        for line in label_text:
            draw.text((10, y), str(line), fill='black')
            y += 20
        try:
            import barcode
            from barcode.writer import ImageWriter
            code = barcode.get('code128', primary.identifier_value, writer=ImageWriter())
            barcode_img = code.render({'module_width': 0.5, 'module_height': 10})
            img.paste(barcode_img, (10, y + 10))
        except Exception:
            pass
        buf = io.BytesIO()
        img.save(buf, format=format_type)
        buf.seek(0)
        response = HttpResponse(buf.read(), content_type=f'image/{format_type.lower()}')
        response['Content-Disposition'] = f'attachment; filename="label_{primary.identifier_value}.{format_type.lower()}"'
        return response


class BulkLabelSheetView(AuthenticatedMixin, APIView):
    """Render all generated barcodes on a single printable PDF."""
    def get(self, request):
        org = org_for(request.user)
        item_id = request.query_params.get('item_id')
        warehouse_id = request.query_params.get('warehouse_id')
        prefix = request.query_params.get('prefix', '')
        start_number = request.query_params.get('start_number', '1')
        count = request.query_params.get('count', '1')
        format_type = request.query_params.get('label_format', 'barcode')
        identifiers = InventoryIdentifier.objects.filter(
            organization=org, is_primary=True
        ).select_related('item', 'inventory_unit')
        if item_id:
            identifiers = identifiers.filter(item_id=item_id)
        if warehouse_id:
            identifiers = identifiers.filter(inventory_unit__warehouse_id=warehouse_id)
        if prefix and start_number and count:
            try:
                start = int(start_number)
                cnt = int(count)
                vals = [f'{prefix}-{start + i:05d}' for i in range(cnt)]
                identifiers = identifiers.filter(identifier_value__in=vals)[:cnt]
            except (ValueError, TypeError):
                pass
        identifiers = list(identifiers[:200])
        
        from io import BytesIO
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        import barcode
        from barcode.writer import ImageWriter
        import qrcode
        import tempfile
        import os
        
        pdf_buf = BytesIO()
        c = canvas.Canvas(pdf_buf, pagesize=A4)
        width, height = A4
        
        # Layout: 3 columns, 8 rows per page = 24 labels per page
        col_width = width / 3
        row_height = height / 8
        x_margin = 20
        y_margin = 20
        
        for idx, ident in enumerate(identifiers):
            col = idx % 3
            row = (idx // 3) % 8
            page = idx // 24
            
            if page > 0 and idx % 24 == 0:
                c.showPage()
            
            x = x_margin + col * col_width
            y = height - y_margin - (row + 1) * row_height
            
            # Generate barcode/QR image
            img_buf = BytesIO()
            if format_type == 'barcode':
                code = barcode.get('code128', ident.identifier_value, writer=ImageWriter())
                code.write(img_buf, options={'write_text': True, 'module_width': 0.3, 'module_height': 10})
            else:
                img = qrcode.make(ident.identifier_value)
                img.save(img_buf, format='PNG')
            img_buf.seek(0)
            
            # Save to temp file for reportlab
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
                tmp.write(img_buf.read())
                tmp_path = tmp.name
            
            # Draw image and text
            label_w = col_width - 20
            label_h = min(60, row_height - 20)
            c.drawImage(tmp_path, x + 10, y, width=label_w, height=label_h)
            c.setFont("Helvetica", 7)
            c.drawString(x + 10, y - 12, ident.identifier_value)
            c.drawString(x + 10, y - 24, f"{ident.item.name_en} ({ident.item.sku})")
            
            # Clean up temp file
            os.unlink(tmp_path)
        
        c.save()
        pdf_buf.seek(0)
        
        response = HttpResponse(pdf_buf.read(), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="bulk_labels_{format_type}.pdf"'
        return response


class StockBalanceView(AuthenticatedMixin, APIView):
    """List current on-hand stock balances per item per warehouse.

    Balances are aggregated by warehouse + item + location, summing quantities across lots.
    Five transaction-type columns (Receipt, Issued, Opening stock, Returned, Damaged) are
    computed from posted transaction history.
    """
    def get(self, request):
        from django.db.models import Sum, Q
        from .models import InventoryBalance, InventoryTransactionLine

        org = org_for(request.user)
        whs = accessible_warehouses(request.user)
        item_filter = request.query_params.get('item_id')
        wh_filter = request.query_params.get('warehouse_id')

        # --- Aggregate balances by (warehouse, item, location) ---
        balance_qs = InventoryBalance.objects.filter(
            organization=org, warehouse__in=whs
        )
        if item_filter:
            balance_qs = balance_qs.filter(item_id=item_filter)
        if wh_filter:
            balance_qs = balance_qs.filter(warehouse_id=wh_filter)

        balances_by_key = {}
        for b in balance_qs.iterator():
            key = (str(b.warehouse.id), str(b.item.id), str(b.location_id) if b.location_id else '')
            if key not in balances_by_key:
                balances_by_key[key] = {
                    'warehouse': b.warehouse,
                    'item': b.item,
                    'location': b.location,
                    'quantity': Decimal('0'),
                    'reserved_quantity': Decimal('0'),
                    'available_quantity': Decimal('0'),
                    'damaged_quantity': Decimal('0'),
                    'unit_cost': Decimal('0'),
                }
            agg = balances_by_key[key]
            if b.inventory_status == 'DAMAGED':
                agg['damaged_quantity'] += b.quantity
            else:
                agg['quantity'] += b.quantity
                agg['reserved_quantity'] += b.reserved_quantity
                agg['available_quantity'] += b.available_quantity
            if b.unit_cost:
                agg['unit_cost'] = b.unit_cost

        # --- Transaction-type aggregates ---
        tx_line_kws = dict(
            transaction__organization=org,
            transaction__warehouse__in=whs,
            transaction__status='POSTED',
        )
        if item_filter:
            tx_line_kws['item_id'] = item_filter
        if wh_filter:
            tx_line_kws['transaction__warehouse_id'] = wh_filter

        tx_type_cols = {
            'RECEIPT': 'receipt',
            'ISSUE': 'issued',
            'OPENING': 'opening',
            'RETURN': 'returned',
            'DAMAGE': 'damaged',
        }
        tx_aggs = {}
        for tx_type, col in tx_type_cols.items():
            agg_qs = InventoryTransactionLine.objects.filter(
                **tx_line_kws, transaction__transaction_type=tx_type
            ).values('transaction__warehouse_id', 'item_id', 'location_id')
            agg_qs = agg_qs.annotate(total=Sum('quantity'))
            for row in agg_qs:
                tkey = (str(row['transaction__warehouse_id']),
                        str(row['item_id']),
                        str(row['location_id']) if row['location_id'] else '')
                if tkey not in tx_aggs:
                    tx_aggs[tkey] = {}
                tx_aggs[tkey][col] = row['total'] or Decimal('0')

        data = []
        for key, agg in balances_by_key.items():
            tx = tx_aggs.get(key, {})
            w = agg['warehouse']; it = agg['item']; loc = agg['location']
            data.append({
                'warehouse': w.code,
                'warehouse_id': str(w.id),
                'warehouse_name': w.name_en,
                'item_id': str(it.id),
                'sku': it.sku,
                'name': it.name_en,
                'category': it.category.name_en if it.category else None,
                'tracking_mode': it.item_type.tracking_mode if it.item_type else None,
                'location': loc.code if loc else None,
                'on_hand': _fmt_qty(agg['quantity']),
                'reserved': _fmt_qty(agg['reserved_quantity']),
                'available': _fmt_qty(agg['available_quantity']),
                'damaged': _fmt_qty(agg['damaged_quantity']),
                'receipt': _fmt_qty(tx.get('receipt', Decimal('0'))),
                'issued': _fmt_qty(tx.get('issued', Decimal('0'))),
                'opening': _fmt_qty(tx.get('opening', Decimal('0'))),
                'returned': _fmt_qty(tx.get('returned', Decimal('0'))),
                'unit_cost': _fmt_qty(agg['unit_cost']),
            })
        data.sort(key=lambda x: (x['warehouse'], x['sku'], x.get('location') or ''))
        return Response(data[:500])


class DSearchView(AuthenticatedMixin, APIView):
    """Detailed cross-warehouse stock search by SKU, item name, or barcode."""
    def get(self, request):
        from django.db.models import Q
        org = org_for(request.user)
        q = str(request.query_params.get('q', '')).strip()
        warehouses = accessible_warehouses(request.user)
        balances = InventoryBalance.objects.filter(
            organization=org, warehouse__in=warehouses
        ).select_related('warehouse', 'item', 'item__item_type', 'item__category', 'location', 'lot')
        if q:
            balances = balances.filter(Q(item__sku__icontains=q) | Q(item__name_en__icontains=q))
        results = []
        for b in balances[:500]:
            results.append({
                'sku': b.item.sku,
                'name': b.item.name_en,
                'item_id': str(b.item.id),
                'warehouse': b.warehouse.code,
                'warehouse_name': b.warehouse.name_en,
                'location': b.location.code if b.location else None,
                'on_hand': str(b.quantity),
                'reserved': str(b.reserved_quantity),
                'available': str(b.available_quantity),
                'unit_cost': str(b.unit_cost),
                'value': str(b.quantity * b.unit_cost),
                'tracking_mode': b.item.item_type.tracking_mode if b.item.item_type else None,
            })
        identifiers = InventoryIdentifier.objects.filter(
            organization=org, is_active=True, is_primary=True
        ).select_related('item', 'inventory_unit', 'inventory_unit__current_location', 'inventory_unit__warehouse')
        if q:
            identifiers = identifiers.filter(identifier_value__icontains=q)
        for ident in identifiers[:200]:
            if ident.inventory_unit:
                u = ident.inventory_unit
                results.append({
                    'sku': u.item.sku,
                    'name': u.item.name_en,
                    'barcode': ident.identifier_value,
                    'warehouse': u.warehouse.code if u.warehouse else None,
                    'warehouse_name': u.warehouse.name_en if u.warehouse else None,
                    'location': u.current_location.code if u.current_location else None,
                    'on_hand': '1' if u.status == 'AVAILABLE' else '0',
                    'reserved': '1' if u.status == 'RESERVED' else '0',
                    'available': '1' if u.status == 'AVAILABLE' else '0',
                    'unit_price': str(u.unit_price),
                    'value': str(u.unit_price),
                    'tracking_mode': u.item.item_type.tracking_mode if u.item.item_type else None,
                })
        return Response({'results': results[:500]})


class ScanResolveView(AuthenticatedMixin, APIView):
    def post(self, request):
        scan_value = request.data.get('scan_value', '').strip()
        if not scan_value:
            return Response({'detail': 'scan_value is required.'}, status=400)
        org = org_for(request.user)
        identifier = InventoryIdentifier.objects.filter(
            organization=org, identifier_value=scan_value, is_active=True
        ).select_related('item', 'inventory_unit', 'inventory_unit__current_location', 'inventory_unit__warehouse', 'inventory_unit__item').first()
        if not identifier:
            return Response({'found': False, 'detail': 'No item or unit found for this scan.'}, status=200)
        result = {'found': True, 'identifier_type': identifier.identifier_type}
        if identifier.inventory_unit:
            unit = identifier.inventory_unit
            loc = unit.current_location
            wh = unit.warehouse or (loc.warehouse if loc else None)
            result['inventory_unit'] = {
                'id': str(unit.id),
                'oid': unit.oid,
                'status': unit.status,
                'quantity': str(unit.quantity),
                'item': unit.item.name_en,
                'sku': unit.item.sku,
                'unit_price': str(unit.unit_price),
                'manufacturing_date': unit.manufacturing_date.isoformat() if unit.manufacturing_date else None,
                'expiry_date': unit.expiry_date.isoformat() if unit.expiry_date else None,
                'location': loc.name_en if loc else None,
                'location_code': loc.code if loc else None,
                'warehouse': wh.code if wh else None,
                'warehouse_name': wh.name_en if wh else None,
                'lot': unit.lot.lot_number if unit.lot else None,
            }
        if identifier.item:
            result['item'] = {
                'id': str(identifier.item.id),
                'sku': identifier.item.sku,
                'name': identifier.item.name_en,
            }
        return Response(result, status=200)


class DropdownOptionsView(AuthenticatedMixin, APIView):
    """Manage configurable dropdown/master-data values via SystemSetting.

    Reads/writes SystemSetting entries with keys like:
      - dropdown.options.location_types
      - dropdown.options.item_tracking_modes
      - dropdown.options.device_types
      - dropdown.options.unit_types
      - dropdown.options.category_types

    Each setting stores a JSON list of {value, label_en, label_bn} dicts.
    """

    DEFAULTS = {
        'location_types': [
            {'value': 'ZONE', 'label_en': 'Zone', 'label_bn': 'জোন'},
            {'value': 'SHED', 'label_en': 'Shed', 'label_bn': 'শেড'},
            {'value': 'SECTION', 'label_en': 'Section', 'label_bn': 'সেকশন'},
            {'value': 'RACK', 'label_en': 'Rack', 'label_bn': 'র্যাক'},
            {'value': 'SHELF', 'label_en': 'Shelf', 'label_bn': 'শেলফ'},
            {'value': 'BIN', 'label_en': 'Bin', 'label_bn': 'বিন'},
        ],
        'item_tracking_modes': [
            {'value': 'BULK', 'label_en': 'Bulk', 'label_bn': 'বালk'},
            {'value': 'LOT', 'label_en': 'Lot', 'label_bn': 'লট'},
            {'value': 'SERIALIZED', 'label_en': 'Serialized', 'label_bn': 'সিরিয়ালড'},
        ],
        'device_types': [
            {'value': 'BARCODE_SCANNER', 'label_en': 'Barcode Scanner', 'label_bn': 'বারকোড স্ক্যানার'},
            {'value': 'RFID_READER', 'label_en': 'RFID Reader', 'label_bn': 'আরএফআইডি রিডার'},
            {'value': 'BLE_GATEWAY', 'label_en': 'BLE Gateway', 'label_bn': 'বিএলই গেটওয়ে'},
            {'value': 'SMART_SHELF', 'label_en': 'Smart Shelf', 'label_bn': 'স্মার্ট শেলফ'},
            {'value': 'IOT_SENSOR', 'label_en': 'IoT Sensor', 'label_bn': 'আইওটি সেন্সর'},
            {'value': 'BARCODE_PRINTER', 'label_en': 'Barcode Printer', 'label_bn': 'বারকোড প্রিন্টার'},
            {'value': 'MOBILE_TERMINAL', 'label_en': 'Mobile Terminal', 'label_bn': 'মোবাইল টার্মিনাল'},
            {'value': 'FIXED_RFID_PORTAL', 'label_en': 'Fixed RFID Portal', 'label_bn': 'ফিক্সড আরএফআইডি পোর্টাল'},
            {'value': 'HANDHELD_RFID_READER', 'label_en': 'Handheld RFID Reader', 'label_bn': 'হ্যান্ডহেল্ড আরএফআইডি রিডার'},
        ],
    }

    def get(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'SETTINGS_VIEW'):
            return Response({'detail': 'Permission denied.'}, status=403)
        all_opts = {}
        org = org_for(request.user)
        for key, default in self.DEFAULTS.items():
            setting = SystemSetting.objects.filter(organization=org, key=f'dropdown.options.{key}', warehouse=None).first()
            if setting and setting.value_json:
                opts = setting.value_json if isinstance(setting.value_json, list) else default
            else:
                opts = default
            all_opts[key] = opts
        # Also return device types from model.TYPES for completeness
        all_opts['device_types'] = list(dict(HardwareDevice.TYPES))
        for key, default in self.DEFAULTS.items():
            if key != 'device_types':
                setting = SystemSetting.objects.filter(organization=org, key=f'dropdown.options.{key}', warehouse=None).first()
                if setting and setting.value_json:
                    all_opts[key] = setting.value_json if isinstance(setting.value_json, list) else default
                else:
                    all_opts[key] = default
        return Response(all_opts)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'SETTINGS_MANAGE'):
            return Response({'detail': 'Permission denied.'}, status=403)
        key = request.data.get('key')
        options = request.data.get('options')
        if not key or not options:
            return Response({'detail': 'key and options are required.'}, status=400)
        if isinstance(options, str):
            try:
                options = json.loads(options)
            except (json.JSONDecodeError, ValueError):
                return Response({'detail': 'options must be valid JSON.'}, status=400)
        if not isinstance(options, list):
            return Response({'detail': 'options must be a list.'}, status=400)
        if key not in self.DEFAULTS:
            return Response({'detail': f'Unknown dropdown key: {key}.'}, status=400)
        obj, _ = SystemSetting.objects.update_or_create(
            organization=org_for(request.user), key=f'dropdown.options.{key}', warehouse=None,
            defaults={'value_json': options}
        )
        audit(request.user, 'CHANGE_DROPDOWN', 'SystemSetting', obj.id, request=request,
               after={'key': key, 'options_count': len(options)})
        return Response({'ok': True, 'key': key, 'count': len(options)})


class BulkBarcodeGenerateView(AuthenticatedMixin, APIView):
    """Generate multiple barcodes for a single item with sequential numbering.

    Each barcode is linked to a unique InventoryUnit (physical trackable item).
    The unit is created in AVAILABLE status and linked to the barcode identifier.

    Request:
      item_id (UUID, required)
      warehouse_id (UUID, required)
      quantity (int, required)
      prefix (str, optional — defaults to first 3 chars of item SKU)
      start_number (int, optional — defaults to 1)
      unit_price (decimal, optional)
      manufacturing_date (date string, optional)
      expiry_date (date string, optional)
      location_id (UUID, optional — sets initial location)
      print_all (bool, optional — if true, returns a combined label sheet URL)
      format (str, optional — 'barcode' or 'qr', defaults to 'barcode')

    Response: {generated, barcodes: [{identifier_value, image_url, id, unit_oid, status}], label_sheet_url (if print_all)}
    """

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'STOCK_IN'):
            return Response({'detail': 'Permission denied.'}, status=403)
        item_id = request.data.get('item_id')
        warehouse_id = request.data.get('warehouse_id')
        quantity = request.data.get('quantity')
        format_type = request.data.get('format', 'barcode')  # 'barcode' or 'qr'
        if format_type not in ('barcode', 'qr'):
            return Response({'detail': 'format must be "barcode" or "qr".'}, status=400)
        if not item_id or not warehouse_id or not quantity:
            return Response({'detail': 'item_id, warehouse_id and quantity are required.'}, status=400)
        try:
            quantity = int(quantity)
        except (ValueError, TypeError):
            return Response({'detail': 'quantity must be an integer.'}, status=400)
        if quantity < 1 or quantity > 1000:
            return Response({'detail': 'quantity must be between 1 and 1000.'}, status=400)
        org = org_for(request.user)
        item = Item.objects.filter(pk=item_id, organization=org).first()
        if not item:
            return Response({'detail': 'Item not found.'}, status=404)
        warehouse = Warehouse.objects.filter(pk=warehouse_id, organization=org).first()
        if not warehouse:
            return Response({'detail': 'Warehouse not found.'}, status=404)
        identifier_type = 'BARCODE' if format_type == 'barcode' else 'QR_CODE'
        prefix = request.data.get('prefix') or (item.sku[:3] if item.sku else 'ITM').upper()
        start_number = int(request.data.get('start_number', 1))
        location_id = request.data.get('location_id')
        location = Location.objects.filter(pk=location_id, warehouse=warehouse).first() if location_id else None
        unit_price = Decimal(str(request.data.get('unit_price', '0')))
        mfg_date = request.data.get('manufacturing_date')
        expiry_date = request.data.get('expiry_date')
        print_all = bool(request.data.get('print_all', False))
        results = []
        with transaction.atomic():
            existing = set(
                InventoryIdentifier.objects.filter(
                    organization=org, identifier_type=identifier_type,
                    identifier_value__startswith=f'{prefix}-', is_active=True
                ).values_list('identifier_value', flat=True)
            )
            # Also check existing InventoryUnit OIDs to avoid unique constraint violation
            existing_oids = set(
                InventoryUnit.objects.filter(
                    organization=org, oid__startswith=f'{prefix}-'
                ).values_list('oid', flat=True)
            )
            existing.update(existing_oids)
            actual_start = start_number
            for i in range(quantity):
                seq = actual_start + i
                identifier_value = f'{prefix}-{seq:05d}'
                while identifier_value in existing:
                    seq += 1
                    identifier_value = f'{prefix}-{seq:05d}'
                if seq >= 99999:
                    break
                unit = InventoryUnit.objects.create(
                    organization=org,
                    item=item,
                    warehouse=warehouse,
                    oid=identifier_value,
                    quantity=Decimal('1'),
                    status='AVAILABLE',
                    condition='GOOD',
                    current_location=location,
                    unit_price=unit_price,
                    manufacturing_date=mfg_date,
                    expiry_date=expiry_date,
                )
                InventoryIdentifier.objects.create(
                    organization=org, item=item, inventory_unit=unit,
                    identifier_type=identifier_type,
                    identifier_value=identifier_value, is_system_generated=True, is_primary=True, is_active=True,
                )
                existing.add(identifier_value)
                image_endpoint = 'barcode' if format_type == 'barcode' else 'qr'
                results.append({
                    'identifier_value': identifier_value,
                    'image_url': f'/api/{image_endpoint}/{identifier_value}/',
                    'id': str(unit.id),
                    'unit_oid': unit.oid,
                    'status': unit.status,
                    'item_name': item.name_en,
                    'sku': item.sku,
                })
        audit(request.user, 'GENERATE_BARCODES', 'InventoryUnit', item.id, request=request,
               after={'item': item.sku, 'item_id': str(item.id), 'item_type': item.item_type.name_en, 'item_type_code': item.item_type.code,
                      'warehouse': warehouse.code, 'warehouse_id': str(warehouse.id), 'count': quantity, 'prefix': prefix,
                      'start_number': start_number, 'format': format_type})
        BarcodeGenerationRecord.objects.create(
            organization=org, warehouse=warehouse, item=item, generated_by=request.user,
            prefix=prefix, start_number=start_number, quantity=quantity,
            format_type=format_type, identifier_type=identifier_type,
            identifier_values=[r['identifier_value'] for r in results],
        )
        response = {'generated': len(results), 'barcodes': results}
        if print_all:
            response['label_sheet_url'] = f'/api/labels/bulk/?item_id={item_id}&warehouse_id={warehouse_id}&prefix={prefix}&start_number={start_number}&count={quantity}&label_format={format_type}'
        return Response(response, status=201)


class BarcodeHistoryView(AuthenticatedMixin, APIView):
    """List past barcode/QR code generation records for the current organization."""
    def get(self, request):
        org = org_for(request.user)
        qs = BarcodeGenerationRecord.objects.filter(organization=org).select_related(
            'item', 'item__item_type', 'warehouse', 'generated_by'
        ).order_by('-created_at')
        return Response([
            {
                'id': str(r.id),
                'created_at': r.created_at,
                'generated_by': r.generated_by.username,
                'generated_by_name': (r.generated_by.first_name + ' ' + r.generated_by.last_name).strip() or r.generated_by.username,
                'item_id': str(r.item.id),
                'item_sku': r.item.sku,
                'item_name': r.item.name_en,
                'item_type': r.item.item_type.name_en,
                'item_type_code': r.item.item_type.code,
                'tracking_mode': r.item.item_type.tracking_mode,
                'warehouse_id': str(r.warehouse.id),
                'warehouse_code': r.warehouse.code,
                'warehouse_name': r.warehouse.name_en,
                'prefix': r.prefix,
                'start_number': r.start_number,
                'quantity': r.quantity,
                'format': r.format_type,
                'identifier_type': r.identifier_type,
                'identifier_values': r.identifier_values,
                'first_identifier': r.identifier_values[0] if r.identifier_values else '',
            }
            for r in qs
        ])


class MassStockView(AuthenticatedMixin, APIView):
    def post(self, request):
        operation = request.data.get('operation')
        warehouse_id = request.data.get('warehouse_id')
        scans = request.data.get('scans', [])
        if not operation or not warehouse_id:
            return Response({'detail': 'operation and warehouse_id are required.'}, status=400)
        if not isinstance(scans, list) or len(scans) < 1:
            return Response({'detail': 'scans must be a non-empty list.'}, status=400)
        org = org_for(request.user)
        warehouse = Warehouse.objects.filter(pk=warehouse_id, organization=org).first()
        if not warehouse:
            return Response({'detail': 'Warehouse not found.'}, status=404)
        if not is_super_admin(request.user) and not has_permission(request.user, 'STOCK_IN' if operation in {'RECEIPT','OPENING','RETURN'} else 'STOCK_OUT', warehouse):
            return Response({'detail': 'Permission denied.'}, status=403)
        results = []
        tx_numbers = []
        seen_scans = set()
        for scan in scans:
            value = str(scan.get('scan_value', '')).strip()
            quantity = Decimal(str(scan.get('quantity', '1')))
            unit_cost = Decimal(str(scan.get('unit_cost', '0')))
            is_duplicate = value in seen_scans
            seen_scans.add(value)
            identifier = InventoryIdentifier.objects.filter(
                organization=org, identifier_value=value, is_active=True
            ).select_related('item', 'inventory_unit').first()
            if not identifier:
                results.append({'scan_value': value, 'status': 'ERROR', 'detail': 'Unknown scan value.'})
                continue
            if is_duplicate:
                results.append({'scan_value': value, 'status': 'DUPLICATE', 'detail': 'Scan already processed in this batch.'})
                continue
            if not unit_cost and identifier.inventory_unit and identifier.inventory_unit.unit_price:
                unit_cost = identifier.inventory_unit.unit_price
            item = identifier.inventory_unit.item if identifier.inventory_unit else identifier.item
            try:
                tx = post_stock_transaction(
                    user=request.user, warehouse=warehouse, operation=operation, item=item,
                    quantity=quantity, unit_cost=unit_cost, note=f'Bulk scan: {value}', request=request,
                    inventory_unit=identifier.inventory_unit if identifier.inventory_unit else None,
                    location=identifier.inventory_unit.current_location if identifier.inventory_unit else None,
                )
                tx_numbers.append(tx.number)
                unit_status = identifier.inventory_unit.status if identifier.inventory_unit else None
                results.append({'scan_value': value, 'status': 'OK', 'transaction': tx.number, 'unit_status': unit_status})
            except ValueError as exc:
                results.append({'scan_value': value, 'status': 'ERROR', 'detail': str(exc)})
        return Response({'operation': operation, 'transactions': tx_numbers, 'results': results}, status=201)


class RequisitionView(AuthenticatedMixin, APIView):
    def get(self, request):
        qs = Requisition.objects.filter(warehouse__in=accessible_warehouses(request.user)).prefetch_related('lines__item').order_by('-created_at')[:300]
        return Response(RequisitionSerializer(qs, many=True).data)

    def post(self, request):
        ser = RequisitionCreateSerializer(data=request.data); ser.is_valid(raise_exception=True)
        warehouse = Warehouse.objects.filter(pk=ser.validated_data['warehouse_id']).first()
        if not warehouse or not has_permission(request.user, 'REQUISITION_CREATE', warehouse):
            return Response({'detail':'Permission denied.'}, status=403)
        with transaction.atomic():
            req = Requisition.objects.create(
                organization=org_for(request.user), number=next_number('REQ', Requisition), warehouse=warehouse,
                requester=request.user, purpose=ser.validated_data.get('purpose',''), required_date=ser.validated_data.get('required_date'),
                status='SUBMITTED'
            )
            for line in ser.validated_data['lines']:
                item = Item.objects.filter(pk=line.get('item_id'), organization=org_for(request.user)).first()
                qty = Decimal(str(line.get('quantity', 0)))
                if not item or qty <= 0:
                    raise ValueError('Invalid requisition line.')
                RequisitionLine.objects.create(requisition=req, item=item, requested_quantity=qty)
            req.status = 'PENDING_APPROVAL'; req.save(update_fields=['status','updated_at'])
            audit(request.user, 'CREATE', 'Requisition', req.id, request=request, after={'number': req.number})
        return Response(RequisitionSerializer(req).data, status=201)


class RequisitionActionView(AuthenticatedMixin, APIView):
    @transaction.atomic
    def post(self, request, pk, action):
        req = Requisition.objects.filter(pk=pk, warehouse__in=accessible_warehouses(request.user)).first()
        if not req:
            return Response({'detail':'Requisition not found.'}, status=404)
        action = action.upper()
        if action == 'APPROVE':
            if not has_permission(request.user, 'REQUISITION_APPROVE', req.warehouse):
                return Response({'detail':'Permission denied.'}, status=403)
            for line in req.lines.select_related('item'):
                reserve_requisition_line(line, request.user, req.warehouse)
            req.status = 'APPROVED'
        elif action == 'REJECT':
            if not has_permission(request.user, 'REQUISITION_APPROVE', req.warehouse):
                return Response({'detail':'Permission denied.'}, status=403)
            req.status = 'REJECTED'
        elif action == 'CANCEL':
            if req.requester_id != request.user.id and not has_permission(request.user, 'REQUISITION_APPROVE', req.warehouse):
                return Response({'detail':'Permission denied.'}, status=403)
            req.status = 'CANCELLED'
        else:
            return Response({'detail':'Unsupported action.'}, status=400)
        req.save(update_fields=['status','updated_at'])
        ApprovalAction.objects.create(requisition=req, actor=request.user, action=action, comment=request.data.get('comment',''))
        audit(request.user, action, 'Requisition', req.id, request=request)
        return Response(RequisitionSerializer(req).data)


class RequisitionIssueView(AuthenticatedMixin, APIView):
    def post(self, request, pk):
        req = Requisition.objects.filter(pk=pk, warehouse__in=accessible_warehouses(request.user)).prefetch_related('lines').first()
        if not req:
            return Response({'detail':'Requisition not found.'}, status=404)
        if not has_permission(request.user, 'STOCK_OUT', req.warehouse):
            return Response({'detail':'Permission denied.'}, status=403)
        line_results = []
        for line in req.lines.select_related('item'):
            remaining = line.approved_quantity - line.issued_quantity
            if remaining <= 0:
                continue
            qty = min(remaining, Decimal(str(request.data.get('quantity', remaining))))
            tx = post_stock_transaction(user=request.user, warehouse=req.warehouse, operation='ISSUE', item=line.item,
                                        quantity=qty, request=request)
            from .services import consume_reservation
            consume_reservation(line, qty)
            line.issued_quantity += qty
            line.save(update_fields=['issued_quantity','updated_at'])
            line_results.append({'line': str(line.id), 'issued': str(qty), 'transaction': tx.number})
        total_remaining = sum((l.approved_quantity-l.issued_quantity for l in req.lines.all()), Decimal('0'))
        req.status = 'COMPLETED' if total_remaining <= 0 else 'PARTIALLY_ISSUED'
        req.save(update_fields=['status','updated_at'])
        return Response({'requisition': RequisitionSerializer(req).data, 'issues': line_results})


class TransferView(AuthenticatedMixin, APIView):
    def get(self, request):
        qs = StockTransfer.objects.filter(source_warehouse__in=accessible_warehouses(request.user)).select_related('source_warehouse','destination_warehouse','requested_by').prefetch_related('lines__item').order_by('-created_at')
        return Response(TransferSerializer(qs, many=True).data)

    def post(self, request):
        ser = TransferCreateSerializer(data=request.data); ser.is_valid(raise_exception=True)
        src = Warehouse.objects.filter(pk=ser.validated_data['source_warehouse_id']).first()
        dst = Warehouse.objects.filter(pk=ser.validated_data['destination_warehouse_id']).first()
        if not src or not dst or src.id == dst.id:
            return Response({'detail':'Valid different source/destination warehouses are required.'}, status=400)
        if not has_permission(request.user, 'TRANSFER_CREATE', src):
            return Response({'detail':'Permission denied.'}, status=403)
        with transaction.atomic():
            tr = StockTransfer.objects.create(
                organization=org_for(request.user), number=next_number('TRF', StockTransfer), source_warehouse=src,
                destination_warehouse=dst, requested_by=request.user, note=ser.validated_data.get('note',''), status='PENDING_APPROVAL'
            )
            for line in ser.validated_data['lines']:
                item = Item.objects.filter(pk=line.get('item_id'), organization=org_for(request.user)).first()
                qty = Decimal(str(line.get('quantity',0)))
                if not item or qty <= 0: raise ValueError('Invalid transfer line.')
                StockTransferLine.objects.create(transfer=tr, item=item, quantity=qty)
        return Response(TransferSerializer(tr).data, status=201)


class TransferActionView(AuthenticatedMixin, APIView):
    def post(self, request, pk, action):
        tr = StockTransfer.objects.filter(pk=pk, source_warehouse__in=accessible_warehouses(request.user)).prefetch_related('lines__item').first()
        if not tr:
            return Response({'detail':'Transfer not found.'}, status=404)
        action = action.upper()
        if action == 'APPROVE':
            if not has_permission(request.user,'TRANSFER_APPROVE',tr.source_warehouse): return Response({'detail':'Permission denied.'},status=403)
            tr.status = 'APPROVED'
        elif action == 'DISPATCH':
            if not has_permission(request.user,'STOCK_OUT',tr.source_warehouse): return Response({'detail':'Permission denied.'},status=403)
            for line in tr.lines.select_related('item'):
                tx = post_stock_transaction(user=request.user, warehouse=tr.source_warehouse, operation='ISSUE', item=line.item,
                                            quantity=line.quantity, request=request)
                line.shipped_quantity = line.quantity; line.save(update_fields=['shipped_quantity','updated_at'])
                InventoryInTransit.objects.create(transfer=tr, transfer_line=line, item=line.item, lot=line.lot, quantity=line.quantity)
            tr.status='IN_TRANSIT'; tr.dispatched_at=timezone.now()
        elif action == 'RECEIVE':
            if not has_permission(request.user,'TRANSFER_RECEIVE',tr.destination_warehouse): return Response({'detail':'Permission denied.'},status=403)
            for line in tr.lines.select_related('item'):
                remaining = line.shipped_quantity - line.received_quantity
                if remaining > 0:
                    post_stock_transaction(user=request.user, warehouse=tr.destination_warehouse, operation='RECEIPT', item=line.item,
                                           quantity=remaining, request=request)
                    line.received_quantity += remaining; line.save(update_fields=['received_quantity','updated_at'])
            tr.status='RECEIVED'; tr.received_at=timezone.now()
            tr.in_transit_items.update(status='RECEIVED', received_at=timezone.now())
        elif action == 'CANCEL':
            if not has_permission(request.user,'TRANSFER_APPROVE',tr.source_warehouse): return Response({'detail':'Permission denied.'},status=403)
            tr.status='CANCELLED'
        else:
            return Response({'detail':'Unsupported action.'},status=400)
        tr.save(update_fields=['status','dispatched_at','received_at','updated_at'])
        audit(request.user, action, 'StockTransfer', tr.id, request=request)
        return Response(TransferSerializer(tr).data)


class AuditView(AuthenticatedMixin, APIView):
    def get(self, request):
        qs = StockAudit.objects.filter(warehouse__in=accessible_warehouses(request.user)).order_by('-created_at')
        return Response(AuditSerializer(qs, many=True).data)

    def post(self, request):
        ser = AuditCreateSerializer(data=request.data); ser.is_valid(raise_exception=True)
        warehouse = Warehouse.objects.filter(pk=ser.validated_data['warehouse_id']).first()
        if not warehouse or not has_permission(request.user,'AUDIT_CREATE',warehouse): return Response({'detail':'Permission denied.'},status=403)
        loc = Location.objects.filter(pk=ser.validated_data.get('location_id')).first() if ser.validated_data.get('location_id') else None
        with transaction.atomic():
            audit_obj = StockAudit.objects.create(organization=org_for(request.user), number=next_number('AUD', StockAudit), warehouse=warehouse,
                                                   location=loc, initiated_by=request.user, status='ASSIGNED')
            qs = InventoryBalance.objects.filter(warehouse=warehouse)
            if loc: qs = qs.filter(location=loc)
            for bal in qs.select_related('item','lot','location'):
                StockAuditLine.objects.create(audit=audit_obj, item=bal.item, lot=bal.lot, location=bal.location,
                                              expected_quantity=bal.quantity, counted_quantity=bal.quantity, variance_quantity=0)
            for uid in ser.validated_data['auditor_ids']:
                user = User.objects.filter(pk=uid, organization_memberships__organization=org_for(request.user)).first()
                if user:
                    StockAuditAssignment.objects.create(audit=audit_obj,user=user,assigned_by=request.user)
        return Response(AuditSerializer(audit_obj).data,status=201)


class AuditActionView(AuthenticatedMixin, APIView):
    def post(self, request, pk, action):
        obj = StockAudit.objects.filter(pk=pk, warehouse__in=accessible_warehouses(request.user)).first()
        if not obj: return Response({'detail':'Audit not found.'},status=404)
        action = action.upper()
        if action == 'START':
            if not has_permission(request.user,'AUDIT_PERFORM',obj.warehouse): return Response({'detail':'Permission denied.'},status=403)
            obj.status='IN_PROGRESS'; obj.started_at=timezone.now()
        elif action == 'SUBMIT':
            if not has_permission(request.user,'AUDIT_PERFORM',obj.warehouse): return Response({'detail':'Permission denied.'},status=403)
            for line in obj.lines.all():
                line.counted_quantity = Decimal(str(request.data.get('counted', line.counted_quantity))) if request.data.get('counted') is not None else line.counted_quantity
                line.variance_quantity = line.counted_quantity - line.expected_quantity
                line.save(update_fields=['counted_quantity','variance_quantity','updated_at'])
            obj.status='SUBMITTED'; obj.submitted_at=timezone.now()
        elif action == 'APPROVE':
            if not has_permission(request.user,'AUDIT_APPROVE',obj.warehouse): return Response({'detail':'Permission denied.'},status=403)
            obj.status='APPROVED'; obj.approved_at=timezone.now()
            for line in obj.lines.all():
                if line.variance_quantity:
                    post_stock_transaction(user=request.user, warehouse=obj.warehouse, operation='RECEIPT' if line.variance_quantity > 0 else 'ISSUE', item=line.item,
                                           quantity=abs(line.variance_quantity), location=line.location, unit_cost=0, request=request)
        elif action == 'REJECT':
            if not has_permission(request.user,'AUDIT_APPROVE',obj.warehouse): return Response({'detail':'Permission denied.'},status=403)
            obj.status='REJECTED'
        else:
            return Response({'detail':'Unsupported action.'},status=400)
        obj.save(update_fields=['status','started_at','submitted_at','approved_at','updated_at'])
        return Response(AuditSerializer(obj).data)


class ReorderView(AuthenticatedMixin, APIView):
    def get(self, request):
        qs = ItemWarehousePolicy.objects.filter(warehouse__in=accessible_warehouses(request.user)).select_related('item','warehouse')
        return Response([
            {'id': str(p.id), 'item': p.item.name_en, 'sku': p.item.sku, 'warehouse': p.warehouse.name_en,
             'reorder_point': str(p.reorder_point), 'maximum_stock': str(p.maximum_stock or ''),
             'reorder_quantity': str(p.reorder_quantity or ''), 'safety_stock': str(p.safety_stock or '')}
            for p in qs
        ])

    def post(self, request):
        item_id = request.data.get('item_id')
        warehouse_id = request.data.get('warehouse_id')
        if not item_id or not warehouse_id:
            return Response({'detail': 'item_id and warehouse_id are required.'}, status=400)
        item = Item.objects.filter(pk=item_id, organization=org_for(request.user)).first()
        warehouse = Warehouse.objects.filter(pk=warehouse_id, organization=org_for(request.user)).first()
        if not item or not warehouse or not has_permission(request.user,'SETTINGS_MANAGE',warehouse):
            return Response({'detail':'Permission denied.'}, status=403)
        obj, _ = ItemWarehousePolicy.objects.update_or_create(
            item=item, warehouse=warehouse,
            defaults={
                'organization': org_for(request.user),
                'reorder_point': Decimal(str(request.data.get('reorder_point',0))),
                'maximum_stock': Decimal(str(request.data['maximum_stock'])) if request.data.get('maximum_stock') else None,
                'reorder_quantity': Decimal(str(request.data['reorder_quantity'])) if request.data.get('reorder_quantity') else None,
                'safety_stock': Decimal(str(request.data['safety_stock'])) if request.data.get('safety_stock') else None,
            }
        )
        return Response({'id':str(obj.id),'ok':True})


class PutawayRecommendationsView(AuthenticatedMixin, APIView):
    def post(self, request):
        item_id = request.data.get('item_id')
        warehouse_id = request.data.get('warehouse_id')
        quantity = Decimal(str(request.data.get('quantity', '1')))
        org = org_for(request.user)
        item = Item.objects.filter(pk=item_id, organization=org).first()
        warehouse = Warehouse.objects.filter(pk=warehouse_id).first()
        if not item or not warehouse:
            return Response({'detail':'Valid item and warehouse are required.'}, status=400)
        if warehouse.organization_id != org.id:
            return Response({'detail':'Permission denied.'}, status=403)
        # Recommend: prefer SHELF/SLOT locations with capacity, avoid full locations
        locations = Location.objects.filter(warehouse=warehouse, location_type__in=['SHELF','SLOT','BIN']).order_by('location_type','code')
        recommendations = []
        remaining = quantity
        for loc in locations:
            if remaining <= 0:
                break
            current = InventoryBalance.objects.filter(warehouse=warehouse, location=loc, item=item).aggregate(total=Sum('quantity'))['total'] or Decimal('0')
            capacity = loc.capacity_quantity or Decimal('999999')
            available_cap = capacity - current
            if available_cap > 0:
                put_qty = min(remaining, available_cap)
                recommendations.append({
                    'location_id': str(loc.id), 'location_code': loc.code, 'location_name': loc.name_en,
                    'location_type': loc.location_type, 'recommended_quantity': str(put_qty),
                    'current_quantity': str(current), 'capacity': str(capacity)
                })
                remaining -= put_qty
        if remaining > 0:
            recommendations.append({
                'location_id': None, 'location_code': 'UNASSIGNED', 'location_name': 'No capacity — create new location',
                'location_type': 'ZONE', 'recommended_quantity': str(remaining),
                'current_quantity': '0', 'capacity': '0'
            })
        audit(request.user, 'PUTAWAY_RECOMMEND', 'Item', item.id, request=request,
              after={'warehouse': str(warehouse.id), 'quantity': str(quantity), 'locations': len(recommendations)})
        return Response({'item': item.name_en, 'sku': item.sku, 'warehouse': warehouse.name_en,
                         'quantity': str(quantity), 'recommendations': recommendations})


class NotificationView(AuthenticatedMixin, APIView):
    def get(self, request):
        return Response(NotificationSerializer(Notification.objects.filter(user=request.user).order_by('-created_at')[:200], many=True).data)

    def patch(self, request, pk):
        n = Notification.objects.filter(pk=pk, user=request.user).first()
        if not n: return Response({'detail':'Notification not found.'},status=404)
        n.is_read = True; n.read_at = timezone.now(); n.save(update_fields=['is_read','read_at','updated_at'])
        return Response(NotificationSerializer(n).data)


class AuditLogView(AuthenticatedMixin, APIView):
    def get(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user,'AUDIT_VIEW'):
            return Response({'detail':'Permission denied.'},status=403)
        logs = AuditLog.objects.filter(organization=org_for(request.user)).select_related('actor').order_by('-occurred_at')[:1000]
        return Response(AuditLogSerializer(logs, many=True).data)


class LoginHistoryView(AuthenticatedMixin, APIView):
    def get(self, request):
        if is_super_admin(request.user) or has_permission(request.user,'USER_VIEW'):
            qs = LoginSession.objects.filter(user__organization_memberships__organization=org_for(request.user)).select_related('user')
        else:
            qs = LoginSession.objects.filter(user=request.user)
        return Response([
            {'id':str(x.id),'user_id':x.user_id,'user':x.user.username,'login_at':x.login_at,'logout_at':x.logout_at,'ip_address':x.ip_address,
'device_type':x.device_type,'browser':x.browser,'operating_system':x.operating_system,'city':x.city,'region':x.region,
              'country':x.country,'location_source':x.location_source,'status':x.status,'forced_logout':x.forced_logout}
            for x in qs.order_by('-login_at')[:1000]
        ])


class ForceLogoutView(AuthenticatedMixin, APIView):
    def post(self, request, pk=None):
        if pk is None:
            return Response({'detail':'User id required.'},status=400)
        if not is_super_admin(request.user) and not has_permission(request.user,'USER_EDIT'):
            return Response({'detail':'Permission denied.'},status=403)
        target = User.objects.filter(pk=pk).first()
        if not target: return Response({'detail':'User not found.'},status=404)
        LoginSession.objects.filter(user=target,status='ACTIVE').update(status='FORCED_LOGOUT',forced_logout=True,forced_logout_at=timezone.now(),logout_at=timezone.now())
        return Response({'ok':True})


class DashboardView(AuthenticatedMixin, APIView):
    def get(self, request):
        warehouses = accessible_warehouses(request.user)
        balances = InventoryBalance.objects.filter(warehouse__in=warehouses).select_related('item','warehouse','lot')
        total = sum((x.quantity for x in balances), Decimal('0'))
        reserved = sum((x.reserved_quantity for x in balances), Decimal('0'))
        available = total - reserved
        value = sum((x.quantity * x.unit_cost for x in balances), Decimal('0'))
        by_wh = {}
        by_category = {}
        for b in balances:
            by_wh[b.warehouse.name_en] = by_wh.get(b.warehouse.name_en, Decimal('0')) + b.quantity
            by_category[b.item.category.name_en] = by_category.get(b.item.category.name_en, Decimal('0')) + b.quantity
        reorder_items = []
        for p in ItemWarehousePolicy.objects.filter(warehouse__in=warehouses).select_related('item','warehouse'):
            qty = sum((b.available_quantity for b in balances.filter(item=p.item, warehouse=p.warehouse)), Decimal('0'))
            if qty <= p.reorder_point:
                reorder_items.append({'item':p.item.name_en,'warehouse':p.warehouse.name_en,'quantity':str(qty),'reorder_point':str(p.reorder_point)})

        date_range = request.query_params.get('date_range', 'all')
        start = None; end = timezone.now()
        if date_range == 'today':
            start = timezone.now() - timedelta(hours=24)
        elif date_range == 'week':
            start = timezone.now() - timedelta(days=7)
        elif date_range == 'month':
            start = timezone.now() - timedelta(days=30)
        elif date_range == 'past_month':
            start = timezone.now() - timedelta(days=60)
        elif date_range == 'year':
            start = timezone.now() - timedelta(days=365)
        sd = request.query_params.get('start_date'); ed = request.query_params.get('end_date')
        if sd: start = sd; end = None
        if ed: end = ed
        if not start and not ed and date_range == 'all':
            start = timezone.now() - timedelta(days=180)

        txs = InventoryTransaction.objects.filter(warehouse__in=warehouses, status='POSTED')
        if start: txs = txs.filter(created_at__gte=start)
        if end: txs = txs.filter(created_at__lte=end)

        total_issued = InventoryTransactionLine.objects.filter(transaction__in=txs, transaction__transaction_type='ISSUE').aggregate(total=Sum('quantity'))['total'] or Decimal('0')
        total_transfers = InventoryTransactionLine.objects.filter(transaction__in=txs, transaction__transaction_type__in=['TRANSFER_DISPATCH','TRANSFER_RECEIVE']).aggregate(total=Sum('quantity'))['total'] or Decimal('0')
        total_receipts = InventoryTransactionLine.objects.filter(transaction__in=txs, transaction__transaction_type='RECEIPT').aggregate(total=Sum('quantity'))['total'] or Decimal('0')

        daily = txs.annotate(date=TruncDate('created_at')).values('date').annotate(count=Count('id')).order_by('date')
        daily_transactions = {str(d['date']): d['count'] for d in daily}

        by_type = txs.values('transaction_type').annotate(count=Count('id'))
        transactions_by_type = {d['transaction_type']: d['count'] for d in by_type}

        tx_values = txs.values('created_at','transaction_type')
        monthly = {}
        for tx in tx_values:
            key = tx['created_at'].strftime('%Y-%m')
            monthly[key] = monthly.get(key, 0) + 1

        return Response({
            'total_quantity':str(total), 'reserved_quantity':str(reserved), 'available_quantity':str(available),
            'stock_value':str(value), 'item_types': balances.values('item_id').distinct().count(),
            'warehouses': warehouses.count(), 'items_in_reorder':len(reorder_items), 'reorder_items':reorder_items,
            'total_issued':str(total_issued), 'total_transfers':str(total_transfers), 'total_receipts':str(total_receipts),
            'stock_by_warehouse':{k:str(v) for k,v in by_wh.items()}, 'stock_by_category':{k:str(v) for k,v in by_category.items()},
            'monthly_transactions':monthly, 'daily_transactions':daily_transactions, 'transactions_by_type':transactions_by_type,
            'date_range':date_range,
        })


def _inventory_report_data(request, filters=None):
    filters = filters or {}
    qs = InventoryBalance.objects.filter(warehouse__in=accessible_warehouses(request.user)).select_related('item','warehouse','location','lot')
    if filters.get('warehouse_id'):
        qs = qs.filter(warehouse_id=filters['warehouse_id'])
    if filters.get('item_id'):
        qs = qs.filter(item_id=filters['item_id'])
    if filters.get('category_id'):
        qs = qs.filter(item__category_id=filters['category_id'])
    rows = []
    for b in qs.order_by('warehouse__code','item__sku','location__code'):
        rows.append([
            b.item.sku, b.item.name_en, b.item.category.name_en, b.warehouse.name_en,
            b.location.name_en if b.location else 'Unassigned', b.lot.lot_number if b.lot else '',
            str(int(b.quantity)), str(int(b.reserved_quantity)), str(int(b.available_quantity)), str(int(b.unit_cost)), str(int(b.quantity*b.unit_cost)),
        ])
    return rows


class ReportView(AuthenticatedMixin, APIView):
    column_headers = ['SKU','Item','Category','Warehouse','Location','Lot','Quantity','Reserved','Available','Unit Cost','Total Value']
    def get(self, request):
        rows = _inventory_report_data(request, dict(request.query_params.items()))
        return Response({'columns':self.column_headers,'rows':rows})

    def post(self, request):
        fmt = str(request.data.get('format','csv')).lower()
        columns = request.data.get('columns') or self.column_headers
        rows = _inventory_report_data(request, request.data.get('filters') or {})
        ReportExecution.objects.create(
            organization=org_for(request.user),
            report_definition=None,
            requested_by=request.user,
            filters_json=request.data.get('filters') or {},
            columns_json=columns,
            warehouse_scope_json=[str(w.id) for w in accessible_warehouses(request.user)],
            format=fmt,
            status='COMPLETED'
        )
        audit(request.user, 'REPORT_EXECUTE', 'ReportExecution', None, request=request, after={'format': fmt, 'columns': list(columns), 'row_count': str(len(rows))})
        indices = [self.column_headers.index(c) for c in columns if c in self.column_headers]
        use_headers = [self.column_headers[i] for i in indices]
        use_rows = [[row[i] for i in indices] for row in rows]
        if fmt == 'csv':
            resp = HttpResponse(content_type='text/csv')
            resp['Content-Disposition'] = 'attachment; filename="inventory-report.csv"'
            writer = csv.writer(resp); writer.writerow(use_headers); writer.writerows(use_rows); return resp
        if fmt == 'xlsx':
            wb = Workbook(); ws = wb.active; ws.title = 'Inventory'; ws.append(use_headers)
            for row in use_rows: ws.append(row)
            buf = io.BytesIO(); wb.save(buf); buf.seek(0)
            resp = HttpResponse(buf.read(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            resp['Content-Disposition'] = 'attachment; filename="inventory-report.xlsx"'; return resp
        if fmt == 'pdf':
            buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=landscape(A4)); width, height = landscape(A4)
            y = height - 35; c.setFont('Helvetica-Bold', 9); c.drawString(30, y, 'Smart Inventory Report'); y -= 20
            c.setFont('Helvetica', 7)
            for h in use_headers[:12]:
                c.drawString(30 + use_headers.index(h)*65, y, h[:10])
            y -= 14
            for row in use_rows:
                for idx, val in enumerate(row[:12]): c.drawString(30 + idx*65, y, str(val)[:10])
                y -= 12
                if y < 35:
                    c.showPage(); y = height - 35; c.setFont('Helvetica', 7)
            c.save(); buf.seek(0)
            resp = HttpResponse(buf.read(), content_type='application/pdf')
            resp['Content-Disposition'] = 'attachment; filename="inventory-report.pdf"'; return resp
        return Response({'detail':'Unsupported format'}, status=400)


class SettingsView(AuthenticatedMixin, APIView):
    def get(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user,'SETTINGS_VIEW'):
            return Response({'detail':'Permission denied.'},status=403)
        rows = SystemSetting.objects.filter(organization=org_for(request.user), warehouse__isnull=True).order_by('key')
        return Response([{'key':r.key,'value':None if r.is_sensitive else r.value_json,'sensitive':r.is_sensitive} for r in rows])

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user,'SETTINGS_MANAGE'):
            return Response({'detail':'Permission denied.'},status=403)
        key = request.data.get('key'); value = request.data.get('value')
        if not key: return Response({'detail':'key is required.'},status=400)
        obj, _ = SystemSetting.objects.update_or_create(organization=org_for(request.user), key=key, warehouse=None,
                                                         defaults={'value_json':value})
        audit(request.user,'CHANGE_SETTING','SystemSetting',obj.id,request=request,after={'key':key})
        return Response({'ok':True})


class EmailConfigView(AuthenticatedMixin, APIView):
    def get(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user,'SETTINGS_VIEW'):
            return Response({'detail':'Permission denied.'},status=403)
        obj = EmailConfiguration.objects.filter(organization=org_for(request.user)).first()
        if not obj: return Response({})
        return Response({'smtp_host':obj.smtp_host,'smtp_port':obj.smtp_port,'security_mode':obj.security_mode,'username':obj.username,
                         'from_email':obj.from_email,'from_name':obj.from_name,'reply_to':obj.reply_to,'timeout_seconds':obj.timeout_seconds,'is_enabled':obj.is_enabled})

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user,'SETTINGS_MANAGE'):
            return Response({'detail':'Permission denied.'},status=403)
        obj, _ = EmailConfiguration.objects.update_or_create(organization=org_for(request.user), defaults={
            'smtp_host':request.data.get('smtp_host',''),'smtp_port':int(request.data.get('smtp_port',587)),
            'security_mode':request.data.get('security_mode','TLS'),'username':request.data.get('username',''),
            'encrypted_password':encrypt_secret(request.data.get('password','')),'from_email':request.data.get('from_email',''),
            'from_name':request.data.get('from_name',''),'reply_to':request.data.get('reply_to',''),
            'timeout_seconds':int(request.data.get('timeout_seconds',15)),'is_enabled':bool(request.data.get('is_enabled',False))
        })
        audit(request.user,'CHANGE_EMAIL_CONFIG','EmailConfiguration',obj.id,request=request)
        return Response({'ok':True})


class MonthlySnapshotView(AuthenticatedMixin, APIView):
    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user,'REPORT_EXPORT'):
            return Response({'detail':'Permission denied.'},status=403)
        snap_month = date.today().replace(day=1)
        snap, created = InventoryMonthlySnapshot.objects.get_or_create(organization=org_for(request.user), snapshot_month=snap_month)
        if not created and snap.status == 'FINAL':
            return Response({'detail':'Snapshot already exists for this month.'},status=409)
        InventoryMonthlySnapshotLine.objects.filter(snapshot=snap).delete()
        qs = InventoryBalance.objects.filter(warehouse__in=accessible_warehouses(request.user)).select_related('item','warehouse','location','lot')
        for b in qs:
            InventoryMonthlySnapshotLine.objects.create(snapshot=snap, warehouse=b.warehouse, location=b.location, item=b.item, lot=b.lot,
                                                        inventory_status=b.inventory_status, quantity=b.quantity,
                                                        reserved_quantity=b.reserved_quantity, available_quantity=b.available_quantity,
                                                        unit_cost=b.unit_cost, total_value=b.quantity*b.unit_cost)
        snap.status='FINAL'; snap.save(update_fields=['status','updated_at'])
        return Response({'id':str(snap.id),'snapshot_month':snap.snapshot_month,'lines':snap.lines.count(),'status':snap.status})


class HardwareDeviceView(AuthenticatedMixin, APIView):
    def get(self, request):
        return Response(list(HardwareDevice.objects.filter(organization=org_for(request.user)).values('id','name','device_type','manufacturer','model','serial_number','warehouse_id','location_id','status','last_seen_at')))

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user,'SETTINGS_MANAGE'):
            return Response({'detail':'Permission denied.'},status=403)
        data=request.data.copy(); data['organization_id']=str(org_for(request.user).id)
        obj=HardwareDevice.objects.create(**{k:v for k,v in data.items() if k in {
            'organization_id','name','device_type','manufacturer','model','serial_number','device_identifier','warehouse_id','location_id','connection_type','configuration','status'
        }})
        return Response({'id':str(obj.id),'name':obj.name,'device_type':obj.device_type},status=201)


class HardwareEventView(AuthenticatedMixin, APIView):
    def post(self, request):
        device = HardwareDevice.objects.filter(pk=request.data.get('device_id'),organization=org_for(request.user)).first()
        if not device: return Response({'detail':'Device not found.'},status=404)
        if device.device_type != 'RFID_READER' and not is_super_admin(request.user):
            pass  # allow any device type to post events
        # Duplicate event handling: check for recent identical events from same device
        event_time = request.data.get('event_time')
        if event_time:
            from datetime import timedelta as _td
            existing = HardwareEvent.objects.filter(
                device=device, identifier_type=request.data.get('identifier_type',''),
                identifier_value=request.data.get('identifier_value',''),
                event_time__gte=timezone.now() - _td(minutes=1)
            ).first()
            if existing:
                return Response({'id':str(existing.id),'status':existing.processing_status,'duplicate':True},status=200)
        event = HardwareEvent.objects.create(
            organization=org_for(request.user), device=device, event_type=request.data.get('event_type','DETECTED'),
            identifier_type=request.data.get('identifier_type',''), identifier_value=request.data.get('identifier_value',''),
            warehouse_id=request.data.get('warehouse_id') or device.warehouse_id, location_id=request.data.get('location_id') or device.location_id,
            event_time=timezone.now(), signal_strength=request.data.get('signal_strength'), confidence_score=request.data.get('confidence_score'),
            payload_json=request.data.get('payload_json') or request.data.get('payload') or {}, processing_status='RECEIVED'
        )
        device.last_seen_at=timezone.now(); device.save(update_fields=['last_seen_at','updated_at'])
        if event.identifier_value:
            ident = InventoryIdentifier.objects.filter(organization=org_for(request.user), identifier_type=event.identifier_type,
                                                         identifier_value=event.identifier_value, is_active=True).select_related('inventory_unit').first()
            if ident and ident.inventory_unit and event.location_id:
                unit=ident.inventory_unit
                unit.last_detected_location_id=event.location_id; unit.last_detected_at=event.event_time
                unit.last_detection_source=device.device_type
                unit.detection_confidence=event.confidence_score
                unit.save(update_fields=['last_detected_location','last_detected_at','last_detection_source','detection_confidence','updated_at'])
                # Mismatch detection: official vs detected location
                if unit.current_location_id and event.location_id and unit.current_location_id != event.location_id:
                    audit(request.user, 'LOCATION_MISMATCH', 'InventoryUnit', unit.id, request=request,
                          after={'detected_location': str(event.location_id), 'official_location': str(unit.current_location_id)})
                    Notification.objects.create(
                        organization=org_for(request.user), user=request.user,
                        event_code='LOCATION_MISMATCH',
                        title_en='Location mismatch detected',
                        message_en=f'RFID tag {ident.identifier_value} detected at {event.location.name_en if event.location else event.location_id}, but unit is officially at {unit.current_location.name_en if unit.current_location else "unknown"}.',
                        entity_type='InventoryUnit', entity_id=str(unit.id)
                    )
        event.processing_status='PROCESSED'; event.processed_at=timezone.now(); event.save(update_fields=['processing_status','processed_at','updated_at'])
        return Response({'id':str(event.id),'status':event.processing_status},status=201)


class IntegrationSystemView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        systems = IntegrationSystem.objects.filter(organization=org)
        return Response(IntegrationSystemSerializer(systems, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'SETTINGS_MANAGE'):
            return Response({'detail': 'Permission denied.'}, status=403)
        data = request.data.copy()
        ser = IntegrationSystemSerializer(data=data, context={'organization': org_for(request.user)})
        ser.is_valid(raise_exception=True)
        obj = ser.save()
        audit(request.user, 'INTEGRATION_SYSTEM_CREATED', 'IntegrationSystem', obj.id, request=request, after={'name': obj.name, 'code': obj.code})
        return Response(ser.data, status=201)

    def patch(self, request, pk=None):
        if not is_super_admin(request.user) and not has_permission(request.user, 'SETTINGS_MANAGE'):
            return Response({'detail': 'Permission denied.'}, status=403)
        obj = IntegrationSystem.objects.filter(organization=org_for(request.user), pk=pk).first()
        if not obj:
            return Response({'detail': 'Not found.'}, status=404)
        old_vals = {'name': obj.name, 'code': obj.code, 'is_enabled': obj.is_enabled}
        ser = IntegrationSystemSerializer(obj, data=request.data, partial=True, context={'organization': org_for(request.user)})
        ser.is_valid(raise_exception=True)
        obj = ser.save()
        audit(request.user, 'INTEGRATION_SYSTEM_UPDATED', 'IntegrationSystem', obj.id, request=request,
              before=old_vals, after={'name': obj.name, 'is_enabled': obj.is_enabled})
        return Response(ser.data)


class ExternalItemMappingView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        mappings = ExternalItemMapping.objects.filter(integration_system__organization=org).select_related('integration_system', 'item')
        return Response(ExternalItemMappingSerializer(mappings, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'SETTINGS_MANAGE'):
            return Response({'detail': 'Permission denied.'}, status=403)
        ser = ExternalItemMappingSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if ser.validated_data['integration_system'].organization_id != org_for(request.user).id:
            return Response({'detail': 'Organization mismatch.'}, status=403)
        obj = ser.save()
        audit(request.user, 'EXTERNAL_MAPPING_CREATED', 'ExternalItemMapping', obj.id, request=request,
              after={'integration': obj.integration_system.code, 'external_id': obj.external_item_id})
        return Response(ser.data, status=201)


class ImportJobView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        jobs = ImportJob.objects.filter(organization=org).select_related('integration_system')
        import_type = request.query_params.get('import_type')
        if import_type:
            jobs = jobs.filter(import_type=import_type)
        status = request.query_params.get('status')
        if status:
            jobs = jobs.filter(status=status)
        return Response(ImportJobSerializer(jobs, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'SETTINGS_MANAGE'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        data = request.data.copy()
        ser = ImportJobSerializer(data=data, context={'organization': org})
        ser.is_valid(raise_exception=True)
        if ser.validated_data.get('file_attachment'):
            attach = ser.validated_data['file_attachment']
            if attach.organization_id != org.id:
                return Response({'detail': 'Attachment belongs to a different organization.'}, status=403)
        job = ser.save()
        audit(request.user, 'IMPORT_JOB_CREATED', 'ImportJob', job.id, request=request,
              after={'import_type': job.import_type, 'status': job.status})
        return Response(ImportJobSerializer(job).data, status=201)


class ImportJobProcessView(AuthenticatedMixin, APIView):
    def post(self, request, pk):
        job = ImportJob.objects.filter(organization=org_for(request.user), pk=pk).first()
        if not job:
            return Response({'detail': 'Import job not found.'}, status=404)
        if not is_super_admin(request.user) and not has_permission(request.user, 'SETTINGS_MANAGE'):
            return Response({'detail': 'Permission denied.'}, status=403)
        from .tasks import process_import_job_task
        task = process_import_job_task.delay(str(job.id), request.user.id
        )
        return Response({'job_id': str(job.id), 'task_id': task.id, 'status': 'STARTED'}, status=202)


class SearchView(AuthenticatedMixin, APIView):
    def get(self, request):
        from django.db.models import Q
        org = org_for(request.user)
        wh_id = request.query_params.get('warehouse_id')
        q = str(request.query_params.get('q', '')).strip()
        category_id = request.query_params.get('category_id')
        item_type_id = request.query_params.get('item_type_id')
        min_qty = request.query_params.get('min_quantity')
        items = Item.objects.filter(organization=org)
        if q:
            items = items.filter(Q(sku__icontains=q) | Q(name_en__icontains=q) | Q(name_bn__icontains=q))
        if category_id:
            items = items.filter(category_id=category_id)
        if item_type_id:
            items = items.filter(item_type_id=item_type_id)
        if wh_id:
            wh = Warehouse.objects.filter(organization=org, pk=wh_id).first()
            if wh:
                items = items.filter(pk__in=InventoryBalance.objects.filter(organization=org, warehouse=wh).values('item_id'))
        if min_qty:
            try:
                mq = Decimal(min_qty)
                items = items.filter(pk__in=InventoryBalance.objects.filter(organization=org, available_quantity__gte=mq).values('item_id'))
            except Exception:
                pass
        items = items[:50]
        ids = InventoryIdentifier.objects.filter(organization=org, is_active=True)
        if q:
            ids = ids.filter(Q(identifier_value__icontains=q))
        if wh_id:
            ids = ids.filter(inventory_unit__current_location__warehouse_id=wh_id)
        ids = ids[:50]
        return Response({
            'items': ItemSerializer(items, many=True).data,
            'identifiers': InventoryIdentifierSerializer(ids, many=True).data,
        })


class OTPView(AuthenticatedMixin, APIView):
    def post(self, request):
        purpose = str(request.data.get('purpose', 'LOGIN'))
        channel = str(request.data.get('channel', 'EMAIL'))
        user_id = request.data.get('user_id')
        ip = client_ip(request)
        rate_key = f"otp_rate:{ip}:{user_id or 'unknown'}"
        existing_requests = cache.get(rate_key, 0)
        if existing_requests >= 5:
            return Response({'detail': 'OTP request rate limit exceeded. Try again later.'}, status=429)
        cache.set(rate_key, existing_requests + 1, timeout=600)
        if not user_id:
            return Response({'detail': 'user_id required.'}, status=400)
        user_obj = User.objects.filter(pk=user_id, is_active=True).first()
        if not user_obj:
            return Response({'detail': 'User not found.'}, status=404)
        org = org_for(request.user)
        membership = OrganizationMembership.objects.filter(user=user_obj, organization=org, status='ACTIVE').first()
        if not membership:
            return Response({'detail': 'User not in organization.'}, status=403)
        existing = OneTimePassword.objects.filter(
            organization=org, user=user_obj, purpose=purpose, used_at__isnull=True,
            expires_at__gt=timezone.now()
        ).first()
        if existing:
            existing.used_at = timezone.now()
            existing.save(update_fields=['used_at', 'updated_at'])
        import secrets as _secrets
        raw_code = _secrets.token_hex(3)[:6]
        code_hash = hashlib.sha256(raw_code.encode()).hexdigest()
        otp = OneTimePassword.objects.create(
            organization=org, user=user_obj, code_hash=code_hash, purpose=purpose, channel=channel,
            expires_at=timezone.now() + timedelta(minutes=10),
            ip_address=client_ip(request),
            delivery_destination=user_obj.email if channel == 'EMAIL' else getattr(user_obj.profile, 'mobile', '')
        )
        audit(request.user, 'OTP_REQUESTED', 'OneTimePassword', otp.id, request=request,
              after={'purpose': purpose, 'channel': channel})
        from .services import send_sms, send_email
        if channel == 'EMAIL':
            send_email('Login Verification Code', f'Your verification code is: {raw_code}', [user_obj.email])
        elif channel == 'SMS':
            mobile = getattr(user_obj.profile, 'mobile', '')
            if mobile:
                send_sms(mobile, f'Your verification code is: {raw_code}')
        SecurityEvent.objects.create(
            organization=org, user=request.user, event_type='OTP_REQUEST',
            ip_address=client_ip(request), user_agent=request.META.get('HTTP_USER_AGENT', '')[:1000],
            details_json={'purpose': purpose, 'channel': channel}
        )
        return Response({'ok': True, 'expires_in_seconds': 600})

    def get(self, request):
        org = org_for(request.user)
        purpose = request.query_params.get('purpose', 'LOGIN')
        otps = OneTimePassword.objects.filter(organization=org, purpose=purpose)
        return Response({'count': otps.count(), 'active': otps.filter(used_at__isnull=True, expires_at__gt=timezone.now()).count()})


class OTPVerifyView(AuthenticatedMixin, APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        raw_code = str(request.data.get('code', '')).strip()
        purpose = str(request.data.get('purpose', 'LOGIN'))
        user_id = request.data.get('user_id')
        if not raw_code or not user_id:
            return Response({'detail': 'Code and user_id required.'}, status=400)
        user_obj = User.objects.filter(pk=user_id, is_active=True).first()
        if not user_obj:
            return Response({'detail': 'Invalid code.'}, status=400)
        code_hash = hashlib.sha256(raw_code.encode()).hexdigest()
        otp = OneTimePassword.objects.filter(
            user=user_obj, purpose=purpose, code_hash=code_hash,
            used_at__isnull=True, expires_at__gt=timezone.now()
        ).order_by('-created_at').first()
        if not otp:
            SecurityEvent.objects.create(
                organization=getattr(user_obj, 'profile', None) and org_for(user_obj) or None,
                user=user_obj, event_type='OTP_FAILED',
                ip_address=client_ip(request), user_agent=request.META.get('HTTP_USER_AGENT', '')[:1000],
                details_json={'purpose': purpose, 'attempt': 'no_matching_otp'}, severity='WARNING'
            )
            return Response({'detail': 'Invalid or expired code.'}, status=400)
        if otp.attempt_count >= 3:
            otp.used_at = timezone.now()
            otp.save(update_fields=['used_at', 'updated_at'])
            return Response({'detail': 'Code expired after too many attempts.'}, status=400)
        otp.attempt_count += 1
        otp.used_at = timezone.now()
        otp.save(update_fields=['attempt_count', 'used_at', 'updated_at'])
        SecurityEvent.objects.create(
            organization=org_for(user_obj),
            user=user_obj, event_type='OTP_VERIFY',
            ip_address=client_ip(request), user_agent=request.META.get('HTTP_USER_AGENT', '')[:1000],
            details_json={'purpose': purpose, 'attempts': otp.attempt_count}
        )
        return Response({'ok': True, 'valid': True})


class GatePassView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        passes = GatePass.objects.filter(organization=org).select_related('warehouse', 'item', 'uom')
        wh_id = request.query_params.get('warehouse_id')
        if wh_id:
            passes = passes.filter(warehouse_id=wh_id)
        status = request.query_params.get('status')
        if status:
            passes = passes.filter(status=status)
        return Response(GatePassSerializer(passes, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'STOCK_IN') and not has_permission(request.user, 'STOCK_OUT'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        number = next_number('GP', GatePass)
        wh = Warehouse.objects.filter(organization=org, pk=request.data.get('warehouse_id')).first()
        if not wh:
            return Response({'detail': 'Warehouse not found.'}, status=400)
        item = Item.objects.filter(organization=org, pk=request.data.get('item_id')).first()
        if not item:
            return Response({'detail': 'Item not found.'}, status=400)
        uom = UOM.objects.filter(organization=org, pk=request.data.get('uom_id')).first()
        if not uom:
            uom = item.item_type.base_uom if item.item_type else UOM.objects.filter(organization=org).first()
        gp = GatePass.objects.create(
            organization=org, warehouse=wh, number=number, item=item,
            quantity=request.data.get('quantity'), uom=uom,
            direction=request.data.get('direction', 'OUT'),
            driver_name=request.data.get('driver_name', ''),
            driver_phone=request.data.get('driver_phone', ''),
            vehicle_number=request.data.get('vehicle_number', ''),
            vehicle_type=request.data.get('vehicle_type', ''),
            receiver_name=request.data.get('receiver_name', ''),
            receiver_phone=request.data.get('receiver_phone', ''),
            purpose=request.data.get('purpose', ''),
            notes=request.data.get('notes', ''),
            status='PENDING_APPROVAL'
        )
        audit(request.user, 'GATE_PASS_CREATED', 'GatePass', gp.id, request=request,
              after={'number': number, 'item': item.sku, 'direction': gp.direction, 'status': gp.status})
        return Response(GatePassSerializer(gp).data, status=201)


class GatePassActionView(AuthenticatedMixin, APIView):
    def post(self, request, pk, action):
        gp = GatePass.objects.filter(organization=org_for(request.user), pk=pk).first()
        if not gp:
            return Response({'detail': 'Gate pass not found.'}, status=404)
        if action == 'approve':
            if gp.status != 'PENDING_APPROVAL':
                return Response({'detail': f'Cannot approve in status {gp.status}.'}, status=400)
            if not has_permission(request.user, 'STOCK_IN') or not has_permission(request.user, 'STOCK_OUT'):
                return Response({'detail': 'Permission denied.'}, status=403)
            gp.status = 'APPROVED'
            gp.approved_by = request.user
            gp.approved_at = timezone.now()
            gp.save(update_fields=['status', 'approved_by', 'approved_at', 'updated_at'])
            audit(request.user, 'GATE_PASS_APPROVED', 'GatePass', gp.id, request=request)
        elif action == 'reject':
            if gp.status != 'PENDING_APPROVAL':
                return Response({'detail': f'Cannot reject in status {gp.status}.'}, status=400)
            if not has_permission(request.user, 'STOCK_IN') or not has_permission(request.user, 'STOCK_OUT'):
                return Response({'detail': 'Permission denied.'}, status=403)
            gp.status = 'REJECTED'
            gp.save(update_fields=['status', 'updated_at'])
            audit(request.user, 'GATE_PASS_REJECTED', 'GatePass', gp.id, request=request)
        elif action == 'gate_in':
            if gp.status != 'APPROVED':
                return Response({'detail': f'Cannot gate-in in status {gp.status}.'}, status=400)
            gp.gate_in_at = timezone.now()
            gp.status = 'IN_PROGRESS'
            gp.save(update_fields=['gate_in_at', 'status', 'updated_at'])
            audit(request.user, 'GATE_PASS_GATE_IN', 'GatePass', gp.id, request=request)
        elif action == 'gate_out':
            if gp.status != 'IN_PROGRESS':
                return Response({'detail': f'Cannot gate-out in status {gp.status}.'}, status=400)
            gp.gate_out_at = timezone.now()
            gp.status = 'COMPLETED'
            gp.save(update_fields=['gate_out_at', 'status', 'updated_at'])
            audit(request.user, 'GATE_PASS_GATE_OUT', 'GatePass', gp.id, request=request)
        elif action == 'cancel':
            gp.status = 'CANCELLED'
            gp.save(update_fields=['status', 'updated_at'])
            audit(request.user, 'GATE_PASS_CANCELLED', 'GatePass', gp.id, request=request)
        else:
            return Response({'detail': 'Unknown action.'}, status=400)
        return Response(GatePassSerializer(gp).data)


class SensitiveSettingView(AuthenticatedMixin, APIView):
    def get(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'SETTINGS_VIEW'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        settings_objs = SystemSetting.objects.filter(organization=org)
        result = []
        for s in settings_objs:
            entry = {'key': s.key, 'scope_type': s.scope_type}
            if s.is_sensitive:
                entry['value'] = '••••••'
            else:
                entry['value'] = s.value_json
            result.append(entry)
        return Response(result)


class ResetDatabaseView(AuthenticatedMixin, APIView):
    def post(self, request):
        if not is_super_admin(request.user):
            return Response({'detail': 'Only super admins can reset the database.'}, status=403)
        org = org_for(request.user)
        keep_models = {
            'users.User', 'users.UserProfile', 'users.Group', 'users.Permission',
            'contenttypes.ContentType', 'auth.User', 'sessions.Session',
            'admin.LogEntry', 'django_cel.Task', 'django_cel.Worker',
        }
        protected_codes = {'SUPER_ADMIN', 'STORE_IN_CHARGE', 'STORE_APPROVER', 'STORE_WORKER', 'MANAGER'}
        deleted_counts = {}
        app_models = apps.get_app_config('app').get_models()
        model_order = sorted(app_models, key=lambda m: m._meta.label, reverse=True)
        with transaction.atomic():
            for model in model_order:
                label = model._meta.label
                if label in keep_models or label == 'app.Organization' or label == 'app.OrganizationBranding' or label == 'app.OrganizationMembership' or label == 'app.PermissionDef' or label == 'app.Role' or label == 'app.RolePermission' or label == 'app.Warehouse' or label == 'app.Location' or label == 'app.RoleWarehouseScope' or label == 'app.UserRoleAssignment' or label == 'app.UserProfile' or label == 'app.SystemSetting' or label == 'app.EmailConfiguration':
                    continue
                if hasattr(model, 'organization'):
                    count = model.objects.filter(organization=org).count()
                    model.objects.filter(organization=org).delete()
                else:
                    count = model.objects.count()
                    model.objects.all().delete()
                if count:
                    deleted_counts[label] = count
            Role.objects.filter(organization=org).exclude(code__in=protected_codes).delete()
        audit(request.user, 'RESET_DATABASE', 'Organization', org.id, request=request,
              after={'deleted_counts': deleted_counts})
        return Response({'ok': True, 'message': f'Database reset for organization {org.name_en}. Deleted {deleted_counts}. Users, roles, permissions, warehouses, and settings preserved.'})


class WarehouseTaskView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        tasks = WarehouseTask.objects.filter(organization=org, warehouse__in=accessible_warehouses(request.user))
        task_type = request.query_params.get('task_type')
        if task_type:
            tasks = tasks.filter(task_type=task_type)
        status = request.query_params.get('status')
        if status:
            tasks = tasks.filter(status=status)
        return Response(WarehouseTaskSerializer(tasks, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'STOCK_IN') and not has_permission(request.user, 'STOCK_OUT'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        wh = Warehouse.objects.filter(organization=org, pk=request.data.get('warehouse_id')).first()
        if not wh:
            return Response({'detail': 'Warehouse not found.'}, status=400)
        if not has_permission(request.user, 'STOCK_IN', wh) and not has_permission(request.user, 'STOCK_OUT', wh):
            return Response({'detail': 'Permission denied for this warehouse.'}, status=403)
        task = WarehouseTask.objects.create(
            organization=org, warehouse=wh,
            task_type=request.data.get('task_type', 'PICKING'),
            assigned_to_id=request.data.get('assigned_to_id'),
            priority=int(request.data.get('priority', 100)),
            due_at=request.data.get('due_at'),
            reference_id=request.data.get('reference_id', ''),
            notes=request.data.get('notes', '')
        )
        audit(request.user, 'WAREHOUSE_TASK_CREATED', 'WarehouseTask', task.id, request=request,
              after={'task_type': task.task_type, 'warehouse': wh.code})
        return Response(WarehouseTaskSerializer(task).data, status=201)


class PickingListView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        lists = PickingList.objects.filter(organization=org, warehouse__in=accessible_warehouses(request.user))
        return Response(PickingListSerializer(lists, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'STOCK_OUT'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        wh = Warehouse.objects.filter(organization=org, pk=request.data.get('warehouse_id')).first()
        if not wh:
            return Response({'detail': 'Warehouse not found.'}, status=400)
        number = next_number('PK', PickingList)
        task = WarehouseTask.objects.create(
            organization=org, warehouse=wh, task_type='PICKING', status='CREATED'
        ) if not request.data.get('task_id') else WarehouseTask.objects.filter(pk=request.data['task_id']).first()
        pl = PickingList.objects.create(
            organization=org, warehouse=wh, number=number, task=task,
            status='CREATED',
            planned_at=timezone.now() + timedelta(hours=24) if not request.data.get('planned_at') else request.data.get('planned_at')
        )
        lines_data = request.data.get('lines', [])
        total = 0
        for line_data in lines_data:
            item = Item.objects.filter(organization=org, pk=line_data.get('item_id')).first()
            if not item:
                continue
            loc = Location.objects.filter(warehouse=wh, pk=line_data.get('location_id')).first() if line_data.get('location_id') else None
            PickingLine.objects.create(
                picking_list=pl, item=item, inventory_unit_id=line_data.get('inventory_unit_id'),
                location=loc, quantity=Decimal(str(line_data.get('quantity', 0))),
                uom=item.item_type.base_uom if item.item_type else UOM.objects.filter(organization=org).first(),
                is_verified=False
            )
            total += 1
        pl.total_lines = total
        pl.save(update_fields=['total_lines', 'updated_at'])
        audit(request.user, 'PICKING_LIST_CREATED', 'PickingList', pl.id, request=request,
              after={'number': number, 'lines': total})
        return Response(PickingListSerializer(pl).data, status=201)


class PickingActionView(AuthenticatedMixin, APIView):
    def post(self, request, pk, action):
        pl = PickingList.objects.filter(organization=org_for(request.user), pk=pk).first()
        if not pl:
            return Response({'detail': 'Picking list not found.'}, status=404)
        if action == 'pick':
            line_id = request.data.get('line_id')
            quantity = Decimal(str(request.data.get('quantity', 0)))
            line = pl.lines.filter(pk=line_id).first()
            if not line:
                return Response({'detail': 'Line not found.'}, status=400)
            if line.picked_quantity + quantity > line.quantity:
                return Response({'detail': 'Picked quantity exceeds required quantity.'}, status=400)
            line.picked_quantity += quantity
            line.is_verified = True
            line.save(update_fields=['picked_quantity', 'is_verified', 'updated_at'])
            pl.picked_lines = pl.lines.filter(is_verified=True).count()
            pl.save(update_fields=['picked_lines', 'updated_at'])
            audit(request.user, 'PICKING_LINE_VERIFIED', 'PickingLine', line.id, request=request,
                  after={'picked_quantity': str(line.picked_quantity)})
            return Response(PickingLineSerializer(line).data)
        elif action == 'complete':
            if pl.picked_lines < pl.total_lines:
                return Response({'detail': 'Not all lines picked.'}, status=400)
            pl.status = 'COMPLETED'
            pl.completed_at = timezone.now()
            pl.save(update_fields=['status', 'completed_at', 'updated_at'])
            if pl.task:
                pl.task.status = 'COMPLETED'
                pl.task.completed_at = timezone.now()
                pl.task.save(update_fields=['status', 'completed_at', 'updated_at'])
            audit(request.user, 'PICKING_LIST_COMPLETED', 'PickingList', pl.id, request=request)
            return Response(PickingListSerializer(pl).data)
        elif action == 'cancel':
            pl.status = 'CANCELLED'
            pl.save(update_fields=['status', 'updated_at'])
            audit(request.user, 'PICKING_LIST_CANCELLED', 'PickingList', pl.id, request=request)
            return Response(PickingListSerializer(pl).data)
        return Response({'detail': 'Unknown action.'}, status=400)


class PackingListView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        lists = PackingList.objects.filter(organization=org, warehouse__in=accessible_warehouses(request.user))
        return Response(PackingListSerializer(lists, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'STOCK_OUT'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        wh = Warehouse.objects.filter(organization=org, pk=request.data.get('warehouse_id')).first()
        if not wh:
            return Response({'detail': 'Warehouse not found.'}, status=400)
        picking_list = PickingList.objects.filter(organization=org, pk=request.data.get('picking_list_id')).first()
        if not picking_list or picking_list.status != 'COMPLETED':
            return Response({'detail': 'Picking list must be completed.'}, status=400)
        number = next_number('PK', PackingList)
        task = WarehouseTask.objects.create(organization=org, warehouse=wh, task_type='PACKING', status='CREATED')
        pl = PackingList.objects.create(
            organization=org, warehouse=wh, number=number, picking_list=picking_list, task=task,
            box_number=request.data.get('box_number', ''),
            shipping_carrier=request.data.get('shipping_carrier', ''),
            tracking_number=request.data.get('tracking_number', ''),
            total_items=request.data.get('total_items', 0)
        )
        audit(request.user, 'PACKING_LIST_CREATED', 'PackingList', pl.id, request=request,
              after={'number': number, 'box': pl.box_number})
        return Response(PackingListSerializer(pl).data, status=201)


class PackingActionView(AuthenticatedMixin, APIView):
    def post(self, request, pk, action):
        pl = PackingList.objects.filter(organization=org_for(request.user), pk=pk).first()
        if not pl:
            return Response({'detail': 'Packing list not found.'}, status=404)
        if action == 'complete':
            pl.status = 'COMPLETED'
            pl.completed_at = timezone.now()
            pl.save(update_fields=['status', 'completed_at', 'updated_at'])
            if pl.task:
                pl.task.status = 'COMPLETED'
                pl.task.completed_at = timezone.now()
                pl.task.save(update_fields=['status', 'completed_at', 'updated_at'])
            audit(request.user, 'PACKING_LIST_COMPLETED', 'PackingList', pl.id, request=request)
            return Response(PackingListSerializer(pl).data)
        elif action == 'cancel':
            pl.status = 'CANCELLED'
            pl.save(update_fields=['status', 'updated_at'])
            return Response(PackingListSerializer(pl).data)
        return Response({'detail': 'Unknown action.'}, status=400)


class KitView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        kits = Kit.objects.filter(organization=org, is_active=True).select_related('parent_item', 'child_item')
        parent_id = request.query_params.get('parent_item_id')
        if parent_id:
            kits = kits.filter(parent_item_id=parent_id)
        return Response(KitSerializer(kits, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'SETTINGS_MANAGE'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        parent = Item.objects.filter(organization=org, pk=request.data.get('parent_item_id')).first()
        child = Item.objects.filter(organization=org, pk=request.data.get('child_item_id')).first()
        if not parent or not child:
            return Response({'detail': 'Parent and child items required.'}, status=400)
        kit, _ = Kit.objects.get_or_create(
            organization=org, parent_item=parent, child_item=child,
            defaults={'quantity': Decimal(str(request.data.get('quantity', 1))), 'is_active': request.data.get('is_active', True)}
        )
        if not _:
            kit.quantity = Decimal(str(request.data.get('quantity', kit.quantity)))
            kit.is_active = request.data.get('is_active', kit.is_active)
            kit.save(update_fields=['quantity', 'is_active', 'updated_at'])
        audit(request.user, 'KIT_CREATED', 'Kit', kit.id, request=request,
              after={'parent': parent.sku, 'child': child.sku, 'quantity': str(kit.quantity)})
        return Response(KitSerializer(kit).data, status=201)


class PalletView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        pallets = Pallet.objects.filter(organization=org, warehouse__in=accessible_warehouses(request.user))
        wh_id = request.query_params.get('warehouse_id')
        if wh_id:
            pallets = pallets.filter(warehouse_id=wh_id)
        return Response(PalletSerializer(pallets, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'STOCK_IN'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        wh = Warehouse.objects.filter(organization=org, pk=request.data.get('warehouse_id')).first()
        if not wh:
            return Response({'detail': 'Warehouse not found.'}, status=400)
        loc = Location.objects.filter(warehouse=wh, pk=request.data.get('location_id')).first() if request.data.get('location_id') else None
        item = Item.objects.filter(organization=org, pk=request.data.get('item_id')).first() if request.data.get('item_id') else None
        pallet = Pallet.objects.create(
            organization=org, warehouse=wh, code=request.data.get('code'),
            location=loc, item=item,
            quantity=Decimal(str(request.data.get('quantity', 0))),
            uom=UOM.objects.filter(organization=org).first(),
            height=request.data.get('height'), weight=request.data.get('weight'),
            dimensions_json=request.data.get('dimensions_json', {})
        )
        audit(request.user, 'PALLET_CREATED', 'Pallet', pallet.id, request=request,
              after={'code': pallet.code, 'warehouse': wh.code})
        return Response(PalletSerializer(pallet).data, status=201)


class ContainerView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        containers = Container.objects.filter(organization=org, warehouse__in=accessible_warehouses(request.user))
        return Response(ContainerSerializer(containers, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'STOCK_IN'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        wh = Warehouse.objects.filter(organization=org, pk=request.data.get('warehouse_id')).first()
        if not wh:
            return Response({'detail': 'Warehouse not found.'}, status=400)
        item = Item.objects.filter(organization=org, pk=request.data.get('item_id')).first() if request.data.get('item_id') else None
        container = Container.objects.create(
            organization=org, warehouse=wh, code=request.data.get('code'),
            item=item, quantity=Decimal(str(request.data.get('quantity', 0))),
            uom=UOM.objects.filter(organization=org).first(),
            seal_number=request.data.get('seal_number', '')
        )
        audit(request.user, 'CONTAINER_CREATED', 'Container', container.id, request=request,
              after={'code': container.code, 'seal': container.seal_number})
        return Response(ContainerSerializer(container).data, status=201)


class BatchLabelView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        labels = BatchLabel.objects.filter(organization=org, warehouse__in=accessible_warehouses(request.user))
        status = request.query_params.get('status')
        if status:
            labels = labels.filter(status=status)
        return Response(BatchLabelSerializer(labels, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'STOCK_IN'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        wh = Warehouse.objects.filter(organization=org, pk=request.data.get('warehouse_id')).first()
        if not wh:
            return Response({'detail': 'Warehouse not found.'}, status=400)
        item = Item.objects.filter(organization=org, pk=request.data.get('item_id')).first()
        if not item:
            return Response({'detail': 'Item not found.'}, status=400)
        loc = Location.objects.filter(warehouse=wh, pk=request.data.get('location_id')).first()
        code = next_number('BL', BatchLabel) + f'-{item.sku}'
        label = BatchLabel.objects.create(
            organization=org, warehouse=wh, code=code, item=item,
            quantity=Decimal(str(request.data.get('quantity', 0))),
            uom=UOM.objects.filter(organization=org).first(),
            lot_id=request.data.get('lot_id'),
            batch_number=request.data.get('batch_number', ''),
            location=loc if loc else None
        )
        audit(request.user, 'BATCH_LABEL_CREATED', 'BatchLabel', label.id, request=request,
              after={'code': label.code, 'quantity': str(label.quantity)})
        return Response(BatchLabelSerializer(label).data, status=201)


class BatchLabelActionView(AuthenticatedMixin, APIView):
    def post(self, request, pk, action):
        label = BatchLabel.objects.filter(organization=org_for(request.user), pk=pk).first()
        if not label:
            return Response({'detail': 'Batch label not found.'}, status=404)
        if action == 'apply':
            if label.status != 'PENDING':
                return Response({'detail': f'Cannot apply in status {label.status}.'}, status=400)
            tx = post_stock_transaction(
                user=request.user, warehouse=label.warehouse, operation='RECEIPT',
                item=label.item, quantity=label.quantity, unit_cost=Decimal('0'),
                location=label.location, lot_number=label.batch_number or '',
                note=f'Batch label {label.code} applied', request=request
            )
            label.applied_to_transaction = tx
            label.status = 'APPLIED'
            label.save(update_fields=['applied_to_transaction', 'status', 'updated_at'])
            audit(request.user, 'BATCH_LABEL_APPLIED', 'BatchLabel', label.id, request=request,
                  after={'transaction': str(tx.id)})
            return Response(BatchLabelSerializer(label).data)
        elif action == 'cancel':
            label.status = 'CANCELLED'
            label.save(update_fields=['status', 'updated_at'])
            return Response(BatchLabelSerializer(label).data)
        return Response({'detail': 'Unknown action.'}, status=400)


class CycleCountView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        counts = CycleCount.objects.filter(organization=org, warehouse__in=accessible_warehouses(request.user))
        return Response(CycleCountSerializer(counts, many=True).data)

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'AUDIT_PERFORM'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        wh = Warehouse.objects.filter(organization=org, pk=request.data.get('warehouse_id')).first()
        if not wh:
            return Response({'detail': 'Warehouse not found.'}, status=400)
        item = Item.objects.filter(organization=org, pk=request.data.get('item_id')).first()
        if not item:
            return Response({'detail': 'Item not found.'}, status=400)
        loc = Location.objects.filter(warehouse=wh, pk=request.data.get('location_id')).first() if request.data.get('location_id') else None
        balance = InventoryBalance.objects.filter(organization=org, warehouse=wh, item=item)
        if loc:
            balance = balance.filter(location=loc)
        expected = balance.aggregate(total=Sum('quantity'))['total'] or Decimal('0')
        from datetime import datetime
        next_date = datetime.now().date() + timedelta(days=int(request.data.get('frequency_days', 30)))
        cc = CycleCount.objects.create(
            organization=org, warehouse=wh, location=loc, item=item,
            count_frequency_days=int(request.data.get('frequency_days', 30)),
            next_count_date=next_date,
            last_counted_quantity=expected,
            status='SCHEDULED'
        )
        audit(request.user, 'CYCLE_COUNT_SCHEDULED', 'CycleCount', cc.id, request=request,
              after={'item': item.sku, 'expected': str(expected), 'next_date': str(next_date)})
        return Response(CycleCountSerializer(cc).data, status=201)


class CycleCountActionView(AuthenticatedMixin, APIView):
    def post(self, request, pk, action):
        cc = CycleCount.objects.filter(organization=org_for(request.user), pk=pk).first()
        if not cc:
            return Response({'detail': 'Cycle count not found.'}, status=404)
        if action == 'start':
            cc.status = 'IN_PROGRESS'
            cc.save(update_fields=['status', 'updated_at'])
        elif action == 'record':
            if cc.status not in ('IN_PROGRESS', 'SCHEDULED'):
                return Response({'detail': f'Cannot record in status {cc.status}.'}, status=400)
            cc.recorded_quantity = Decimal(str(request.data.get('quantity', 0)))
            cc.variance_quantity = cc.recorded_quantity - cc.last_counted_quantity
            cc.recorded_by = request.user
            cc.recorded_at = timezone.now()
            cc.status = 'COMPLETED'
            cc.save(update_fields=['recorded_quantity', 'variance_quantity', 'recorded_by', 'recorded_at', 'status', 'updated_at'])
            audit(request.user, 'CYCLE_COUNT_COMPLETED', 'CycleCount', cc.id, request=request,
              after={'counted': str(cc.recorded_quantity), 'expected': str(cc.last_counted_quantity), 'variance': str(cc.variance_quantity)})
        elif action == 'adjust':
            if not cc.discrepancy_adjusted and cc.variance_quantity != 0:
                movement_type = 'RECEIPT' if cc.variance_quantity > 0 else 'ISSUE'
                post_stock_transaction(
                    user=request.user, warehouse=cc.warehouse, operation=movement_type,
                    item=cc.item, quantity=abs(cc.variance_quantity), unit_cost=Decimal('0'),
                    location=cc.location, note=f'Cycle count adjustment {cc.id}', request=request
                )
                cc.discrepancy_adjusted = True
                cc.save(update_fields=['discrepancy_adjusted', 'updated_at'])
            audit(request.user, 'CYCLE_COUNT_ADJUSTED', 'CycleCount', cc.id, request=request)
        elif action == 'cancel':
            cc.status = 'CANCELLED'
            cc.save(update_fields=['status', 'updated_at'])
        else:
            return Response({'detail': 'Unknown action.'}, status=400)
        return Response(CycleCountSerializer(cc).data)


class SecurityEventView(AuthenticatedMixin, APIView):
    def get(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'AUDIT_LOG_VIEW'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        events = SecurityEvent.objects.filter(organization=org).order_by('-created_at')[:200]
        event_type = request.query_params.get('event_type')
        if event_type:
            events = events.filter(event_type=event_type)
        return Response(SecurityEventSerializer(events, many=True).data)


class AIInsightView(AuthenticatedMixin, APIView):
    def get(self, request):
        org = org_for(request.user)
        insights = AIInsight.objects.filter(organization=org).exclude(is_dismissed=True).order_by('-created_at')[:100]
        wh_id = request.query_params.get('warehouse_id')
        if wh_id:
            insights = insights.filter(warehouse_id=wh_id)
        insight_type = request.query_params.get('type')
        if insight_type:
            insights = insights.filter(insight_type=insight_type)
        return Response([
            {'id': str(i.id), 'insight_type': i.insight_type, 'title_en': i.title_en,
             'description_en': i.description_en, 'confidence': float(i.confidence) if i.confidence else None,
             'data_json': i.data_json, 'is_ai_generated': i.is_ai_generated,
             'source_method': i.source_method, 'created_at': i.created_at}
            for i in insights
        ])

    def post(self, request):
        if not is_super_admin(request.user) and not has_permission(request.user, 'STOCK_VIEW'):
            return Response({'detail': 'Permission denied.'}, status=403)
        org = org_for(request.user)
        wh_id = request.data.get('warehouse_id')
        wh = Warehouse.objects.filter(organization=org, pk=wh_id, status__in=['ACTIVE', 'MAINTENANCE']).first() if wh_id else None
        if wh_id and not wh:
            return Response({'detail': 'Warehouse not found.'}, status=400)
        insight_type = request.data.get('type')
        if insight_type == 'DEMAND_FORECAST':
            item = Item.objects.filter(organization=org, pk=request.data.get('item_id')).first()
            if not item:
                return Response({'detail': 'Item not found.'}, status=400)
            result = forecast_demand(request.user, wh, item)
            return Response(result)
        elif insight_type == 'REORDER_RECOMMENDATION':
            result = reorder_recommendations(request.user, wh if wh else warehouse_of_user(request.user))
            return Response(result)
        elif insight_type == 'SLOW_STOCK':
            result = detect_slow_stock(request.user, wh if wh else warehouse_of_user(request.user))
            return Response(result)
        elif insight_type == 'ANOMALY_DETECTION':
            result = detect_anomalies(request.user, wh if wh else warehouse_of_user(request.user))
            return Response(result)
        elif insight_type == 'NL_SEARCH':
            result = natural_language_search(request.user, str(request.data.get('query', '')))
            return Response(result)
        elif insight_type == 'SUMMARY':
            result = generate_inventory_summary(request.user, wh if wh else warehouse_of_user(request.user))
            return Response(result)
        elif insight_type == 'WAREHOUSE_RECOMMENDATION':
            result = warehouse_recommendations(request.user, wh if wh else warehouse_of_user(request.user))
            return Response(result)
        return Response({'detail': 'Unknown insight type.'}, status=400)

    def delete(self, request, pk):
        insight = AIInsight.objects.filter(organization=org_for(request.user), pk=pk).first()
        if not insight:
            return Response({'detail': 'Not found.'}, status=404)
        insight.is_dismissed = True
        insight.dismissed_at = timezone.now()
        insight.dismissed_by = request.user
        insight.save(update_fields=['is_dismissed', 'dismissed_at', 'dismissed_by', 'updated_at'])
        return Response({'ok': True})


def warehouse_of_user(user):
    from .models import Warehouse
    ws = accessible_warehouses(user)
    return ws.first() if ws.exists() else None
