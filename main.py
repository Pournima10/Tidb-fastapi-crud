import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import pymysql
import pymysql.cursors
import certifi
from openai import OpenAI

# Load variables from .env file when running locally
load_dotenv()

app = FastAPI(title="TiDB Employee CRUD API")

# Optional: Allows local frontend testing on a different port
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "port": int(os.getenv("DB_PORT", 4000)),  # FIX 1: Convert port to int
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME"),
    "cursorclass": pymysql.cursors.DictCursor,
    "ssl": {"ca": certifi.where()},
}

client = OpenAI(
    api_key=os.getenv("GENAI_API_KEY", "").strip(),
    base_url=os.getenv("GENAI_BASE_URL", "").strip(),
)

GENAI_MODEL = os.getenv("GENAI_MODEL", "amazon.nova-lite-v1:0").strip()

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

class ChatRequest(BaseModel):
    question: str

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
                cursor.execute("SELECT * FROM employees ORDER BY id ASC")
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
                # FIX 2: Check if employee exists first so unchanged data doesn't trigger a false 404
                cursor.execute("SELECT id FROM employees WHERE id = %s", (emp_id,))
                if not cursor.fetchone():
                    raise HTTPException(status_code=404, detail="Employee not found")

                sql = "UPDATE employees SET name = %s, role = %s WHERE id = %s"
                cursor.execute(sql, (emp.name, emp.role, emp_id))
            conn.commit()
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

@app.post("/chat")
def chat(req: ChatRequest):

    try:
        conn = get_connection()

        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT
                        id,
                        name,
                        role
                    FROM employees
                    ORDER BY id
                """)

                employees = cursor.fetchall()

        finally:
            conn.close()

        context = "\n".join(
            [
                f"ID: {e['id']}, Name: {e['name']}, Role: {e['role']}"
                for e in employees
            ]
        )

        prompt = f"""
You are an Employee Assistant.

Employee Data:
{context}

Rules:
- Answer only using employee data.
- Never perform INSERT.
- Never perform UPDATE.
- Never perform DELETE.
- Never modify data.
- If answer not found say:
  'Information not available in employee data.'

Question:
{req.question}
"""

        response = client.chat.completions.create(
            model=GENAI_MODEL,
            temperature=0,
            messages=[
                {
                    "role": "system",
                    "content": "You are a read-only employee assistant."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        return {
            "answer": response.choices[0].message.content
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )