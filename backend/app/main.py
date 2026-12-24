import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.models import Agent
from app.routers import (
    agents,
    auth,
    chat,
    clusters,
    conversations,
    dashboard,
    health,
    notifications,
    orders,
    prices,
    products,
    retailers,
    settings as settings_router,
    webhooks,
)
from app.security import decode_access_token
from app.services.price_simulator import stop_simulator
from app.websocket_manager import ws_manager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app_settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if app_settings.APP_ENV == "production":
        try:
            Base.metadata.create_all(bind=engine)
            db = SessionLocal()
            try:
                if db.query(Agent).count() == 0:
                    from app.seed_data import seed_all
                    seed_all(reset=False)
            finally:
                db.close()
        except Exception as exc:
            logging.getLogger(__name__).warning("Production startup DB init/seed skipped: %s", exc)
    yield
    stop_simulator()


app = FastAPI(
    title="Gramik Price Intelligence API",
    description="AI-Powered Price Clustering & Retailer Communication Platform",
    version="1.0.0",
    lifespan=lifespan,
)

allowed_origins = [
    app_settings.FRONTEND_URL,
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys(allowed_origins)),
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(products.router)
app.include_router(prices.router)
app.include_router(clusters.router)
app.include_router(retailers.router)
app.include_router(agents.router)
app.include_router(conversations.router)
app.include_router(orders.router)
app.include_router(chat.router)
app.include_router(webhooks.router)
app.include_router(notifications.router)
app.include_router(settings_router.router)


@app.websocket("/ws/updates")
async def websocket_updates(
    websocket: WebSocket,
    token: str | None = Query(None),
    channel: str = Query("dashboard"),
):
    """
    Authenticated WebSocket endpoint for real-time agent queues, simulator updates,
    price runs, clustering recalculations, and alerts.
    """
    if not token:
        await websocket.close(code=4001, reason="Authentication token required")
        return

    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        await websocket.close(code=4003, reason="Invalid or expired token")
        return

    agent_id = int(payload["sub"])
    role = str(payload.get("role", "agent"))
    await ws_manager.connect(websocket, agent_id=agent_id, role=role, channel=channel)
    try:
        while True:
            # Keep connection alive; ignore client ping frames/text
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)
