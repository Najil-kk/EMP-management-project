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
:root{--bg:#f3f1ff;--card:#ffffff;--text:#1d2033;--muted:#6c7189;--line:#e7e8f3;--input:#f7f7fd;--danger:#e11d48;--danger-soft:#ffe4ea}
@media (prefers-color-scheme:dark){:root{--bg:#12111c;--card:#1b1a29;--text:#eceaf7;--muted:#a09fbd;--line:#2c2b42;--input:#232236;--danger:#fb7185;--danger-soft:#40202a}}
.c0{--a:#6d28d9;--b:#ede9fe}.c1{--a:#db2777;--b:#fce7f3}.c2{--a:#0d9488;--b:#ccfbf1}.c3{--a:#ea580c;--b:#ffedd5}.c4{--a:#0284c7;--b:#e0f2fe}.c5{--a:#16a34a;--b:#dcfce7}
@media (prefers-color-scheme:dark){.c0{--a:#c4b5fd;--b:#2e2455}.c1{--a:#f9a8d4;--b:#4a1d36}.c2{--a:#5eead4;--b:#123a36}.c3{--a:#fdba74;--b:#4a2a12}.c4{--a:#7dd3fc;--b:#10324a}.c5{--a:#86efac;--b:#143a22}}
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;background:var(--bg);color:var(--text);line-height:1.5}
header{background:linear-gradient(120deg,#4f46e5,#9333ea 55%,#ec4899);color:#fff}
.bar{max-width:1180px;margin:0 auto;padding:28px 24px;display:flex;align-items:center;gap:16px}
.logo{width:52px;height:52px;border-radius:16px;background:rgba(255,255,255,.22);display:flex;align-items:center;justify-content:center;font-weight:800;font-size:24px}
.bar h1{margin:0;font-size:24px}.bar p{margin:0;font-size:14px;opacity:.92}
main{max-width:1180px;margin:0 auto;padding:24px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:16px;margin-bottom:20px}
.stat{border-radius:18px;padding:20px 22px;color:#fff}
.stat span{display:block;font-size:13px;opacity:.92}
.stat strong{display:block;font-size:30px;margin-top:2px}
.s1{background:linear-gradient(135deg,#6366f1,#8b5cf6)}.s2{background:linear-gradient(135deg,#ec4899,#f43f5e)}.s3{background:linear-gradient(135deg,#0d9488,#22c55e)}.s4{background:linear-gradient(135deg,#f97316,#f59e0b)}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:22px}
.chip{padding:6px 14px;border-radius:999px;background:var(--b);color:var(--a);font-size:13px;font-weight:700}
.layout{display:grid;grid-template-columns:350px minmax(0,1fr);gap:24px;align-items:start}
@media (max-width:920px){.layout{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:24px}
.card h2{margin:0 0 16px;font-size:18px}
form.add{display:grid;gap:14px}
label{display:grid;gap:6px;font-size:13px;font-weight:600;color:var(--muted)}
input{width:100%;padding:12px 13px;border:1px solid var(--line);border-radius:12px;background:var(--input);color:var(--text);font:inherit;font-size:14px}
input:focus{outline:2px solid #8b5cf6;outline-offset:1px;border-color:transparent}
.btn,button.btn{display:inline-block;padding:12px 16px;border:0;border-radius:12px;background:linear-gradient(120deg,#4f46e5,#9333ea);color:#fff;font:inherit;font-size:14px;font-weight:700;cursor:pointer;text-decoration:none;text-align:center}
.btn:hover{filter:brightness(1.08)}
.btn.light{background:var(--b);color:var(--a)}
.btn.red{background:var(--danger-soft);color:var(--danger)}
.btn.sm{padding:7px 13px;font-size:13px;border-radius:10px}
.cancel{text-align:center;font-size:13px;color:var(--muted);text-decoration:none}
.head{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px}
.head h2{margin:0}.count{font-size:13px;color:var(--muted)}
.wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:14px}
th{text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);padding:10px 12px;border-bottom:1px solid var(--line)}
td{padding:13px 12px;border-bottom:1px solid var(--line);vertical-align:middle}
tr:last-child td{border-bottom:0}
tbody tr:hover td{background:var(--input)}
.who{display:flex;align-items:center;gap:12px}
.av{width:40px;height:40px;border-radius:50%;background:var(--a);color:var(--card);display:flex;align-items:center;justify-content:center;font-weight:800;flex:none}
.who b{display:block}.who small{color:var(--muted)}
.tag{display:inline-block;padding:4px 12px;border-radius:999px;background:var(--b);color:var(--a);font-size:12px;font-weight:700}
.sal{font-weight:700;color:var(--a)}
.acts{display:flex;gap:8px;white-space:nowrap}.acts form{margin:0}
.empty{text-align:center;padding:44px 12px;color:var(--muted)}
footer{text-align:center;color:var(--muted);font-size:13px;padding:8px 0 32px}
</style>
</head>
<body>
<header><div class="bar">
<div class="logo">E</div>
<div><h1>Employee Management System</h1><p>Manage your team in one place</p></div>
</div></header>
<main>
<section class="stats">
<div class="stat s1"><span>Total employees</span><strong>{{ employees|length }}</strong></div>
<div class="stat s2"><span>Departments</span><strong>{{ employees|map(attribute='department')|unique|list|length }}</strong></div>
<div class="stat s3"><span>Monthly payroll</span><strong>{{ '{:,.0f}'.format((employees|sum(attribute='salary'))|float) }}</strong></div>
<div class="stat s4"><span>Average salary</span><strong>{% if employees %}{{ '{:,.0f}'.format(((employees|sum(attribute='salary'))|float) / (employees|length)) }}{% else %}0{% endif %}</strong></div>
</section>
{% if employees %}
<div class="chips">
{% for g in employees|groupby('department') %}<span class="chip c{{ g.grouper|length % 6 }}">{{ g.grouper }} - {{ g.list|length }}</span>{% endfor %}
</div>
{% endif %}
<div class="layout">
<section class="card">
<h2>{% if emp %}Edit employee{% else %}Add employee{% endif %}</h2>
<form class="add" method="post" action="{% if emp %}/update/{{ emp.id }}{% else %}/add{% endif %}">
<label>Full name<input name="name" placeholder="e.g. Asha Menon" maxlength="100" value="{{ emp.name if emp else '' }}" required></label>
<label>Email<input name="email" type="email" placeholder="name@company.com" maxlength="120" value="{{ emp.email if emp else '' }}" required></label>
<label>Department<input name="department" placeholder="e.g. IT" maxlength="80" value="{{ emp.department if emp else '' }}" required></label>
<label>Position<input name="position" placeholder="e.g. DevOps Engineer" maxlength="80" value="{{ emp.position if emp else '' }}" required></label>
<label>Salary<input name="salary" type="number" step="0.01" min="0" placeholder="e.g. 45000" value="{{ emp.salary if emp else '' }}" required></label>
<button class="btn" type="submit">{% if emp %}Update employee{% else %}Save employee{% endif %}</button>
{% if emp %}<a class="cancel" href="/">Cancel</a>{% endif %}
</form>
</section>
<section class="card">
<div class="head"><h2>Employees</h2><span class="count">{{ employees|length }} total</span></div>
{% if employees %}
<div class="wrap">
<table>
<tr><th>Employee</th><th>Department</th><th>Position</th><th>Salary</th><th>Actions</th></tr>
{% for e in employees %}
<tr class="c{{ e.department|length % 6 }}">
<td><div class="who"><div class="av">{{ e.name[:1]|upper }}</div><div><b>{{ e.name }}</b><small>{{ e.email }}</small></div></div></td>
<td><span class="tag">{{ e.department }}</span></td>
<td>{{ e.position }}</td>
<td class="sal">{{ '{:,.0f}'.format(e.salary|float) }}</td>
<td><div class="acts">
<a class="btn light sm" href="/edit/{{ e.id }}">Edit</a>
<form method="post" action="/delete/{{ e.id }}" onsubmit="return confirm('Delete this employee?')"><button class="btn red sm" type="submit">Delete</button></form>
</div></td>
</tr>
{% endfor %}
</table>
</div>
{% else %}
<div class="empty">No employees yet. Add the first employee using the form.</div>
{% endif %}
</section>
</div>
</main>
<footer>Employee Management System</footer>
</body>
</html>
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
