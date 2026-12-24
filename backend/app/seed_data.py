"""
One-command database seeder for Gramik Price Intelligence.
Usage:
  python -m app.seed_data          # seeds if empty
  python -m app.seed_data --reset  # clears and reseeds cleanly
"""
import argparse
import os
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import text

from app.database import SessionLocal
from app.models import (
    Agent,
    Cluster,
    ClusterChangeLog,
    ClusterMember,
    Conversation,
    Location,
    Message,
    NotificationLog,
    Order,
    OrderItem,
    PriceCurrent,
    PriceHistory,
    PriceRun,
    Product,
    Retailer,
    RetailerCluster,
    SystemConfig,
)
from app.security import hash_password
from app.services.clustering_service import recalculate_clusters
from app.services.config_service import DEFAULT_CONFIG_MAP

PRODUCTS_DATA = [
    # Fertilisers
    ("GRM-FERT-001", "DAP 50kg", ["dap", "dap 50", "iffco dap", "diammonium phosphate"], "Fertilisers", "IFFCO", "50kg", "bag", 1350),
    ("GRM-FERT-002", "Urea 45kg", ["urea", "urea 45", "neem urea"], "Fertilisers", "IFFCO", "45kg", "bag", 266),
    ("GRM-FERT-003", "NPK 12-32-16 50kg", ["npk", "npk 50kg", "npk 12 32 16"], "Fertilisers", "IFFCO", "50kg", "bag", 1470),
    ("GRM-FERT-004", "SSP 50kg", ["ssp", "single super phosphate", "ssp 50"], "Fertilisers", "Coromandel", "50kg", "bag", 460),
    ("GRM-FERT-005", "MOP Potash 50kg", ["mop", "potash", "muriate of potash"], "Fertilisers", "IPL", "50kg", "bag", 1700),
    ("GRM-FERT-006", "NPK 19-19-19 1kg", ["npk 19", "water soluble npk"], "Fertilisers", "Mahadhan", "1kg", "pack", 145),
    ("GRM-FERT-007", "Calcium Nitrate 25kg", ["calcium nitrate", "cn 25kg"], "Fertilisers", "Yara", "25kg", "bag", 1620),
    # Seeds
    ("GRM-SEED-001", "Hybrid Paddy Seed 6444 3kg", ["paddy seed", "dhan beej", "6444"], "Seeds", "Bayer Arize", "3kg", "pack", 1180),
    ("GRM-SEED-002", "Wheat Seed HD-2967 40kg", ["wheat seed", "gehu beej", "hd 2967"], "Seeds", "Shriram", "40kg", "bag", 1680),
    ("GRM-SEED-003", "Mustard Seed Pioneer 45S46 1kg", ["mustard seed", "sarson beej", "45s46"], "Seeds", "Pioneer", "1kg", "pack", 790),
    ("GRM-SEED-004", "Hybrid Maize Seed 5kg", ["maize seed", "makka beej"], "Seeds", "Dekalb", "5kg", "pack", 1950),
    ("GRM-SEED-005", "Moong Bean Seed 4kg", ["moong seed", "moong beej"], "Seeds", "Mahyco", "4kg", "pack", 820),
    ("GRM-SEED-006", "Potato Seed Kufri Bahar 50kg", ["potato seed", "aloo beej"], "Seeds", "Gramik Select", "50kg", "bag", 1420),
    ("GRM-SEED-007", "Berseem Fodder Seed 2kg", ["berseem", "chara beej"], "Seeds", "Advanta", "2kg", "pack", 540),
    # Crop Protection (Pesticides & Herbicides)
    ("GRM-PROT-001", "Glyphosate 41% SL 1L", ["glyphosate", "roundup", "herbicide"], "Crop Protection", "Bayer", "1L", "bottle", 520),
    ("GRM-PROT-002", "Imidacloprid 17.8% SL 250ml", ["imidacloprid", "confidor", "insecticide"], "Crop Protection", "Bayer", "250ml", "bottle", 435),
    ("GRM-PROT-003", "Chlorpyrifos 20% EC 1L", ["chlorpyrifos", "dursban", "pesticide"], "Crop Protection", "UPL", "1L", "bottle", 490),
    ("GRM-PROT-004", "Mancozeb 75% WP 500g", ["mancozeb", "dithane", "fungicide"], "Crop Protection", "UPL", "500g", "pack", 310),
    ("GRM-PROT-005", "Pendimethalin 30% EC 1L", ["pendimethalin", "stomp"], "Crop Protection", "BASF", "1L", "bottle", 615),
    ("GRM-PROT-006", "Azoxystrobin + Tebuconazole 250ml", ["azoxystrobin", "custodia"], "Crop Protection", "Adama", "250ml", "bottle", 760),
    ("GRM-PROT-007", "Cartap Hydrochloride 4% GR 5kg", ["cartap", "caldan"], "Crop Protection", "Dhanuka", "5kg", "pack", 580),
    ("GRM-PROT-008", "2,4-D Amine Salt 58% SL 500ml", ["2 4 d", "weedicide"], "Crop Protection", "Atul", "500ml", "bottle", 240),
    # Crop Nutrition
    ("GRM-NUTR-001", "Zinc Sulphate 33% 5kg", ["zinc", "zinc sulphate", "zinc 5kg"], "Crop Nutrition", "IFFCO", "5kg", "pack", 475),
    ("GRM-NUTR-002", "Sulphur 90% WDG 3kg", ["sulphur", "cosavet"], "Crop Nutrition", "Sulphur Mills", "3kg", "pack", 360),
    ("GRM-NUTR-003", "Humic Acid Bio-Stimulant 1L", ["humic acid", "bio stimulant"], "Crop Nutrition", "Biostadt", "1L", "bottle", 640),
    ("GRM-NUTR-004", "Boron 20% Micronutrient 500g", ["boron", "micronutrient"], "Crop Nutrition", "Aries Agro", "500g", "pack", 295),
    ("GRM-NUTR-005", "Nano Urea Liquid 500ml", ["nano urea", "iffco nano"], "Crop Nutrition", "IFFCO", "500ml", "bottle", 225),
    ("GRM-NUTR-006", "Seaweed Extract Granules 10kg", ["seaweed", "biovita", "sagarika"], "Crop Nutrition", "PI Industries", "10kg", "bucket", 710),
]

