import json
import asyncio
import secrets
import socket
from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from config import settings
from dashboard.api import create_router

STATIC_DIR = Path(__file__).parent / "static"

# Connected WebSocket clients
clients: set[WebSocket] = set()

# Dashboard auth token (from .env or auto-generated)
_dashboard_token = settings.DASHBOARD_TOKEN or secrets.token_urlsafe(24)


def get_dashboard_token() -> str:
    return _dashboard_token


def _check_token(token: str) -> bool:
    if not _dashboard_token:
        return True
    return secrets.compare_digest(token, _dashboard_token)


async def broadcast(message: dict):
    global clients
    if not clients:
        return
    data = json.dumps(message, ensure_ascii=False, default=str)
    disconnected = set()
    for ws in clients:
        try:
            await ws.send_text(data)
        except Exception:
            disconnected.add(ws)
    clients -= disconnected


def create_app(logger, state: dict, tracker=None) -> FastAPI:
    app = FastAPI(title="MiroFish Dashboard", docs_url=None, redoc_url=None)

    # Set broadcast function in main module
    from main import set_broadcast
    set_broadcast(broadcast)

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Auth middleware
    @app.middleware("http")
    async def auth_middleware(request: Request, call_next):
        path = request.url.path

        # API routes require token
        if path.startswith("/api"):
            token = (
                request.headers.get("Authorization", "").replace("Bearer ", "")
                or request.query_params.get("token", "")
            )
            if not _check_token(token):
                return JSONResponse(
                    status_code=401,
                    content={"error": "Unauthorized"},
                )

        response = await call_next(request)

        # Prevent browser caching of static HTML files
        if path.startswith("/static") and path.endswith(".html"):
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"

        return response

    # API routes
    router = create_router(logger, state, tracker)
    app.include_router(router, prefix="/api")

    # WebSocket endpoint (token required as query param)
    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket, token: str = Query(default="")):
        if not _check_token(token):
            await ws.close(code=4001, reason="Unauthorized")
            return
        await ws.accept()
        clients.add(ws)
        try:
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            clients.discard(ws)
        except Exception:
            clients.discard(ws)

    # Serve static files
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    async def root(request: Request):
        qs = request.url.query
        target = "/static/index.html"
        if qs:
            target += "?" + qs
        return RedirectResponse(url=target)

    return app


async def start_server(app: FastAPI, host: str, port: int):
    import logging
    # Suppress uvicorn bind error noise (we handle it)
    logging.getLogger("uvicorn.error").setLevel(logging.CRITICAL)

    config = uvicorn.Config(app, host=host, port=port, log_level="error")
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None

    _bind_ok = {"value": False}

    async def _serve():
        try:
            await server.serve()
            _bind_ok["value"] = True
        except SystemExit:
            pass
        except OSError as e:
            if "10048" in str(e) or "Address already in use" in str(e):
                print(f"[Dashboard] Port {port} busy - will retry")
            else:
                print(f"[Dashboard] Server error: {e}")
        except Exception as e:
            print(f"[Dashboard] Server error: {e}")

    asyncio.create_task(_serve())
    await asyncio.sleep(2)

    # Check if server actually started
    if server.started:
        print(f"[Dashboard] Started on http://localhost:{port}")
        if _dashboard_token:
            print(f"[Dashboard] Access: http://localhost:{port}/?token={_dashboard_token}")
        else:
            print(f"[Dashboard] WARNING: No DASHBOARD_TOKEN set - running without auth")
    else:
        print(f"[Dashboard] Failed to bind port {port} - dashboard unavailable")
