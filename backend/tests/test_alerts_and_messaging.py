import hashlib
import hmac
import json
from twilio.request_validator import RequestValidator

from app.config import get_settings
from app.models import Cluster, NotificationLog, PriceCurrent, Retailer, RetailerCluster
from app.services.alert_service import process_price_run_alerts
from app.services.config_service import set_config_value
from app.services.messaging import SimulatorProvider, get_messaging_provider
from app.services.price_simulator import run_price_ingestion


def test_threshold_targeting_and_duplicate_alert_prevention(db, seeded_core):
    """Tests #8, #9 & #10: >=2% threshold triggers alert ONLY for affected cluster retailers, and prevents duplicates."""
    dap = seeded_core["dap"]
    l_lko, _, _, l_knp = seeded_core["locations"]
    ret_lko = seeded_core["ret_lko"]
    ret_knp = seeded_core["ret_knp"]

    # First run creates clusters
    run_price_ingestion(db, trigger_alerts=False, price_overrides={})

    # Link ret_lko to Lucknow's DAP cluster and ret_knp to Kanpur's DAP cluster
    pc_lko = db.query(PriceCurrent).filter(PriceCurrent.sku_id == dap.id, PriceCurrent.location_id == l_lko.id).first()
    pc_knp = db.query(PriceCurrent).filter(PriceCurrent.sku_id == dap.id, PriceCurrent.location_id == l_knp.id).first()
    db.query(RetailerCluster).delete()
    db.add_all([
        RetailerCluster(retailer_id=ret_lko.id, cluster_id=pc_lko.cluster_id),
        RetailerCluster(retailer_id=ret_knp.id, cluster_id=pc_knp.cluster_id),
    ])
    db.commit()

    # Change ONLY Lucknow price by +4.5% (1340 -> 1400), keep Kanpur unchanged
    res = run_price_ingestion(
        db,
        trigger_alerts=True,
        price_overrides={(dap.id, l_lko.id): 1400.00},
    )

    assert res["alerts"]["sent"] == 1
    notifs = db.query(NotificationLog).all()
    assert len(notifs) == 1
    assert notifs[0].retailer_id == ret_lko.id
    assert "DAP 50kg" in notifs[0].message
    assert "1340 -> Rs. 1400" in notifs[0].message

    # Re-running alert processor for the same price_run_id must NOT duplicate alerts
    dup_res = process_price_run_alerts(db, price_run_id=res["run_id"])
    assert dup_res["sent"] == 0
    assert dup_res["skipped"] == 1
    assert db.query(NotificationLog).count() == 1


def test_messaging_provider_fallback(db, monkeypatch):
    """Test #16: Selecting twilio/meta without credentials falls back cleanly to SimulatorProvider."""
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "")
    monkeypatch.setenv("META_WHATSAPP_TOKEN", "")
    get_settings.cache_clear()

    provider_tw = get_messaging_provider(db, provider_override="twilio")
    assert isinstance(provider_tw, SimulatorProvider)

    provider_meta = get_messaging_provider(db, provider_override="meta")
    assert isinstance(provider_meta, SimulatorProvider)


def test_webhook_signature_validation(client, db, seeded_core, monkeypatch):
    """Test #17: Twilio and Meta webhooks reject invalid signatures and accept valid signed requests."""
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "test_twilio_secret")
    monkeypatch.setenv("META_APP_SECRET", "test_meta_secret")
    get_settings.cache_clear()

    # 1. Invalid Twilio signature -> 403
    bad_tw = client.post(
        "/api/webhooks/twilio",
        data={"From": "whatsapp:+919811111111", "Body": "DAP ka rate", "MessageSid": "SM123"},
        headers={"X-Twilio-Signature": "invalid"},
    )
    assert bad_tw.status_code == 403

    # 2. Valid Twilio signature -> 200 TwiML
    url = "http://testserver/api/webhooks/twilio"
    form_params = {"From": "whatsapp:+919811111111", "Body": "DAP ka rate", "MessageSid": "SM12345"}
    sig = RequestValidator("test_twilio_secret").compute_signature(url, form_params)
    good_tw = client.post(
        "/api/webhooks/twilio",
        data=form_params,
        headers={"X-Twilio-Signature": sig},
    )
    assert good_tw.status_code == 200
    assert "DAP 50kg" in good_tw.text

    # 3. Invalid Meta signature -> 403
    meta_body = json.dumps({
        "entry": [{"changes": [{"value": {"messages": [{"from": "919811111111", "id": "wamid.1", "text": {"body": "DAP ka rate"}}]}}]}]
    }).encode("utf-8")
    bad_meta = client.post(
        "/api/webhooks/meta",
        content=meta_body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=deadbeef"},
    )
    assert bad_meta.status_code == 403

    # 4. Valid Meta signature -> 200
    meta_sig = "sha256=" + hmac.new(b"test_meta_secret", meta_body, hashlib.sha256).hexdigest()
    good_meta = client.post(
        "/api/webhooks/meta",
        content=meta_body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": meta_sig},
    )
    assert good_meta.status_code == 200
    assert "DAP 50kg" in good_meta.json()["reply"]

    get_settings.cache_clear()


def test_send_crop_message_endpoint(client, db, seeded_core):
    """Send live crop rate & advisory message via configured MessagingProvider."""
    dap = seeded_core["dap"]
    ret_lko = seeded_core["ret_lko"]
    headers = seeded_core["headers"]

    res = client.post(
        "/api/notifications/send-crop-message",
        json={
            "retailer_id": ret_lko.id,
            "sku_ids": [dap.id],
            "district": "Lucknow",
            "custom_message": "Kharif stock available today.",
            "language": "hi",
            "provider_override": "simulator",
        },
        headers=headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "DELIVERED"
    assert "DAP 50kg" in body["message"]
    assert "Kharif stock available today." in body["message"]
    assert db.query(NotificationLog).filter(NotificationLog.id == body["id"]).first() is not None


def test_group_auto_notify_on_price_update(db, seeded_core):
    """Every price update automatically sends WhatsApp notifications to all configured group numbers."""
    dap = seeded_core["dap"]
    l_lko = seeded_core["locations"][0]

    set_config_value(db, "whatsapp_alert_recipients", "7017336936, 9302284380")
    db.commit()

    res = run_price_ingestion(
        db,
        trigger_alerts=True,
        price_overrides={(dap.id, l_lko.id): 1355.00},  # < 2% manual tweak still notifies group!
    )
    assert res["group_alerts"]["recipients"] == 2
    assert res["group_alerts"]["sent"] == 2

    phones_notified = {
        r.phone
        for nl, r in db.query(NotificationLog, Retailer).join(Retailer, NotificationLog.retailer_id == Retailer.id).all()
    }
    assert "+917017336936" in phones_notified
    assert "+919302284380" in phones_notified
