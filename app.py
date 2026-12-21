import os import time import csv import io from decimal import Decimal,
InvalidOperation

from flask import ( Flask, request, redirect, url_for,
render_template_string, flash, Response ) import pymysql

app = Flask(name) app.secret_key = os.getenv(“FLASK_SECRET_KEY”,
“ems-development-key”)

DB_HOST = os.getenv(“DB_HOST”, “db”) DB_PORT = int(os.getenv(“DB_PORT”,
“3306”)) DB_NAME = os.getenv(“DB_NAME”, “ems_db”) DB_USER =
os.getenv(“DB_USER”, “appuser”) DB_PASSWORD = os.getenv(“DB_PASSWORD”,
“apppassword”)

PER_PAGE = 8

def get_connection(): return pymysql.connect( host=DB_HOST,
port=DB_PORT, user=DB_USER, password=DB_PASSWORD, database=DB_NAME,
cursorclass=pymysql.cursors.DictCursor, connect_timeout=5,
autocommit=True )

def initialize_database(): for attempt in range(30): try: with
get_connection() as connection: with connection.cursor() as cursor:
cursor.execute(““” CREATE TABLE IF NOT EXISTS employees ( id INT
AUTO_INCREMENT PRIMARY KEY, name VARCHAR(100) NOT NULL, email
VARCHAR(120) NOT NULL, department VARCHAR(80) NOT NULL, position
VARCHAR(80) NOT NULL, salary DECIMAL(10,2) NOT NULL, created_at
TIMESTAMP DEFAULT CURRENT_TIMESTAMP ) “““) return except Exception: if
attempt == 29: raise time.sleep(2)

def read_form(): name = request.form.get(“name”, ““).strip() email =
request.form.get(”email”, ““).strip() department =
request.form.get(”department”, ““).strip() position =
request.form.get(”position”, ““).strip()

    try:
        salary = Decimal(request.form.get("salary", ""))
        if not salary.is_finite() or salary < 0 or salary > Decimal("99999999.99"):
            return None
    except (InvalidOperation, ValueError):
        return None

    if not all([name, email, department, position]):
        return None

    if len(name) > 100 or len(email) > 120:
        return None

    if len(department) > 80 or len(position) > 80:
        return None

    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        return None

    return name, email, department, position, salary

def email_exists(email, exclude_id=None): with get_connection() as
connection: with connection.cursor() as cursor: if exclude_id:
cursor.execute( “SELECT id FROM employees WHERE email=%s AND id!=%s”,
(email, exclude_id) ) else: cursor.execute( “SELECT id FROM employees
WHERE email=%s”, (email,) ) return cursor.fetchone() is not None

def get_filters(): search = request.args.get(“search”, ““).strip()
department = request.args.get(”department”, ““).strip()

    allowed_sorts = {
        "name": "name",
        "salary": "salary",
        "department": "department",
        "date": "created_at"
    }

    sort = request.args.get("sort", "date")
    order = request.args.get("order", "desc").lower()

    sort_column = allowed_sorts.get(sort, "created_at")
    sort_order = "ASC" if order == "asc" else "DESC"

    return search, department, sort, sort_order, sort_column

def get_where(search, department): conditions = [] params = []

    if search:
        conditions.append(
            "(name LIKE %s OR email LIKE %s OR position LIKE %s)"
        )
        pattern = f"%{search}%"
        params.extend([pattern, pattern, pattern])

    if department:
        conditions.append("department=%s")
        params.append(department)

    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    return where, params

def get_departments(): with get_connection() as connection: with
connection.cursor() as cursor: cursor.execute(““” SELECT department,
COUNT(*) AS total FROM employees GROUP BY department ORDER BY total DESC
“““) return cursor.fetchall()

def get_dashboard_stats(): with get_connection() as connection: with
connection.cursor() as cursor: cursor.execute(““” SELECT COUNT(*) AS
total, COUNT(DISTINCT department) AS departments, COALESCE(SUM(salary),
0) AS payroll, COALESCE(AVG(salary), 0) AS average_salary FROM employees
“““) return cursor.fetchone()

def get_employees(search=““, department=”“, sort_column=”created_at”,
sort_order=“DESC”, limit=None, offset=0):

    where, params = get_where(search, department)

    # sort_column and sort_order are selected only from fixed allowlists.
    sql = "SELECT * FROM employees" + where
    sql += f" ORDER BY {sort_column} {sort_order}, id DESC"

    if limit is not None:
        sql += " LIMIT %s OFFSET %s"
        params.extend([limit, offset])

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()

PAGE = ““” <!DOCTYPE html>
Employee Management System
    <div class="logo">E</div>
    <div>
        <h1>Employee Management System</h1>
        <p>Smart workforce management dashboard</p>
    </div>

{% with messages = get_flashed_messages(with_categories=true) %} {% for
category,message in messages %}

{{ message }}

{% endfor %} {% endwith %}

        <span>Total Employees</span>
        <strong>{{ stats.total }}</strong>
    </div>
    <div class="stat s2">
        <span>Departments</span>
        <strong>{{ stats.departments }}</strong>
    </div>
    <div class="stat s3">
        <span>Monthly Payroll</span>
        <strong>{{ "{:,.0f}".format(stats.payroll|float) }}</strong>
    </div>
    <div class="stat s4">
        <span>Average Salary</span>
        <strong>{{ "{:,.0f}".format(stats.average_salary|float) }}</strong>
    </div>

{{ “Edit Employee” if emp else “Add New Employee” }}
Full Name

