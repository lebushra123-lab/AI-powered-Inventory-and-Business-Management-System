"""
Seed script: creates initial admin user + sample data for testing.
Run: python seed.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

from app.db.session import SessionLocal, engine, Base
from app.core.security import get_password_hash
from app.models import Employee, Category, Supplier, Product
from datetime import date


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    # Check if already seeded
    if db.query(Employee).first():
        print("⚠️  Database already seeded. Skipping.")
        db.close()
        return

    print("🌱 Seeding database...")

    # ── Admin User ────────────────────────────────────────────────────────────
    admin = Employee(
        full_name="Admin User",
        email="admin@shop.com",
        hashed_password=get_password_hash("admin123"),
        role="admin",
        salary=80000,
        hire_date=date.today(),
        is_active=True
    )
    manager = Employee(
        full_name="Store Manager",
        email="manager@shop.com",
        hashed_password=get_password_hash("manager123"),
        role="manager",
        salary=60000,
        hire_date=date.today(),
        is_active=True
    )
    cashier = Employee(
        full_name="John Cashier",
        email="cashier@shop.com",
        hashed_password=get_password_hash("cashier123"),
        role="cashier",
        salary=35000,
        hire_date=date.today(),
        is_active=True
    )
    db.add_all([admin, manager, cashier])
    db.flush()

    # ── Categories ────────────────────────────────────────────────────────────
    categories = [
        Category(name="Electronics", description="Electronic devices and accessories"),
        Category(name="Beverages", description="Drinks and beverages"),
        Category(name="Snacks", description="Snacks and confectionery"),
        Category(name="Dairy", description="Milk, cheese, and dairy products"),
        Category(name="Clothing", description="Apparel and accessories"),
    ]
    db.add_all(categories)
    db.flush()

    # ── Suppliers ─────────────────────────────────────────────────────────────
    suppliers = [
        Supplier(
            name="TechDistrib Ltd",
            email="orders@techdistrib.com",
            phone="+1-800-TECH",
            contact_person="Alice Chen",
            payment_terms=30
        ),
        Supplier(
            name="FoodCo Wholesale",
            email="supply@foodco.com",
            phone="+1-800-FOOD",
            contact_person="Bob Khan",
            payment_terms=15
        ),
        Supplier(
            name="Fashion Forward",
            email="buy@fashionforward.com",
            phone="+1-800-FASHION",
            contact_person="Sara Ali",
            payment_terms=45
        ),
    ]
    db.add_all(suppliers)
    db.flush()

    # ── Products ──────────────────────────────────────────────────────────────
    products = [
        Product(
            name="Wireless Earbuds Pro",
            sku="ELEC-001",
            barcode="8901234567890",
            category_id=categories[0].id,
            supplier_id=suppliers[0].id,
            cost_price=25.00,
            selling_price=59.99,
            current_stock=45,
            min_stock_level=10,
            reorder_quantity=30,
        ),
        Product(
            name="USB-C Charging Cable",
            sku="ELEC-002",
            barcode="8901234567891",
            category_id=categories[0].id,
            supplier_id=suppliers[0].id,
            cost_price=3.50,
            selling_price=12.99,
            current_stock=8,  # Low stock!
            min_stock_level=20,
            reorder_quantity=100,
        ),
        Product(
            name="Cola 330ml",
            sku="BEV-001",
            barcode="5000112602649",
            category_id=categories[1].id,
            supplier_id=suppliers[1].id,
            cost_price=0.40,
            selling_price=1.20,
            current_stock=240,
            min_stock_level=50,
            reorder_quantity=200,
            unit="can"
        ),
        Product(
            name="Orange Juice 1L",
            sku="BEV-002",
            barcode="5000112602650",
            category_id=categories[1].id,
            supplier_id=suppliers[1].id,
            cost_price=0.90,
            selling_price=2.50,
            current_stock=5,  # Low stock!
            min_stock_level=20,
            reorder_quantity=60,
            unit="litre"
        ),
        Product(
            name="Chocolate Chip Cookies 200g",
            sku="SNK-001",
            barcode="5000118148811",
            category_id=categories[2].id,
            supplier_id=suppliers[1].id,
            cost_price=0.80,
            selling_price=2.49,
            current_stock=85,
            min_stock_level=25,
            reorder_quantity=100,
        ),
        Product(
            name="Fresh Milk 1L",
            sku="DAI-001",
            barcode="5000159484695",
            category_id=categories[3].id,
            supplier_id=suppliers[1].id,
            cost_price=0.65,
            selling_price=1.80,
            current_stock=30,
            min_stock_level=40,
            reorder_quantity=80,
            unit="litre"
        ),
        Product(
            name="Basic White T-Shirt",
            sku="CLO-001",
            barcode="1234567890123",
            category_id=categories[4].id,
            supplier_id=suppliers[2].id,
            cost_price=5.00,
            selling_price=19.99,
            current_stock=60,
            min_stock_level=15,
            reorder_quantity=50,
        ),
        Product(
            name="Bluetooth Speaker Mini",
            sku="ELEC-003",
            barcode="8901234567892",
            category_id=categories[0].id,
            supplier_id=suppliers[0].id,
            cost_price=15.00,
            selling_price=34.99,
            current_stock=0,  # Out of stock!
            min_stock_level=5,
            reorder_quantity=20,
        ),
    ]
    db.add_all(products)
    db.commit()

    print("✅ Seeded successfully!")
    print("\n📋 Login credentials:")
    print("  Admin:   admin@shop.com    / admin123")
    print("  Manager: manager@shop.com  / manager123")
    print("  Cashier: cashier@shop.com  / cashier123")
    print("\n🚀 Run the server: uvicorn app.main:app --reload")
    print("📖 API docs: http://localhost:8000/docs")

    db.close()


if __name__ == "__main__":
    seed()
