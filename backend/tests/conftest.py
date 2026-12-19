import os
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg2://jaypathak@localhost:5432/gramik_test",
)
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["MESSAGING_PROVIDER"] = "simulator"

from app.config import get_settings
get_settings.cache_clear()

from app.database import Base, get_db
from app.main import app
from app.models import Agent, Location, PriceCurrent, Product, Retailer, RetailerCluster
from app.security import create_access_token, hash_password

test_engine = create_engine(TEST_DB_URL, pool_pre_ping=True)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="session", autouse=True)
def setup_test_schema():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture()
def db():
    session = TestingSessionLocal()
    # Clean all tables between tests for strict isolation
    table_names = [t.name for t in reversed(Base.metadata.sorted_tables)]
    session.execute(text(f"TRUNCATE TABLE {', '.join(table_names)} RESTART IDENTITY CASCADE"))
    session.commit()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def seeded_core(db):
    """Create minimal realistic test fixture: 2 agents, 2 SKUs, 4 locations, prices, 2 retailers."""
    admin = Agent(
        name="Admin User",
        phone="+919000000001",
        email="admin@gramik.in",
        password_hash=hash_password("admin123"),
        role="admin",
        active=True,
    )
    ag1 = Agent(
        name="Rajesh Sharma",
        phone="+919839100001",
        email="rajesh@gramik.in",
        password_hash=hash_password("gramik123"),
        role="agent",
        active=True,
    )
    ag2 = Agent(
        name="Priya Verma",
        phone="+919839100002",
        email="priya@gramik.in",
        password_hash=hash_password("gramik123"),
        role="agent",
        active=True,
    )
    db.add_all([admin, ag1, ag2])
    db.flush()

    dap = Product(
        sku_code="GRM-FERT-001",
        name="DAP 50kg",
        aliases=["dap", "dap 50"],
        category="Fertilisers",
        brand="IFFCO",
        pack_size="50kg",
        unit="bag",
    )
    urea = Product(
        sku_code="GRM-FERT-002",
        name="Urea 45kg",
        aliases=["urea"],
        category="Fertilisers",
        brand="IFFCO",
        pack_size="45kg",
        unit="bag",
    )
    db.add_all([dap, urea])
    db.flush()

    l_lko = Location(district="Lucknow", dark_store_name="Lucknow Hub", pin_code="226001", address="LKO")
    l_bbk = Location(district="Barabanki", dark_store_name="Barabanki Hub", pin_code="225001", address="BBK")
    l_stp = Location(district="Sitapur", dark_store_name="Sitapur Hub", pin_code="261001", address="STP")
    l_knp = Location(district="Kanpur", dark_store_name="Kanpur Hub", pin_code="208001", address="KNP")
    db.add_all([l_lko, l_bbk, l_stp, l_knp])
    db.flush()

    # Intentional bimodal pricing for DAP across districts (LKO/BBK ~1340, STP/KNP ~1420)
    db.add_all([
        PriceCurrent(sku_id=dap.id, location_id=l_lko.id, price=Decimal("1340.00")),
        PriceCurrent(sku_id=dap.id, location_id=l_bbk.id, price=Decimal("1350.00")),
        PriceCurrent(sku_id=dap.id, location_id=l_stp.id, price=Decimal("1415.00")),
        PriceCurrent(sku_id=dap.id, location_id=l_knp.id, price=Decimal("1425.00")),
        # Single location only for Urea to exercise small-group fallback
        PriceCurrent(sku_id=urea.id, location_id=l_lko.id, price=Decimal("266.00")),
    ])
    db.flush()

    ret_lko = Retailer(
        phone="+919811111111",
        shop_name="Kisan Beej Bhandar",
        owner_name="Ramesh Maurya",
        pin_code="226001",
        district="Lucknow",
        language="hi",
    )
    ret_knp = Retailer(
        phone="+919822222222",
        shop_name="Kanpur Krishi Kendra",
        owner_name="Suresh Tiwari",
        pin_code="208001",
        district="Kanpur",
        language="en",
    )
    db.add_all([ret_lko, ret_knp])
    db.commit()

    token = create_access_token({"sub": str(admin.id), "role": admin.role, "email": admin.email})
    agent1_token = create_access_token({"sub": str(ag1.id), "role": ag1.role, "email": ag1.email})

    return {
        "admin": admin,
        "ag1": ag1,
        "ag2": ag2,
        "dap": dap,
        "urea": urea,
        "locations": [l_lko, l_bbk, l_stp, l_knp],
        "ret_lko": ret_lko,
        "ret_knp": ret_knp,
        "headers": {"Authorization": f"Bearer {token}"},
        "agent1_headers": {"Authorization": f"Bearer {agent1_token}"},
    }
