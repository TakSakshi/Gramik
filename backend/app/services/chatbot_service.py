import logging
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models import (
    Cluster,
    ClusterMember,
    Conversation,
    Location,
    Message,
    Order,
    OrderItem,
    PriceCurrent,
    Product,
    Retailer,
    RetailerCluster,
)
from app.services.alert_service import parse_recipient_phones
from app.services.config_service import get_config_value
from app.services.messaging import SimulatorProvider, get_messaging_provider, normalize_phone
from app.services.routing_service import assign_agent_to_conversation

logger = logging.getLogger(__name__)

PIN_DISTRICT_MAP = {
    "226": "Lucknow",
    "225": "Barabanki",
    "261": "Sitapur",
    "208": "Kanpur",
    "209": "Kanpur",
}


def _resolve_district_from_pin(db: Session, pin_code: str) -> str:
    loc = db.query(Location).filter(Location.pin_code == pin_code).first()
    if loc:
        return loc.district
    prefix = pin_code[:3]
    if prefix in PIN_DISTRICT_MAP:
        return PIN_DISTRICT_MAP[prefix]
    return "Lucknow"


def _find_product_from_text(db: Session, text: str) -> Optional[Product]:
    q = text.lower().strip()
    if not q:
        return None
    products = db.query(Product).all()
    # Exact / substring match on sku_code, name, or aliases (longest match first)
    scored: List[Tuple[int, Product]] = []
    for p in products:
        candidates = [p.name.lower(), p.sku_code.lower()] + [str(a).lower() for a in (p.aliases or [])]
        for cand in candidates:
            if not cand:
                continue
            if cand == q:
                scored.append((1000 + len(cand), p))
            elif re.search(rf"\b{re.escape(cand)}\b", q):
                scored.append((500 + len(cand), p))
            elif cand in q:
                scored.append((100 + len(cand), p))
    if not scored:
        return None
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[0][1]


def _get_current_price_for_retailer(
    db: Session, sku_id: int, district: str
) -> Optional[Tuple[PriceCurrent, Location]]:
    row = (
        db.query(PriceCurrent, Location)
        .join(Location, PriceCurrent.location_id == Location.id)
        .filter(PriceCurrent.sku_id == sku_id, Location.district == district)
        .order_by(PriceCurrent.updated_at.desc())
        .first()
    )
    if row:
        return row
    return (
        db.query(PriceCurrent, Location)
        .join(Location, PriceCurrent.location_id == Location.id)
        .filter(PriceCurrent.sku_id == sku_id)
        .order_by(PriceCurrent.updated_at.desc())
        .first()
    )


def _generate_order_number(db: Session) -> str:
    last = db.query(Order).order_by(Order.id.desc()).first()
    next_seq = 1001 + (last.id if last else 0)
    candidate = f"GRM-{next_seq}"
    while db.query(Order).filter(Order.order_number == candidate).first():
        next_seq += 1
        candidate = f"GRM-{next_seq}"
    return candidate


def _is_agent_handover_request(text: str) -> bool:
    q = text.lower().strip()
    triggers = [
        "agent se baat",
        "agent se bat",
        "talk to agent",
        "human support",
        "human agent",
        "help chahiye",
        "support",
        "customer care",
        "speak with agent",
        "speak to agent",
        "agent",
    ]
    return any(t in q for t in triggers)


def _is_onboarding_reset(text: str) -> bool:
    q = text.lower().strip()
    return q in {"namaste", "start", "register", "onboard", "nayi dukaan"}


def _link_retailer_to_district_clusters(db: Session, retailer: Retailer) -> None:
    clusters = (
        db.query(Cluster)
        .join(ClusterMember, ClusterMember.cluster_id == Cluster.id)
        .join(Location, Location.id == ClusterMember.location_id)
        .filter(Cluster.is_active.is_(True), Location.district == retailer.district)
        .distinct()
        .limit(8)
        .all()
    )
    for cl in clusters:
        exists = (
            db.query(RetailerCluster)
            .filter(RetailerCluster.retailer_id == retailer.id, RetailerCluster.cluster_id == cl.id)
            .first()
        )
        if not exists:
            db.add(RetailerCluster(retailer_id=retailer.id, cluster_id=cl.id))


