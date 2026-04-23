from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, and_, extract
from typing import Optional, List
from datetime import datetime, date, timedelta
import pandas as pd
import io

from app.db.session import get_db
from app.core.security import get_current_active_user, require_role
from app.models import Sale, SaleItem, Product, Employee, Category, StockMovement

router = APIRouter(prefix="/reports", tags=["Reports & Dashboard"])


@router.get("/dashboard")
async def get_dashboard(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    """Main dashboard stats"""
    today = date.today()
    month_start = today.replace(day=1)

    # Revenue today
    revenue_today = db.query(func.sum(Sale.total)).filter(
        func.date(Sale.sale_date) == today,
        Sale.status != "returned"
    ).scalar() or 0

    # Revenue this month
    revenue_month = db.query(func.sum(Sale.total)).filter(
        Sale.sale_date >= datetime.combine(month_start, datetime.min.time()),
        Sale.status != "returned"
    ).scalar() or 0

    # Sales today
    sales_today = db.query(func.count(Sale.id)).filter(
        func.date(Sale.sale_date) == today
    ).scalar() or 0

    # Products stats
    total_products = db.query(func.count(Product.id)).filter(Product.is_active == True).scalar() or 0
    low_stock_count = db.query(func.count(Product.id)).filter(
        Product.is_active == True,
        Product.current_stock <= Product.min_stock_level
    ).scalar() or 0

    # Top products this month by quantity sold
    top_products = db.query(
        Product.name,
        Product.sku,
        func.sum(SaleItem.quantity).label("total_sold"),
        func.sum(SaleItem.total).label("total_revenue")
    ).join(SaleItem).join(Sale).filter(
        Sale.sale_date >= datetime.combine(month_start, datetime.min.time()),
        Sale.status != "returned"
    ).group_by(Product.id, Product.name, Product.sku).order_by(
        func.sum(SaleItem.quantity).desc()
    ).limit(5).all()

    # Recent sales (last 5)
    recent_sales = db.query(Sale).order_by(Sale.sale_date.desc()).limit(5).all()

    # Total employees
    total_employees = db.query(func.count(Employee.id)).filter(Employee.is_active == True).scalar() or 0

    # Pending purchase orders
    from app.models import PurchaseOrder
    pending_orders = db.query(func.count(PurchaseOrder.id)).filter(
        PurchaseOrder.status == "pending"
    ).scalar() or 0

    return {
        "total_revenue_today": round(revenue_today, 2),
        "total_revenue_month": round(revenue_month, 2),
        "total_sales_today": sales_today,
        "total_products": total_products,
        "low_stock_count": low_stock_count,
        "pending_orders": pending_orders,
        "total_employees": total_employees,
        "top_products": [
            {
                "name": p.name,
                "sku": p.sku,
                "total_sold": p.total_sold,
                "total_revenue": round(p.total_revenue, 2)
            } for p in top_products
        ],
        "recent_sales": [
            {
                "invoice": s.invoice_number,
                "total": s.total,
                "date": s.sale_date.isoformat(),
                "payment_status": s.payment_status
            } for s in recent_sales
        ]
    }


@router.get("/sales")
async def get_sales_report(
    date_from: date = Query(default=(date.today() - timedelta(days=30))),
    date_to: date = Query(default=date.today()),
    group_by: str = Query(default="day", description="day, week, month"),
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    """Detailed sales report"""
    sales = db.query(
        func.date(Sale.sale_date).label("date"),
        func.count(Sale.id).label("total_sales"),
        func.sum(Sale.total).label("total_revenue"),
        func.avg(Sale.total).label("avg_order_value")
    ).filter(
        Sale.sale_date >= datetime.combine(date_from, datetime.min.time()),
        Sale.sale_date <= datetime.combine(date_to, datetime.max.time()),
        Sale.status != "returned"
    ).group_by(func.date(Sale.sale_date)).order_by(func.date(Sale.sale_date)).all()

    # Top products in period
    top_products = db.query(
        Product.name,
        Product.sku,
        func.sum(SaleItem.quantity).label("total_sold"),
        func.sum(SaleItem.total).label("total_revenue")
    ).join(SaleItem).join(Sale).filter(
        Sale.sale_date >= datetime.combine(date_from, datetime.min.time()),
        Sale.sale_date <= datetime.combine(date_to, datetime.max.time()),
        Sale.status != "returned"
    ).group_by(Product.id, Product.name, Product.sku).order_by(
        func.sum(SaleItem.total).desc()
    ).limit(10).all()

    total_revenue = sum(s.total_revenue or 0 for s in sales)
    total_sales_count = sum(s.total_sales or 0 for s in sales)

    return {
        "period": f"{date_from} to {date_to}",
        "total_revenue": round(total_revenue, 2),
        "total_sales": total_sales_count,
        "average_order_value": round(total_revenue / total_sales_count, 2) if total_sales_count else 0,
        "top_products": [
            {
                "name": p.name,
                "sku": p.sku,
                "total_sold": p.total_sold,
                "total_revenue": round(p.total_revenue, 2)
            } for p in top_products
        ],
        "revenue_by_day": [
            {
                "date": str(s.date),
                "sales": s.total_sales,
                "revenue": round(s.total_revenue or 0, 2),
                "avg_order": round(s.avg_order_value or 0, 2)
            } for s in sales
        ]
    }


@router.get("/stock")
async def get_stock_report(
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager", "warehouse"))
):
    """Full stock value and status report"""
    products = db.query(Product).filter(Product.is_active == True).all()

    total_stock_value = sum(p.current_stock * p.cost_price for p in products)
    low_stock = [p for p in products if p.current_stock <= p.min_stock_level and p.current_stock > 0]
    out_of_stock = [p for p in products if p.current_stock == 0]

    top_value = sorted(products, key=lambda p: p.current_stock * p.cost_price, reverse=True)[:10]

    return {
        "total_products": len(products),
        "total_stock_value": round(total_stock_value, 2),
        "low_stock_count": len(low_stock),
        "out_of_stock_count": len(out_of_stock),
        "low_stock_products": [
            {
                "id": p.id,
                "name": p.name,
                "sku": p.sku,
                "current_stock": p.current_stock,
                "min_stock_level": p.min_stock_level,
                "reorder_quantity": p.reorder_quantity
            } for p in low_stock
        ],
        "out_of_stock_products": [
            {"id": p.id, "name": p.name, "sku": p.sku} for p in out_of_stock
        ],
        "top_stock_value": [
            {
                "name": p.name,
                "sku": p.sku,
                "stock": p.current_stock,
                "unit_cost": p.cost_price,
                "total_value": round(p.current_stock * p.cost_price, 2)
            } for p in top_value
        ]
    }


@router.get("/export/sales")
async def export_sales_csv(
    date_from: date = Query(default=(date.today() - timedelta(days=30))),
    date_to: date = Query(default=date.today()),
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    """Export sales data as CSV"""
    sales = db.query(Sale).filter(
        Sale.sale_date >= datetime.combine(date_from, datetime.min.time()),
        Sale.sale_date <= datetime.combine(date_to, datetime.max.time()),
    ).order_by(Sale.sale_date.desc()).all()

    data = []
    for s in sales:
        data.append({
            "Invoice": s.invoice_number,
            "Date": s.sale_date.strftime("%Y-%m-%d %H:%M"),
            "Customer ID": s.customer_id or "Walk-in",
            "Employee ID": s.employee_id,
            "Subtotal": s.subtotal,
            "Discount": s.discount,
            "Tax": s.tax,
            "Total": s.total,
            "Payment Method": s.payment_method,
            "Payment Status": s.payment_status,
            "Status": s.status,
        })

    df = pd.DataFrame(data)
    output = io.StringIO()
    df.to_csv(output, index=False)
    output.seek(0)

    return StreamingResponse(
        io.BytesIO(output.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=sales_{date_from}_{date_to}.csv"}
    )


@router.get("/export/inventory")
async def export_inventory_excel(
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    """Export full inventory as Excel"""
    products = db.query(Product).filter(Product.is_active == True).all()

    data = []
    for p in products:
        data.append({
            "SKU": p.sku,
            "Name": p.name,
            "Barcode": p.barcode or "",
            "Category": p.category.name if p.category else "",
            "Supplier": p.supplier.name if p.supplier else "",
            "Current Stock": p.current_stock,
            "Min Level": p.min_stock_level,
            "Cost Price": p.cost_price,
            "Selling Price": p.selling_price,
            "Stock Value": round(p.current_stock * p.cost_price, 2),
            "Profit Margin %": round(p.profit_margin, 2),
            "Low Stock": "YES" if p.is_low_stock else "NO",
        })

    df = pd.DataFrame(data)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Inventory")
    output.seek(0)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=inventory_report.xlsx"}
    )


@router.get("/revenue-by-category")
async def revenue_by_category(
    date_from: date = Query(default=(date.today() - timedelta(days=30))),
    date_to: date = Query(default=date.today()),
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    result = db.query(
        Category.name.label("category"),
        func.sum(SaleItem.total).label("revenue"),
        func.sum(SaleItem.quantity).label("units_sold")
    ).join(Product, Product.category_id == Category.id)\
     .join(SaleItem, SaleItem.product_id == Product.id)\
     .join(Sale)\
     .filter(
        Sale.sale_date >= datetime.combine(date_from, datetime.min.time()),
        Sale.sale_date <= datetime.combine(date_to, datetime.max.time()),
        Sale.status != "returned"
    ).group_by(Category.name).order_by(func.sum(SaleItem.total).desc()).all()

    return [
        {"category": r.category, "revenue": round(r.revenue or 0, 2), "units_sold": r.units_sold}
        for r in result
    ]