LOCATIONS_DATA = [
    ("Lucknow", "Lucknow Central Hub", "226001", "Transport Nagar, Kanpur Road, Lucknow, UP"),
    ("Lucknow", "Bakshi Ka Talab Store", "226201", "Sitapur Highway, BKT, Lucknow, UP"),
    ("Barabanki", "Barabanki Mandi Depot", "225001", "Nawabganj Mandi Road, Barabanki, UP"),
    ("Barabanki", "Ramsanehighat Hub", "225409", "Ayodhya Road, Barabanki, UP"),
    ("Sitapur", "Sitapur Krishi Kendra", "261001", "Eye Hospital Road, Sitapur, UP"),
    ("Sitapur", "Biswan Dark Store", "261201", "Mandi Samiti Complex, Biswan, Sitapur, UP"),
    ("Kanpur", "Kanpur Dehat Hub", "208001", "Fazalganj Industrial Area, Kanpur, UP"),
    ("Kanpur", "Bilhaur Agri Store", "209202", "GT Road, Bilhaur, Kanpur, UP"),
]

AGENTS_DATA = [
    ("Admin Coordinator", "+919000000001", "admin@gramik.in", "admin123", "admin"),
    ("Rajesh Sharma", "+919839100001", "rajesh@gramik.in", "gramik123", "agent"),
    ("Priya Verma", "+919839100002", "priya@gramik.in", "gramik123", "agent"),
    ("Amit Tiwari", "+919839100003", "amit@gramik.in", "gramik123", "agent"),
    ("Sunita Yadav", "+919839100004", "sunita@gramik.in", "gramik123", "agent"),
]

