import csv
import io
import os
import time
from flask import Flask, request, redirect, url_for, render_template_string, Response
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


def dept_color(name):
    return sum(ord(ch) for ch in (name or "").lower()) % 6


def money(value):
    return "{:,.0f}".format(float(value or 0))


app.add_template_global(dept_color)
app.add_template_global(money)


PAGE = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Employee Management System</title>
<style>
:root{--bg:#f4f3ff;--card:#ffffff;--text:#1d2033;--muted:#6c7189;--line:#e7e8f3;--brand:#6d28d9;--brand-d:#5b21b6;--danger:#e11d48;--danger-soft:#ffe4ea}
@media (prefers-color-scheme:dark){:root{--bg:#12111c;--card:#1b1a29;--text:#eceaf7;--muted:#a09fbd;--line:#2c2b42;--brand:#a78bfa;--brand-d:#c4b5fd;--danger:#fb7185;--danger-soft:#40202a}}
.c0{--a:#6d28d9;--b:#ede9fe}.c1{--a:#db2777;--b:#fce7f3}.c2{--a:#0d9488;--b:#ccfbf1}.c3{--a:#ea580c;--b:#ffedd5}.c4{--a:#0284c7;--b:#e0f2fe}.c5{--a:#16a34a;--b:#dcfce7}
@media (prefers-color-scheme:dark){.c0{--a:#c4b5fd;--b:#2e2455}.c1{--a:#f9a8d4;--b:#4a1d36}.c2{--a:#5eead4;--b:#123a36}.c3{--a:#fdba74;--b:#4a2a12}.c4{--a:#7dd3fc;--b:#10324a}.c5{--a:#86efac;--b:#143a22}}
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;background:var(--bg);color:var(--text);line-height:1.5}
header{background:linear-gradient(120deg,#4f46e5,#9333ea 55%,#ec4899);color:#fff}
.bar{max-width:1180px;margin:0 auto;padding:26px 24px;display:flex;align-items:center;gap:16px}
.logo{width:48px;height:48px;border-radius:14px;background:rgba(255,255,255,.22);display:flex;align-items:center;justify-content:center;font-weight:800;font-size:22px}
.bar h1{margin:0;font-size:22px}.bar p{margin:0;font-size:14px;opacity:.9}
main{max-width:1180px;margin:0 auto;padding:24px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:16px;margin-bottom:24px}
.stat{border-radius:16px;padding:18px 20px;color:#fff}
.stat span{display:block;font-size:13px;opacity:.9}
.stat strong{display:block;font-size:28px;margin-top:2px}
.s1{background:linear-gradient(135deg,#6366f1,#8b5cf6)}.s2{background:linear-gradient(135deg,#ec4899,#f43f5e)}.s3{background:linear-gradient(135deg,#0d9488,#22c55e)}.s4{background:linear-gradient(135deg,#f97316,#f59e0b)}
.layout{display:grid;grid-template-columns:350px minmax(0,1fr);gap:24px;align-items:start}
@media (max-width:920px){.layout{grid-template-columns:1fr}}
.col{display:grid;gap:24px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:22px}
.card h2{margin:0 0 16px;font-size:17px}
form.add{display:grid;gap:14px}
label{display:grid;gap:6px;font-size:13px;font-weight:600;color:var(--muted)}
input,select{width:100%;padding:11px 12px;border:1px solid var(--line);border-radius:10px;background:var(--bg);color:var(--text);font:inherit;font-size:14px}
input:focus,select:focus{outline:2px solid var(--brand);outline-offset:1px;border-color:transparent}
.btn{display:inline-block;padding:11px 16px;border:0;border-radius:10px;background:var(--brand);color:#fff;font:inherit;font-size:14px;font-weight:600;cursor:pointer;text-decoration:none;text-align:center}
.btn:hover{background:var(--brand-d)}
.btn.light{background:var(--b,#ede9fe);color:var(--a,var(--brand))}
.btn.red{background:var(--danger-soft);color:var(--danger)}
.btn.out{background:transparent;color:var(--brand);border:1px solid var(--line)}
.btn.sm{padding:7px 12px;font-size:13px}
.cancel{text-align:center;font-size:13px;color:var(--muted);text-decoration:none}
.tools{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr) minmax(0,1fr) auto auto;gap:10px;margin-bottom:16px;align-items:center}
@media (max-width:760px){.tools{grid-template-columns:1fr 1fr}}
.head{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:14px}
.head h2{margin:0}.count{font-size:13px;color:var(--muted)}
.wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:14px}
th{text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);padding:10px 12px;border-bottom:1px solid var(--line)}
td{padding:12px;border-bottom:1px solid var(--line);vertical-align:middle}
tr:last-child td{border-bottom:0}
.who{display:flex;align-items:center;gap:12px}
.av{width:38px;height:38px;border-radius:50%;background:var(--a);color:var(--card);display:flex;align-items:center;justify-content:center;font-weight:700;flex:none}
.who b{display:block}.who small{color:var(--muted)}
.tag{display:inline-block;padding:3px 11px;border-radius:999px;background:var(--b);color:var(--a);font-size:12px;font-weight:700}
.acts{display:flex;gap:8px;white-space:nowrap}.acts form{margin:0}
.empty{text-align:center;padding:40px 12px;color:var(--muted)}
.dept{margin-bottom:14px}
.dept:last-child{margin-bottom:0}
.dept .row{display:flex;justify-content:space-between;font-size:13px;margin-bottom:5px}
.track{height:9px;border-radius:99px;background:var(--b)}
.fill{height:9px;border-radius:99px;background:var(--a)}
.top{margin-top:16px;padding-top:14px;border-top:1px solid var(--line);font-size:13px;color:var(--muted)}
.top b{color:var(--text)}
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
<div class="stat s1"><span>Total employees</span><strong>{{ total_count }}</strong></div>
<div class="stat s2"><span>Departments</span><strong>{{ dept_count }}</strong></div>
<div class="stat s3"><span>Monthly payroll</span><strong>{{ money(payroll) }}</strong></div>
<div class="stat s4"><span>Average salary</span><strong>{{ money(avg_salary) }}</strong></div>
</section>
<div class="layout">
<div class="col">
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
<h2>Departments</h2>
{% if dept_stats %}
{% for d in dept_stats %}
<div class="dept c{{ d.color }}">
<div class="row"><span>{{ d.name }}</span><span>{{ d.count }}</span></div>
<div class="track"><div class="fill" style="width:{{ d.pct }}%"></div></div>
</div>
{% endfor %}
{% if top %}<div class="top">Highest paid: <b>{{ top.name }}</b> ({{ money(top.salary) }})</div>{% endif %}
{% else %}
<div class="empty">No data yet.</div>
{% endif %}
</section>
</div>
<section class="card">
<div class="head">
<h2>Employees</h2>
<span class="count">Showing {{ employees|length }} of {{ total_count }}</span>
</div>
<form class="tools" method="get" action="/">
<input type="search" name="q" value="{{ q }}" placeholder="Search name, email, position" aria-label="Search">
<select name="dept" aria-label="Department">
<option value="">All departments</option>
{% for d in departments %}<option value="{{ d }}" {% if dept == d %}selected{% endif %}>{{ d }}</option>{% endfor %}
</select>
<select name="sort" aria-label="Sort by">
<option value="newest" {% if sort == 'newest' %}selected{% endif %}>Newest first</option>
<option value="name" {% if sort == 'name' %}selected{% endif %}>Name A-Z</option>
<option value="salary_high" {% if sort == 'salary_high' %}selected{% endif %}>Salary high-low</option>
<option value="salary_low" {% if sort == 'salary_low' %}selected{% endif %}>Salary low-high</option>
</select>
<button class="btn sm" type="submit">Apply</button>
<a class="btn out sm" href="/export">Export CSV</a>
</form>
{% if employees %}
<div class="wrap">
<table>
<tr><th>Employee</th><th>Department</th><th>Position</th><th>Salary</th><th>Actions</th></tr>
{% for e in employees %}
<tr class="c{{ dept_color(e.department) }}">
<td><div class="who"><div class="av">{{ e.name[:1]|upper }}</div><div><b>{{ e.name }}</b><small>{{ e.email }}</small></div></div></td>
<td><span class="tag">{{ e.department }}</span></td>
<td>{{ e.position }}</td>
<td>{{ money(e.salary) }}</td>
<td><div class="acts">
<a class="btn light sm" href="/edit/{{ e.id }}">Edit</a>
<form method="post" action="/delete/{{ e.id }}" onsubmit="return confirm('Delete this employee?')"><button class="btn red sm" type="submit">Delete</button></form>
</div></td>
</tr>
{% endfor %}
</table>
</div>
{% else %}
<div class="empty">{% if total_count %}No employees match your search.{% else %}No employees yet. Add the first employee using the form.{% endif %}</div>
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


def build_context(emp=None):
    rows = list(fetch_employees())
    q = request.args.get("q", "").strip()
    dept = request.args.get("dept", "").strip()
    sort = request.args.get("sort", "newest")

    counts = {}
    for r in rows:
        counts[r["department"]] = counts.get(r["department"], 0) + 1
    biggest = max(counts.values()) if counts else 1
    dept_stats = [
        {"name": n, "count": c, "pct": round(c * 100 / biggest), "color": dept_color(n)}
        for n, c in sorted(counts.items(), key=lambda x: (-x[1], x[0]))
    ]

    payroll = sum(float(r["salary"]) for r in rows)
    top = max(rows, key=lambda r: float(r["salary"])) if rows else None

    shown = rows
    if q:
        needle = q.lower()
        shown = [
            r for r in shown
            if needle in (r["name"] + " " + r["email"] + " " + r["position"] + " " + r["department"]).lower()
        ]
    if dept:
        shown = [r for r in shown if r["department"] == dept]
    if sort == "name":
        shown = sorted(shown, key=lambda r: r["name"].lower())
    elif sort == "salary_high":
        shown = sorted(shown, key=lambda r: float(r["salary"]), reverse=True)
    elif sort == "salary_low":
        shown = sorted(shown, key=lambda r: float(r["salary"]))

    return {
        "employees": shown,
        "emp": emp,
        "q": q,
        "dept": dept,
        "sort": sort,
        "departments": sorted(counts.keys()),
        "dept_stats": dept_stats,
        "total_count": len(rows),
        "dept_count": len(counts),
        "payroll": payroll,
        "avg_salary": payroll / len(rows) if rows else 0,
        "top": top,
    }


def safe_cell(value):
    text = str(value)
    if text[:1] in ("=", "+", "-", "@"):
        return "'" + text
    return text


@app.route("/")
def index():
    return render_template_string(PAGE, **build_context())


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
    return render_template_string(PAGE, **build_context(emp))


@app.route("/export")
def export_csv():
    rows = fetch_employees()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ID", "Name", "Email", "Department", "Position", "Salary"])
    for r in rows:
        writer.writerow([
            r["id"], safe_cell(r["name"]), safe_cell(r["email"]),
            safe_cell(r["department"]), safe_cell(r["position"]), r["salary"]
        ])
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=employees.csv"}
    )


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