Email Address

Department

Position

Monthly Salary

{{ “Update Employee” if emp else “Save Employee” }}
{% if emp %} Cancel {% endif %}

Department Overview
{% if departments %} {% for d in departments %}

    <span class="department-name">{{ d.department }}</span>
    <div class="track">
        <div class="fill"
        style="width:{{ (d.total / stats.total * 100) if stats.total else 0 }}%"></div>
    </div>
    <span class="department-total">{{ d.total }}</span>

{% endfor %} {% else %}
No department data available.
{% endif %}

Employee Directory
{{ total }} employees

All Departments {% for d in departments %} <option value=“{{
d.department }}” {{ “selected” if department == d.department else “” }}>
{{ d.department }} {% endfor %}

<option value=“date” {{ “selected” if sort==“date” else “” }}>Date
<option value=“name” {{ “selected” if sort==“name” else “” }}>Name
<option value=“salary” {{ “selected” if sort==“salary” else “” }}>Salary
<option value=“department” {{ “selected” if sort==“department” else “”
}}>Department

<option value=“desc” {{ “selected” if order==“desc” else “”
}}>Descending <option value=“asc” {{ “selected” if order==“asc” else “”
}}>Ascending

Apply
Reset
Download CSV

{% if employees %}

Employee
Department
Position
Salary
Actions
{% for e in employees %}
{{ e.name[:1]|upper }}

{{ e.name }} {{ e.email }}

{{ e.department }}
{{ e.position }}
{{ “{:,.0f}”.format(e.salary|float) }}
Edit
Delete

{% endfor %}

{% if page > 1 %} Previous {% endif %}

{{ page }} / {{ pages }}

{% if page < pages %} Next {% endif %}

{% else %}

No employees found
Try another search or add a new employee.

{% endif %}

Employee Management System · Version 2.0
““”

@app.route(“/”) def index(): search, department, sort, order,
sort_column = get_filters()

    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1

    where, params = get_where(search, department)

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS total FROM employees" + where,
                params
            )
            total = cursor.fetchone()["total"]

    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    offset = (page - 1) * PER_PAGE

    employees = get_employees(
        search, department, sort_column, order, PER_PAGE, offset
    )

    return render_template_string(
        PAGE,
        employees=employees,
        emp=None,
        stats=get_dashboard_stats(),
        departments=get_departments(),
        search=search,
        department=department,
        sort=sort,
        order=order.lower(),
        page=page,
        pages=pages,
        total=total
    )

@app.route(“/add”, methods=[“POST”]) def add_employee(): data =
read_form()

    if not data:
        flash("Please enter valid employee details.", "error")
        return redirect(url_for("index"))

    if email_exists(data[1]):
        flash("This email address is already registered.", "error")
        return redirect(url_for("index"))

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO employees
                (name,email,department,position,salary)
                VALUES (%s,%s,%s,%s,%s)
            """, data)

    flash("Employee added successfully!", "success")
    return redirect(url_for("index"))

@app.route(“/edit/”) def edit_employee(emp_id): with get_connection() as
connection: with connection.cursor() as cursor: cursor.execute(
“SELECT * FROM employees WHERE id=%s”, (emp_id,) ) emp =
cursor.fetchone()

    if not emp:
        flash("Employee not found.", "error")
        return redirect(url_for("index"))

    search, department, sort, order, sort_column = get_filters()
    employees = get_employees(
        search, department, sort_column, order, PER_PAGE, 0
    )

    return render_template_string(
        PAGE,
        employees=employees,
        emp=emp,
        stats=get_dashboard_stats(),
        departments=get_departments(),
        search=search,
        department=department,
        sort=sort,
        order=order.lower(),
        page=1,
        pages=1,
        total=len(employees)
    )

@app.route(“/update/”, methods=[“POST”]) def update_employee(emp_id):
data = read_form()

    if not data:
        flash("Please enter valid employee details.", "error")
        return redirect(url_for("index"))

    if email_exists(data[1], emp_id):
        flash("This email address belongs to another employee.", "error")
        return redirect(url_for("index"))

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE employees
                SET name=%s,email=%s,department=%s,position=%s,salary=%s
                WHERE id=%s
            """, data + (emp_id,))

    flash("Employee updated successfully!", "success")
    return redirect(url_for("index"))

@app.route(“/delete/”, methods=[“POST”]) def delete_employee(emp_id):
with get_connection() as connection: with connection.cursor() as cursor:
cursor.execute( “DELETE FROM employees WHERE id=%s”, (emp_id,) )

    flash("Employee deleted successfully.", "success")
    return redirect(url_for("index"))

@app.route(“/export”) def export_csv(): search, department, sort, order,
sort_column = get_filters()

    employees = get_employees(
        search, department, sort_column, order
    )

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "ID", "Name", "Email", "Department",
        "Position", "Salary", "Created At"
    ])

    for e in employees:
        writer.writerow([
            e["id"], e["name"], e["email"],
            e["department"], e["position"],
            e["salary"], e["created_at"]
        ])

    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
            "attachment; filename=employees.csv"
        }
    )

@app.route(“/health”) def health(): try: with get_connection() as
connection: with connection.cursor() as cursor: cursor.execute(“SELECT
1”)

        return {"status": "healthy", "database": "connected"}, 200

    except Exception:
        return {"status": "unhealthy", "database": "disconnected"}, 503

if name == “main”: initialize_database() app.run(host=“0.0.0.0”,
port=5000)
