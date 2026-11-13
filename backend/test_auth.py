import os

os.environ["SKIP_MODEL_LOAD"] = "1"

import importlib
import numpy as np
import pandas as pd
import pytest

from app import app, generate_password_hash, get_db_connection, initialize_database

app_module = importlib.import_module("app")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    database_path = tmp_path / "users.sqlite3"
    monkeypatch.setattr("app.DATABASE_PATH", str(database_path))
    initialize_database()
    app.config.update(TESTING=True, SECRET_KEY="test-secret")
    with app.test_client() as test_client:
        yield test_client


def csrf_header(client):
    token = client.get_cookie("csrf_token")
    return {"X-CSRF-Token": token.value}


def register(client, email="student@example.com"):
    return client.post(
        "/register",
        json={"name": "Student", "email": email, "password": "password123"},
    )


def create_admin(email="admin@example.com"):
    with get_db_connection() as connection:
        connection.execute(
            """
            INSERT INTO users (name, email, password_hash, role)
            VALUES (?, ?, ?, 'admin')
            """,
            ("Admin", email, generate_password_hash("password123")),
        )


def login(client, email, password="password123"):
    return client.post("/login", json={"email": email, "password": password})


def test_registers_student_and_returns_authenticated_user(client):
    response = register(client)

    assert response.status_code == 201
    assert response.json["user"]["role"] == "student"
    assert response.json["user"]["email"] == "student@example.com"
    assert "password" not in response.json["user"]
    assert client.get("/me").status_code == 200


def test_public_registration_cannot_create_admin(client):
    response = client.post(
        "/register",
        json={"name": "Admin", "email": "admin@example.com", "password": "password123", "role": "admin"},
    )

    assert response.status_code == 403


def test_duplicate_email_is_rejected(client):
    assert register(client).status_code == 201

    response = register(client)

    assert response.status_code == 409


def test_invalid_credentials_are_rejected(client):
    register(client)

    response = login(client, "student@example.com", "wrong-password")

    assert response.status_code == 401


def test_unauthenticated_user_cannot_access_me(client):
    response = client.get("/me")

    assert response.status_code == 401


def test_student_cannot_access_admin_matching(client):
    register(client)

    response = client.post(
        "/match_resumes",
        json={"job_index": 0},
        headers=csrf_header(client),
    )

    assert response.status_code == 403


def test_admin_cannot_access_student_matching(client):
    create_admin()
    assert login(client, "admin@example.com").status_code == 200

    response = client.post(
        "/match_internships",
        json={"resume_index": 0},
        headers=csrf_header(client),
    )

    assert response.status_code == 403


def test_logout_clears_authenticated_session(client):
    register(client)

    response = client.post("/logout", headers=csrf_header(client))

    assert response.status_code == 200
    assert client.get("/me").status_code == 401


class FakeSentenceTransformer:
    def __init__(self, _model_name):
        pass

    def encode(self, texts, convert_to_tensor=True):
        values = np.ones((len(texts), 3), dtype=float)

        class Encoded:
            def cpu(self):
                return self

            def numpy(self):
                return values

        return Encoded()


def test_matching_data_is_ready_when_dataset_loads(tmp_path, monkeypatch):
    pd.DataFrame({"Resume": ["Python developer"]}).to_csv(
        tmp_path / "resumes_updated.csv",
        index=False,
    )
    monkeypatch.setattr("app.BASE_DIR", str(tmp_path))
    monkeypatch.setattr(
        "app.internships_df_loaded",
        pd.DataFrame({"Role": ["Python Intern"]}),
    )
    monkeypatch.setattr("app.SentenceTransformer", FakeSentenceTransformer)

    app_module.load_data_and_model()

    assert app_module.matching_data_ready is True
    assert app_module.matching_data_error is None
    assert app_module.resumes_df_loaded is not None
    assert app_module.similarity_matrix is not None


def test_matching_data_records_missing_dataset(tmp_path, monkeypatch):
    monkeypatch.setattr("app.BASE_DIR", str(tmp_path))
    monkeypatch.setattr(
        "app.internships_df_loaded",
        pd.DataFrame({"Role": ["Python Intern"]}),
    )
    monkeypatch.setattr("app.SentenceTransformer", FakeSentenceTransformer)

    app_module.load_data_and_model()

    assert app_module.matching_data_ready is False
    assert "Required resume dataset was not found" in app_module.matching_data_error


def test_matching_endpoint_returns_503_when_data_is_unavailable(client, monkeypatch):
    assert register(client).status_code == 201
    monkeypatch.setattr("app.matching_data_ready", False)
    monkeypatch.setattr("app.matching_data_error", "Required resume dataset is missing")

    def keep_data_unavailable():
        return None

    monkeypatch.setattr("app.load_data_and_model", keep_data_unavailable)

    response = client.post(
        "/match_internships",
        json={"resume_index": 0},
        headers=csrf_header(client),
    )

    assert response.status_code == 503
    assert response.json["error"] == "Matching data is unavailable"
    assert "resume dataset" in response.json["message"]


def test_student_can_retrieve_available_internships(client):
    assert register(client).status_code == 201

    response = client.get("/get_internships")

    assert response.status_code == 200
    assert response.json["data"]
    assert {"id", "title", "company", "location", "available_spots"} <= set(
        response.json["data"][0]
    )


def test_admin_can_retrieve_dashboard_stats(client):
    assert register(client).status_code == 201
    client.post("/logout", headers=csrf_header(client))
    create_admin()
    assert login(client, "admin@example.com", "password123").status_code == 200

    response = client.get("/admin/dashboard/stats")

    assert response.status_code == 200
    assert response.json["data"]["totalStudents"] == 1
    assert response.json["data"]["totalInternships"] > 0
    assert response.json["data"]["pendingApplications"] == 0
