from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional, List
from datetime import datetime, date
from enum import Enum


# ─── Enums ────────────────────────────────────────────────────────────────────

class EmployeeRole(str, Enum):
    admin = "admin"
    manager = "manager"
    cashier = "cashier"
    warehouse = "warehouse"

class OrderStatus(str, Enum):
    pending = "pending"
    confirmed = "confirmed"
    shipped = "shipped"
    delivered = "delivered"
    cancelled = "cancelled"
    returned = "returned"

class PaymentStatus(str, Enum):
    pending = "pending"
    paid = "paid"
    partial = "partial"
    overdue = "overdue"


# ─── Token ────────────────────────────────────────────────────────────────────

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    user_id: Optional[int] = None


# ─── Category ─────────────────────────────────────────────────────────────────

class CategoryBase(BaseModel):
    name: str
    description: Optional[str] = None

class CategoryCreate(CategoryBase):
    pass

class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None

class CategoryOut(CategoryBase):
    id: int
    created_at: datetime
    class Config:
        from_attributes = True


# ─── Supplier ─────────────────────────────────────────────────────────────────

class SupplierBase(BaseModel):
    name: str
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    contact_person: Optional[str] = None
    payment_terms: Optional[int] = 30

class SupplierCreate(SupplierBase):
    pass

class SupplierUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    contact_person: Optional[str] = None
    payment_terms: Optional[int] = None
    is_active: Optional[bool] = None

class SupplierOut(SupplierBase):
    id: int
    is_active: bool
    created_at: datetime
    class Config:
        from_attributes = True


# ─── Product ──────────────────────────────────────────────────────────────────

class ProductBase(BaseModel):
    name: str
    sku: str
    barcode: Optional[str] = None
    description: Optional[str] = None
    category_id: Optional[int] = None
    supplier_id: Optional[int] = None
    cost_price: float
    selling_price: float
    min_stock_level: Optional[int] = 10
    max_stock_level: Optional[int] = 500
    reorder_quantity: Optional[int] = 50
    unit: Optional[str] = "piece"
    image_url: Optional[str] = None

class ProductCreate(ProductBase):
    current_stock: Optional[int] = 0

class ProductUpdate(BaseModel):
    name: Optional[str] = None
    barcode: Optional[str] = None
    description: Optional[str] = None
    category_id: Optional[int] = None
    supplier_id: Optional[int] = None
    cost_price: Optional[float] = None
    selling_price: Optional[float] = None
    min_stock_level: Optional[int] = None
    max_stock_level: Optional[int] = None
    reorder_quantity: Optional[int] = None
    unit: Optional[str] = None
    is_active: Optional[bool] = None
    image_url: Optional[str] = None

class ProductOut(ProductBase):
    id: int
    current_stock: int
    is_active: bool
    is_low_stock: bool
    profit_margin: float
    category: Optional[CategoryOut] = None
    supplier: Optional[SupplierOut] = None
    created_at: datetime
    class Config:
        from_attributes = True


# ─── Stock ────────────────────────────────────────────────────────────────────

class StockAdjustment(BaseModel):
    product_id: int
    quantity: int  # positive = add, negative = remove
    notes: Optional[str] = None

class StockMovementOut(BaseModel):
    id: int
    product_id: int
    movement_type: str
    quantity: int
    quantity_before: int
    quantity_after: int
    reference_type: Optional[str]
    notes: Optional[str]
    created_at: datetime
    class Config:
        from_attributes = True


# ─── Employee ─────────────────────────────────────────────────────────────────

class EmployeeBase(BaseModel):
    full_name: str
    email: EmailStr
    phone: Optional[str] = None
    role: EmployeeRole = EmployeeRole.cashier
    salary: Optional[float] = 0.0
    hire_date: Optional[date] = None

class EmployeeCreate(EmployeeBase):
    password: str

