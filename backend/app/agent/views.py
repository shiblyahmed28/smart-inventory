"""Stage-2 Agent API views.

Endpoints:
  POST /api/agent/chat/         — send a message, get agent reply + tool results
  GET  /api/agent/tools/        — list tools available to the current context
  GET  /api/agent/sessions/<id>/ — retrieve conversation history
  GET  /api/agent/proposals/     — list AI action proposals for the organization
  GET  /api/agent/proposals/<pk>/— retrieve a specific proposal (cross-org → 403)
  POST /api/agent/proposals/<pk>/confirm/ — confirm a pending proposal
  POST /api/agent/proposals/<pk>/execute/ — execute a confirmed proposal (Phase 2.5)

All endpoints require authentication. The warehouse is resolved through the
existing org-scoped ``resolve_scoped_warehouse`` helper so a foreign-organization
warehouse yields 404.
"""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from app.ai.core import resolve_scoped_warehouse, is_ai_enabled, check_ai_rate_limit
from app.ai.exceptions import (
    AIDisabled, AIAccessDenied, AIRateLimited,
)
from app.ai.core import ai_security_headers
from app.models import AIAgentSession, AIUsageLog, AIActionProposal, AIInsightJob
from app.services import org_for, audit
from .orchestrator import AgentOrchestrator, AgentError
from .context import build_context
from .registry import get_registry


class _AuthenticatedMixin:
    permission_classes = [IsAuthenticated]


def _ai_admin_check(user):
    from app.services import is_super_admin, has_permission
    return is_super_admin(user) or has_permission(user, "AI_MANAGE")


