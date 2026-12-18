import os
import time
from flask import Flask, request, redirect, url_for, render_template_string
import pymysql

app = Flask(__name__)

DB_HOST = os.getenv("DB_HOST", "db")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_NAME = os.getenv("DB_NAME", "ems_db")
DB_USER = os.getenv("DB_USER", "appuser")
DB_PASSWORD = os.getenv("DB_PASSWORD", "apppassword")


def get_connection():
    return pymysql.connect(
        host=DB_HOST, port=DB_PORT, user=DB_USER,
        password=DB_PASSWORD, database=DB_NAME,
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5, autocommit=True
    )


def initialize_database():
    for attempt in range(30):
        try:
            connection = get_connection()
            with connection.cursor() as cursor:
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS employees (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        name VARCHAR(100) NOT NULL,
                        email VARCHAR(120) NOT NULL,
                        department VARCHAR(80) NOT NULL,
                        position VARCHAR(80) NOT NULL,
                        salary DECIMAL(10,2) NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
            connection.close()
            return
        except Exception:
            if attempt == 29:
                raise
            time.sleep(2)


PAGE = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Employee Management System</title>
<style>
body{font-family:Arial,sans-serif;background:#f4f6f8;margin:0;color:#202833}
main{max-width:900px;margin:45px auto;padding:28px;background:white;border-radius:12px;box-shadow:0 4px 18px #0001}
h1{margin-top:0}form.add{display:grid;gap:10px;margin-bottom:28px}
input{padding:12px;border:1px solid #ccd3dc;border-radius:7px;font:inherit}
button,.btn{padding:8px 14px;background:#1769aa;color:white;border:0;border-radius:7px;cursor:pointer;text-decoration:none;font-size:14px}
.del{background:#c62828}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:10px;border-top:1px solid #e5e9ee;font-size:14px}
td form{display:inline}.empty{color:#667085}
</style>
</head>
<body><main>
<h1>Employee Management System</h1>
<p>A Flask application connected to a MySQL database.</p>
<h2>{% if emp %}Edit employee{% else %}Add employee{% endif %}</h2>
<form class="add" method="post" action="{% if emp %}/update/{{ emp.id }}{% else %}/add{% endif %}">
<input name="name" placeholder="Full name" maxlength="100" value="{{ emp.name if emp else '' }}" required>
<input name="email" type="email" placeholder="Email" maxlength="120" value="{{ emp.email if emp else '' }}" required>
<input name="department" placeholder="Department" maxlength="80" value="{{ emp.department if emp else '' }}" required>
<input name="position" placeholder="Position" maxlength="80" value="{{ emp.position if emp else '' }}" required>
<input name="salary" type="number" step="0.01" min="0" placeholder="Salary" value="{{ emp.salary if emp else '' }}" required>
<button type="submit">{% if emp %}Update employee{% else %}Save employee{% endif %}</button>
</form>
<h2>Employees</h2>
{% if employees %}
<table>
<tr><th>ID</th><th>Name</th><th>Email</th><th>Department</th><th>Position</th><th>Salary</th><th>Actions</th></tr>
{% for e in employees %}
<tr>
<td>{{ e.id }}</td><td>{{ e.name }}</td><td>{{ e.email }}</td><td>{{ e.department }}</td><td>{{ e.position }}</td><td>{{ e.salary }}</td>
<td><a class="btn" href="/edit/{{ e.id }}">Edit</a>
<form method="post" action="/delete/{{ e.id }}"><button class="del" type="submit">Delete</button></form></td>
</tr>
{% endfor %}
</table>
{% else %}
<p class="empty">No employees yet. Add the first employee above.</p>
{% endif %}
</main></body></html>
"""


def read_form():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    department = request.form.get("department", "").strip()
    position = request.form.get("position", "").strip()
    try:
        salary = float(request.form.get("salary", ""))
    except ValueError:
        return None
    if not (name and email and department and position) or salary < 0:
        return None
    return (name, email, department, position, salary)


def fetch_employees():
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, name, email, department, position, salary FROM employees ORDER BY id DESC"
            )
            return cursor.fetchall()


@app.route("/")
def index():
    return render_template_string(PAGE, employees=fetch_employees(), emp=None)


@app.route("/edit/<int:emp_id>")
def edit_employee(emp_id):
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, name, email, department, position, salary FROM employees WHERE id = %s",
                (emp_id,)
            )
            emp = cursor.fetchone()
    if not emp:
        return redirect(url_for("index"))
    return render_template_string(PAGE, employees=fetch_employees(), emp=emp)


@app.route("/add", methods=["POST"])
def add_employee():
    data = read_form()
    if data:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO employees (name, email, department, position, salary) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    data
                )
    return redirect(url_for("index"))


@app.route("/update/<int:emp_id>", methods=["POST"])
def update_employee(emp_id):
    data = read_form()
    if data:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE employees SET name=%s, email=%s, department=%s, position=%s, salary=%s "
                    "WHERE id=%s",
                    data + (emp_id,)
                )
    return redirect(url_for("index"))


@app.route("/delete/<int:emp_id>", methods=["POST"])
def delete_employee(emp_id):
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM employees WHERE id = %s", (emp_id,))
    return redirect(url_for("index"))


@app.route("/health")
def health():
    try:
        connection = get_connection()
        connection.close()
        return {"status": "healthy", "database": "connected"}, 200
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}, 503


if __name__ == "__main__":
    initialize_database()
    app.run(host="0.0.0.0", port=5000)
