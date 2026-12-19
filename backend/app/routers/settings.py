from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Agent
from app.schemas import SettingsUpdateRequest
from app.security import get_current_agent
from app.services.config_service import get_all_config, set_config_value
from app.services.messaging import get_provider_status_summary
from app.services.price_simulator import get_simulator_status, start_simulator

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
def get_settings_view(
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    cfg = get_all_config(db)
    cfg["provider_status"] = get_provider_status_summary()
    cfg["simulator_status"] = get_simulator_status()
    return cfg


@router.put("")
def update_settings_view(
    payload: SettingsUpdateRequest,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    data = payload.model_dump(exclude_unset=True)
    for key, val in data.items():
        if isinstance(val, bool):
            set_config_value(db, key, "true" if val else "false")
        else:
            set_config_value(db, key, str(val))
    db.commit()

    # If simulator is running and interval changed, reschedule cleanly
    sim_stat = get_simulator_status()
    if "price_simulator_interval_minutes" in data and sim_stat["running"]:
        start_simulator(interval_minutes=int(data["price_simulator_interval_minutes"]))

    cfg = get_all_config(db)
    cfg["provider_status"] = get_provider_status_summary()
    cfg["simulator_status"] = get_simulator_status()
    return cfg
