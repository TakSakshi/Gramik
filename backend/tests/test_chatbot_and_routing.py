from app.models import Cluster, Conversation, Order, PriceCurrent, Retailer, RetailerCluster
from app.services.price_simulator import run_price_ingestion


def test_retailer_onboarding_flow(client, db, seeded_core):
    """Test #11: Stateful Hindi/English onboarding creates and saves a new Retailer by PIN code."""
    phone = "+919899887766"

    r1 = client.post("/api/chat/simulator/webhook", json={"phone": phone, "message": "Namaste"})
    assert r1.status_code == 200
    assert "Language chunein" in r1.json()["reply"]

    r2 = client.post("/api/chat/simulator/webhook", json={"phone": phone, "message": "1"})
    assert "dukaan ka naam" in r2.json()["reply"].lower()

    r3 = client.post("/api/chat/simulator/webhook", json={"phone": phone, "message": "Awadh Agro Center"})
    assert "apna naam" in r3.json()["reply"].lower()

    r4 = client.post("/api/chat/simulator/webhook", json={"phone": phone, "message": "Alok Singh"})
    assert "pin code" in r4.json()["reply"].lower()

    r5 = client.post("/api/chat/simulator/webhook", json={"phone": phone, "message": "226001"})
    assert "Lucknow" in r5.json()["reply"]

    saved = db.query(Retailer).filter(Retailer.phone == phone).first()
    assert saved is not None
    assert saved.shop_name == "Awadh Agro Center"
    assert saved.owner_name == "Alok Singh"
    assert saved.district == "Lucknow"


def test_rate_query_order_creation_and_agent_handover_e2e(client, db, seeded_core):
    """Tests #12, #13, #14, #15 + Full End-to-End Acceptance Flow."""
    headers = seeded_core["headers"]
    dap = seeded_core["dap"]
    ag1 = seeded_core["ag1"]
    ag2 = seeded_core["ag2"]
    ret_lko = seeded_core["ret_lko"]
    l_lko = seeded_core["locations"][0]

    # Step 1-8: Run price simulator -> clustering -> alerts
    run_res = client.post(
        "/api/prices/run",
        json={"variation_percent": 4.0, "trigger_alerts": True},
        headers=headers,
    )
    assert run_res.status_code == 200

    # Assign ag1 explicitly to Lucknow DAP cluster so handover is deterministic
    pc_lko = db.query(PriceCurrent).filter(PriceCurrent.sku_id == dap.id, PriceCurrent.location_id == l_lko.id).first()
    cl = db.query(Cluster).filter(Cluster.id == pc_lko.cluster_id).first()
    cl.agent_id = ag1.id
    if not db.query(RetailerCluster).filter_by(retailer_id=ret_lko.id, cluster_id=cl.id).first():
        db.add(RetailerCluster(retailer_id=ret_lko.id, cluster_id=cl.id))
    db.commit()

    expected_unit_price = float(pc_lko.price)

    # Step 10: Retailer queries DAP price
    q_res = client.post(
        "/api/chat/simulator/webhook",
        json={"phone": ret_lko.phone, "message": "DAP ka rate"},
    )
    assert q_res.status_code == 200
    assert "DAP 50kg" in q_res.json()["reply"]
    assert "Stock: Available" in q_res.json()["reply"]

    # Step 11-12: Retailer initiates order -> quantity 20 -> confirms
    o1 = client.post("/api/chat/simulator/webhook", json={"phone": ret_lko.phone, "message": "1"})
    assert "Kitne bag" in o1.json()["reply"]

    o2 = client.post("/api/chat/simulator/webhook", json={"phone": ret_lko.phone, "message": "20"})
    assert "Cart:" in o2.json()["reply"]

    o3 = client.post("/api/chat/simulator/webhook", json={"phone": ret_lko.phone, "message": "1"})
    assert "GRM-" in o3.json()["reply"]

    order_row = db.query(Order).filter(Order.retailer_id == ret_lko.id).first()
    assert order_row is not None
    assert round(float(order_row.total), 2) == round(expected_unit_price * 20, 2)

    # Order status query
    st_res = client.post("/api/chat/simulator/webhook", json={"phone": ret_lko.phone, "message": "status"})
    assert order_row.order_number in st_res.json()["reply"]

    # Step 13-14: Retailer asks to talk to agent -> routed to ag1
    h_res = client.post(
        "/api/chat/simulator/webhook",
        json={"phone": ret_lko.phone, "message": "Agent se baat karni hai"},
    )
    assert h_res.status_code == 200
    assert ag1.name in h_res.json()["reply"]
    assert h_res.json()["routed_to_agent"] is True
    conv_id = h_res.json()["conversation_id"]

    # Step 15-17: Agent inspects conversation & replies -> appears in simulator
    detail = client.get(f"/api/conversations/{conv_id}", headers=seeded_core["agent1_headers"])
    assert detail.status_code == 200
    assert detail.json()["retailer_phone"] == ret_lko.phone
    assert len(detail.json()["current_prices"]) > 0

    reply_res = client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"body": "Namaste Ramesh ji, 20 bag DAP aaj dispatch karwa rahe hain."},
        headers=seeded_core["agent1_headers"],
    )
    assert reply_res.status_code == 200
    assert reply_res.json()["delivery_status"] == "DELIVERED"

    sim_view = client.get(f"/api/chat/conversations/{conv_id}")
    assert any("20 bag DAP aaj dispatch" in m["body"] for m in sim_view.json()["messages"])

    # Also test inactive agent fallback routing!
    ag1.active = False
    db.commit()
    ret_knp = seeded_core["ret_knp"]
    if not db.query(RetailerCluster).filter_by(retailer_id=ret_knp.id, cluster_id=cl.id).first():
        db.add(RetailerCluster(retailer_id=ret_knp.id, cluster_id=cl.id))
    db.commit()

    fallback_res = client.post(
        "/api/chat/simulator/webhook",
        json={"phone": ret_knp.phone, "message": "Talk to agent"},
    )
    assert fallback_res.status_code == 200
    assert ag2.name in fallback_res.json()["reply"]


def test_locked_deal_unaffected_by_price_change_and_dashboard_changes(client, db, seeded_core):
    """Website buyer order locks current prices; subsequent price changes do not affect the deal and appear in dashboard."""
    headers = seeded_core["headers"]
    dap = seeded_core["dap"]
    urea = seeded_core["urea"]
    l_lko = seeded_core["locations"][0]
    ret_lko = seeded_core["ret_lko"]

    # 1. Buyer places multi-item order on website at current Lucknow prices (DAP=1340, Urea=266)
    order_res = client.post(
        "/api/orders",
        json={
            "retailer_id": ret_lko.id,
            "district": "Lucknow",
            "items": [
                {"sku_id": dap.id, "quantity": 10, "location_id": l_lko.id},
                {"sku_id": urea.id, "quantity": 5, "location_id": l_lko.id},
            ],
        },
        headers=headers,
    )
    assert order_res.status_code == 201
    created = order_res.json()
    assert created["price_locked"] is True
    assert created["total"] == round(1340.0 * 10 + 266.0 * 5, 2)

    # 2. Price spikes on DAP (1340 -> 1500) after deal is locked
    upd = client.post(
        "/api/prices/update",
        json={"sku_id": dap.id, "location_id": l_lko.id, "new_price": 1500.0, "trigger_alerts": False},
        headers=headers,
    )
    assert upd.status_code == 200

    # 3. Verify locked deal total & unit_price remain completely unchanged while market comparison updates
    fetched = client.get(f"/api/orders/{created['id']}", headers=headers).json()
    assert fetched["total"] == round(1340.0 * 10 + 266.0 * 5, 2)
    dap_item = next(it for it in fetched["items"] if it["sku_id"] == dap.id)
    assert dap_item["unit_price"] == 1340.0
    assert dap_item["current_market_price"] == 1500.0
    assert fetched["current_market_total"] == round(1500.0 * 10 + 266.0 * 5, 2)

    # 4. Verify dashboard recent-activity exposes SKU price changes
    act = client.get("/api/dashboard/recent-activity", headers=headers).json()
    assert len(act["recent_price_changes"]) >= 1
    latest = act["recent_price_changes"][0]
    assert latest["product_name"] == "DAP 50kg"
    assert latest["previous_price"] == 1340.0
    assert latest["new_price"] == 1500.0

    # 5. Also verify chatbot quoted price locks before confirmation even if price changes mid-cart
    client.post("/api/chat/simulator/webhook", json={"phone": ret_lko.phone, "message": "DAP ka rate"})
    client.post("/api/chat/simulator/webhook", json={"phone": ret_lko.phone, "message": "1"})
    quote = client.post("/api/chat/simulator/webhook", json={"phone": ret_lko.phone, "message": "4"})
    assert "6000" in quote.json()["reply"]  # 4 x 1500

    # Price increases again to 1650 before user confirms "1"
    client.post(
        "/api/prices/update",
        json={"sku_id": dap.id, "location_id": l_lko.id, "new_price": 1650.0, "trigger_alerts": False},
        headers=headers,
    )
    confirm = client.post("/api/chat/simulator/webhook", json={"phone": ret_lko.phone, "message": "1"})
    assert "1500.00" in confirm.json()["reply"]
