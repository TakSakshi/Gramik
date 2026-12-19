import json
from xml.sax.saxutils import escape
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.services.chatbot_service import process_inbound_message
from app.services.messaging.meta_provider import MetaWhatsAppProvider
from app.services.messaging.twilio_provider import TwilioWhatsAppProvider
from app.websocket_manager import ws_manager

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/twilio")
async def twilio_webhook(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    provider = TwilioWhatsAppProvider(settings)

    raw_body = await request.body()
    form_data = await request.form()
    params = {k: str(v) for k, v in form_data.items()}
    headers = {k.lower(): v for k, v in request.headers.items()}

    if not provider.verify_webhook(headers, raw_body, url=str(request.url), form_params=params):
        raise HTTPException(status_code=403, detail="Invalid Twilio webhook signature")

    norm = provider.receive_webhook(params)
    res = process_inbound_message(
        db,
        from_phone=norm.from_phone,
        body=norm.body,
        provider_name="twilio",
        wa_message_id=norm.wa_message_id,
    )

    if not res["duplicate"]:
        await ws_manager.broadcast(
            "new_retailer_message",
            {"conversation_id": res["conversation_id"], "retailer_id": res["retailer_id"], "body": norm.body},
        )
        if res["routed_to_agent"] and res["routed_info"]:
            await ws_manager.broadcast(
                "new_agent_conversation",
                {"conversation_id": res["conversation_id"], "agent_id": res["routed_info"]["agent"].id},
            )

    reply = res.get("reply")
    if reply:
        twiml = f"<Response><Message>{escape(reply)}</Message></Response>"
    else:
        twiml = "<Response/>"
    return Response(content=twiml, media_type="application/xml")


@router.get("/meta")
def meta_webhook_verify(
    hub_mode: str | None = Query(None, alias="hub.mode"),
    hub_verify_token: str | None = Query(None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(None, alias="hub.challenge"),
):
    settings = get_settings()
    if hub_mode == "subscribe" and settings.META_VERIFY_TOKEN and hub_verify_token == settings.META_VERIFY_TOKEN:
        return Response(content=hub_challenge or "", media_type="text/plain")
    raise HTTPException(status_code=403, detail="Meta webhook verification failed")


@router.post("/meta")
async def meta_webhook(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    provider = MetaWhatsAppProvider(settings)

    raw_body = await request.body()
    headers = {k.lower(): v for k, v in request.headers.items()}

    if not provider.verify_webhook(headers, raw_body, url=str(request.url)):
        raise HTTPException(status_code=403, detail="Invalid Meta webhook signature")

    payload = json.loads(raw_body.decode("utf-8") or "{}")
    norm = provider.receive_webhook(payload)
    if not norm.from_phone or not norm.body:
        return {"status": "ignored"}

    res = process_inbound_message(
        db,
        from_phone=norm.from_phone,
        body=norm.body,
        provider_name="meta",
        wa_message_id=norm.wa_message_id,
    )

    if not res["duplicate"]:
        await ws_manager.broadcast(
            "new_retailer_message",
            {"conversation_id": res["conversation_id"], "retailer_id": res["retailer_id"], "body": norm.body},
        )
        if res["routed_to_agent"] and res["routed_info"]:
            await ws_manager.broadcast(
                "new_agent_conversation",
                {"conversation_id": res["conversation_id"], "agent_id": res["routed_info"]["agent"].id},
            )

    return {"status": "ok", "conversation_id": res["conversation_id"], "reply": res.get("reply")}