class AgentToolListView(_AuthenticatedMixin, APIView):
    """List tools available to the authenticated user's context.

    Optionally accepts ``warehouse_id`` to scope the listing.
    """

    def get(self, request):
        if not is_ai_enabled(request.user):
            return Response({"detail": "AI is disabled."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        warehouse_id = request.query_params.get("warehouse_id")
        warehouse = None
        if warehouse_id:
            warehouse = resolve_scoped_warehouse(request.user, warehouse_id)
            if warehouse is None:
                return Response({"detail": "Warehouse not found in scope."}, status=status.HTTP_404_NOT_FOUND)
        ctx = build_context(request.user, warehouse)
        from .policy import PolicyChecker
        checker = PolicyChecker(get_registry())
        tools = checker.available_tools(ctx)
        audit(request.user, "AGENT_TOOL_LIST", "AIUsageLog", None, request=request,
              after={"count": len(tools), "tool_names": [t.name for t in tools]})
        return Response({"tools": [t.to_dict() for t in tools]})


class AgentChatView(_AuthenticatedMixin, APIView):
    """Main agent chat endpoint.

    POST {message: "...", warehouse_id?: "...", session_id?: "...", args?: {}}

    Returns:
      {
        session_id, reply, provider, tools: [tool call results], warnings, elapsed_ms
      }
    """

    def post(self, request):
        message = request.data.get("message")
        if not message or not isinstance(message, str) or not message.strip():
            return Response({"detail": "message is required."}, status=status.HTTP_400_BAD_REQUEST)
        if len(message) > 4096:
            return Response({"detail": "Message too long (max 4096 characters)."},
                            status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        warehouse_id = request.data.get("warehouse_id")
        session_id = request.data.get("session_id")
        args = request.data.get("args") or {}

        warehouse = None
        if warehouse_id:
            warehouse = resolve_scoped_warehouse(request.user, warehouse_id)
            if warehouse is None:
                return Response({"detail": "Warehouse not found in scope."}, status=status.HTTP_404_NOT_FOUND)

        try:
            orch = AgentOrchestrator(request.user, warehouse)
        except AIDisabled:
            return Response({"detail": "AI is disabled."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except AIAccessDenied as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)

        try:
            result = orch.chat(message, session_id=session_id, args=args)
        except AIRateLimited as exc:
            response = Response({"detail": str(exc), "reply": str(exc)}, status=429)
            for k, v in ai_security_headers().items():
                response[k] = v
            response["Retry-After"] = "60"
            return response
        except (AgentError, Exception) as exc:
            audit(request.user, "AGENT_ERROR", "AIUsageLog", None, request=request,
                  after={"error": redact_secrets(str(exc))})
            return Response(
                {"detail": "Agent error. Please try again.",
                 "reply": "I encountered an error processing your request."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        response = Response(result)
        for k, v in ai_security_headers().items():
            response[k] = v
        return response


class AgentSessionView(_AuthenticatedMixin, APIView):
    """Retrieve or list agent sessions.

    GET /api/agent/sessions/             — list sessions for the user
    GET /api/agent/sessions/<uuid>/      — get a session's conversation
    DELETE /api/agent/sessions/<uuid>/   — deactivate a session
    """

    def get(self, request, session_id=None):
        org = org_for(request.user)
        if session_id:
            try:
                session = AIAgentSession.objects.get(
                    session_id=session_id, user=request.user, organization=org
                )
            except AIAgentSession.DoesNotExist:
                return Response({"detail": "Session not found."}, status=status.HTTP_404_NOT_FOUND)
            return Response({
                "session_id": session.session_id,
                "model": session.model,
                "provider": session.provider,
                "language": session.language,
                "warehouse_id": session.warehouse_id,
                "conversation": session.conversation,
                "is_active": session.is_active,
                "created_at": session.created_at,
                "updated_at": session.updated_at,
            })
        qs = AIAgentSession.objects.filter(user=request.user, organization=org, is_active=True).order_by("-created_at")[:50]
        return Response([
            {
                "session_id": s.session_id,
                "model": s.model,
                "provider": s.provider,
                "warehouse_id": s.warehouse_id,
                "created_at": s.created_at,
                "updated_at": s.updated_at,
            }
            for s in qs
        ])

    def delete(self, request, session_id):
        org = org_for(request.user)
        try:
            session = AIAgentSession.objects.get(
                session_id=session_id, user=request.user, organization=org
            )
        except AIAgentSession.DoesNotExist:
            return Response({"detail": "Session not found."}, status=status.HTTP_404_NOT_FOUND)
        session.is_active = False
        session.save(update_fields=["is_active"])
        audit(request.user, "AGENT_SESSION_CLOSED", "AIAgentSession", str(session.session_id),
              request=request)
        return Response({"status": "deactivated"})


def _serialize_proposal(proposal: AIActionProposal) -> dict:
    """Serialize an AIActionProposal for API output."""
    return {
        "id": str(proposal.proposal_id),
        "action_type": proposal.action_type,
        "tool_name": proposal.tool_name,
        "endpoint": proposal.endpoint,
        "proposal": proposal.proposal,
        "expected_impact": proposal.expected_impact,
        "warnings": proposal.warnings,
        "blocking_errors": proposal.blocking_errors,
        "validation_status": proposal.validation_status,
        "status": proposal.status,
        "confirmation_required": proposal.confirmation_required,
        "created_at": proposal.created_at,
        "updated_at": proposal.updated_at,
    }


class AgentProposalListView(_AuthenticatedMixin, APIView):
    """List AI action proposals for the authenticated user's organization.

    GET /api/agent/proposals/
    Accepts ``status`` (comma-separated: PENDING, CONFIRMED, REJECTED, CANCELLED)
    and ``action_type`` query params for filtering.
    """

    def get(self, request):
        if not is_ai_enabled(request.user):
            return Response({"detail": "AI is disabled."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        org = org_for(request.user)
        qs = AIActionProposal.objects.filter(organization=org)

        status_filter = request.query_params.get("status")
        if status_filter:
            statuses = [s.strip().upper() for s in status_filter.split(",")]
            qs = qs.filter(status__in=statuses)

        action_type_filter = request.query_params.get("action_type")
        if action_type_filter:
            qs = qs.filter(action_type=action_type_filter)

        qs = qs.order_by("-created_at")

        return Response({
            "proposals": [_serialize_proposal(p) for p in qs]
        })


class AgentProposalDetailView(_AuthenticatedMixin, APIView):
    """Retrieve or act on a specific AI action proposal.

    GET    /api/agent/proposals/<pk>/         — retrieve proposal
    POST   /api/agent/proposals/<pk>/confirm/ — confirm a pending proposal

    Proposals are organization-scoped: accessing a proposal from another
    organization yields 403 Forbidden.
    """

    def get(self, request, pk):
        if not is_ai_enabled(request.user):
            return Response({"detail": "AI is disabled."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        org = org_for(request.user)
        try:
            proposal = AIActionProposal.objects.select_related("warehouse").get(
                proposal_id=pk, organization=org
            )
        except AIActionProposal.DoesNotExist:
            return Response({"detail": "Proposal not found."},
                            status=status.HTTP_404_NOT_FOUND)

        audit(request.user, "AI_PROPOSAL_VIEW", "AIActionProposal",
              str(proposal.proposal_id), request=request)
        return Response(_serialize_proposal(proposal))

    def post(self, request, pk):
        """Handle proposal confirmation or execution based on URL path.

        - POST /api/agent/proposals/<pk>/confirm/ — confirm a pending proposal
        - POST /api/agent/proposals/<pk>/execute/ — execute a confirmed proposal
        """
        if not is_ai_enabled(request.user):
            return Response({"detail": "AI is disabled."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        org = org_for(request.user)
        try:
            proposal = AIActionProposal.objects.get(
                proposal_id=pk, organization=org
            )
        except AIActionProposal.DoesNotExist:
            return Response({"detail": "Proposal not found."},
                            status=status.HTTP_404_NOT_FOUND)

        is_execute = request.path.endswith("/execute/")
        if is_execute:
            return self._execute_proposal(request, proposal)
        return self._confirm_proposal(request, proposal)

    def _confirm_proposal(self, request, proposal):
        """Confirm a pending AI action proposal (Phase 2.4)."""
        if not proposal.can_confirm():
            return Response(
                {"detail": f"Proposal cannot be confirmed (status={proposal.status}, "
                           f"validation={proposal.validation_status})."},
                status=status.HTTP_409_CONFLICT
            )

        if proposal.blocking_errors:
            return Response(
                {"detail": "Proposal has blocking errors and cannot be confirmed.",
                 "blocking_errors": proposal.blocking_errors},
                status=status.HTTP_409_CONFLICT
            )

        if not proposal.confirmation_required:
            return Response(
                {"detail": "Proposal does not require confirmation.",
                 "status": proposal.status},
                status=status.HTTP_400_BAD_REQUEST
            )

        token = request.data.get("confirmation_token", "")
        proposal.reviewed_by = request.user
        proposal.confirm(confirmation_token=token)
        audit(request.user, "AI_PROPOSAL_CONFIRMED", "AIActionProposal",
              str(proposal.proposal_id), request=request,
              after={"action_type": proposal.action_type, "endpoint": proposal.endpoint})

        return Response({
            "status": "confirmed",
            "proposal_id": str(proposal.proposal_id),
            "proposal": _serialize_proposal(proposal)
        })

    def _execute_proposal(self, request, proposal):
        """Execute a confirmed AI action proposal (Phase 2.5).

        POST /api/agent/proposals/<pk>/execute/

        Re-validates authorization, org scope, warehouse scope, stock levels,
        and idempotency before executing through the existing inventory service.
        All execution happens in an atomic transaction.
        """
        from app.services import execute_ai_proposal

        token = request.data.get("confirmation_token", "")
        result = execute_ai_proposal(proposal, request.user, confirmation_token=token)

        if result["success"]:
            audit(request.user, "AI_PROPOSAL_EXECUTED", "AIActionProposal",
                  str(proposal.proposal_id), request=request,
                  after={"receipt": result["execution_receipt"]})
            return Response({
                "status": "executed",
                "proposal_id": str(proposal.proposal_id),
                "execution_receipt": result["execution_receipt"],
                "proposal": _serialize_proposal(proposal),
            })
        else:
            audit(request.user, "AI_PROPOSAL_EXECUTION_FAILED", "AIActionProposal",
                  str(proposal.proposal_id), request=request,
                  after={"error": result["error"]})
            return Response({
                "status": "failed",
                "proposal_id": str(proposal.proposal_id),
                "error": result["error"],
            }, status=status.HTTP_409_CONFLICT)


class AIInsightJobView(_AuthenticatedMixin, APIView):
    """API for viewing and managing scheduled AI insight jobs (Phase 2.8).

    GET  /api/agent/jobs/                 — list jobs for the user's org
    GET  /api/agent/jobs/<pk>/            — retrieve a specific job
    POST /api/agent/jobs/<pk>/run/        — manually trigger a job
    POST /api/agent/jobs/<pk>/toggle/     — enable/disable a job
    GET  /api/agent/jobs/metrics/         — operational metrics for the org
    GET  /api/agent/jobs/<pk>/history/    — last N run histories for a job
    """

    def get(self, request, pk=None):
        """Handle both list and detail GET."""
        if pk is None:
            return self._list(request)
        return self._retrieve(request, pk)

    def _list(self, request):
        org = org_for(request.user)
        if not org:
            return Response({'detail': 'No organization found.'}, status=400)
        jobs = AIInsightJob.objects.filter(organization=org)
        wh_id = request.query_params.get('warehouse_id')
        if wh_id:
            jobs = jobs.filter(warehouse_id=wh_id)
        job_type = request.query_params.get('type')
        if job_type:
            jobs = jobs.filter(job_type=job_type)
        enabled = request.query_params.get('enabled')
        if enabled is not None:
            jobs = jobs.filter(is_enabled=enabled.lower() == 'true')
        jobs = jobs.order_by('-last_run_at')[:50]
        return Response([self._serialize_job(j) for j in jobs])

    def _retrieve(self, request, pk):
        org = org_for(request.user)
        if not org:
            return Response({'detail': 'No organization found.'}, status=400)
        try:
            job = AIInsightJob.objects.get(pk=pk, organization=org)
        except AIInsightJob.DoesNotExist:
            return Response({'detail': 'Job not found.'}, status=404)
        return Response(self._serialize_job(job))

    def post(self, request, pk):
        """Handle POST to /run/ or /toggle/ based on URL path."""
        org = org_for(request.user)
        if not org:
            return Response({'detail': 'No organization found.'}, status=400)
        try:
            job = AIInsightJob.objects.get(pk=pk, organization=org)
        except AIInsightJob.DoesNotExist:
            return Response({'detail': 'Job not found.'}, status=404)

        is_run = request.path.endswith('/run/')
        is_toggle = request.path.endswith('/toggle/')

        if is_run:
            return self._run_job(request, job)
        elif is_toggle:
            return self._toggle_job(request, job)

        return Response({'detail': 'Unknown action.'}, status=400)

    def _run_job(self, request, job):
        if not _ai_admin_check(request.user):
            return Response({'detail': 'Permission denied.'}, status=403)
        from app.tasks import (
            ai_stockout_scan, ai_reorder_scan, ai_anomaly_scan,
            ai_requisition_review, ai_transfer_review, ai_audit_variance_review,
            ai_daily_brief, ai_weekly_summary,
        )
        task_map = {
            'STOCKOUT_SCAN': ai_stockout_scan,
            'REORDER_SCAN': ai_reorder_scan,
            'ANOMALY_SCAN': ai_anomaly_scan,
            'REQUISITION_REVIEW': ai_requisition_review,
            'TRANSFER_REVIEW': ai_transfer_review,
            'AUDIT_VARIANCE': ai_audit_variance_review,
            'DAILY_BRIEF': ai_daily_brief,
            'WEEKLY_SUMMARY': ai_weekly_summary,
        }
        task_fn = task_map.get(job.job_type)
        if not task_fn:
            return Response({'detail': f'Unknown job type: {job.job_type}'}, status=400)

        try:
            from celery import current_app
            task_fn.delay(
                organization_id=job.organization_id,
                warehouse_id=job.warehouse_id,
            )
            audit(request.user, 'AI_JOB_TRIGGERED', 'AIInsightJob',
                   str(job.id), request=request,
                   after={'job_type': job.job_type, 'mode': 'celery'})
            return Response({'status': 'triggered', 'job_id': str(job.id),
                             'job_type': job.job_type})
        except Exception:
            from app.agent.services import run_background_intelligence_job
            result = run_background_intelligence_job(
                job.job_type,
                organization_id=job.organization_id,
                warehouse_id=job.warehouse_id,
            )
            audit(request.user, 'AI_JOB_TRIGGERED', 'AIInsightJob',
                   str(job.id), request=request,
                   after={'job_type': job.job_type, 'mode': 'direct', 'result': result})
            return Response({'status': 'triggered', 'job_id': str(job.id),
                             'job_type': job.job_type, 'result': result})

    def _toggle_job(self, request, job):
        if not _ai_admin_check(request.user):
            return Response({'detail': 'Permission denied.'}, status=403)
        job.is_enabled = not job.is_enabled
        job.save(update_fields=['is_enabled'])
        audit(request.user, 'AI_JOB_TOGGLED', 'AIInsightJob',
               str(job.id), request=request,
               after={'is_enabled': job.is_enabled})
        return Response({'status': 'toggled', 'is_enabled': job.is_enabled,
                         'job_id': str(job.id)})

    def _serialize_job(self, job):
        return {
            'id': str(job.id),
            'job_type': job.job_type,
            'name_en': job.name_en,
            'is_enabled': job.is_enabled,
            'schedule': job.schedule,
            'cron_expression': job.cron_expression,
            'status': job.status,
            'last_run_at': job.last_run_at.isoformat() if job.last_run_at else None,
            'last_run_status': job.last_run_status,
            'last_run_duration_ms': job.last_run_duration_ms,
            'last_error': job.last_error,
            'run_count': job.run_count,
            'failure_count': job.failure_count,
            'consecutive_failures': job.consecutive_failures,
            'next_run_at': job.next_run_at.isoformat() if job.next_run_at else None,
            'warehouse_id': str(job.warehouse_id) if job.warehouse_id else None,
            'max_retries': job.max_retries,
            'timeout_seconds': job.timeout_seconds,
        }


class AIInsightJobMetricsView(_AuthenticatedMixin, APIView):
    """GET /api/agent/jobs/metrics/ — operational metrics for the user's org."""

    def get(self, request):
        org = org_for(request.user)
        if not org:
            return Response({'detail': 'No organization found.'}, status=400)
        from app.agent.services import get_job_metrics
        return Response(get_job_metrics(org))


class AIInsightJobHistoryView(_AuthenticatedMixin, APIView):
    """GET /api/agent/jobs/<job_id>/history/ — last N run histories for a job."""

    def get(self, request, pk):
        org = org_for(request.user)
        if not org:
            return Response({'detail': 'No organization found.'}, status=400)
        try:
            job = AIInsightJob.objects.get(pk=pk, organization=org)
        except AIInsightJob.DoesNotExist:
            return Response({'detail': 'Job not found.'}, status=404)
        limit = min(int(request.query_params.get('limit', 20)), 100)
        # Build a simple history from the job's run metadata
        history = []
        if job.last_run_at:
            history.append({
                'run_at': job.last_run_at.isoformat(),
                'status': job.last_run_status,
                'duration_ms': job.last_run_duration_ms,
                'result': job.last_run_result or {},
                'error': job.last_error,
            })
        return Response({'job_id': str(job.id), 'history': history[:limit]})


class AIHealthView(_AuthenticatedMixin, APIView):
    """GET /api/agent/health/ — operational health of AI subsystem."""

    def get(self, request):
        org = org_for(request.user)
        if not org:
            return Response({'detail': 'No organization found.'}, status=400)
        from app.ai.core import is_ai_enabled
        from app.ai.providers import get_ai_provider
        from app.models import AIModelVersion
        enabled = is_ai_enabled(request.user)
        provider = get_ai_provider()
        model = AIModelVersion.objects.filter(is_default=True, is_active=True).first()
        provider_health = provider.health() if hasattr(provider, 'health') else {'available': False}
        return Response({
            'ai_enabled': enabled,
            'model': model.model if model else None,
            'provider': provider.__class__.__name__,
            'provider_health': provider_health,
        })


class AIMetricsView(_AuthenticatedMixin, APIView):
    """GET /api/agent/metrics/ — aggregate AI usage metrics for the org."""

    def get(self, request):
        org = org_for(request.user)
        if not org:
            return Response({'detail': 'No organization found.'}, status=400)
        from app.models import AIUsageLog, AIActionProposal
        from django.db.models import Count, Avg, Q
        from django.utils import timezone
        import datetime as dt
        cutoff = timezone.now() - dt.timedelta(days=7)
        logs = AIUsageLog.objects.filter(organization=org, created_at__gte=cutoff)
        proposal_stats = AIActionProposal.objects.filter(
            organization=org, created_at__gte=cutoff
        ).values_list('status', flat=True)
        status_counts = {}
        for s in proposal_stats:
            status_counts[s] = status_counts.get(s, 0) + 1
        avg_latency = logs.aggregate(avg=Avg('latency_ms'))['avg'] or 0
        return Response({
            'total_requests': logs.count(),
            'error_count': logs.filter(status='ERROR').count(),
            'timeout_count': logs.filter(status='TIMEOUT').count(),
            'rate_limited_count': logs.filter(error_category='rate_limited').count(),
            'avg_latency_ms': int(avg_latency),
            'top_tools': list(
                logs.values_list('tool_names', flat=True)
                .filter(tool_names__len__gt=0)
                .order_by('-created_at')[:50]
            ),
            'proposals': status_counts,
        })


def redact_secrets(text):
    """Redact common secret patterns from text for safe logging."""
    import re
    patterns = [
        (r'sk-[a-zA-Z0-9]{20,}', '[REDACTED_OPENAI_KEY]'),
        (r'Bearer\s+[a-zA-Z0-9_.-]+', 'Bearer [REDACTED]'),
        (r'api[_-]?key\s*[=:]\s*["\']?[a-zA-Z0-9_-]{16,}', 'api_key=[REDACTED]'),
        (r'password\s*[=:]\s*["\']?[^\s"\']+["\']?', 'password=[REDACTED]'),
    ]
    result = str(text)
    for pattern, replacement in patterns:
        result = re.sub(pattern, replacement, result, flags=re.IGNORECASE)
    return result
