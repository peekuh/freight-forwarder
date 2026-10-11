from http import HTTPStatus

from ninja import NinjaAPI
from ninja.errors import ValidationError
from core.errors import DomainError
from freight.api import router as freight_router

api = NinjaAPI(title="Freight Forwarder", version="1.0")

@api.exception_handler(DomainError)
def domain_error(request, exc):
    return api.create_response(request, {"ok": False, "code": exc.code, "message": exc.message}, status=exc.status)


@api.exception_handler(ValidationError)
def invalid_input(request, exc):
    message = "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
        for error in exc.errors
    )
    return api.create_response(
        request,
        {"ok": False, "code": "invalid_input", "message": message},
        status=HTTPStatus.UNPROCESSABLE_ENTITY,
    )

api.add_router("", freight_router)