def _format_rate_reply(product: Product, pc: PriceCurrent, lang: str) -> str:
    price_val = float(pc.price)
    price_disp = f"{int(round(price_val))}" if abs(price_val - round(price_val)) < 0.05 else f"{price_val:.2f}"
    ts = pc.updated_at.astimezone(timezone.utc).strftime("%d %b, %I:%M %p")
    if lang == "en":
        return (
            f"{product.name} - Rs. {price_disp}/{product.unit}\n"
            f"Stock: Available\n"
            f"Rate updated: {ts}\n\n"
            f"1. Place order\n"
            f"2. More products\n"
            f"3. Talk to agent"
        )
    return (
        f"{product.name} - Rs. {price_disp}/{product.unit}\n"
        f"Stock: Available\n"
        f"Rate updated: {ts}\n\n"
        f"1. Order karein\n"
        f"2. Aur products\n"
        f"3. Agent se baat karein"
    )


def _format_fallback(lang: str) -> str:
    if lang == "en":
        return (
            "Sorry, I didn't understand that.\n"
            "Choose an option or type a product name (e.g. 'DAP rate'):\n\n"
            "1. Check product rates\n"
            "2. Check order status\n"
            "3. Talk to human agent"
        )
    return (
        "Maaf kijiye, main samajh nahi paaya.\n"
        "Kripya option chunein ya product ka naam likhein (jaise 'DAP ka rate'):\n\n"
        "1. Product rate dekhein\n"
        "2. Order status dekhein\n"
        "3. Agent se baat karein"
    )


