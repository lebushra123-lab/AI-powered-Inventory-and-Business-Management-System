from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime, date

from app.db.session import get_db
from app.core.security import get_current_active_user, require_role, get_password_hash
from app.models import Employee, Attendance
from app.schemas import EmployeeCreate, EmployeeUpdate, EmployeeOut, AttendanceCreate, AttendanceOut

router = APIRouter(prefix="/employees", tags=["Employees"])


# ─── Employee CRUD ────────────────────────────────────────────────────────────

@router.get("/", response_model=List[EmployeeOut])
async def get_employees(
    skip: int = 0, limit: int = 100,
    role: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    query = db.query(Employee).filter(Employee.is_active == True)
    if role:
        query = query.filter(Employee.role == role)
    return query.offset(skip).limit(limit).all()


@router.post("/", response_model=EmployeeOut)
async def create_employee(
    employee: EmployeeCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin"))
):
    existing = db.query(Employee).filter(Employee.email == employee.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed_pw = get_password_hash(employee.password)
    db_employee = Employee(
        **{k: v for k, v in employee.model_dump().items() if k != "password"},
        hashed_password=hashed_pw
    )
    db.add(db_employee)
    db.commit()
    db.refresh(db_employee)
    return db_employee


@router.get("/{employee_id}", response_model=EmployeeOut)
async def get_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    employee = db.query(Employee).filter(Employee.id == employee_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    return employee


@router.put("/{employee_id}", response_model=EmployeeOut)
async def update_employee(
    employee_id: int,
    employee_update: EmployeeUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin"))
):
    employee = db.query(Employee).filter(Employee.id == employee_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    for key, value in employee_update.model_dump(exclude_unset=True).items():
        setattr(employee, key, value)
    db.commit()
    db.refresh(employee)
    return employee


@router.delete("/{employee_id}")
async def deactivate_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin"))
):
    employee = db.query(Employee).filter(Employee.id == employee_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    if employee.id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate yourself")
    employee.is_active = False
    db.commit()
    return {"message": "Employee deactivated"}


# ─── Attendance ───────────────────────────────────────────────────────────────

@router.post("/attendance/check-in")
async def check_in(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    """Employee check-in for today"""
    today = date.today()
    existing = db.query(Attendance).filter(
        Attendance.employee_id == current_user.id,
        Attendance.date == today
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Already checked in today")

    attendance = Attendance(
        employee_id=current_user.id,
        date=today,
        check_in=datetime.now(),
        status="present"
    )
    db.add(attendance)
    db.commit()
    return {"message": "Checked in successfully", "time": attendance.check_in}


@router.post("/attendance/check-out")
async def check_out(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    """Employee check-out for today"""
    today = date.today()
    attendance = db.query(Attendance).filter(
        Attendance.employee_id == current_user.id,
        Attendance.date == today
    ).first()
    if not attendance:
        raise HTTPException(status_code=400, detail="No check-in found for today")
    if attendance.check_out:
        raise HTTPException(status_code=400, detail="Already checked out")

    attendance.check_out = datetime.now()
    db.commit()
    return {"message": "Checked out successfully", "time": attendance.check_out}


@router.get("/attendance/", response_model=List[AttendanceOut])
async def get_attendance(
    employee_id: Optional[int] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    query = db.query(Attendance)
    if employee_id:
        query = query.filter(Attendance.employee_id == employee_id)
    if date_from:
        query = query.filter(Attendance.date >= date_from)
    if date_to:
        query = query.filter(Attendance.date <= date_to)
    return query.order_by(Attendance.date.desc()).all()


@router.post("/attendance/manual", response_model=AttendanceOut)
async def mark_attendance_manual(
    attendance: AttendanceCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    """Manually mark attendance for an employee"""
    existing = db.query(Attendance).filter(
        Attendance.employee_id == attendance.employee_id,
        Attendance.date == attendance.date
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Attendance already exists for this date")

    db_attendance = Attendance(**attendance.model_dump())
    db.add(db_attendance)
    db.commit()
    db.refresh(db_attendance)
    return db_attendance


@router.get("/{employee_id}/salary-report")
async def get_salary_report(
    employee_id: int,
    month: int,
    year: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    """Calculate monthly salary with attendance deductions"""
    employee = db.query(Employee).filter(Employee.id == employee_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    # Count attendance for the month
    from calendar import monthrange
    total_working_days = monthrange(year, month)[1]

    attendances = db.query(Attendance).filter(
        Attendance.employee_id == employee_id,
        Attendance.date >= date(year, month, 1),
        Attendance.date <= date(year, month, total_working_days)
    ).all()

    present_days = sum(1 for a in attendances if a.status in ["present", "half_day"])
    half_days = sum(1 for a in attendances if a.status == "half_day")
    absent_days = total_working_days - len(attendances)
    daily_salary = employee.salary / total_working_days
    deduction = (absent_days * daily_salary) + (half_days * daily_salary * 0.5)
    net_salary = employee.salary - deduction

    return {
        "employee": employee.full_name,
        "month": f"{year}-{month:02d}",
        "base_salary": employee.salary,
        "total_working_days": total_working_days,
        "present_days": present_days,
        "absent_days": absent_days,
        "deduction": round(deduction, 2),
        "net_salary": round(net_salary, 2)
    }
