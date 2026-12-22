"""Starts the web server.

Run from the project root:  uvicorn main:app --app-dir backend --reload
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from api.accounts import router as accounts_router
from api.orders import router as orders_router
from api.restaurants import router as restaurants_router
from core.errors import TwiggyError
from db import get_pool


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield  # the server runs here
    get_pool().close()


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
app.include_router(accounts_router)
app.include_router(restaurants_router)
app.include_router(orders_router)


@app.exception_handler(TwiggyError)
def show_twiggy_error(request: Request, error: TwiggyError) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if error.status == 401 else None
    body = {"error": {"code": error.code, "message": error.message}}
    return JSONResponse(body, status_code=error.status, headers=headers)


@app.exception_handler(RequestValidationError)
def show_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    # FastAPI's default reply repeats what was sent, which could include a password.
    problems = [f"{'.'.join(map(str, e['loc'][1:])) or 'body'}: {e['msg']}" for e in error.errors()]
    body = {"error": {"code": "INVALID_INPUT", "message": "; ".join(problems)}}
    return JSONResponse(body, status_code=422)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}
