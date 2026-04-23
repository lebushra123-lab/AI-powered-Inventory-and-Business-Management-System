# 🏪 Smart Inventory & Business Management System

A production-ready FastAPI backend for shop/business management with AI-powered demand forecasting.

---

## 🚀 Quick Start

### Option 1: Docker (Recommended)
```bash
git clone <your-repo>
cd inventory_system
cp .env.example .env
docker-compose up --build
```
API will be available at `http://localhost:8000`

### Option 2: Manual Setup
```bash
# 1. Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Setup PostgreSQL
createdb inventory_db

# 4. Configure environment
cp .env.example .env
# Edit .env with your database credentials

# 5. Run migrations
alembic upgrade head

# 6. Seed sample data
python seed.py

# 7. Start server
uvicorn app.main:app --reload
```

---

## 📖 API Documentation

Once running, visit:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

---

## 🔑 Default Credentials (after seeding)

| Role    | Email                | Password     |
|---------|----------------------|--------------|
| Admin   | admin@shop.com       | admin123     |
| Manager | manager@shop.com     | manager123   |
| Cashier | cashier@shop.com     | cashier123   |

---

## 🗂️ Project Structure

```
inventory_system/
├── app/
│   ├── main.py                    # FastAPI app entry point
│   ├── core/
│   │   ├── config.py              # Settings / environment variables
│   │   └── security.py            # JWT auth, password hashing, RBAC
│   ├── db/
│   │   └── session.py             # SQLAlchemy engine & session
│   ├── models/
│   │   └── __init__.py            # All SQLAlchemy models
│   ├── schemas/
│   │   └── __init__.py            # All Pydantic schemas
│   ├── services/
│   │   └── ai_service.py          # ML demand forecasting logic
│   └── api/v1/
│       ├── __init__.py            # Router aggregator
│       └── endpoints/
│           ├── auth.py            # Login, /me
│           ├── products.py        # Product CRUD + stock adjust
│           ├── sales.py           # Sales, invoices, returns
│           ├── suppliers.py       # Suppliers + purchase orders
│           ├── employees.py       # Employees + attendance + salary
│           ├── reports.py         # Dashboard + CSV/Excel export
│           ├── ai_predictions.py  # AI stock + trend predictions
│           └── misc.py            # Categories + customers
├── alembic/                       # Database migrations
├── tests/
│   └── test_api.py                # Pytest test suite
├── seed.py                        # Sample data seeder
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── .env.example
```

---

## 🔐 Role-Based Access Control

| Endpoint              | Admin | Manager | Cashier | Warehouse |
|-----------------------|-------|---------|---------|-----------|
| View products         | ✅    | ✅      | ✅      | ✅        |
| Create/edit products  | ✅    | ✅      | ❌      | ❌        |
| Delete products       | ✅    | ❌      | ❌      | ❌        |
| Create sales          | ✅    | ✅      | ✅      | ❌        |
| Process returns       | ✅    | ✅      | ❌      | ❌        |
| Manage employees      | ✅    | ❌      | ❌      | ❌        |
| View reports          | ✅    | ✅      | ❌      | ❌        |
| Adjust stock          | ✅    | ✅      | ❌      | ✅        |
| AI predictions        | ✅    | ✅      | ❌      | ❌        |
| Receive PO            | ✅    | ✅      | ❌      | ✅        |

---

## 🤖 AI Features

### Stock Predictions (`GET /api/v1/ai/stock-predictions`)
- Weighted moving average over 90-day sales history
- Linear trend detection
- Days-until-stockout calculation
- Urgency classification: `critical`, `high`, `medium`, `low`

### Sales Trend Forecasting (`GET /api/v1/ai/sales-trends`)
- Month-over-month comparison
- Trend direction: `increasing`, `decreasing`, `stable`
- Projected next-month sales

### Smart Reorder Suggestions (`GET /api/v1/ai/reorder-suggestions`)
- Aggregates all prediction data
- Optional OpenAI-powered natural language insights
- Estimated reorder cost calculation
- Grouped by urgency

### Per-Product Forecast (`GET /api/v1/ai/demand-forecast/{product_id}`)
- Detailed 30-day historical + 14-day projected
- Confidence score
- Trend slope

> **Note:** AI features work without OpenAI — they use built-in ML (scikit-learn + numpy).
> Set `OPENAI_API_KEY` in `.env` for enhanced natural language insights.

---

## 📊 Key API Endpoints

### Authentication
```
POST /api/v1/auth/login         # Get JWT token
GET  /api/v1/auth/me            # Current user info
```

### Products
```
GET    /api/v1/products/                    # List (filter by category, low_stock, etc.)
POST   /api/v1/products/                    # Create product
GET    /api/v1/products/{id}               # Get product
PUT    /api/v1/products/{id}               # Update product
DELETE /api/v1/products/{id}               # Soft delete
POST   /api/v1/products/adjust-stock       # Manual stock adjustment
GET    /api/v1/products/{id}/stock-history # Movement history
```

### Sales
```
POST  /api/v1/sales/              # Create sale (auto-deducts stock)
GET   /api/v1/sales/              # List sales
GET   /api/v1/sales/{id}         # Sale detail
PATCH /api/v1/sales/{id}/payment # Update payment status
POST  /api/v1/sales/{id}/return  # Process return (re-adds stock)
```

### Reports
```
GET /api/v1/reports/dashboard         # Dashboard stats
GET /api/v1/reports/sales             # Sales report
GET /api/v1/reports/stock             # Stock report
GET /api/v1/reports/export/sales      # Download CSV
GET /api/v1/reports/export/inventory  # Download Excel
GET /api/v1/reports/revenue-by-category
```

---

## 🧪 Running Tests

```bash
pytest tests/ -v
```

---

## 🌍 Deployment Notes

For production:
1. Change `SECRET_KEY` in `.env` to a strong random string
2. Set `DEBUG=False`
3. Use a proper PostgreSQL instance
4. Configure CORS origins in `main.py`
5. Use gunicorn: `gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker`
