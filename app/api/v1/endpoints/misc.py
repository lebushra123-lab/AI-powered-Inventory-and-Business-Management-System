from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional

from app.db.session import get_db
from app.core.security import get_current_active_user, require_role
from app.models import Category, Customer
from app.schemas import CategoryCreate, CategoryUpdate, CategoryOut, CustomerCreate, CustomerOut

# ─── Categories ───────────────────────────────────────────────────────────────
categories_router = APIRouter(prefix="/categories", tags=["Categories"])

@categories_router.get("/", response_model=List[CategoryOut])
async def get_categories(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    return db.query(Category).all()

@categories_router.post("/", response_model=CategoryOut)
async def create_category(
    category: CategoryCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    existing = db.query(Category).filter(Category.name == category.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Category already exists")
    db_cat = Category(**category.model_dump())
    db.add(db_cat)
    db.commit()
    db.refresh(db_cat)
    return db_cat

@categories_router.put("/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: int,
    category_update: CategoryUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    cat = db.query(Category).filter(Category.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    for key, value in category_update.model_dump(exclude_unset=True).items():
        setattr(cat, key, value)
    db.commit()
    db.refresh(cat)
    return cat

@categories_router.delete("/{category_id}")
async def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin"))
):
    cat = db.query(Category).filter(Category.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    db.delete(cat)
    db.commit()
    return {"message": "Category deleted"}


# ─── Customers ────────────────────────────────────────────────────────────────
customers_router = APIRouter(prefix="/customers", tags=["Customers"])

@customers_router.get("/", response_model=List[CustomerOut])
async def get_customers(
    skip: int = 0, limit: int = 100,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    query = db.query(Customer)
    if search:
        query = query.filter(
            Customer.name.ilike(f"%{search}%") | Customer.phone.ilike(f"%{search}%")
        )
    return query.offset(skip).limit(limit).all()

@customers_router.post("/", response_model=CustomerOut)
async def create_customer(
    customer: CustomerCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    db_customer = Customer(**customer.model_dump())
    db.add(db_customer)
    db.commit()
    db.refresh(db_customer)
    return db_customer

@customers_router.get("/{customer_id}", response_model=CustomerOut)
async def get_customer(
    customer_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer

@customers_router.get("/{customer_id}/purchase-history")
async def get_customer_history(
    customer_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    from app.models import Sale
    from sqlalchemy import func
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    sales = db.query(Sale).filter(Sale.customer_id == customer_id).all()
    total_spent = sum(s.total for s in sales if s.status != "returned")
    
    return {
        "customer": {
            "id": customer.id,
            "name": customer.name,
            "loyalty_points": customer.loyalty_points
        },
        "total_orders": len(sales),
        "total_spent": round(total_spent, 2),
        "recent_orders": [
            {
                "invoice": s.invoice_number,
                "date": s.sale_date.isoformat(),
                "total": s.total,
                "status": s.status
            } for s in sorted(sales, key=lambda x: x.sale_date, reverse=True)[:10]
        ]
    }