SHOP_PREFIXES = [
    "Kisan", "Gramin", "Bharat", "Shree", "Annadata", "Jai Jawan", "Navratna",
    "Harit", "Krishi", "Awadh", "Ganga", "Surya", "Lakshmi", "Shivam", "Maurya",
    "Verma", "Tiwari", "Patel", "Chauhan", "Yadav", "Mishra", "Gupta", "Singh",
    "Pradhan", "Saini", "Awasthi", "Pandey",
]
SHOP_SUFFIXES = [
    "Khad Beej Bhandar", "Agro Kendra", "Krishi Sewa Kendra", "Fertilizer Store",
    "Agri Mart", "Beej Agency", "Kisan Seva",
]
FIRST_NAMES = [
    "Ramesh", "Suresh", "Mahesh", "Dinesh", "Vijay", "Alok", "Manoj", "Deepak",
    "Anil", "Sanjay", "Pawan", "Vivek", "Nitin", "Harish", "Rakesh", "Mukesh",
    "Gaurav", "Ashish", "Pradeep", "Santosh",
]
LAST_NAMES = [
    "Maurya", "Verma", "Tiwari", "Yadav", "Patel", "Singh", "Mishra", "Gupta",
    "Chauhan", "Shukla", "Pandey", "Srivastava",
]

DISTRICT_PINS = {
    "Lucknow": ["226001", "226010", "226201", "226301"],
    "Barabanki": ["225001", "225121", "225409", "225305"],
    "Sitapur": ["261001", "261201", "261145", "261303"],
    "Kanpur": ["208001", "208020", "209202", "209304"],
}


def reset_database(db) -> None:
    tables = [
        "notification_log",
        "order_items",
        "orders",
        "message",
        "conversation",
        "retailer_cluster",
        "retailer",
        "cluster_change_log",
        "cluster_member",
        "price_history",
        "price_current",
        "cluster",
        "price_run",
        "agent",
        "location",
        "product",
        "system_config",
    ]
    if db.bind and db.bind.dialect.name == "sqlite":
        for table in tables:
            db.execute(text(f"DELETE FROM {table}"))
    else:
        db.execute(text(f"TRUNCATE TABLE {', '.join(tables)} RESTART IDENTITY CASCADE"))
    db.commit()


