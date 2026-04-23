from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.db.session import get_db
from app.core.security import get_current_active_user, require_role
from app.models import Product, Category, Supplier, StockMovement
from app.schemas import ProductCreate, ProductUpdate, ProductOut, StockAdjustment, StockMovementOut

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("/", response_model=List[ProductOut])
async def get_products(
    skip: int = 0,
    limit: int = 100,
    search: Optional[str] = None,
    category_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    low_stock_only: bool = False,
    is_active: Optional[bool] = True,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    """Get all products with optional filters"""
    query = db.query(Product)
    if is_active is not None:
        query = query.filter(Product.is_active == is_active)
    if search:
        query = query.filter(
            Product.name.ilike(f"%{search}%") |
            Product.sku.ilike(f"%{search}%") |
            Product.barcode.ilike(f"%{search}%")
        )
    if category_id:
        query = query.filter(Product.category_id == category_id)
    if supplier_id:
        query = query.filter(Product.supplier_id == supplier_id)
    if low_stock_only:
        # Filter where current_stock <= min_stock_level
        from sqlalchemy import text
        query = query.filter(Product.current_stock <= Product.min_stock_level)

    return query.offset(skip).limit(limit).all()


@router.post("/", response_model=ProductOut)
async def create_product(
    product: ProductCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    """Create a new product"""
    # Check SKU uniqueness
    existing = db.query(Product).filter(Product.sku == product.sku).first()
    if existing:
        raise HTTPException(status_code=400, detail="SKU already exists")

    db_product = Product(**product.model_dump())
    db.add(db_product)
    db.commit()
    db.refresh(db_product)

    # Record initial stock movement
    if db_product.current_stock > 0:
        movement = StockMovement(
            product_id=db_product.id,
            movement_type="in",
            quantity=db_product.current_stock,
            quantity_before=0,
            quantity_after=db_product.current_stock,
            reference_type="manual",
            notes="Initial stock",
            created_by=current_user.id
        )
        db.add(movement)
        db.commit()

    return db_product


@router.get("/{product_id}", response_model=ProductOut)
async def get_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@router.put("/{product_id}", response_model=ProductOut)
async def update_product(
    product_id: int,
    product_update: ProductUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    update_data = product_update.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(product, key, value)

    db.commit()
    db.refresh(product)
    return product


@router.delete("/{product_id}")
async def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin"))
):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    product.is_active = False  # Soft delete
    db.commit()
    return {"message": "Product deactivated successfully"}


@router.post("/adjust-stock", response_model=StockMovementOut)
async def adjust_stock(
    adjustment: StockAdjustment,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager", "warehouse"))
):
    """Manually adjust stock levels"""
    product = db.query(Product).filter(Product.id == adjustment.product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    old_stock = product.current_stock
    new_stock = old_stock + adjustment.quantity

    if new_stock < 0:
        raise HTTPException(status_code=400, detail="Stock cannot go below 0")

    product.current_stock = new_stock
    movement = StockMovement(
        product_id=product.id,
        movement_type="in" if adjustment.quantity > 0 else "out",
        quantity=abs(adjustment.quantity),
        quantity_before=old_stock,
        quantity_after=new_stock,
        reference_type="manual",
        notes=adjustment.notes,
        created_by=current_user.id
    )
    db.add(movement)
    db.commit()
    db.refresh(movement)
    return movement


@router.get("/{product_id}/stock-history", response_model=List[StockMovementOut])
async def get_stock_history(
    product_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    movements = db.query(StockMovement).filter(
        StockMovement.product_id == product_id
    ).order_by(StockMovement.created_at.desc()).all()
    return movements
