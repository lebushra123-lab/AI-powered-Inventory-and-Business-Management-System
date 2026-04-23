"""
AI Service for demand prediction and smart reorder suggestions.
Uses scikit-learn for time-series-based forecasting and optional OpenAI for insights.
"""
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, date, timedelta
from typing import List, Optional
import numpy as np

from app.models import Product, Sale, SaleItem
from app.schemas import StockPrediction, SalesTrendPrediction
from app.core.config import settings


def get_product_daily_sales(db: Session, product_id: int, days: int = 90) -> List[float]:
    """Get daily sales quantities for a product over the last N days"""
    start_date = date.today() - timedelta(days=days)
    
    sales_data = db.query(
        func.date(Sale.sale_date).label("sale_date"),
        func.sum(SaleItem.quantity).label("quantity")
    ).join(SaleItem).filter(
        SaleItem.product_id == product_id,
        Sale.sale_date >= datetime.combine(start_date, datetime.min.time()),
        Sale.status != "returned"
    ).group_by(func.date(Sale.sale_date)).all()
    
    # Fill missing days with 0
    sales_by_date = {str(s.sale_date): float(s.quantity) for s in sales_data}
    result = []
    for i in range(days):
        day = start_date + timedelta(days=i)
        result.append(sales_by_date.get(str(day), 0.0))
    
    return result


def predict_demand(daily_sales: List[float], forecast_days: int = 7) -> dict:
    """
    Simple but effective demand prediction using:
    - Weighted moving average (recent days weighted more)
    - Trend detection using linear regression
    """
    if not daily_sales or sum(daily_sales) == 0:
        return {
            "predicted_daily": 0.0,
            "trend_slope": 0.0,
            "confidence": 0.0
        }
    
    sales = np.array(daily_sales)
    
    # Weighted moving average — last 30 days, recent weighted more
    recent = sales[-30:] if len(sales) >= 30 else sales
    weights = np.linspace(0.5, 1.5, len(recent))  # linear weight increase
    weighted_avg = float(np.average(recent, weights=weights))
    
    # Linear regression for trend
    x = np.arange(len(sales[-30:])) if len(sales) >= 30 else np.arange(len(sales))
    y = sales[-30:] if len(sales) >= 30 else sales
    if len(x) > 1:
        slope = float(np.polyfit(x, y, 1)[0])
    else:
        slope = 0.0
    
    # Confidence based on data consistency (low variance = high confidence)
    variance = float(np.var(recent))
    max_variance = max(np.mean(recent) ** 2, 1)
    confidence = max(0.0, min(1.0, 1.0 - (variance / max_variance)))
    
    return {
        "predicted_daily": max(0.0, weighted_avg + slope),
        "trend_slope": slope,
        "confidence": round(confidence, 2)
    }


def get_reorder_urgency(days_until_stockout: float) -> str:
    if days_until_stockout <= 3:
        return "critical"
    elif days_until_stockout <= 7:
        return "high"
    elif days_until_stockout <= 14:
        return "medium"
    else:
        return "low"


def predict_product_stock(db: Session, product: Product) -> StockPrediction:
    """Generate stock prediction for a single product"""
    daily_sales = get_product_daily_sales(db, product.id, days=90)
    forecast = predict_demand(daily_sales, forecast_days=30)
    
    predicted_daily = forecast["predicted_daily"]
    predicted_7 = predicted_daily * 7
    predicted_30 = predicted_daily * 30
    
    # Days until stockout
    if predicted_daily > 0:
        days_until_stockout = product.current_stock / predicted_daily
    else:
        days_until_stockout = 999.0  # No demand
    
    # Smart reorder quantity: cover 30 days demand + safety buffer
    recommended_reorder = max(
        product.reorder_quantity,
        int(predicted_30 * 1.2)  # 20% safety stock
    )
    
    urgency = get_reorder_urgency(days_until_stockout)
    
    return StockPrediction(
        product_id=product.id,
        product_name=product.name,
        current_stock=product.current_stock,
        predicted_demand_7days=round(predicted_7, 1),
        predicted_demand_30days=round(predicted_30, 1),
        days_until_stockout=round(min(days_until_stockout, 999), 1),
        recommended_reorder_quantity=recommended_reorder,
        reorder_urgency=urgency,
        confidence=forecast["confidence"]
    )


