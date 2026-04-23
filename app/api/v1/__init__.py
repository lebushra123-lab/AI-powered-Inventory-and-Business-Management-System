from fastapi import APIRouter
from app.api.v1.endpoints import (
    auth, products, sales, suppliers, employees, reports, ai_predictions
)
from app.api.v1.endpoints.misc import categories_router, customers_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(products.router)
api_router.include_router(sales.router)
api_router.include_router(suppliers.router)
api_router.include_router(employees.router)
api_router.include_router(reports.router)
api_router.include_router(ai_predictions.router)
api_router.include_router(categories_router)
api_router.include_router(customers_router)
