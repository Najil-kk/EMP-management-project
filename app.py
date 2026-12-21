import os
import time
import csv
import io
from decimal import Decimal, InvalidOperation

from flask import (
    Flask, request, redirect, url_for,
    render_template_string, flash, Response
)
import pymysql

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "change-this-development-secret")

DB_HOST = os.getenv("DB_HOST", "db")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_NAME = os.getenv("DB_NAME", "ems_db")
DB_USER = os.getenv("DB_USER", "appuser")
DB_PASSWORD = os.getenv("DB_PASSWORD", "apppassword")

PER_PAGE = 8


def get_connection():
    return pymysql.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
        autocommit=True
    )


def initialize_database():
    for attempt in range(30):
        try:
            connection = get_connection()
            try:
                with connection.cursor() as cursor:
                    cursor.execute("""
                        CREATE TABLE IF NOT EXISTS employees (
                            id INT AUTO_INCREMENT PRIMARY KEY,
                            name VARCHAR(100) NOT NULL,
                            email VARCHAR(120) NOT NULL UNIQUE,
                            department VARCHAR(80) NOT NULL,
                            position VARCHAR(80) NOT NULL,
                            salary DECIMAL(10,2) NOT NULL,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        )
                    """)
            finally:
                connection.close()
            return
        except Exception:
            if attempt == 29:
                raise
            time.sleep(2)


def read_form():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    department = request.form.get("department", "").strip()
    position = request.form.get("position", "").strip()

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


def get_filters():
    search = request.args.get("search", "").strip()
    department = request.args.get("department", "").strip()

    sort_columns = {
        "name": "name",
        "salary": "salary",
        "department": "department",
        "date": "created_at"
    }
    sort = request.args.get("sort", "date")
    sort_column = sort_columns.get(sort, "created_at")
    order = "ASC" if request.args.get("order", "desc").lower() == "asc" else "DESC"

    return search, department, sort, sort_column, order


def build_where(search, department):
    conditions = []
    params = []

    if search:
        conditions.append(
            "(name LIKE %s OR email LIKE %s OR position LIKE %s)"
        )
        pattern = "%" + search + "%"
        params.extend([pattern, pattern, pattern])

    if department:
        conditions.append("department = %s")
        params.append(department)

    where_sql = " WHERE " + " AND ".join(conditions) if conditions else ""
    return where_sql, params


def fetch_departments():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT department, COUNT(*) AS total
                FROM employees
                GROUP BY department
                ORDER BY department
            """)
            return cursor.fetchall()
    finally:
        connection.close()


def fetch_stats():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    COUNT(*) AS total,
                    COUNT(DISTINCT department) AS departments,
                    COALESCE(SUM(salary), 0) AS payroll,
                    COALESCE(AVG(salary), 0) AS average_salary
                FROM employees
            """)
            return cursor.fetchone()
    finally:
        connection.close()


def fetch_employees(search="", department="", sort_column="created_at",
                    order="DESC", limit=None, offset=0):
    where_sql, params = build_where(search, department)

    # sort_column and order come only from fixed allowlists above.
    sql = "SELECT * FROM employees" + where_sql
    sql += " ORDER BY " + sort_column + " " + order + ", id DESC"

    if limit is not None:
        sql += " LIMIT %s OFFSET %s"
        params.extend([limit, offset])

    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()
    finally:
        connection.close()


def email_exists(email, exclude_id=None):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            if exclude_id is None:
                cursor.execute(
                    "SELECT id FROM employees WHERE email = %s",
                    (email,)
                )
            else:
                cursor.execute(
                    "SELECT id FROM employees WHERE email = %s AND id != %s",
                    (email, exclude_id)
                )
            return cursor.fetchone() is not None
    finally:
        connection.close()


