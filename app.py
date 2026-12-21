import os
import io
import csv
import time
import secrets
import subprocess
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import wraps

import pymysql
from flask import (Flask, request, redirect, url_for, render_template,
                   flash, session, send_file, abort)
from werkzeug.security import generate_password_hash, check_password_hash
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-this-secret-before-deployment")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

DB_HOST = os.getenv("DB_HOST", "db")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_NAME = os.getenv("DB_NAME", "ems_db")
DB_USER = os.getenv("DB_USER", "appuser")
DB_PASSWORD = os.getenv("DB_PASSWORD", "apppassword")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "ChangeMe123!")
BACKUP_DIR = os.getenv("BACKUP_DIR", "/app/backups")


def get_connection():
    return pymysql.connect(
        host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD,
        database=DB_NAME, cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5, autocommit=True
    )


def query(sql, params=(), one=False):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone() if one else cur.fetchall()


def execute(sql, params=()):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.lastrowid


def init_db():
    # Retry until the MySQL container is ready.
    for attempt in range(30):
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    # Keep the original employees table and its existing columns/data intact.
                    cur.execute("""CREATE TABLE IF NOT EXISTS employees (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        name VARCHAR(100) NOT NULL,
                        email VARCHAR(120) NOT NULL,
                        department VARCHAR(80) NOT NULL,
                        position VARCHAR(80) NOT NULL,
                        salary DECIMAL(10,2) NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )""")
                    cur.execute("""CREATE TABLE IF NOT EXISTS admins (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        username VARCHAR(80) NOT NULL UNIQUE,
                        password_hash VARCHAR(255) NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )""")
                    cur.execute("""CREATE TABLE IF NOT EXISTS employee_profiles (
                        employee_id INT PRIMARY KEY,
                        phone VARCHAR(30), address TEXT, photo_url VARCHAR(500),
                        joining_date DATE, emergency_contact VARCHAR(120),
                        CONSTRAINT fk_profile_employee FOREIGN KEY(employee_id)
                        REFERENCES employees(id) ON DELETE CASCADE
                    )""")
                    cur.execute("""CREATE TABLE IF NOT EXISTS attendance (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        employee_id INT NOT NULL, attendance_date DATE NOT NULL,
                        check_in TIME NULL, check_out TIME NULL,
                        status ENUM('Present','Absent','Leave') NOT NULL DEFAULT 'Present',
                        notes VARCHAR(255), created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE KEY uq_attendance_day(employee_id, attendance_date),
                        CONSTRAINT fk_att_employee FOREIGN KEY(employee_id)
                        REFERENCES employees(id) ON DELETE CASCADE
                    )""")
                    cur.execute("""CREATE TABLE IF NOT EXISTS payroll (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        employee_id INT NOT NULL, pay_month CHAR(7) NOT NULL,
                        basic_salary DECIMAL(10,2) NOT NULL,
                        allowances DECIMAL(10,2) NOT NULL DEFAULT 0,
                        deductions DECIMAL(10,2) NOT NULL DEFAULT 0,
                        net_salary DECIMAL(10,2) NOT NULL,
                        paid_on DATE NULL, status ENUM('Pending','Paid') NOT NULL DEFAULT 'Pending',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE KEY uq_payroll_month(employee_id, pay_month),
                        CONSTRAINT fk_pay_employee FOREIGN KEY(employee_id)
                        REFERENCES employees(id) ON DELETE CASCADE
                    )""")
                    cur.execute("""CREATE TABLE IF NOT EXISTS notifications (
                        id INT AUTO_INCREMENT PRIMARY KEY, message VARCHAR(500) NOT NULL,
                        category VARCHAR(40) NOT NULL DEFAULT 'Info',
                        is_read TINYINT(1) NOT NULL DEFAULT 0,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )""")
                    cur.execute("SELECT id FROM admins WHERE username=%s", (ADMIN_USERNAME,))
                    if not cur.fetchone():
                        cur.execute("INSERT INTO admins(username,password_hash) VALUES(%s,%s)",
                                    (ADMIN_USERNAME, generate_password_hash(ADMIN_PASSWORD)))
            return
        except Exception:
            if attempt == 29:
                raise
            time.sleep(2)


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("admin_id"):
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapped


@app.context_processor
def shared_context():
    unread = 0
    if session.get("admin_id"):
        try:
            unread = query("SELECT COUNT(*) AS n FROM notifications WHERE is_read=0", one=True)["n"]
        except Exception:
            pass
    return {"unread_notifications": unread, "today": date.today().isoformat()}


@app.before_request
def csrf_guard():
    if request.method == "POST" and request.endpoint not in ("login",):
        token = session.get("_csrf")
        if not token or request.form.get("_csrf") != token:
            abort(400, "Invalid or expired form token")


@app.context_processor
def csrf_context():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return {"csrf_token": session["_csrf"]}


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        admin = query("SELECT * FROM admins WHERE username=%s", (request.form.get("username", "").strip(),), one=True)
        if admin and check_password_hash(admin["password_hash"], request.form.get("password", "")):
            session.clear()
            session["admin_id"] = admin["id"]
            session["username"] = admin["username"]
            session["_csrf"] = secrets.token_urlsafe(32)
            flash("Welcome back.", "success")
            return redirect(url_for("index"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


def employee_form():
    fields = [request.form.get(k, "").strip() for k in ("name", "email", "department", "position")]
    try:
        salary = Decimal(request.form.get("salary", ""))
        if not salary.is_finite() or salary < 0 or salary > Decimal("99999999.99"):
            raise InvalidOperation()
    except (InvalidOperation, ValueError):
        return None
    if not all(fields) or len(fields[0]) > 100 or len(fields[1]) > 120 or len(fields[2]) > 80 or len(fields[3]) > 80:
        return None
    return tuple(fields) + (salary,)


def employee_filters():
    search = request.args.get("q", "").strip()
    dept = request.args.get("department", "").strip()
    min_salary = request.args.get("min_salary", "").strip()
    max_salary = request.args.get("max_salary", "").strip()
    sql = "SELECT * FROM employees WHERE 1=1"
    params = []
    if search:
        sql += " AND (name LIKE %s OR email LIKE %s OR position LIKE %s)"
        params += [f"%{search}%"] * 3
    if dept:
        sql += " AND department=%s"
        params.append(dept)
    if min_salary:
        try: sql += " AND salary >= %s"; params.append(Decimal(min_salary))
        except InvalidOperation: pass
    if max_salary:
        try: sql += " AND salary <= %s"; params.append(Decimal(max_salary))
        except InvalidOperation: pass
    sort = request.args.get("sort", "id")
    sort_map = {"id": "id DESC", "name": "name ASC", "salary": "salary DESC", "department": "department ASC"}
    sql += " ORDER BY " + sort_map.get(sort, "id DESC")
    return query(sql, tuple(params)), search, dept


@app.route("/")
@login_required
def index():
    employees, search, department = employee_filters()
    stats = query("""SELECT COUNT(*) total, COUNT(DISTINCT department) departments,
        COALESCE(SUM(salary),0) payroll, COALESCE(AVG(salary),0) average_salary
        FROM employees""", one=True)
    departments = query("SELECT DISTINCT department FROM employees ORDER BY department")
    dept_stats = query("SELECT department, COUNT(*) total, COALESCE(SUM(salary),0) payroll FROM employees GROUP BY department ORDER BY total DESC")
    highest = query("SELECT name,salary FROM employees ORDER BY salary DESC LIMIT 1", one=True)
    recent = query("SELECT id,name,created_at FROM employees ORDER BY created_at DESC LIMIT 5")
    return render_template("index.html", employees=employees, stats=stats, departments=departments,
                           dept_stats=dept_stats, highest=highest, recent=recent,
                           search=search, selected_department=department)


@app.route("/add", methods=["POST"])
@login_required
def add_employee():
    data = employee_form()
    if not data:
        flash("Please enter valid employee details and salary.", "error")
        return redirect(url_for("index"))
    try:
        emp_id = execute("INSERT INTO employees(name,email,department,position,salary) VALUES(%s,%s,%s,%s,%s)", data)
        execute("INSERT INTO employee_profiles(employee_id,joining_date) VALUES(%s,%s)", (emp_id, request.form.get("joining_date") or None))
        execute("INSERT INTO notifications(message,category) VALUES(%s,'Employee')", (f"New employee added: {data[0]}",))
        flash("Employee added successfully.", "success")
    except pymysql.err.IntegrityError:
        flash("Could not add employee. Check for duplicate or invalid data.", "error")
    return redirect(url_for("index"))


@app.route("/edit/<int:emp_id>")
@login_required
def edit_employee(emp_id):
    emp = query("SELECT e.*,p.phone,p.address,p.photo_url,p.joining_date,p.emergency_contact FROM employees e LEFT JOIN employee_profiles p ON p.employee_id=e.id WHERE e.id=%s", (emp_id,), one=True)
    if not emp: abort(404)
    return render_template("employee.html", emp=emp)


@app.route("/update/<int:emp_id>", methods=["POST"])
@login_required
def update_employee(emp_id):
    data = employee_form()
    if not data:
        flash("Please enter valid employee details.", "error")
        return redirect(url_for("edit_employee", emp_id=emp_id))
    execute("UPDATE employees SET name=%s,email=%s,department=%s,position=%s,salary=%s WHERE id=%s", data + (emp_id,))
    execute("""INSERT INTO employee_profiles(employee_id,phone,address,photo_url,joining_date,emergency_contact)
        VALUES(%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE phone=VALUES(phone),address=VALUES(address),
        photo_url=VALUES(photo_url),joining_date=VALUES(joining_date),emergency_contact=VALUES(emergency_contact)""",
        (emp_id, request.form.get("phone"), request.form.get("address"), request.form.get("photo_url"),
         request.form.get("joining_date") or None, request.form.get("emergency_contact")))
    flash("Employee profile updated.", "success")
    return redirect(url_for("edit_employee", emp_id=emp_id))


@app.route("/delete/<int:emp_id>", methods=["POST"])
@login_required
def delete_employee(emp_id):
    emp = query("SELECT name FROM employees WHERE id=%s", (emp_id,), one=True)
    if emp:
        execute("DELETE FROM employees WHERE id=%s", (emp_id,))
        execute("INSERT INTO notifications(message,category) VALUES(%s,'Employee')", (f"Employee deleted: {emp['name']}",))
        flash("Employee deleted.", "success")
    return redirect(url_for("index"))


@app.route("/attendance", methods=["GET", "POST"])
@login_required
def attendance():
    if request.method == "POST":
        try:
            emp_id = int(request.form["employee_id"])
            day = date.fromisoformat(request.form["attendance_date"])
            status = request.form["status"]
            if status not in ("Present", "Absent", "Leave"): raise ValueError()
            execute("""INSERT INTO attendance(employee_id,attendance_date,check_in,check_out,status,notes)
                VALUES(%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE check_in=VALUES(check_in),
                check_out=VALUES(check_out),status=VALUES(status),notes=VALUES(notes)""",
                (emp_id, day, request.form.get("check_in") or None, request.form.get("check_out") or None,
                 status, request.form.get("notes", "")[:255]))
            flash("Attendance saved.", "success")
        except (ValueError, KeyError, pymysql.err.IntegrityError):
            flash("Please check the attendance details.", "error")
        return redirect(url_for("attendance"))
    rows = query("""SELECT a.*,e.name,e.department FROM attendance a JOIN employees e ON e.id=a.employee_id
                    ORDER BY attendance_date DESC,id DESC LIMIT 200""")
    return render_template("attendance.html", employees=query("SELECT id,name FROM employees ORDER BY name"), rows=rows)


@app.route("/payroll", methods=["GET", "POST"])
@login_required
def payroll():
    if request.method == "POST":
        try:
            emp_id = int(request.form["employee_id"])
            month = request.form["pay_month"]
            basic = Decimal(request.form["basic_salary"])
            allowances = Decimal(request.form.get("allowances") or "0")
            deductions = Decimal(request.form.get("deductions") or "0")
            if len(month) != 7 or basic < 0 or allowances < 0 or deductions < 0: raise ValueError()
            net = basic + allowances - deductions
            if net < 0: raise ValueError()
            execute("""INSERT INTO payroll(employee_id,pay_month,basic_salary,allowances,deductions,net_salary,status)
                VALUES(%s,%s,%s,%s,%s,%s,'Pending') ON DUPLICATE KEY UPDATE basic_salary=VALUES(basic_salary),
                allowances=VALUES(allowances),deductions=VALUES(deductions),net_salary=VALUES(net_salary)""",
                (emp_id, month, basic, allowances, deductions, net))
            execute("INSERT INTO notifications(message,category) VALUES(%s,'Payroll')", (f"Payroll created for {month}.",))
            flash("Payroll record saved.", "success")
        except Exception:
            flash("Please enter valid payroll details.", "error")
        return redirect(url_for("payroll"))
    rows = query("SELECT p.*,e.name FROM payroll p JOIN employees e ON e.id=p.employee_id ORDER BY pay_month DESC,p.id DESC")
    return render_template("payroll.html", employees=query("SELECT id,name,salary FROM employees ORDER BY name"), rows=rows)


@app.route("/payroll/<int:pay_id>/paid", methods=["POST"])
@login_required
def mark_paid(pay_id):
    execute("UPDATE payroll SET status='Paid',paid_on=%s WHERE id=%s", (date.today(), pay_id))
    flash("Payroll marked as paid.", "success")
    return redirect(url_for("payroll"))


@app.route("/notifications")
@login_required
def notifications():
    rows = query("SELECT * FROM notifications ORDER BY created_at DESC LIMIT 100")
    execute("UPDATE notifications SET is_read=1")
    return render_template("notifications.html", rows=rows)


@app.route("/export/<kind>")
@login_required
def export_employees(kind):
    employees, _, _ = employee_filters()
    headers = ["ID", "Name", "Email", "Department", "Position", "Salary"]
    records = [[e["id"], e["name"], e["email"], e["department"], e["position"], str(e["salary"])] for e in employees]
    if kind == "csv":
        output = io.StringIO()
        writer = csv.writer(output); writer.writerow(headers); writer.writerows(records)
        return send_file(io.BytesIO(output.getvalue().encode("utf-8-sig")), mimetype="text/csv",
                         as_attachment=True, download_name="employees.csv")
    if kind == "excel":
        wb = Workbook(); ws = wb.active; ws.title = "Employees"
        ws.append(headers)
        for row in records: ws.append(row)
        for cell in ws[1]: cell.font = __import__("openpyxl").styles.Font(bold=True)
        buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                         as_attachment=True, download_name="employees.xlsx")
    if kind == "pdf":
        buf = io.BytesIO(); doc = SimpleDocTemplate(buf, pagesize=landscape(A4))
        data = [headers] + records
        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#4338ca")),
            ("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.4,colors.HexColor("#dddddd")),
            ("PADDING",(0,0),(-1,-1),7),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#f3f4f6")])]))
        doc.build([Paragraph("Employee Management Report", getSampleStyleSheet()["Title"]), Spacer(1,14), table])
        buf.seek(0)
        return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name="employees.pdf")
    abort(404)


@app.route("/backup", methods=["GET", "POST"])
@login_required
def backup():
    if request.method == "POST":
        os.makedirs(BACKUP_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"ems_backup_{stamp}.sql"
        path = os.path.join(BACKUP_DIR, filename)
        # mysqldump is included in the MySQL client image only if installed in this app image.
        command = ["mysqldump", "--host", DB_HOST, "--port", str(DB_PORT),
                   "--user", DB_USER, f"--password={DB_PASSWORD}", DB_NAME]
        try:
            with open(path, "wb") as output:
                subprocess.run(command, stdout=output, stderr=subprocess.PIPE, check=True, timeout=120)
            flash(f"Database backup created: {filename}", "success")
        except Exception as exc:
            if os.path.exists(path): os.remove(path)
            flash(f"Backup failed. Ensure mysqldump is installed and DB access is configured. ({exc})", "error")
        return redirect(url_for("backup"))
    files = sorted(os.listdir(BACKUP_DIR), reverse=True) if os.path.isdir(BACKUP_DIR) else []
    return render_template("backup.html", files=files)


@app.route("/backup/download/<path:filename>")
@login_required
def download_backup(filename):
    if not filename.endswith(".sql") or "/" in filename or "\\" in filename: abort(404)
    path = os.path.join(BACKUP_DIR, filename)
    if not os.path.isfile(path): abort(404)
    return send_file(path, as_attachment=True, download_name=filename)


@app.route("/health")
def health():
    try:
        query("SELECT 1", one=True)
        return {"status": "healthy", "database": "connected"}, 200
    except Exception:
        return {"status": "unhealthy", "database": "disconnected"}, 503


@app.errorhandler(400)
def bad_request(error):
    return render_template("error.html", code=400, message="Bad request or expired form. Please go back and try again."), 400


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, message="The requested page or record was not found."), 404


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000)
