"""
Basic tests for the Inventory API.
Run: pytest tests/ -v
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.db.session import Base, get_db
from app.core.security import get_password_hash
from app.models import Employee

# ── Test DB (SQLite in-memory) ────────────────────────────────────────────────
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    # Create test admin
    db = TestingSessionLocal()
    admin = Employee(
        full_name="Test Admin",
        email="test@admin.com",
        hashed_password=get_password_hash("testpass123"),
        role="admin",
        is_active=True
    )
    db.add(admin)
    db.commit()
    db.close()
    yield
    Base.metadata.drop_all(bind=engine)


client = TestClient(app)


def get_auth_token():
    response = client.post("/api/v1/auth/login", data={
        "username": "test@admin.com",
        "password": "testpass123"
    })
    return response.json()["access_token"]


# ── Auth Tests ────────────────────────────────────────────────────────────────

def test_login_success():
    response = client.post("/api/v1/auth/login", data={
        "username": "test@admin.com",
        "password": "testpass123"
    })
    assert response.status_code == 200
    assert "access_token" in response.json()


def test_login_wrong_password():
    response = client.post("/api/v1/auth/login", data={
        "username": "test@admin.com",
        "password": "wrongpassword"
    })
    assert response.status_code == 401


def test_get_me():
    token = get_auth_token()
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == "test@admin.com"


def test_protected_without_token():
    response = client.get("/api/v1/products/")
    assert response.status_code == 401


# ── Category Tests ────────────────────────────────────────────────────────────

def test_create_and_get_category():
    token = get_auth_token()
    headers = {"Authorization": f"Bearer {token}"}

    # Create
    response = client.post("/api/v1/categories/", json={
        "name": "Electronics",
        "description": "Electronic devices"
    }, headers=headers)
    assert response.status_code == 200
    cat_id = response.json()["id"]

    # Get all
    response = client.get("/api/v1/categories/", headers=headers)
    assert response.status_code == 200
    assert any(c["id"] == cat_id for c in response.json())


# ── Product Tests ─────────────────────────────────────────────────────────────

def test_create_product():
    token = get_auth_token()
    headers = {"Authorization": f"Bearer {token}"}

    response = client.post("/api/v1/products/", json={
        "name": "Test Product",
        "sku": "TEST-001",
        "cost_price": 10.0,
        "selling_price": 25.0,
        "current_stock": 100,
        "min_stock_level": 10
    }, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["sku"] == "TEST-001"
    assert data["current_stock"] == 100


def test_duplicate_sku_rejected():
    token = get_auth_token()
    headers = {"Authorization": f"Bearer {token}"}

    product_data = {
        "name": "Product A",
        "sku": "SAME-SKU",
        "cost_price": 5.0,
        "selling_price": 10.0
    }
    client.post("/api/v1/products/", json=product_data, headers=headers)
    response = client.post("/api/v1/products/", json=product_data, headers=headers)
    assert response.status_code == 400


def test_get_products():
    token = get_auth_token()
    headers = {"Authorization": f"Bearer {token}"}

    response = client.get("/api/v1/products/", headers=headers)
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