class EmployeeUpdate(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    role: Optional[EmployeeRole] = None
    salary: Optional[float] = None
    is_active: Optional[bool] = None

class EmployeeOut(EmployeeBase):
    id: int
    is_active: bool
    created_at: datetime
    class Config:
        from_attributes = True


# ─── Attendance ───────────────────────────────────────────────────────────────

class AttendanceBase(BaseModel):
    employee_id: int
    date: date
    status: Optional[str] = "present"
    notes: Optional[str] = None

class AttendanceCreate(AttendanceBase):
    pass

class AttendanceOut(AttendanceBase):
    id: int
    check_in: Optional[datetime]
    check_out: Optional[datetime]
    class Config:
        from_attributes = True


# ─── Customer ─────────────────────────────────────────────────────────────────

class CustomerBase(BaseModel):
    name: str
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    address: Optional[str] = None

class CustomerCreate(CustomerBase):
    pass

class CustomerOut(CustomerBase):
    id: int
    loyalty_points: int
    created_at: datetime
    class Config:
        from_attributes = True


# ─── Sale Item ────────────────────────────────────────────────────────────────

class SaleItemCreate(BaseModel):
    product_id: int
    quantity: int
    discount: Optional[float] = 0.0

class SaleItemOut(BaseModel):
    id: int
    product_id: int
    quantity: int
    unit_price: float
    discount: float
    total: float
    product: Optional[ProductOut] = None
    class Config:
        from_attributes = True


# ─── Sale ─────────────────────────────────────────────────────────────────────

class SaleCreate(BaseModel):
    customer_id: Optional[int] = None
    payment_method: Optional[str] = "cash"
    discount: Optional[float] = 0.0
    tax: Optional[float] = 0.0
    notes: Optional[str] = None
    items: List[SaleItemCreate]

class SaleOut(BaseModel):
    id: int
    invoice_number: str
    customer_id: Optional[int]
    employee_id: Optional[int]
    status: OrderStatus
    payment_status: PaymentStatus
    payment_method: str
    subtotal: float
    discount: float
    tax: float
    total: float
    notes: Optional[str]
    sale_date: datetime
    items: List[SaleItemOut] = []
    customer: Optional[CustomerOut] = None
    class Config:
        from_attributes = True


# ─── Purchase Order ───────────────────────────────────────────────────────────

class PurchaseItemCreate(BaseModel):
    product_id: int
    quantity_ordered: int
    unit_cost: float

class PurchaseOrderCreate(BaseModel):
    supplier_id: int
    expected_date: Optional[date] = None
    notes: Optional[str] = None
    items: List[PurchaseItemCreate]

class PurchaseOrderUpdate(BaseModel):
    status: Optional[OrderStatus] = None
    payment_status: Optional[PaymentStatus] = None
    received_date: Optional[date] = None
    notes: Optional[str] = None

class PurchaseItemOut(BaseModel):
    id: int
    product_id: int
    quantity_ordered: int
    quantity_received: int
    unit_cost: float
    total: float
    product: Optional[ProductOut] = None
    class Config:
        from_attributes = True

class PurchaseOrderOut(BaseModel):
    id: int
    order_number: str
    supplier_id: int
    status: OrderStatus
    payment_status: PaymentStatus
    subtotal: float
    tax: float
    total: float
    expected_date: Optional[date]
    received_date: Optional[date]
    notes: Optional[str]
    created_at: datetime
    supplier: Optional[SupplierOut] = None
    items: List[PurchaseItemOut] = []
    class Config:
        from_attributes = True


# ─── Reports ──────────────────────────────────────────────────────────────────

class DashboardStats(BaseModel):
    total_revenue_today: float
    total_revenue_month: float
    total_sales_today: int
    total_products: int
    low_stock_count: int
    pending_orders: int
    total_employees: int
    top_products: List[dict]
    recent_sales: List[dict]

class SalesReport(BaseModel):
    period: str
    total_revenue: float
    total_sales: int
    average_order_value: float
    top_products: List[dict]
    revenue_by_day: List[dict]

class StockReport(BaseModel):
    total_products: int
    total_stock_value: float
    low_stock_products: List[dict]
    out_of_stock_products: List[dict]
    top_stock_value: List[dict]


# ─── AI Predictions ───────────────────────────────────────────────────────────

class StockPrediction(BaseModel):
    product_id: int
    product_name: str
    current_stock: int
    predicted_demand_7days: float
    predicted_demand_30days: float
    days_until_stockout: float
    recommended_reorder_quantity: int
    reorder_urgency: str  # high, medium, low
    confidence: float

class SalesTrendPrediction(BaseModel):
    product_id: int
    product_name: str
    current_month_sales: float
    predicted_next_month_sales: float
    trend: str  # increasing, decreasing, stable
    percentage_change: float
