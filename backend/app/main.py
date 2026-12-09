import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.exceptions import ConflictError, NotFoundError
from app.core.settings import BACKEND_DIR, settings
from app.routers.audio import router as audio_router
from app.routers.auth import router as auth_router
from app.routers.channel_messages import router as channel_messages_router
from app.routers.channel_user import router as channel_user_router
from app.routers.chat import router as chat_router
from app.routers.clinical_condition import router as clinical_condition_router
from app.routers.patient import router as patient_router
from app.routers.user import router as user_router

logging.basicConfig(level=logging.INFO)
logging.getLogger("app.pipeline").setLevel(settings.pipeline_log_level)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

app = FastAPI(title="NASC API")


@app.get("/health")
async def health():
    return {"status": "ok"}


app.include_router(auth_router)
app.include_router(user_router)
app.include_router(channel_user_router)
app.include_router(chat_router)
app.include_router(channel_messages_router)
app.include_router(audio_router)
app.include_router(patient_router)
app.include_router(clinical_condition_router)

app.mount(
    "/frontend",
    StaticFiles(
        directory=BACKEND_DIR / "frontend",
        html=True,
    ),
    name="frontend",
)


@app.exception_handler(NotFoundError)
async def not_found_handler(
    _: Request,
    exc: NotFoundError,
) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"detail": str(exc)},
    )


@app.exception_handler(ConflictError)
async def conflict_handler(_: Request, exc: ConflictError) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    _: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "detail": [
                {
                    "loc": error["loc"],
                    "msg": error["msg"],
                    "type": error["type"],
                }
                for error in exc.errors()
            ]
        },
    )
