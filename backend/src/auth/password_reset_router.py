"""Public reset routes with sanitized validation errors."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth import password_resets, schemas
from src.core.config import settings
from src.core.dependencies import get_db

NO_STORE = {"Cache-Control": "no-store"}
INVALID_LINK = "Invalid or expired reset link"


class ResetRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request):
            try:
                response = await handler(request)
            except RequestValidationError:
                return JSONResponse({"detail": "Invalid password reset request"}, status_code=422, headers=NO_STORE)
            response.headers.update(NO_STORE)
            return response

        return handle


router = APIRouter(prefix="/password-reset", route_class=ResetRoute)


@router.post("/request", status_code=202)
async def request_reset(body: schemas.PasswordResetRequest, db: AsyncSession = Depends(get_db)):
    if not settings.SMTP_HOST:
        raise HTTPException(status_code=503, detail="Password reset email is unavailable", headers=NO_STORE)
    await password_resets.request_reset(db, body.email, body.language)
    return {"status": "accepted"}


@router.post("/check", status_code=204)
async def check_reset(body: schemas.PasswordResetToken, db: AsyncSession = Depends(get_db)):
    if not await password_resets.valid(db, body.token):
        raise HTTPException(status_code=400, detail=INVALID_LINK, headers=NO_STORE)
    return Response(status_code=204)


@router.post("/confirm", status_code=204)
async def confirm_reset(body: schemas.PasswordResetConfirm, db: AsyncSession = Depends(get_db)):
    if not await password_resets.reset(db, body.token, body.password):
        raise HTTPException(status_code=400, detail=INVALID_LINK, headers=NO_STORE)
    return Response(status_code=204)

