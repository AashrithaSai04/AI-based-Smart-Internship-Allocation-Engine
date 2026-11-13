import pytest

import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    database_path = tmp_path / "applications.sqlite3"
    monkeypatch.setattr(app, "DATABASE_PATH", str(database_path))
    app.initialize_database()
    app.app.config.update(TESTING=True, SECRET_KEY="test-secret")
    with app.app.test_client() as test_client:
        yield test_client


def csrf_header(client):
    token = client.get_cookie("csrf_token")
    return {"X-CSRF-Token": token.value}


def register_student(client, email="student@example.com"):
    return client.post(
        "/register",
        json={"name": "Student", "email": email, "password": "password123"},
    )


def create_admin():
    with app.get_db_connection() as connection:
        connection.execute(
            """
            INSERT INTO users (name, email, password_hash, role)
            VALUES (?, ?, ?, 'admin')
            """,
            ("Admin", "admin@example.com", app.generate_password_hash("password123")),
        )


def login(client, email, password):
    return client.post("/login", json={"email": email, "password": password})


def internship_id():
    return int(app.load_internships_from_database().iloc[0]["Internship_Index"])


def application_payload(internship):
    return {
        "student_name": "Forged Name",
        "student_email": "forged@example.com",
        "internship_id": internship,
        "resume_text": "Python developer with testing experience",
        "location": "Remote",
        "social_category": "General",
        "past_participation": 0,
    }


def test_student_can_submit_and_admin_can_retrieve_application(client):
    assert register_student(client).status_code == 201
    response = client.post(
        "/submit_application",
        json=application_payload(internship_id()),
        headers=csrf_header(client),
    )

    assert response.status_code == 201
    assert response.json["status"] == "pending"

    client.post("/logout", headers=csrf_header(client))
    create_admin()
    assert login(client, "admin@example.com", "password123").status_code == 200

    response = client.get("/get_applications")
    assert response.status_code == 200
    assert len(response.json) == 1
    assert response.json[0]["student_name"] == "Student"
    assert response.json[0]["student_email"] == "student@example.com"
    assert response.json[0]["internship_id"] == internship_id()


def test_duplicate_application_is_rejected(client):
    assert register_student(client).status_code == 201
    internship = internship_id()
    headers = csrf_header(client)

    assert client.post(
        "/submit_application",
        json=application_payload(internship),
        headers=headers,
    ).status_code == 201
    duplicate = client.post(
        "/submit_application",
        json=application_payload(internship),
        headers=headers,
    )

    assert duplicate.status_code == 409
    assert "already applied" in duplicate.json["error"]


def test_application_submission_requires_student_authentication(client):
    response = client.post(
        "/submit_application",
        json=application_payload(internship_id()),
    )

    assert response.status_code == 403


def test_application_survives_database_reopen(client):
    assert register_student(client).status_code == 201
    internship = internship_id()
    response = client.post(
        "/submit_application",
        json=application_payload(internship),
        headers=csrf_header(client),
    )
    assert response.status_code == 201

    with app.get_db_connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM applications").fetchone()[0] == 1

    app.load_internships_from_database()
    with app.get_db_connection() as reopened:
        record = reopened.execute(
            "SELECT internship_id, status FROM applications"
        ).fetchone()

    assert record["internship_id"] == internship
    assert record["status"] == "pending"
