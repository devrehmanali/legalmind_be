"""
Prometheus metrics exporter for authorization system.
"""

from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, Info, generate_latest

router = APIRouter(prefix="/metrics", tags=["Metrics"])


# Authorization Metrics
authz_permission_checks = Counter(
    "authz_permission_checks_total",
    "Total permission checks performed",
    ["permission", "decision", "user_role"],
)

authz_check_duration = Histogram(
    "authz_check_duration_seconds",
    "Duration of authorization checks",
    ["check_type"],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0],
)

authz_cache_operations = Counter(
    "authz_cache_operations_total",
    "Cache operations",
    ["operation", "result"],  # hit/miss/set/delete
)

authz_policy_evaluations = Counter(
    "authz_policy_evaluations_total", "ABAC policy evaluations", ["policy_name", "decision"]
)

authz_admin_actions = Counter(
    "authz_admin_actions_total", "Admin actions performed", ["action", "admin_user_id"]
)

authz_active_users = Gauge("authz_active_users_by_role", "Active users by role", ["role"])

authz_failed_access = Counter(
    "authz_failed_access_attempts_total", "Failed access attempts", ["resource_type", "reason"]
)

# System Info
authz_info = Info("authz_system", "Authorization system information")
authz_info.info({"version": "1.0.0", "type": "rbac_abac", "cache_backend": "redis"})


@router.get("/prometheus")
async def prometheus_metrics():
    """Expose metrics in Prometheus format"""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


# Helper functions for tracking
def track_permission_check(permission: str, decision: bool, user_role: str):
    """Track a permission check"""
    authz_permission_checks.labels(
        permission=permission, decision="allow" if decision else "deny", user_role=user_role
    ).inc()


def track_cache_operation(operation: str, result: str):
    """Track cache operation"""
    authz_cache_operations.labels(operation=operation, result=result).inc()


def track_policy_evaluation(policy_name: str, decision: str):
    """Track policy evaluation"""
    authz_policy_evaluations.labels(policy_name=policy_name, decision=decision).inc()
