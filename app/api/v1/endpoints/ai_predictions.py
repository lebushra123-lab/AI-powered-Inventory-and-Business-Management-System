from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.db.session import get_db
from app.core.security import get_current_active_user, require_role
from app.models import Product
from app.schemas import StockPrediction, SalesTrendPrediction
from app.services.ai_service import (
    predict_product_stock, predict_sales_trend,
    get_ai_reorder_insights
)

router = APIRouter(prefix="/ai", tags=["AI Predictions"])


@router.get("/stock-predictions", response_model=List[StockPrediction])
async def get_stock_predictions(
    limit: int = Query(default=20, le=100),
    urgency_filter: Optional[str] = Query(
        default=None, description="Filter by: critical, high, medium, low"
    ),
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    """
    Predict stock depletion for all active products.
    Uses weighted moving average + linear trend analysis.
    """
    products = db.query(Product).filter(
        Product.is_active == True
    ).limit(limit).all()
    
    predictions = [predict_product_stock(db, p) for p in products]
    
    if urgency_filter:
        predictions = [p for p in predictions if p.reorder_urgency == urgency_filter]
    
    # Sort by urgency (critical first)
    urgency_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    predictions.sort(key=lambda x: urgency_order.get(x.reorder_urgency, 4))
    
    return predictions


@router.get("/sales-trends", response_model=List[SalesTrendPrediction])
async def get_sales_trends(
    limit: int = Query(default=20, le=100),
    trend_filter: Optional[str] = Query(
        default=None, description="Filter by: increasing, decreasing, stable"
    ),
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    """
    Predict next month's sales trends for products.
    Compares current vs previous month with trend dampening.
    """
    products = db.query(Product).filter(Product.is_active == True).limit(limit).all()
    
    predictions = [predict_sales_trend(db, p) for p in products]
    
    if trend_filter:
        predictions = [p for p in predictions if p.trend == trend_filter]
    
    # Sort by highest predicted sales
    predictions.sort(key=lambda x: x.predicted_next_month_sales, reverse=True)
    
    return predictions


@router.get("/reorder-suggestions")
async def get_reorder_suggestions(
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    """
    Smart reorder suggestions with AI-generated insights.
    Returns products that need restocking with recommendations.
    """
    products = db.query(Product).filter(Product.is_active == True).all()
    predictions = [predict_product_stock(db, p) for p in products]
    
    # Only include products that need reordering
    needs_reorder = [
        p for p in predictions
        if p.reorder_urgency in ["critical", "high", "medium"]
    ]
    
    # Get AI insights
    ai_insight = await get_ai_reorder_insights(needs_reorder)
    
    # Organize by urgency
    by_urgency = {}
    for p in needs_reorder:
        if p.reorder_urgency not in by_urgency:
            by_urgency[p.reorder_urgency] = []
        by_urgency[p.reorder_urgency].append(p)
    
    # Estimated total purchase cost
    total_estimated_cost = 0
    for pred in needs_reorder:
        product = db.query(Product).filter(Product.id == pred.product_id).first()
        if product:
            total_estimated_cost += pred.recommended_reorder_quantity * product.cost_price
    
    return {
        "ai_insight": ai_insight,
        "total_products_to_reorder": len(needs_reorder),
        "estimated_reorder_cost": round(total_estimated_cost, 2),
        "by_urgency": {
            "critical": by_urgency.get("critical", []),
            "high": by_urgency.get("high", []),
            "medium": by_urgency.get("medium", []),
        },
        "all_suggestions": needs_reorder
    }


@router.get("/demand-forecast/{product_id}")
async def get_product_demand_forecast(
    product_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    """Detailed demand forecast for a single product"""
    from app.services.ai_service import get_product_daily_sales, predict_demand
    
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Product not found")
    
    daily_sales_90 = get_product_daily_sales(db, product_id, days=90)
    forecast = predict_demand(daily_sales_90)
    stock_pred = predict_product_stock(db, product)
    trend_pred = predict_sales_trend(db, product)
    
    # Daily breakdown for chart (last 30 days + next 14 projected)
    daily_sales_30 = daily_sales_90[-30:]
    projected = [max(0, forecast["predicted_daily"] + forecast["trend_slope"] * i) for i in range(14)]
    
    return {
        "product": {
            "id": product.id,
            "name": product.name,
            "sku": product.sku,
            "current_stock": product.current_stock,
            "min_stock_level": product.min_stock_level,
        },
        "stock_prediction": stock_pred,
        "trend_prediction": trend_pred,
        "historical_daily_sales_30d": daily_sales_30,
        "projected_daily_sales_14d": [round(v, 1) for v in projected],
        "model_confidence": forecast["confidence"],
        "trend_slope": round(forecast["trend_slope"], 3),
    }
