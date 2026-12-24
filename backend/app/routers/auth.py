from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import ensure_cloud_initialized, get_db
from app.models import Agent
from app.schemas import AgentSummary, LoginRequest, TokenResponse
from app.security import create_access_token, get_current_agent, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    ensure_cloud_initialized()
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
