from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import Base, engine, get_db
from app.models import Agent
from app.schemas import AgentSummary, LoginRequest, TokenResponse
from app.security import create_access_token, get_current_agent, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _ensure_seeded_if_cloud(db: Session) -> None:
    """In production/cloud serverless, create tables and seed if DB is empty."""
    if get_settings().APP_ENV != "production":
        return
    inspector = inspect(engine)
    if not inspector.has_table("agent"):
        Base.metadata.create_all(bind=engine)
    if db.query(Agent).count() == 0:
        from app.seed_data import seed_all
        seed_all(reset=False)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    _ensure_seeded_if_cloud(db)
    agent = db.query(Agent).filter(Agent.email == payload.email.strip().lower()).first()
    if not agent or not verify_password(payload.password, agent.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not agent.active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agent account is inactive",
        )
    token = create_access_token({"sub": str(agent.id), "role": agent.role, "email": agent.email})
    return TokenResponse(access_token=token, agent=AgentSummary.model_validate(agent))


@router.get("/me", response_model=AgentSummary)
def get_me(current_agent: Agent = Depends(get_current_agent)):
    return AgentSummary.model_validate(current_agent)
