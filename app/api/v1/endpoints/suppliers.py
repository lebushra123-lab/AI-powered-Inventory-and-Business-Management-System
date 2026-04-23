from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional

from app.db.session import get_db
from app.core.security import get_current_active_user, require_role
from app.models import Supplier, PurchaseOrder, PurchaseOrderItem, Product, StockMovement
from app.schemas import (
    SupplierCreate, SupplierUpdate, SupplierOut,
    PurchaseOrderCreate, PurchaseOrderUpdate, PurchaseOrderOut
)
from datetime import datetime
import random, string

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])


def generate_order_number() -> str:
    timestamp = datetime.now().strftime("%Y%m%d%H%M")
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"PO-{timestamp}-{suffix}"


# ─── Supplier CRUD ────────────────────────────────────────────────────────────

@router.get("/", response_model=List[SupplierOut])
async def get_suppliers(
    skip: int = 0, limit: int = 100,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    query = db.query(Supplier).filter(Supplier.is_active == True)
    if search:
        query = query.filter(Supplier.name.ilike(f"%{search}%"))
    return query.offset(skip).limit(limit).all()


@router.post("/", response_model=SupplierOut)
async def create_supplier(
    supplier: SupplierCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    db_supplier = Supplier(**supplier.model_dump())
    db.add(db_supplier)
    db.commit()
    db.refresh(db_supplier)
    return db_supplier


@router.get("/{supplier_id}", response_model=SupplierOut)
async def get_supplier(supplier_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_active_user)):
    supplier = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return supplier


@router.put("/{supplier_id}", response_model=SupplierOut)
async def update_supplier(
    supplier_id: int,
    supplier_update: SupplierUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    supplier = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    for key, value in supplier_update.model_dump(exclude_unset=True).items():
        setattr(supplier, key, value)
    db.commit()
    db.refresh(supplier)
    return supplier


# ─── Purchase Orders ──────────────────────────────────────────────────────────

@router.post("/purchase-orders/", response_model=PurchaseOrderOut)
async def create_purchase_order(
    order_data: PurchaseOrderCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    supplier = db.query(Supplier).filter(Supplier.id == order_data.supplier_id).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    subtotal = 0.0
    items_data = []

    for item in order_data.items:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
        item_total = item.quantity_ordered * item.unit_cost
        subtotal += item_total
        items_data.append({"product": product, **item.model_dump(), "total": item_total})

    order = PurchaseOrder(
        order_number=generate_order_number(),
        supplier_id=order_data.supplier_id,
        subtotal=subtotal,
        total=subtotal,
        expected_date=order_data.expected_date,
        notes=order_data.notes,
        created_by=current_user.id
    )
    db.add(order)
    db.flush()

    for item_info in items_data:
        po_item = PurchaseOrderItem(
            purchase_order_id=order.id,
            product_id=item_info["product_id"],
            quantity_ordered=item_info["quantity_ordered"],
            unit_cost=item_info["unit_cost"],
            total=item_info["total"]
        )
        db.add(po_item)

    db.commit()
    db.refresh(order)
    return order


@router.get("/purchase-orders/", response_model=List[PurchaseOrderOut])
async def get_purchase_orders(
    skip: int = 0, limit: int = 50,
    supplier_id: Optional[int] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    query = db.query(PurchaseOrder)
    if supplier_id:
        query = query.filter(PurchaseOrder.supplier_id == supplier_id)
    if status:
        query = query.filter(PurchaseOrder.status == status)
    return query.order_by(PurchaseOrder.created_at.desc()).offset(skip).limit(limit).all()


@router.patch("/purchase-orders/{order_id}/receive")
async def receive_purchase_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager", "warehouse"))
):
    """Mark purchase order as received and update stock"""
    order = db.query(PurchaseOrder).filter(PurchaseOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    if order.status == "delivered":
        raise HTTPException(status_code=400, detail="Order already received")

    for item in order.items:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        old_stock = product.current_stock
        product.current_stock += item.quantity_ordered
        item.quantity_received = item.quantity_ordered

        movement = StockMovement(
            product_id=product.id,
            movement_type="in",
            quantity=item.quantity_ordered,
            quantity_before=old_stock,
            quantity_after=product.current_stock,
            reference_id=order.id,
            reference_type="purchase",
            notes=f"Purchase {order.order_number}",
            created_by=current_user.id
        )
        db.add(movement)

    order.status = "delivered"
    order.received_date = datetime.now().date()
    db.commit()
    return {"message": "Purchase order received. Stock updated successfully."}
