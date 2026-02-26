from typing import Any, Dict, Optional

from fastapi import Request

from core.schemas.response_models import ErrorDetail, ErrorResponse, SuccessResponse


def _get_request_id(request: Optional[Request]) -> Optional[str]:
    if not request:
        return None
    ctx = getattr(request.state, "context", None)
    if ctx and getattr(ctx, "request_id", None):
        return ctx.request_id
    return request.headers.get("X-Request-ID")


def make_success(data: Any = None, meta: Optional[Dict] = None, request: Optional[Request] = None):
    payload = SuccessResponse(data=data, meta=meta, requestId=_get_request_id(request))
    return payload


def make_error(code: str, message: str, details: Any = None, request: Optional[Request] = None):
    err = ErrorDetail(code=code, message=message, details=details)
    payload = ErrorResponse(error=err, requestId=_get_request_id(request))
    return payload
