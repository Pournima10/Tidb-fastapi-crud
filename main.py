import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
import pymysql
import pymysql.cursors
import certifi

# Load variables from .env file when running locally
load_dotenv()

app = FastAPI(title="TiDB Employee CRUD API")

DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "port": int(os.getenv("DB_PORT", 4000)),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME"),
    "cursorclass": pymysql.cursors.DictCursor,
    "ssl": {"ca": certifi.where()},
}

@app.get("/")
def read_root():
    return FileResponse("index.html")

def get_connection():
    return pymysql.connect(**DB_CONFIG)

# Data models for request validation
class EmployeeCreate(BaseModel):
    id: int
    name: str
    role: str

class EmployeeUpdate(BaseModel):
    name: str
    role: str

# 1. CREATE - Add a new employee
@app.post("/employees", status_code=201)
def create_employee(emp: EmployeeCreate):
    try:
        conn = get_connection()
        try:
            with conn.cursor() as cursor:
                sql = "INSERT INTO employees (id, name, role) VALUES (%s, %s, %s)"
                cursor.execute(sql, (emp.id, emp.name, emp.role))
            conn.commit()
            return {"message": "Employee created", "employee": emp}
        finally:
            conn.close()
    except pymysql.IntegrityError:
        raise HTTPException(status_code=400, detail=f"Employee with ID {emp.id} already exists")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# 2. READ ALL - Get all employees
@app.get("/employees")
def get_all_employees():
    try:
        conn = get_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT * FROM employees")
                rows = cursor.fetchall()
            return {"employees": rows}
        finally:
            conn.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# 3. READ ONE - Get a single employee by ID
@app.get("/employees/{emp_id}")
def get_employee(emp_id: int):
    try:
        conn = get_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT * FROM employees WHERE id = %s", (emp_id,))
                row = cursor.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Employee not found")
            return row
        finally:
            conn.close()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# 4. UPDATE - Update an employee's name and role
@app.put("/employees/{emp_id}")
def update_employee(emp_id: int, emp: EmployeeUpdate):
    try:
        conn = get_connection()
        try:
            with conn.cursor() as cursor:
                sql = "UPDATE employees SET name = %s, role = %s WHERE id = %s"
                affected = cursor.execute(sql, (emp.name, emp.role, emp_id))
            conn.commit()
            if affected == 0:
                raise HTTPException(status_code=404, detail="Employee not found")
            return {"message": "Employee updated", "id": emp_id, "name": emp.name, "role": emp.role}
        finally:
            conn.close()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# 5. DELETE - Remove an employee by ID
@app.delete("/employees/{emp_id}")
def delete_employee(emp_id: int):
    try:
        conn = get_connection()
        try:
            with conn.cursor() as cursor:
                affected = cursor.execute("DELETE FROM employees WHERE id = %s", (emp_id,))
            conn.commit()
            if affected == 0:
                raise HTTPException(status_code=404, detail="Employee not found")
            return {"message": f"Employee {emp_id} deleted"}
        finally:
            conn.close()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
