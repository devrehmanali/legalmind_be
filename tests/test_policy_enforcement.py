import inspect

from modules.documents import router as documents_router
from modules.auth.api import permission_route
from modules.audit import router as audit_router


def test_routes_no_permission_dependency():
    """Ensure none of the public router modules still reference the deprecated
    PermissionDepPolicy helper.  The policy engine should be invoked explicitly
    within route bodies instead of via FastAPI dependencies.
    """
    for module in (documents_router, permission_route, audit_router):
        src = inspect.getsource(module)
        assert "PermissionDepPolicy" not in src, f"{module.__name__} still imports PermissionDepPolicy"


def test_documents_routes_use_enforce_policy():
    """Basic smoke check that document routes call the policy engine."""
    src = inspect.getsource(documents_router)
    assert "enforce_policy" in src