PAGE = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Employee Management System</title>
<style>
:root {
    --bg:#f3f1ff; --card:#fff; --text:#20213a; --muted:#777991;
    --line:#e8e8f2; --purple:#6d28d9; --green:#0d9488; --red:#e11d48;
}
* { box-sizing:border-box; }
body {
    margin:0; font-family:system-ui,-apple-system,"Segoe UI",sans-serif;
    background:var(--bg); color:var(--text);
}
header { background:linear-gradient(120deg,#4f46e5,#9333ea,#ec4899); color:#fff; }
.nav {
    max-width:1250px; margin:auto; padding:23px 25px;
    display:flex; align-items:center; gap:15px;
}
.logo {
    width:52px; height:52px; border-radius:16px; background:#ffffff35;
    display:grid; place-items:center; font-size:25px; font-weight:800;
}
.nav h1 { margin:0; font-size:24px; }
.nav p { margin:2px 0 0; font-size:13px; opacity:.9; }
main { max-width:1250px; margin:auto; padding:25px; }
.stats { display:grid; grid-template-columns:repeat(4,1fr); gap:17px; margin-bottom:22px; }
.stat { padding:21px; border-radius:18px; color:#fff; box-shadow:0 7px 18px #0000000b; }
.stat span { font-size:13px; opacity:.9; }
.stat strong { display:block; font-size:29px; margin-top:5px; }
.s1 { background:linear-gradient(135deg,#6366f1,#8b5cf6); }
.s2 { background:linear-gradient(135deg,#ec4899,#f43f5e); }
.s3 { background:linear-gradient(135deg,#0d9488,#22c55e); }
.s4 { background:linear-gradient(135deg,#f97316,#f59e0b); }
.layout { display:grid; grid-template-columns:340px minmax(0,1fr); gap:22px; align-items:start; }
.card {
    background:var(--card); border:1px solid var(--line); border-radius:19px;
    padding:23px; box-shadow:0 5px 20px #29235c08;
}
.card h2 { font-size:19px; margin:0 0 19px; }
form.add { display:grid; gap:14px; }
label { display:grid; gap:6px; color:var(--muted); font-size:13px; font-weight:600; }
input, select {
    width:100%; padding:12px; border:1px solid var(--line); border-radius:11px;
    background:#f8f7fd; color:#20213a; font:inherit; font-size:14px;
}
input:focus, select:focus { outline:2px solid #a78bfa; border-color:transparent; }
.btn {
    display:inline-block; border:0; padding:11px 15px; border-radius:10px;
    background:linear-gradient(120deg,#4f46e5,#9333ea); color:#fff;
    font-size:13px; font-weight:700; cursor:pointer; text-decoration:none; text-align:center;
}
.btn:hover { filter:brightness(1.08); }
.btn.light { background:#ede9fe; color:#6d28d9; }
.btn.red { background:#ffe4e9; color:#e11d48; }
.btn.green { background:#ccfbf1; color:#0f766e; }
.toolbar { display:flex; flex-wrap:wrap; gap:9px; margin-bottom:17px; }
.toolbar input { flex:1; min-width:150px; }
.toolbar select { width:auto; min-width:120px; }
.head { display:flex; justify-content:space-between; align-items:center; gap:10px; margin-bottom:15px; }
.head h2 { margin:0; }
.count { font-size:13px; color:var(--muted); }
.alert { padding:13px 16px; border-radius:11px; margin-bottom:17px; font-size:14px; font-weight:600; }
.alert.success { background:#d1fae5; color:#047857; }
.alert.error { background:#ffe4e9; color:#be123c; }
.wrap { overflow-x:auto; }
table { width:100%; border-collapse:collapse; font-size:13px; }
th {
    text-align:left; color:var(--muted); font-size:11px; text-transform:uppercase;
    letter-spacing:.04em; padding:12px 9px; border-bottom:1px solid var(--line);
}
td { padding:14px 9px; border-bottom:1px solid var(--line); white-space:nowrap; }
.who { display:flex; align-items:center; gap:10px; }
.av {
    width:39px; height:39px; border-radius:50%; display:grid; place-items:center;
    background:#ede9fe; color:#6d28d9; font-weight:800;
}
.who b { display:block; }
.who small { display:block; color:var(--muted); font-size:11px; }
.tag { background:#ccfbf1; color:#0f766e; padding:5px 11px; border-radius:20px; font-weight:700; }
.sal { font-weight:800; color:#0d9488; }
.acts { display:flex; gap:6px; align-items:center; }
.acts form { margin:0; }
.empty { padding:40px 15px; text-align:center; color:var(--muted); }
.pagination { display:flex; justify-content:center; align-items:center; gap:8px; margin-top:20px; }
.page {
    padding:8px 13px; border-radius:9px; text-decoration:none;
    background:#ede9fe; color:#6d28d9; font-size:13px; font-weight:700;
}
.page.active { background:#6d28d9; color:#fff; }
.department-box { margin-top:22px; }
.department-row { display:flex; align-items:center; gap:12px; margin:14px 0; font-size:13px; }
.department-name { width:95px; overflow:hidden; text-overflow:ellipsis; }
.track { height:9px; background:#f0edfa; border-radius:20px; flex:1; overflow:hidden; }
.fill { height:100%; background:linear-gradient(90deg,#6366f1,#ec4899); border-radius:20px; }
.department-total { width:25px; text-align:right; color:var(--muted); }
footer { text-align:center; padding:30px; color:var(--muted); font-size:13px; }
@media(max-width:950px) {
    .layout { grid-template-columns:1fr; }
    .stats { grid-template-columns:repeat(2,1fr); }
}
@media(max-width:520px) {
    main { padding:14px; }
    .stats { gap:9px; }
    .stat { padding:14px; }
    .stat strong { font-size:23px; }
    .card { padding:17px; }
    .nav h1 { font-size:19px; }
}
</style>
</head>
<body>
<header>
<div class="nav">
    <div class="logo">E</div>
    <div>
        <h1>Employee Management System</h1>
        <p>Smart workforce management dashboard</p>
    </div>
</div>
</header>

<main>
{% with messages = get_flashed_messages(with_categories=true) %}
    {% for category, message in messages %}
        <div class="alert {{ category }}">{{ message }}</div>
    {% endfor %}
{% endwith %}

<section class="stats">
    <div class="stat s1"><span>Total Employees</span><strong>{{ stats.total }}</strong></div>
    <div class="stat s2"><span>Departments</span><strong>{{ stats.departments }}</strong></div>
    <div class="stat s3"><span>Monthly Payroll</span><strong>{{ "{:,.0f}".format(stats.payroll|float) }}</strong></div>
    <div class="stat s4"><span>Average Salary</span><strong>{{ "{:,.0f}".format(stats.average_salary|float) }}</strong></div>
</section>

<div class="layout">
<section>
<div class="card">
<h2>{{ "Edit Employee" if emp else "Add New Employee" }}</h2>
<form class="add" method="post"
action="{{ url_for('update_employee', emp_id=emp.id) if emp else url_for('add_employee') }}">
<label>Full Name
<input name="name" maxlength="100" placeholder="Enter full name"
value="{{ emp.name if emp else '' }}" required>
</label>
<label>Email Address
<input name="email" type="email" maxlength="120" placeholder="name@company.com"
value="{{ emp.email if emp else '' }}" required>
</label>
<label>Department
<input name="department" maxlength="80" placeholder="e.g. IT"
value="{{ emp.department if emp else '' }}" required>
</label>
<label>Position
<input name="position" maxlength="80" placeholder="e.g. DevOps Engineer"
value="{{ emp.position if emp else '' }}" required>
</label>
<label>Monthly Salary
<input name="salary" type="number" min="0" max="99999999.99" step="0.01"
placeholder="Enter salary" value="{{ emp.salary if emp else '' }}" required>
</label>
<button class="btn" type="submit">{{ "Update Employee" if emp else "Save Employee" }}</button>
{% if emp %}<a class="btn light" href="{{ url_for('index') }}">Cancel</a>{% endif %}
</form>
</div>

<div class="card department-box">
<h2>Department Overview</h2>
{% if departments %}
    {% for d in departments %}
    <div class="department-row">
        <span class="department-name">{{ d.department }}</span>
        <div class="track">
            <div class="fill" style="width:{{ (d.total / stats.total * 100) if stats.total else 0 }}%"></div>
        </div>
        <span class="department-total">{{ d.total }}</span>
    </div>
    {% endfor %}
{% else %}
    <p class="empty">No department data available.</p>
{% endif %}
</div>
</section>

<section class="card">
<div class="head">
    <h2>Employee Directory</h2>
    <span class="count">{{ total }} employees</span>
</div>

<form class="toolbar" method="get">
    <input type="text" name="search" placeholder="Search employees..." value="{{ search }}">
    <select name="department">
        <option value="">All Departments</option>
        {% for d in departments %}
        <option value="{{ d.department }}" {{ "selected" if department == d.department else "" }}>
            {{ d.department }}
        </option>
        {% endfor %}
    </select>
    <select name="sort">
        <option value="date" {{ "selected" if sort == "date" else "" }}>Date</option>
        <option value="name" {{ "selected" if sort == "name" else "" }}>Name</option>
        <option value="salary" {{ "selected" if sort == "salary" else "" }}>Salary</option>
        <option value="department" {{ "selected" if sort == "department" else "" }}>Department</option>
    </select>
    <select name="order">
        <option value="desc" {{ "selected" if order == "desc" else "" }}>Descending</option>
        <option value="asc" {{ "selected" if order == "asc" else "" }}>Ascending</option>
    </select>
    <button class="btn" type="submit">Apply</button>
    <a class="btn light" href="{{ url_for('index') }}">Reset</a>
</form>

<p><a class="btn green" href="{{ url_for('export_csv', search=search, department=department, sort=sort, order=order) }}">Download CSV</a></p>

{% if employees %}
<div class="wrap">
<table>
<thead><tr>
    <th>Employee</th><th>Department</th><th>Position</th><th>Salary</th><th>Actions</th>
</tr></thead>
<tbody>
{% for e in employees %}
<tr>
    <td>
        <div class="who">
            <div class="av">{{ e.name[:1]|upper }}</div>
            <div><b>{{ e.name }}</b><small>{{ e.email }}</small></div>
        </div>
    </td>
    <td><span class="tag">{{ e.department }}</span></td>
    <td>{{ e.position }}</td>
    <td class="sal">{{ "{:,.0f}".format(e.salary|float) }}</td>
    <td>
        <div class="acts">
            <a class="btn light" href="{{ url_for('edit_employee', emp_id=e.id) }}">Edit</a>
            <form method="post" action="{{ url_for('delete_employee', emp_id=e.id) }}"
                  onsubmit="return confirm('Delete this employee?')">
                <button class="btn red" type="submit">Delete</button>
            </form>
        </div>
    </td>
</tr>
{% endfor %}
</tbody>
</table>
</div>

<div class="pagination">
    {% if page > 1 %}
    <a class="page" href="{{ url_for('index', search=search, department=department, sort=sort, order=order, page=page-1) }}">Previous</a>
    {% endif %}
    <span class="page active">{{ page }} / {{ pages }}</span>
    {% if page < pages %}
    <a class="page" href="{{ url_for('index', search=search, department=department, sort=sort, order=order, page=page+1) }}">Next</a>
    {% endif %}
</div>
{% else %}
<div class="empty"><h3>No employees found</h3><p>Try another search or add a new employee.</p></div>
{% endif %}
</section>
</div>
</main>
<footer>Employee Management System · Version 2.0</footer>
</body>
</html>
"""


@app.route("/")
def index():
    search, department, sort, sort_column, order = get_filters()
    try:
        page = max(1, int(request.args.get("page", "1")))
    except ValueError:
        page = 1

    where_sql, params = build_where(search, department)
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) AS total FROM employees" + where_sql, params)
            total = cursor.fetchone()["total"]
    finally:
        connection.close()

    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    employees = fetch_employees(
        search, department, sort_column, order,
        limit=PER_PAGE, offset=(page - 1) * PER_PAGE
    )

    return render_template_string(
        PAGE,
        employees=employees,
        emp=None,
        stats=fetch_stats(),
        departments=fetch_departments(),
        search=search,
        department=department,
        sort=sort,
        order=order.lower(),
        page=page,
        pages=pages,
        total=total
    )


@app.route("/add", methods=["POST"])
def add_employee():
    data = read_form()
    if data is None:
        flash("Please enter valid employee details.", "error")
        return redirect(url_for("index"))

    if email_exists(data[1]):
        flash("This email address is already registered.", "error")
        return redirect(url_for("index"))

    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO employees (name, email, department, position, salary)
                VALUES (%s, %s, %s, %s, %s)
            """, data)
    finally:
        connection.close()

    flash("Employee added successfully!", "success")
    return redirect(url_for("index"))


@app.route("/edit/<int:emp_id>")
def edit_employee(emp_id):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM employees WHERE id = %s", (emp_id,))
            emp = cursor.fetchone()
    finally:
        connection.close()

    if emp is None:
        flash("Employee not found.", "error")
        return redirect(url_for("index"))

    search, department, sort, sort_column, order = get_filters()
    employees = fetch_employees(search, department, sort_column, order, PER_PAGE, 0)

    return render_template_string(
        PAGE,
        employees=employees,
        emp=emp,
        stats=fetch_stats(),
        departments=fetch_departments(),
        search=search,
        department=department,
        sort=sort,
        order=order.lower(),
        page=1,
        pages=1,
        total=len(employees)
    )


@app.route("/update/<int:emp_id>", methods=["POST"])
def update_employee(emp_id):
    data = read_form()
    if data is None:
        flash("Please enter valid employee details.", "error")
        return redirect(url_for("index"))

    if email_exists(data[1], exclude_id=emp_id):
        flash("This email address belongs to another employee.", "error")
        return redirect(url_for("index"))

    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE employees
                SET name = %s, email = %s, department = %s,
                    position = %s, salary = %s
                WHERE id = %s
            """, data + (emp_id,))
    finally:
        connection.close()

    flash("Employee updated successfully!", "success")
    return redirect(url_for("index"))


@app.route("/delete/<int:emp_id>", methods=["POST"])
def delete_employee(emp_id):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM employees WHERE id = %s", (emp_id,))
    finally:
        connection.close()

    flash("Employee deleted successfully.", "success")
    return redirect(url_for("index"))


@app.route("/export")
def export_csv():
    search, department, sort, sort_column, order = get_filters()
    employees = fetch_employees(search, department, sort_column, order)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ID", "Name", "Email", "Department",
        "Position", "Salary", "Created At"
    ])

    for employee in employees:
        writer.writerow([
            employee["id"],
            employee["name"],
            employee["email"],
            employee["department"],
            employee["position"],
            employee["salary"],
            employee["created_at"]
        ])

    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=employees.csv"}
    )


@app.route("/health")
def health():
    connection = None
    try:
        connection = get_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return {"status": "healthy", "database": "connected"}, 200
    except Exception:
        return {"status": "unhealthy", "database": "disconnected"}, 503
    finally:
        if connection is not None:
            connection.close()


if __name__ == "__main__":
    initialize_database()
    app.run(host="0.0.0.0", port=5000)
