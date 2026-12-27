"""Starts the web server: the Commerce API under /api and the MCP server at /mcp.

Run from the project root:  uvicorn main:app --app-dir backend --reload
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.accounts import router as accounts_router
from api.chat import router as chat_router
from api.groups import router as groups_router
from api.orders import router as orders_router
from api.restaurants import all_dishes as dishes_router
from api.restaurants import router as restaurants_router
from core.errors import TwiggyError
from db import get_pool, transaction
from mcp_server import mcp, mcp_app


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with mcp.session_manager.run():
        yield  # the server runs here
    get_pool().close()


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
# Any website may call us. That is safe because we never use cookies: a request only works
# if it carries a token, and another website can't read our users' tokens.
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
    expose_headers=["WWW-Authenticate"],
)
app.include_router(accounts_router)
app.include_router(restaurants_router)
app.include_router(dishes_router)
app.include_router(orders_router)
app.include_router(groups_router)
app.include_router(chat_router)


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


@app.get("/")
def home() -> dict:
    return {"name": "Twiggy", "mcp": "/mcp", "api_docs": "/docs", "health": "/api/health"}


@app.get("/api/health")
def health() -> dict:
    """Also wakes the database, which sleeps when nobody uses it."""
    with transaction() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}


# This must come last, because it receives every address not matched above.
app.mount("/", mcp_app)
