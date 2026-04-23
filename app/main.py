from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager

from app.core.config import settings
from app.api.v1 import api_router
from app.db.session import engine, Base


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: create all tables
    Base.metadata.create_all(bind=engine)
    print("✅ Database tables created")
    yield
    # Shutdown
    print("👋 Shutting down")


app = FastAPI(
    title=settings.APP_NAME,
    description="""
## Smart Inventory & Business Management System

A complete backend for shop/business management with AI-powered insights.

### Features
- 🔐 **JWT Authentication** with Role-Based Access Control (admin, manager, cashier, warehouse)
- 📦 **Product Management** — CRUD, categories, barcodes, pricing
- 📊 **Inventory Control** — stock tracking, low stock alerts, movement history
- 💰 **Sales Management** — invoices, returns, payment tracking
- 🚚 **Supplier Management** — purchase orders, stock receiving
- 👥 **Employee Management** — attendance, salary calculation
- 📈 **Reports & Exports** — dashboard, CSV/Excel exports
- 🤖 **AI Predictions** — demand forecasting, smart reorder suggestions
    """,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include all routes
app.include_router(api_router)


@app.get("/", tags=["Health"])
async def root():
    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "version": "1.0.0",
        "docs": "/docs",
        "status": "running"
    }


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "healthy"}