def predict_sales_trend(db: Session, product: Product) -> SalesTrendPrediction:
    """Predict next month sales trend for a product"""
    today = date.today()
    
    # Current month sales
    month_start = today.replace(day=1)
    current_month = db.query(func.sum(SaleItem.quantity)).join(Sale).filter(
        SaleItem.product_id == product.id,
        Sale.sale_date >= datetime.combine(month_start, datetime.min.time()),
        Sale.status != "returned"
    ).scalar() or 0
    
    # Previous month sales
    prev_month_end = month_start - timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)
    prev_month = db.query(func.sum(SaleItem.quantity)).join(Sale).filter(
        SaleItem.product_id == product.id,
        Sale.sale_date >= datetime.combine(prev_month_start, datetime.min.time()),
        Sale.sale_date <= datetime.combine(prev_month_end, datetime.max.time()),
        Sale.status != "returned"
    ).scalar() or 0
    
    # Project current month to full month
    days_elapsed = today.day
    from calendar import monthrange
    total_days = monthrange(today.year, today.month)[1]
    projected_current = (current_month / max(days_elapsed, 1)) * total_days
    
    # Simple prediction: use projected current with trend applied
    if prev_month > 0:
        monthly_change = (projected_current - prev_month) / prev_month
        predicted_next = projected_current * (1 + monthly_change * 0.5)  # dampen trend
    else:
        predicted_next = projected_current
    
    predicted_next = max(0, predicted_next)
    
    if prev_month == 0:
        pct_change = 0.0
        trend = "stable"
    else:
        pct_change = ((projected_current - prev_month) / prev_month) * 100
        if pct_change > 5:
            trend = "increasing"
        elif pct_change < -5:
            trend = "decreasing"
        else:
            trend = "stable"
    
    return SalesTrendPrediction(
        product_id=product.id,
        product_name=product.name,
        current_month_sales=round(projected_current, 1),
        predicted_next_month_sales=round(predicted_next, 1),
        trend=trend,
        percentage_change=round(pct_change, 1)
    )


async def get_ai_reorder_insights(predictions: List[StockPrediction]) -> str:
    """Use OpenAI to generate human-readable insights from predictions"""
    if not settings.OPENAI_API_KEY:
        return generate_rule_based_insights(predictions)
    
    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        
        critical = [p for p in predictions if p.reorder_urgency in ["critical", "high"]]
        
        if not critical:
            return "All stock levels are healthy. No immediate action required."
        
        product_summary = "\n".join([
            f"- {p.product_name}: {p.current_stock} units left, "
            f"~{p.days_until_stockout} days until stockout, "
            f"recommended order: {p.recommended_reorder_quantity} units"
            for p in critical[:10]
        ])
        
        response = await client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {
                    "role": "system",
                    "content": "You are an inventory management assistant. Give concise, actionable reorder recommendations."
                },
                {
                    "role": "user",
                    "content": f"Based on these inventory predictions, give me a brief action plan:\n{product_summary}"
                }
            ],
            max_tokens=300
        )
        return response.choices[0].message.content
    
    except Exception as e:
        return generate_rule_based_insights(predictions)


def generate_rule_based_insights(predictions: List[StockPrediction]) -> str:
    """Fallback rule-based insights when OpenAI is not available"""
    critical = [p for p in predictions if p.reorder_urgency == "critical"]
    high = [p for p in predictions if p.reorder_urgency == "high"]
    
    lines = []
    if critical:
        names = ", ".join(p.product_name for p in critical[:3])
        lines.append(f"🚨 URGENT: Order immediately — {names} will stock out within 3 days.")
    if high:
        names = ", ".join(p.product_name for p in high[:3])
        lines.append(f"⚠️ HIGH PRIORITY: Place orders soon for {names} (within 7 days).")
    if not critical and not high:
        lines.append("✅ Stock levels look healthy. No urgent reorders needed.")
    
    return " ".join(lines)
