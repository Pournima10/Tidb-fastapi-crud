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
import json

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

def add_employee_record(emp_id: int, name: str, role: str):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "INSERT INTO employees (id, name, role) VALUES (%s, %s, %s)",
                (emp_id, name, role),
            )
        conn.commit()
        return {"success": True, "message": "Employee created", "employee": {"id": emp_id, "name": name, "role": role}}
    except pymysql.IntegrityError:
        return {"success": False, "message": f"Employee with ID {emp_id} already exists"}
    finally:
        conn.close()


def update_employee_record(emp_id: int, name: str = None, role: str = None):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id FROM employees WHERE id = %s", (emp_id,))
            if not cursor.fetchone():
                return {"success": False, "message": f"Employee with ID {emp_id} was not found"}

            updates = []
            values = []
            if name is not None:
                updates.append("name = %s")
                values.append(name.strip())
            if role is not None:
                updates.append("role = %s")
                values.append(role.strip())

            if not updates:
                return {"success": False, "message": "Provide a new name or role to update"}

            values.append(emp_id)
            cursor.execute(f"UPDATE employees SET {', '.join(updates)} WHERE id = %s", tuple(values))
        conn.commit()
        return {"success": True, "message": f"Employee {emp_id} updated", "id": emp_id}
    finally:
        conn.close()


def delete_employee_record(emp_id: int):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            affected = cursor.execute("DELETE FROM employees WHERE id = %s", (emp_id,))
        conn.commit()
        if affected == 0:
            return {"success": False, "message": f"Employee with ID {emp_id} was not found"}
        return {"success": True, "message": f"Employee {emp_id} deleted", "id": emp_id}
    finally:
        conn.close()


EMPLOYEE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "add_employee",
            "description": "Add a new employee to the TiDB employee database.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "description": "Unique employee ID."},
                    "name": {"type": "string", "description": "Employee full name."},
                    "role": {"type": "string", "description": "Employee role or job title."}
                },
                "required": ["id", "name", "role"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "update_employee",
            "description": "Update an employee's name and/or role by employee ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "description": "Employee ID to update."},
                    "name": {"type": "string", "description": "Optional new full name."},
                    "role": {"type": "string", "description": "Optional new role or job title."}
                },
                "required": ["id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "delete_employee",
            "description": "Delete an employee by employee ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "description": "Employee ID to delete."}
                },
                "required": ["id"]
            }
        }
    }
]


@app.post("/chat")
def chat(req: ChatRequest):
    try:
        conn = get_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT id, name, role FROM employees ORDER BY id")
                employees = cursor.fetchall()
        finally:
            conn.close()

        context = "\n".join(
            f"ID: {e['id']}, Name: {e['name']}, Role: {e['role']}"
            for e in employees
        )

        messages = [
            {
                "role": "system",
                "content": (
                    "You are an Employee Assistant. Answer using the employee data provided. "
                    "Use the add_employee tool whenever the user asks to add or create an employee. "
                    "Use update_employee to change an existing employee's name or role by ID. "
                    "Use delete_employee to remove an employee by ID. "
                    "Collect any missing required information before calling a tool. "
                    "Do not claim an employee was added, updated, or deleted unless the tool returns success=true. "
                    "Do not modify employee data except by using these tools."
                )
            },
            {
                "role": "user",
                "content": f"Employee Data:\n{context}\n\nQuestion:\n{req.question}"
            }
        ]

        response = client.chat.completions.create(
            model=GENAI_MODEL,
            temperature=0,
            messages=messages,
            tools=EMPLOYEE_TOOLS,
            tool_choice="auto",
        )

        assistant_message = response.choices[0].message
        employee_added = False
        records_changed = False

        if getattr(assistant_message, "tool_calls", None):
            messages.append(assistant_message)

            for tool_call in assistant_message.tool_calls:
                if tool_call.function.name == "add_employee":
                    try:
                        arguments = json.loads(tool_call.function.arguments or "{}")
                        emp_id = int(arguments["id"])
                        name = str(arguments["name"]).strip()
                        role = str(arguments["role"]).strip()

                        if not name or not role:
                            tool_result = {"success": False, "message": "Name and role are required"}
                        else:
                            tool_result = add_employee_record(emp_id, name, role)
                            if tool_result.get("success"):
                                employee_added = True
                                records_changed = True
                    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                        tool_result = {"success": False, "message": f"Invalid employee details: {exc}"}
                elif tool_call.function.name == "update_employee":
                    try:
                        arguments = json.loads(tool_call.function.arguments or "{}")
                        emp_id = int(arguments["id"])
                        name = arguments.get("name")
                        role = arguments.get("role")

                        tool_result = update_employee_record(emp_id, name, role)
                        if tool_result.get("success"):
                            records_changed = True
                    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                        tool_result = {"success": False, "message": f"Invalid update details: {exc}"}
                elif tool_call.function.name == "delete_employee":
                    try:
                        arguments = json.loads(tool_call.function.arguments or "{}")
                        emp_id = int(arguments["id"])

                        tool_result = delete_employee_record(emp_id)
                        if tool_result.get("success"):
                            records_changed = True
                    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                        tool_result = {"success": False, "message": f"Invalid delete details: {exc}"}
                else:
                    tool_result = {"success": False, "message": "Unknown tool"}

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(tool_result),
                })

            final_response = client.chat.completions.create(
                model=GENAI_MODEL,
                temperature=0,
                messages=messages,
            )
            answer = final_response.choices[0].message.content
        else:
            answer = assistant_message.content

        return {"answer": answer, "employee_added": employee_added, "records_changed": records_changed}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))