def process_inbound_message(
    db: Session,
    from_phone: str,
    body: str,
    provider_name: str = "simulator",
    wa_message_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Common stateful chatbot & webhook processor used identically by Simulator, Twilio, and Meta.
    Maintains all state in PostgreSQL and enforces duplicate wa_message_id protection.
    """
    phone = normalize_phone(from_phone)
    text = (body or "").strip()

    # Duplicate webhook protection
    if wa_message_id:
        dup = db.query(Message).filter(Message.wa_message_id == wa_message_id).first()
        if dup:
            return {
                "duplicate": True,
                "conversation_id": dup.conversation_id,
                "retailer_id": dup.retailer_id,
                "inbound_message": dup,
                "outbound_message": None,
                "reply": None,
                "routed_to_agent": False,
            }

    retailer = db.query(Retailer).filter(Retailer.phone == phone).first()
    is_new_retailer = False
    if retailer is None:
        is_new_retailer = True
        retailer = Retailer(
            phone=phone,
            shop_name="Pending Onboarding",
            owner_name="Pending",
            pin_code="000000",
            district="Lucknow",
            language="hi",
        )
        db.add(retailer)
        db.flush()

    conv = (
        db.query(Conversation)
        .filter(Conversation.retailer_id == retailer.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .first()
    )
    if conv is None:
        conv = Conversation(
            retailer_id=retailer.id,
            state="NEW" if is_new_retailer else "IDLE",
            status="OPEN",
            context_json={},
        )
        db.add(conv)
        db.flush()

    inbound_msg = Message(
        conversation_id=conv.id,
        retailer_id=retailer.id,
        direction="INBOUND",
        body=text,
        provider=provider_name,
        wa_message_id=wa_message_id or f"in_{uuid.uuid4().hex[:14]}",
        delivery_status="RECEIVED",
    )
    db.add(inbound_msg)
    db.flush()

    ctx = dict(conv.context_json or {})
    lang = retailer.language or "hi"
    reply_text: Optional[str] = None
    routed_info: Optional[Dict[str, Any]] = None

    # 1. Onboarding state machine
    if is_new_retailer or conv.state == "NEW" or (
        retailer.shop_name == "Pending Onboarding" and not conv.state.startswith("ONBOARDING_")
    ):
        conv.state = "ONBOARDING_LANG"
        reply_text = (
            "Gramik mein swagat hai!\n"
            "Language chunein:\n"
            "1. Hindi\n"
            "2. English"
        )
    elif conv.state == "ONBOARDING_LANG":
        q = text.lower()
        if q in {"1", "hindi", "hi"}:
            retailer.language = "hi"
            lang = "hi"
            conv.state = "ONBOARDING_SHOP"
            reply_text = "Apni dukaan ka naam bhejein."
        elif q in {"2", "english", "en"}:
            retailer.language = "en"
            lang = "en"
            conv.state = "ONBOARDING_SHOP"
            reply_text = "Please send your shop name."
        else:
            reply_text = "Language chunein:\n1. Hindi\n2. English"

    elif conv.state == "ONBOARDING_SHOP":
        if len(text) < 2:
            reply_text = "Kripya sahi dukaan ka naam bhejein." if lang == "hi" else "Please send a valid shop name."
        else:
            retailer.shop_name = text[:200]
            conv.state = "ONBOARDING_NAME"
            reply_text = "Apna naam bhejein." if lang == "hi" else "Please send your name."

    elif conv.state == "ONBOARDING_NAME":
        if len(text) < 2:
            reply_text = "Kripya apna sahi naam bhejein." if lang == "hi" else "Please send your valid name."
        else:
            retailer.owner_name = text[:150]
            conv.state = "ONBOARDING_PIN"
            reply_text = "Pin code bhejein." if lang == "hi" else "Please send your 6-digit PIN code."

    elif conv.state == "ONBOARDING_PIN":
        digits = re.sub(r"\D", "", text)
        if len(digits) != 6 or not digits.startswith(("1", "2", "3", "4", "5", "6", "7", "8", "9")):
            reply_text = (
                "Kripya 6 anko ka sahi PIN code bhejein (jaise 226001)."
                if lang == "hi"
                else "Please send a valid 6-digit PIN code (e.g. 226001)."
            )
        else:
            district = _resolve_district_from_pin(db, digits)
            retailer.pin_code = digits
            retailer.district = district
            _link_retailer_to_district_clusters(db, retailer)
            conv.state = "IDLE"
            if lang == "en":
                reply_text = (
                    f"Registration complete! Welcome {retailer.owner_name} ({retailer.shop_name}, {district}).\n\n"
                    f"Ask for any product rate (e.g. 'DAP rate'), check 'status', or say 'Talk to agent'."
                )
            else:
                reply_text = (
                    f"Registration poora hua! Swagat hai {retailer.owner_name} ({retailer.shop_name}, {district}).\n\n"
                    f"Aap kisi bhi product ka rate pooch sakte hain (jaise 'DAP ka rate'), 'status' dekh sakte hain, ya 'Agent se baat' likh sakte hain."
                )

    # 2. Explicit agent handover
    elif _is_agent_handover_request(text) or (conv.state == "SKU_MENU" and text.strip() == "3") or (
        conv.state == "MAIN_MENU" and text.strip() == "3"
    ):
        routed_info = assign_agent_to_conversation(db, conv, sku_id=ctx.get("last_sku_id"))
        agent_name = routed_info["agent"].name
        if lang == "en":
            reply_text = f"Connecting you to {agent_name}.\nThey will reply shortly."
        else:
            reply_text = f"Aapko {agent_name} se jod rahe hain.\nWo jaldi reply karenge."

    # 3. Conversation currently waiting or active with human agent
    elif conv.state in {"WAITING_AGENT", "AGENT_ACTIVE"} and conv.status in {"WAITING_AGENT", "ACTIVE"}:
        if text.lower() in {"menu", "bot", "reset"}:
            conv.state = "IDLE"
            conv.status = "OPEN"
            reply_text = (
                "Bot menu chalu hai. Product ka naam likhein (jaise 'DAP ka rate') ya 'status' likhein."
                if lang == "hi"
                else "Bot menu active. Type a product name (e.g. 'DAP rate') or 'status'."
            )
        else:
            # Leave reply_text=None so human agent responds via Agent Console!
            reply_text = None

    # 4. Greeting / Menu reset
    elif _is_onboarding_reset(text) or text.lower() in {"hi", "hello", "menu"}:
        conv.state = "MAIN_MENU"
        if lang == "en":
            reply_text = (
                f"Namaste {retailer.owner_name}! How can Gramik help today?\n"
                f"1. Check product rates (or type e.g. 'DAP rate')\n"
                f"2. Order status\n"
                f"3. Talk to agent"
            )
        else:
            reply_text = (
                f"Namaste {retailer.owner_name}! Gramik mein aapka swagat hai:\n"
                f"1. Product rate dekhein (ya likhein 'DAP ka rate')\n"
                f"2. Order status dekhein\n"
                f"3. Agent se baat karein"
            )

    # 5. Order confirmation step
    elif conv.state == "CONFIRMING_ORDER":
        q = text.lower()
        if q in {"1", "confirm", "haan", "yes", "ok"}:
            sku_id = ctx.get("pending_sku_id")
            qty = int(ctx.get("pending_qty") or 0)
            locked_quoted_price = ctx.get("pending_unit_price")
            pending_loc_id = ctx.get("pending_location_id")
            product = db.query(Product).filter(Product.id == sku_id).first()
            price_pair = _get_current_price_for_retailer(db, sku_id, retailer.district) if product else None
            if not product or qty <= 0 or (locked_quoted_price is None and not price_pair):
                conv.state = "IDLE"
                reply_text = "Order process nahi ho saka. Kripya dubara rate check karein."
            else:
                if locked_quoted_price is not None:
                    unit_price = Decimal(str(round(float(locked_quoted_price), 2)))
                    loc_id = pending_loc_id or (price_pair[1].id if price_pair else None)
                else:
                    pc, loc = price_pair
                    unit_price = Decimal(str(round(float(pc.price), 2)))
                    loc_id = loc.id
                subtotal = unit_price * qty
                order_num = _generate_order_number(db)
                now = datetime.now(timezone.utc)
                order = Order(
                    order_number=order_num,
                    retailer_id=retailer.id,
                    district=retailer.district,
                    status="CONFIRMED",
                    total=subtotal,
                    price_locked=True,
                    locked_at=now,
                )
                db.add(order)
                db.flush()
                db.add(
                    OrderItem(
                        order_id=order.id,
                        sku_id=product.id,
                        location_id=loc_id,
                        quantity=qty,
                        unit_price=unit_price,
                        subtotal=subtotal,
                    )
                )
                conv.state = "IDLE"
                ctx.pop("pending_sku_id", None)
                ctx.pop("pending_qty", None)
                ctx.pop("pending_unit_price", None)
                ctx.pop("pending_location_id", None)
                if lang == "en":
                    reply_text = f"Order #{order_num} placed & price locked at Rs. {float(unit_price):.2f}/{product.unit}.\nType 'status' to check order status."
                else:
                    reply_text = f"Order #{order_num} place ho gaya (Rate locked @ Rs. {float(unit_price):.2f}/{product.unit}).\nStatus ke liye 'status' likhein."
        elif q in {"2", "edit", "change"}:
            conv.state = "AWAITING_QTY"
            reply_text = "Kitne bag chahiye?" if lang == "hi" else "How many units do you want?"
        elif q in {"3", "cancel", "nahi", "no"}:
            conv.state = "IDLE"
            ctx.pop("pending_sku_id", None)
            ctx.pop("pending_qty", None)
            ctx.pop("pending_unit_price", None)
            ctx.pop("pending_location_id", None)
            reply_text = "Order cancel kar diya gaya." if lang == "hi" else "Order cancelled."
        else:
            reply_text = "1. Confirm\n2. Edit\n3. Cancel"

    # 6. Quantity input step
    elif conv.state == "AWAITING_QTY":
        nums = re.findall(r"\d+", text)
        if not nums or int(nums[0]) <= 0:
            reply_text = (
                "Kripya sahi sankhya bhejein (jaise 20)."
                if lang == "hi"
                else "Please enter a valid quantity (e.g. 20)."
            )
        else:
            qty = int(nums[0])
            sku_id = ctx.get("last_sku_id")
            product = db.query(Product).filter(Product.id == sku_id).first() if sku_id else None
            price_pair = _get_current_price_for_retailer(db, sku_id, retailer.district) if product else None
            if not product or not price_pair:
                conv.state = "IDLE"
                reply_text = "Product nahi mila. Kripya product ka naam likhein (jaise 'DAP ka rate')."
            else:
                pc, loc = price_pair
                unit_p = float(pc.price)
                total = round(unit_p * qty, 2)
                total_disp = f"{int(round(total))}" if abs(total - round(total)) < 0.05 else f"{total:.2f}"
                ctx["pending_sku_id"] = product.id
                ctx["pending_qty"] = qty
                ctx["pending_unit_price"] = round(unit_p, 2)
                ctx["pending_location_id"] = loc.id
                conv.state = "CONFIRMING_ORDER"
                reply_text = (
                    f"Cart:\n"
                    f"{product.name} x {qty} = Rs. {total_disp}\n\n"
                    f"1. Confirm\n"
                    f"2. Edit\n"
                    f"3. Cancel"
                )

    # 7. Order status query
    elif "status" in text.lower() or (conv.state == "MAIN_MENU" and text.strip() == "2"):
        latest_order = (
            db.query(Order)
            .filter(Order.retailer_id == retailer.id)
            .order_by(Order.created_at.desc(), Order.id.desc())
            .first()
        )
        if not latest_order:
            reply_text = (
                "Abhi koi order nahi mila. Order karne ke liye product ka rate poochein."
                if lang == "hi"
                else "No orders found yet. Ask for a product rate to place an order."
            )
        else:
            items = db.query(OrderItem).filter(OrderItem.order_id == latest_order.id).all()
            item_lines = []
            for it in items:
                prod = db.query(Product).filter(Product.id == it.sku_id).first()
                item_lines.append(f"- {prod.name if prod else it.sku_id} x {it.quantity}")
            items_txt = "\n".join(item_lines)
            total_disp = f"{float(latest_order.total):.2f}"
            reply_text = (
                f"Order #{latest_order.order_number}\n"
                f"Status: {latest_order.status}\n"
                f"{items_txt}\n"
                f"Total: Rs. {total_disp}"
            )

    # 8. Order initiation from SKU_MENU or direct "order"
    elif (
        (conv.state == "SKU_MENU" and (text.strip() == "1" or "order" in text.lower()))
        or text.lower().startswith("order")
    ):
        # If text includes a product name like "order dap", resolve it first
        mentioned_prod = _find_product_from_text(db, text)
        if mentioned_prod:
            ctx["last_sku_id"] = mentioned_prod.id
        if ctx.get("last_sku_id"):
            conv.state = "AWAITING_QTY"
            reply_text = "Kitne bag chahiye?" if lang == "hi" else "How many units do you want?"
        else:
            conv.state = "MAIN_MENU"
            reply_text = (
                "Kis product ka order karna hai? Product ka naam likhein (jaise 'DAP')."
                if lang == "hi"
                else "Which product would you like to order? Send the product name (e.g. 'DAP')."
            )

    # 9. Show more products
    elif (conv.state in {"SKU_MENU", "MAIN_MENU"} and text.strip() in {"1", "2"}) or any(
        w in text.lower() for w in ["aur product", "more product", "products", "list"]
    ):
        if conv.state == "MAIN_MENU" and text.strip() == "1":
            pass  # fall through to list products
        top_products = db.query(Product).order_by(Product.id.asc()).limit(6).all()
        lines = []
        for p in top_products:
            pair = _get_current_price_for_retailer(db, p.id, retailer.district)
            p_str = f"Rs. {float(pair[0].price):.0f}" if pair else "N/A"
            lines.append(f"- {p.name}: {p_str}/{p.unit}")
        header = "Aaj ke mukhya products:" if lang == "hi" else "Today's key products:"
        footer = (
            "\nRate jaanne ke liye product ka naam likhein (jaise 'DAP ka rate')."
            if lang == "hi"
            else "\nType a product name to check rates (e.g. 'DAP rate')."
        )
        reply_text = f"{header}\n" + "\n".join(lines) + footer
        conv.state = "IDLE"

    # 10. Product rate query (e.g. "DAP ka rate")
    else:
        matched_product = _find_product_from_text(db, text)
        if matched_product:
            price_pair = _get_current_price_for_retailer(db, matched_product.id, retailer.district)
            if price_pair:
                pc, loc = price_pair
                ctx["last_sku_id"] = matched_product.id
                ctx["last_location_id"] = loc.id
                conv.state = "SKU_MENU"
                reply_text = _format_rate_reply(matched_product, pc, lang)
            else:
                reply_text = f"{matched_product.name} ka rate abhi uplabdh nahi hai."
        else:
            reply_text = _format_fallback(lang)

    conv.context_json = ctx

    outbound_msg: Optional[Message] = None
    if reply_text is not None:
        if provider_name == "simulator":
            provider = SimulatorProvider()
            send_res = provider.send_message(retailer.phone, reply_text)
        elif provider_name == "twilio":
            # Twilio webhook delivers the reply directly via the TwiML HTTP response
            send_res = SimulatorProvider().send_message(retailer.phone, reply_text)
            send_res.provider = "twilio"
            send_res.status = "SENT"
        else:
            provider = get_messaging_provider(db)
            if provider.name == "twilio":
                only_group = (get_config_value(db, "twilio_only_broadcast_group") or "true").lower() == "true"
                group_phones = parse_recipient_phones(get_config_value(db, "whatsapp_alert_recipients"))
                if only_group and group_phones and retailer.phone not in group_phones:
                    provider = SimulatorProvider()
            send_res = provider.send_message(retailer.phone, reply_text)
        outbound_msg = Message(
            conversation_id=conv.id,
            retailer_id=retailer.id,
            direction="OUTBOUND",
            body=reply_text,
            provider=send_res.provider,
            wa_message_id=send_res.wa_message_id,
            delivery_status=send_res.status,
        )
        db.add(outbound_msg)

    db.commit()
    db.refresh(conv)
    db.refresh(inbound_msg)
    if outbound_msg:
        db.refresh(outbound_msg)

    return {
        "duplicate": False,
        "conversation_id": conv.id,
        "retailer_id": retailer.id,
        "inbound_message": inbound_msg,
        "outbound_message": outbound_msg,
        "reply": reply_text,
        "routed_to_agent": routed_info is not None,
        "routed_info": routed_info,
    }
