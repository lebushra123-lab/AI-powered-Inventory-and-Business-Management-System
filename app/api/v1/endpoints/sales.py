from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime, date
import random, string

from app.db.session import get_db
from app.core.security import get_current_active_user, require_role
from app.models import Sale, SaleItem, Product, Customer, StockMovement
from app.schemas import SaleCreate, SaleOut

router = APIRouter(prefix="/sales", tags=["Sales"])


def generate_invoice_number() -> str:
    timestamp = datetime.now().strftime("%Y%m%d%H%M")
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"INV-{timestamp}-{suffix}"


@router.post("/", response_model=SaleOut)
async def create_sale(
    sale_data: SaleCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    """Create a new sale / invoice"""
    # Validate all products exist and have enough stock
    items_data = []
    subtotal = 0.0

    for item in sale_data.items:
        product = db.query(Product).filter(
            Product.id == item.product_id, Product.is_active == True
        ).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
        if product.current_stock < item.quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock for {product.name}. Available: {product.current_stock}"
            )

        item_total = (product.selling_price * item.quantity) - item.discount
        subtotal += item_total
        items_data.append({
            "product": product,
            "quantity": item.quantity,
            "unit_price": product.selling_price,
            "discount": item.discount,
            "total": item_total
        })

    total = subtotal - sale_data.discount + sale_data.tax

    # Create sale
    sale = Sale(
        invoice_number=generate_invoice_number(),
        customer_id=sale_data.customer_id,
        employee_id=current_user.id,
        payment_method=sale_data.payment_method,
        subtotal=subtotal,
        discount=sale_data.discount,
        tax=sale_data.tax,
        total=total,
        notes=sale_data.notes,
        status="confirmed",
        payment_status="pending"
    )
    db.add(sale)
    db.flush()

    # Create sale items and update stock
    for item_info in items_data:
        product = item_info["product"]
        old_stock = product.current_stock
        new_stock = old_stock - item_info["quantity"]

        sale_item = SaleItem(
            sale_id=sale.id,
            product_id=product.id,
            quantity=item_info["quantity"],
            unit_price=item_info["unit_price"],
            discount=item_info["discount"],
            total=item_info["total"]
        )
        db.add(sale_item)

        # Deduct stock
        product.current_stock = new_stock

        # Record stock movement
        movement = StockMovement(
            product_id=product.id,
            movement_type="out",
            quantity=item_info["quantity"],
            quantity_before=old_stock,
            quantity_after=new_stock,
            reference_id=sale.id,
            reference_type="sale",
            notes=f"Sale {sale.invoice_number}",
            created_by=current_user.id
        )
        db.add(movement)

    # Update customer loyalty points
    if sale_data.customer_id:
        customer = db.query(Customer).filter(Customer.id == sale_data.customer_id).first()
        if customer:
            customer.loyalty_points += int(total // 100)  # 1 point per 100 currency

    db.commit()
    db.refresh(sale)
    return sale


@router.get("/", response_model=List[SaleOut])
async def get_sales(
    skip: int = 0,
    limit: int = 50,
    customer_id: Optional[int] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    payment_status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    query = db.query(Sale)
    if customer_id:
        query = query.filter(Sale.customer_id == customer_id)
    if date_from:
        query = query.filter(Sale.sale_date >= datetime.combine(date_from, datetime.min.time()))
    if date_to:
        query = query.filter(Sale.sale_date <= datetime.combine(date_to, datetime.max.time()))
    if payment_status:
        query = query.filter(Sale.payment_status == payment_status)

    return query.order_by(Sale.sale_date.desc()).offset(skip).limit(limit).all()


@router.get("/{sale_id}", response_model=SaleOut)
async def get_sale(
    sale_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    sale = db.query(Sale).filter(Sale.id == sale_id).first()
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found")
    return sale


@router.patch("/{sale_id}/payment")
async def update_payment_status(
    sale_id: int,
    payment_status: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager", "cashier"))
):
    sale = db.query(Sale).filter(Sale.id == sale_id).first()
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found")
    sale.payment_status = payment_status
    db.commit()
    return {"message": f"Payment status updated to {payment_status}"}


@router.post("/{sale_id}/return")
async def process_return(
    sale_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    """Process a full sale return"""
    sale = db.query(Sale).filter(Sale.id == sale_id).first()
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found")
    if sale.status == "returned":
        raise HTTPException(status_code=400, detail="Sale already returned")

    # Return stock for all items
    for item in sale.items:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        old_stock = product.current_stock
        product.current_stock += item.quantity

        movement = StockMovement(
            product_id=product.id,
            movement_type="return",
            quantity=item.quantity,
            quantity_before=old_stock,
            quantity_after=product.current_stock,
            reference_id=sale.id,
            reference_type="return",
            notes=f"Return for {sale.invoice_number}",
            created_by=current_user.id
        )
        db.add(movement)

    sale.status = "returned"
    db.commit()
    return {"message": "Return processed successfully"}
