"""AI layer API views.

Administrative/management endpoints for the AI foundation (AI-1): the tool
catalog, provider status, model versions, usage logs, and an
authorization-aware tool-execution entry point. The user-facing chat surface
is introduced in AI-2; AI-1 only establishes the secure, scoped boundary.

A local authenticated mixin is used (instead of importing from ``app.views``)
to keep the AI package free of import-time coupling with the inventory views.
"""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from app.services import is_super_admin, has_permission, org_for, audit
from app.models import AIModelVersion, AIUsageLog
from .core import AIOrchestrator, resolve_scoped_warehouse, is_ai_enabled, \
    check_ai_rate_limit, ai_security_headers, MAX_ARGS_BYTES
from .providers import get_ai_provider
from .exceptions import (
    AIDisabled, AIAccessDenied, UnknownToolError, AIToolExecutionError, AIRateLimited,
)


class _AuthenticatedMixin:
    permission_classes = [IsAuthenticated]


def _admin_check(user):
    return is_super_admin(user) or has_permission(user, "AI_MANAGE")


class AIToolsView(_AuthenticatedMixin, APIView):
    """List the allowed AI tools. Admin-only (AI_MANAGE)."""

    def get(self, request):
        if not _admin_check(request.user):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        orch = AIOrchestrator(request.user, None)
        try:
            tools = orch.list_tools()
        except AIDisabled:
            return Response({'detail': 'AI is disabled.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(tools)


class AIProviderStatusView(_AuthenticatedMixin, APIView):
    """Provider health and feature-flag status. Auth required."""

    def get(self, request):
        provider = get_ai_provider()
        return Response({
            'provider': provider.__class__.__name__,
            'model': provider.model,
            'is_mock': getattr(provider, 'is_mock', False),
            'ai_enabled': is_ai_enabled(request.user),
            'health': provider.health(),
        })


class AIModelVersionListView(_AuthenticatedMixin, APIView):
    """List registered model versions. Admin-only (AI_MANAGE)."""

    def get(self, request):
        if not _admin_check(request.user):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        versions = AIModelVersion.objects.filter(is_active=True).order_by('-is_default', '-created_at')
        rows = [{'provider': v.provider, 'model': v.model, 'version': v.version,
                 'is_offline_capable': v.is_offline_capable, 'is_default': v.is_default} for v in versions]
        return Response(rows)


class AIUsageLogView(_AuthenticatedMixin, APIView):
    """List AI usage/audit logs. Admin-only (AI_MANAGE)."""

    def get(self, request):
        if not _admin_check(request.user):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        org = org_for(request.user)
        qs = AIUsageLog.objects.filter(organization=org).order_by('-created_at')[:200]
        rows = [{'feature': u.feature, 'provider': u.provider, 'model': u.model,
                 'tool_names': u.tool_names, 'status': u.status, 'error_category': u.error_category,
                 'latency_ms': u.latency_ms, 'request_id': u.request_id, 'created_at': u.created_at} for u in qs]
        return Response(rows)


class AIToolExecuteView(_AuthenticatedMixin, APIView):
    """Authorization-aware tool execution. POST {tool, warehouse_id?, args?}.

    Warehouse is org-scoped at resolution time; a foreign-organization
    warehouse yields 404. Unknown tools yield 400; permission denial yields
    403; disabled AI yields 503.
    """

    def post(self, request):
        tool_name = request.data.get('tool')
        if not tool_name:
            return Response({'detail': 'tool is required.'}, status=status.HTTP_400_BAD_REQUEST)
        warehouse_id = request.data.get('warehouse_id')
        warehouse = None
        if warehouse_id:
            warehouse = resolve_scoped_warehouse(request.user, warehouse_id)
            if not warehouse:
                return Response({'detail': 'Warehouse not found in scope.'}, status=status.HTTP_404_NOT_FOUND)
        try:
            orch = AIOrchestrator(request.user, warehouse)
            result = orch.execute_tool(tool_name, request.data.get('args') or {})
        except AIDisabled:
            return Response({'detail': 'AI is disabled.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except UnknownToolError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except AIAccessDenied as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except AIToolExecutionError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        audit(request.user, 'AI_TOOL_EXECUTE', 'AIUsageLog', None, request=request,
            after={'tool': tool_name, 'warehouse': str(warehouse.id) if warehouse else None})
        response = Response(result)
        for k, v in ai_security_headers().items():
            response[k] = v
        return response


class AICopilotView(_AuthenticatedMixin, APIView):
    """AI-2 conversational copilot endpoint.

    POST {messages: [{role,content}], warehouse_id?, args?}
    Resolves the warehouse (org-scoped), enforces organization + warehouse
    scope + STOCK_VIEW, routes the latest user message to an allowed typed
    read tool via a deterministic CPU-first router, and returns a labeled
    reply (FACT/CALCULATION/SUMMARY/FORECAST) with evidence/scope.
    """

    def post(self, request):
        messages = request.data.get('messages') or request.data.get('message')
        if not messages:
            return Response({'detail': 'messages is required.'}, status=status.HTTP_400_BAD_REQUEST)
        args = request.data.get('args') or {}
        warehouse_id = request.data.get('warehouse_id')
        import json as _json
        if _json.dumps(args) and len(_json.dumps(args)) > MAX_ARGS_BYTES:
            return Response({'detail': 'args payload too large.'}, status=status.HTTP_400_BAD_REQUEST)
        warehouse = None
        if warehouse_id:
            warehouse = resolve_scoped_warehouse(request.user, warehouse_id)
            if warehouse is None:
                return Response({'detail': 'Warehouse not found in scope.'}, status=status.HTTP_404_NOT_FOUND)
            args = {**args, 'warehouse_id': str(warehouse.id)}
        try:
            check_ai_rate_limit(request.user, "copilot_chat")
        except AIRateLimited as exc:
            response = Response({'detail': str(exc)}, status=429)
            for k, v in ai_security_headers().items():
                response[k] = v
            response['Retry-After'] = '60'
            return response
        try:
            orch = AIOrchestrator(request.user, warehouse)
            result = orch.copilot(messages, args=args)
        except AIDisabled:
            return Response({'detail': 'AI is disabled.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except AIAccessDenied as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except AIToolExecutionError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        audit(request.user, 'AI_COPILOT_REQUEST', 'AIUsageLog', None, request=request,
            after={'label': result.get('label'), 'tools': [t['name'] for t in result.get('tool_calls', [])],
                   'warehouse': str(result.get('scope', {}).get('warehouse'))})
        response = Response(result)
        for k, v in ai_security_headers().items():
            response[k] = v
        return response
