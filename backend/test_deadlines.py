from datetime import datetime, timedelta

import numpy as np
import pytest

import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "DATABASE_PATH", str(tmp_path / "deadlines.sqlite3"))
    app.initialize_database()
    app.app.config.update(TESTING=True, SECRET_KEY="test-secret")
    with app.app.test_client() as test_client:
        yield test_client


def csrf_header(client):
    token = client.get_cookie("csrf_token")
    return {"X-CSRF-Token": token.value}


def create_admin():
    with app.get_db_connection() as connection:
        connection.execute(
            """
            INSERT INTO users (name, email, password_hash, role)
            VALUES (?, ?, ?, 'admin')
            """,
            ("Admin", "admin@example.com", app.generate_password_hash("password123")),
        )


def login(client, email, password="password123"):
    return client.post("/login", json={"email": email, "password": password})


def first_internship_id():
    return int(app.load_internships_from_database().iloc[0]["Internship_Index"])


def register_and_apply(client, email, internship):
    assert client.post(
        "/register",
        json={"name": email.split("@")[0], "email": email, "password": "password123"},
    ).status_code == 201
    assert client.post(
        "/submit_application",
        json={
            "internship_id": internship,
            "resume_text": "Python developer",
            "location": "Remote",
            "social_category": "General",
            "past_participation": 0,
        },
        headers=csrf_header(client),
    ).status_code == 201
    assert client.post("/logout", headers=csrf_header(client)).status_code == 200


def test_deadline_persists_and_updates_existing_value(client):
    create_admin()
    assert login(client, "admin@example.com").status_code == 200
    internship = first_internship_id()
    deadline = "2030-01-02T03:04:05"

    response = client.post(
        "/set_deadline",
        json={"internship_id": internship, "deadline": deadline},
        headers=csrf_header(client),
    )
    assert response.status_code == 200

    app.initialize_database()
    with app.get_db_connection() as connection:
        record = connection.execute(
            "SELECT deadline FROM deadlines WHERE internship_id = ?",
            (internship,),
        ).fetchone()
    assert record["deadline"] == deadline

    replacement = "2031-02-03T04:05:06"
    assert client.post(
        "/set_deadline",
        json={"internship_id": internship, "deadline": replacement},
        headers=csrf_header(client),
    ).status_code == 200
    with app.get_db_connection() as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM deadlines WHERE internship_id = ?",
            (internship,),
        ).fetchone()[0] == 1


def test_deadline_rejects_invalid_internship_and_format(client):
    create_admin()
    assert login(client, "admin@example.com").status_code == 200
    headers = csrf_header(client)

    invalid_id = client.post(
        "/set_deadline",
        json={"internship_id": 999999999, "deadline": "2030-01-01T00:00:00"},
        headers=headers,
    )
    invalid_format = client.post(
        "/set_deadline",
        json={"internship_id": first_internship_id(), "deadline": "not-a-date"},
        headers=headers,
    )
    assert invalid_id.status_code == 404
    assert invalid_format.status_code == 400


class FakeModel:
    def encode(self, texts, convert_to_tensor=True):
        values = np.ones((len(texts), 3), dtype=float)

        class Encoded:
            def cpu(self):
                return self

            def numpy(self):
                return values

        return Encoded()


def test_allocation_is_persisted_limited_by_capacity_and_not_repeated(client, monkeypatch):
    monkeypatch.setattr(app, "model", FakeModel())
    monkeypatch.setattr(app, "internship_embeddings", object())
    monkeypatch.setattr(app, "matching_data_ready", True)
    internship = first_internship_id()
    register_and_apply(client, "one@example.com", internship)
    register_and_apply(client, "two@example.com", internship)

    create_admin()
    assert login(client, "admin@example.com").status_code == 200
    past_deadline = (datetime.now() - timedelta(minutes=1)).isoformat()
    assert client.post(
        "/set_deadline",
        json={"internship_id": internship, "deadline": past_deadline},
        headers=csrf_header(client),
    ).status_code == 200

    response = client.post(
        "/process_deadline_matching",
        json={"internship_id": internship},
        headers=csrf_header(client),
    )
    assert response.status_code == 200
    assert response.json["selected_count"] == 1
    assert response.json["capacity"] == 1

    with app.get_db_connection() as connection:
        internship_row = connection.execute(
            "SELECT allocated_spots, capacity FROM internships WHERE id = ?",
            (internship,),
        ).fetchone()
        statuses = connection.execute(
            "SELECT status FROM applications WHERE internship_id = ? ORDER BY id",
            (internship,),
        ).fetchall()
    assert internship_row["allocated_spots"] == 1
    assert internship_row["allocated_spots"] <= internship_row["capacity"]
    assert [row["status"] for row in statuses] == ["selected", "not_selected"]

    repeated = client.post(
        "/process_deadline_matching",
        json={"internship_id": internship},
        headers=csrf_header(client),
    )
    assert repeated.status_code == 404
    with app.get_db_connection() as connection:
        assert connection.execute(
            "SELECT allocated_spots FROM internships WHERE id = ?",
            (internship,),
        ).fetchone()["allocated_spots"] == 1
