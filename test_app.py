import app as app_module


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


class FakeConnection:
    def __init__(self, rows=None):
        self.cursor_obj = FakeCursor(rows or [])

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return self.cursor_obj

    def close(self):
        pass


def make_client(monkeypatch, rows=None):
    conn = FakeConnection(rows)
    monkeypatch.setattr(app_module, "get_connection", lambda: conn)
    return app_module.app.test_client(), conn


SAMPLE = {"id": 1, "name": "Asha", "email": "asha@example.com",
          "department": "IT", "position": "DevOps Engineer", "salary": 50000}
FORM = {"name": "Asha", "email": "asha@example.com", "department": "IT",
        "position": "DevOps Engineer", "salary": "50000"}


def test_health_ok(monkeypatch):
    client, _ = make_client(monkeypatch)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "healthy"


def test_health_db_down(monkeypatch):
    def boom():
        raise RuntimeError("db down")
    monkeypatch.setattr(app_module, "get_connection", boom)
    response = app_module.app.test_client().get("/health")
    assert response.status_code == 503


def test_index_lists_employees(monkeypatch):
    client, _ = make_client(monkeypatch, [SAMPLE])
    response = client.get("/")
    assert response.status_code == 200
    assert b"Asha" in response.data


def test_add_employee(monkeypatch):
    client, conn = make_client(monkeypatch)
    response = client.post("/add", data=FORM)
    assert response.status_code == 302
    assert "INSERT INTO employees" in conn.cursor_obj.executed[0][0]


def test_add_invalid_salary_is_ignored(monkeypatch):
    client, conn = make_client(monkeypatch)
    client.post("/add", data={**FORM, "salary": "abc"})
    assert conn.cursor_obj.executed == []


def test_update_employee(monkeypatch):
    client, conn = make_client(monkeypatch)
    response = client.post("/update/1", data=FORM)
    assert response.status_code == 302
    assert "UPDATE employees" in conn.cursor_obj.executed[0][0]


def test_delete_employee(monkeypatch):
    client, conn = make_client(monkeypatch)
    response = client.post("/delete/1")
    assert response.status_code == 302
    assert "DELETE FROM employees" in conn.cursor_obj.executed[0][0]