def seed_all(reset: bool = False) -> None:
    random.seed(42)
    db = SessionLocal()
    try:
        if reset:
            reset_database(db)

        if db.query(Product).count() > 0:
            print("Database already contains seeded data. Use --reset to reseed.")
            return

        # 1. System Config defaults
        from app.config import get_settings
        settings = get_settings()
        for k, meta in DEFAULT_CONFIG_MAP.items():
            db.add(SystemConfig(key=k, value=meta["default"](settings), description=meta["description"]))

        # 2. Agents
        agents = []
        for name, phone, email, pwd, role in AGENTS_DATA:
            ag = Agent(
                name=name,
                phone=phone,
                email=email,
                password_hash=hash_password(pwd),
                role=role,
                active=True,
            )
            db.add(ag)
            agents.append(ag)
        db.flush()
        sales_agents = [a for a in agents if a.role == "agent"]

        # 3. Products (28 SKUs)
        products = []
        base_prices = {}
        for sku, name, aliases, cat, brand, pack, unit, base_p in PRODUCTS_DATA:
            prod = Product(
                sku_code=sku,
                name=name,
                aliases=aliases,
                category=cat,
                brand=brand,
                pack_size=pack,
                unit=unit,
            )
            db.add(prod)
            products.append(prod)
            base_prices[sku] = base_p
        db.flush()

        # 4. Locations (4 districts x 2 dark stores = 8 locations)
        locations = []
        for dist, store, pin, addr in LOCATIONS_DATA:
            loc = Location(district=dist, dark_store_name=store, pin_code=pin, address=addr)
            db.add(loc)
            locations.append(loc)
        db.flush()

        # District price multipliers so K-Means discovers natural regional price clusters
        district_bias = {
            "Lucknow": 0.985,
            "Barabanki": 0.992,
            "Sitapur": 1.018,
            "Kanpur": 1.028,
        }

        # 5. Initial baseline PriceCurrent
        for prod in products:
            bp = base_prices[prod.sku_code]
            for loc in locations:
                bias = district_bias.get(loc.district, 1.0) + random.uniform(-0.008, 0.008)
                init_p = round(bp * bias, 2)
                db.add(
                    PriceCurrent(
                        sku_id=prod.id,
                        location_id=loc.id,
                        price=Decimal(str(init_p)),
                        previous_price=None,
                    )
                )
        db.flush()

        # 6. Simulate 24 historical hourly PriceRuns
        now = datetime.now(timezone.utc)
        all_pc = db.query(PriceCurrent).all()
        loc_map = {l.id: l for l in locations}
        prod_map = {p.id: p for p in products}

        for hour_idx in range(24):
            run_time = now - timedelta(hours=(24 - hour_idx))
            run = PriceRun(
                started_at=run_time,
                finished_at=run_time + timedelta(seconds=8),
                rows_in=len(all_pc),
                rows_changed=0,
                status="COMPLETED",
            )
            db.add(run)
            db.flush()

            changed = 0
            for pc in all_pc:
                old_p = float(pc.price)
                if hour_idx == 0:
                    new_p = old_p
                else:
                    # Periodically shift district pricing slightly to generate real cluster movements
                    if hour_idx in (8, 16, 23) and random.random() < 0.35:
                        delta_pct = random.choice([-1, 1]) * random.uniform(2.2, 4.2)
                    elif random.random() < 0.35:
                        delta_pct = random.uniform(-1.8, 1.8)
                    else:
                        delta_pct = 0.0
                    new_p = max(10.0, round(old_p * (1.0 + delta_pct / 100.0), 2))

                if abs(new_p - old_p) >= 0.01:
                    changed += 1
                    pc.previous_price = Decimal(str(round(old_p, 2)))
                    pc.price = Decimal(str(new_p))
                pc.updated_at = run_time

                db.add(
                    PriceHistory(
                        sku_id=pc.sku_id,
                        location_id=pc.location_id,
                        price=Decimal(str(new_p)),
                        previous_price=Decimal(str(round(old_p, 2))),
                        run_id=run.id,
                        recorded_at=run_time,
                    )
                )

            run.rows_changed = changed
            db.flush()

            # Run real K-Means clustering on key historical milestones so change log has real events
            milestones = (0, 23) if (settings.APP_ENV == "production" or os.environ.get("VERCEL")) else (0, 8, 16, 23)
            if hour_idx in milestones:
                recalculate_clusters(db, run_id=run.id)

        # Ensure even workload assignment across sales agents for all active clusters
        active_clusters = db.query(Cluster).filter(Cluster.is_active.is_(True)).order_by(Cluster.id.asc()).all()
        for idx, cl in enumerate(active_clusters):
            cl.agent_id = sales_agents[idx % len(sales_agents)].id
        db.flush()

        # 7. Seed 108 Retailers across the 4 UP districts
        districts_cycle = ["Lucknow", "Barabanki", "Sitapur", "Kanpur"]
        retailers = []
        for i in range(108):
            dist = districts_cycle[i % 4]
            pin = DISTRICT_PINS[dist][i % len(DISTRICT_PINS[dist])]
            prefix = SHOP_PREFIXES[i % len(SHOP_PREFIXES)]
            suffix = SHOP_SUFFIXES[(i // 3) % len(SHOP_SUFFIXES)]
            shop_name = f"{prefix} {suffix} #{i + 1}"
            owner_name = f"{FIRST_NAMES[i % len(FIRST_NAMES)]} {LAST_NAMES[(i * 3) % len(LAST_NAMES)]}"
            phone = f"+9198{10000000 + i:08d}"
            lang = "hi" if i % 5 != 0 else "en"
            r = Retailer(
                phone=phone,
                shop_name=shop_name,
                owner_name=owner_name,
                pin_code=pin,
                district=dist,
                language=lang,
            )
            db.add(r)
            retailers.append(r)
        db.flush()

        # Map each retailer to 4-6 relevant clusters in their district
        clusters_by_district = {d: [] for d in districts_cycle}
        for cl in active_clusters:
            members = db.query(ClusterMember).filter(ClusterMember.cluster_id == cl.id).all()
            cl_dists = {loc_map[m.location_id].district for m in members if m.location_id in loc_map}
            for d in cl_dists:
                if d in clusters_by_district:
                    clusters_by_district[d].append(cl)

        for idx, r in enumerate(retailers):
            dist_clusters = clusters_by_district.get(r.district, []) or active_clusters
            # Guarantee DAP 50kg & Urea 45kg clusters in retailer's district are always linked to first 40 retailers
            dap_prod = next((p for p in products if p.sku_code == "GRM-FERT-001"), None)
            chosen = []
            if dap_prod:
                for cl in dist_clusters:
                    if cl.sku_id == dap_prod.id:
                        chosen.append(cl)
            # Add 4 more rotating clusters
            for offset in range(4):
                if dist_clusters:
                    c = dist_clusters[(idx + offset) % len(dist_clusters)]
                    if c not in chosen:
                        chosen.append(c)
            for cl in chosen:
                db.add(RetailerCluster(retailer_id=r.id, cluster_id=cl.id))
        db.flush()

        # 8. Seed sample Orders (24 orders)
        order_statuses = ["CONFIRMED", "PROCESSING", "DISPATCHED", "DELIVERED"]
        for i in range(24):
            r = retailers[i * 2]
            prod = products[i % 10]
            pc = (
                db.query(PriceCurrent)
                .join(Location, PriceCurrent.location_id == Location.id)
                .filter(PriceCurrent.sku_id == prod.id, Location.district == r.district)
                .first()
            )
            unit_p = Decimal(str(pc.price)) if pc else Decimal("1350.00")
            qty = random.choice([5, 10, 15, 20, 30, 50])
            subtotal = unit_p * qty
            order = Order(
                order_number=f"GRM-{1001 + i}",
                retailer_id=r.id,
                status=order_statuses[i % len(order_statuses)],
                total=subtotal,
                created_at=now - timedelta(hours=random.randint(1, 22)),
            )
            db.add(order)
            db.flush()
            db.add(
                OrderItem(
                    order_id=order.id,
                    sku_id=prod.id,
                    quantity=qty,
                    unit_price=unit_p,
                    subtotal=subtotal,
                )
            )

        # 9. Seed sample Conversations & Messages (waiting, active, resolved, open)
        sample_scenarios = [
            (retailers[0], sales_agents[0], "WAITING_AGENT", "WAITING_AGENT", [
                ("INBOUND", "DAP ka rate kya hai aaj?"),
                ("OUTBOUND", "DAP 50kg - Rs. 1350/bag\nStock: Available\n\n1. Order karein\n2. Aur products\n3. Agent se baat karein"),
                ("INBOUND", "Agent se baat karni hai, 50 bag bulk discount chahiye."),
                ("OUTBOUND", f"Aapko {sales_agents[0].name} se jod rahe hain.\nWo jaldi reply karenge."),
            ]),
            (retailers[1], sales_agents[1], "AGENT_ACTIVE", "ACTIVE", [
                ("INBOUND", "Urea 45kg rate please"),
                ("OUTBOUND", "Urea 45kg - Rs. 266/bag\nStock: Available"),
                ("INBOUND", "Talk to agent regarding delivery slot in Barabanki"),
                ("OUTBOUND", f"Aapko {sales_agents[1].name} se jod rahe hain.\nWo jaldi reply karenge."),
                ("OUTBOUND", "Namaste! Main Priya bol rahi hoon. Kal subah 10 baje Barabanki depot se dispatch ho jayega."),
            ]),
            (retailers[2], sales_agents[2], "WAITING_AGENT", "WAITING_AGENT", [
                ("INBOUND", "NPK 12-32-16 aur Zinc ka combo rate bataiye"),
                ("INBOUND", "Help chahiye credit billing ke liye"),
                ("OUTBOUND", f"Aapko {sales_agents[2].name} se jod rahe hain.\nWo jaldi reply karenge."),
            ]),
            (retailers[3], sales_agents[3], "IDLE", "RESOLVED", [
                ("INBOUND", "SSP 50kg ka rate"),
                ("OUTBOUND", "SSP 50kg - Rs. 460/bag"),
                ("INBOUND", "Agent se baat karni hai"),
                ("OUTBOUND", "Namaste! Aapka order #GRM-1004 dispatch ho chuka hai."),
            ]),
            (retailers[4], None, "IDLE", "OPEN", [
                ("INBOUND", "DAP ka rate"),
                ("OUTBOUND", "DAP 50kg - Rs. 1350/bag\nStock: Available\n\n1. Order karein\n2. Aur products\n3. Agent se baat karein"),
            ]),
        ]

        for idx, (ret, ag, state, status, msgs) in enumerate(sample_scenarios):
            conv = Conversation(
                retailer_id=ret.id,
                agent_id=ag.id if ag else None,
                state=state,
                status=status,
                context_json={"last_sku_id": products[0].id},
                created_at=now - timedelta(hours=3 - (idx % 3)),
                updated_at=now - timedelta(minutes=15 * (idx + 1)),
            )
            db.add(conv)
            db.flush()
            for m_idx, (direction, body) in enumerate(msgs):
                db.add(
                    Message(
                        conversation_id=conv.id,
                        retailer_id=ret.id,
                        agent_id=ag.id if (direction == "OUTBOUND" and ag and m_idx >= 3) else None,
                        direction=direction,
                        body=body,
                        provider="simulator",
                        wa_message_id=f"seed_msg_{idx}_{m_idx}",
                        delivery_status="DELIVERED" if direction == "OUTBOUND" else "RECEIVED",
                        timestamp=now - timedelta(minutes=(30 - m_idx * 4 + idx * 5)),
                    )
                )

        # 10. Seed sample NotificationLog entries from latest price run
        last_run = db.query(PriceRun).order_by(PriceRun.id.desc()).first()
        if last_run and active_clusters:
            for i in range(6):
                r = retailers[i]
                cl = active_clusters[i % len(active_clusters)]
                prod = prod_map[cl.sku_id]
                msg_body = (
                    f"Rate update - {cl.label}\n\n"
                    f"{prod.name}:\n"
                    f"Rs. {float(cl.min_price):.0f} -> Rs. {float(cl.max_price):.0f}\n"
                    f"(+2.4%)\n\n"
                    f"Updated: {now.strftime('%d %b %Y, %I:%M %p UTC')}\n\n"
                    f"1. Order karein\n2. Agent se baat karein"
                )
                db.add(
                    NotificationLog(
                        retailer_id=r.id,
                        cluster_id=cl.id,
                        price_run_id=last_run.id,
                        message=msg_body,
                        notification_key=f"seed:run:{last_run.id}:ret:{r.id}:sku:{prod.id}",
                        status="DELIVERED",
                        retry_count=0,
                        sent_at=now - timedelta(minutes=20 - i * 2),
                    )
                )

        db.commit()
        print(
            f"Seeded successfully: {len(products)} SKUs, {len(locations)} locations, "
            f"{len(agents)} agents/admin, {len(retailers)} retailers, "
            f"{len(active_clusters)} active clusters, 24 price runs."
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed Gramik Price Intelligence database")
    parser.add_argument("--reset", action="store_true", help="Truncate all tables before seeding")
    args = parser.parse_args()
    seed_all(reset=args.reset)
