import csv

import pytest

import app


CSV_COLUMNS = [
    "Internship Id", "Role", "Company Name", "Location", "Duration",
    "Stipend", "Intern Type", "Skills", "Perks", "Hiring Since",
    "Opportunity Date", "Opening", "Hired Candidate",
    "Number of Applications", "Website Link", "Sector", "AA_Preference",
    "cleaned_description",
]


@pytest.fixture()
def internship_database(tmp_path, monkeypatch):
    csv_path = tmp_path / "internships.csv"
    rows = [
        {
            "Internship Id": "source-1",
            "Role": "Python Intern",
            "Company Name": "Example Co",
            "Location": "Remote",
            "Duration": "3 Months",
            "Stipend": "10000",
            "Intern Type": "Internship",
            "Skills": "['Python']",
            "Perks": "['Certificate']",
            "Hiring Since": "2026",
            "Opportunity Date": "1 opportunity",
            "Opening": "1",
            "Hired Candidate": "",
            "Number of Applications": "0",
            "Website Link": "https://example.com",
            "Sector": "Technology",
            "AA_Preference": "General",
            "cleaned_description": "python intern",
        },
        {
            "Internship Id": "source-2",
            "Role": "Data Intern",
            "Company Name": "Example Labs",
            "Location": "Remote",
            "Duration": "3 Months",
            "Stipend": "12000",
            "Intern Type": "Internship",
            "Skills": "['SQL']",
            "Perks": "['Certificate']",
            "Hiring Since": "2026",
            "Opportunity Date": "1 opportunity",
            "Opening": "1",
            "Hired Candidate": "",
            "Number of Applications": "0",
            "Website Link": "https://example.com/data",
            "Sector": "Technology",
            "AA_Preference": "General",
            "cleaned_description": "data intern",
        },
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    monkeypatch.setattr(app, "DATABASE_PATH", str(tmp_path / "stage3.sqlite3"))
    monkeypatch.setattr(app, "internships_file_path", str(csv_path))
    app.initialize_database()
    yield


def test_csv_import_is_repeatable_and_ids_are_stable(internship_database):
    first = app.load_internships_from_database().copy()
    app.initialize_database()
    second = app.load_internships_from_database().copy()

    assert len(first) == 2
    assert len(second) == 2
    assert first["Internship_Index"].tolist() == second["Internship_Index"].tolist()
    assert first["Internship Id"].tolist() == ["source-1", "source-2"]

    with app.get_db_connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM internships").fetchone()[0] == 2


def test_capacity_and_allocated_spots_persist_across_reload(internship_database):
    first = app.load_internships_from_database()
    internship_id = int(first.iloc[0]["Internship_Index"])

    with app.get_db_connection() as connection:
        connection.execute(
            "UPDATE internships SET capacity = ?, allocated_spots = ? WHERE id = ?",
            (4, 1, internship_id),
        )

    reloaded = app.load_internships_from_database()
    record = reloaded[reloaded["Internship_Index"] == internship_id].iloc[0]
    assert int(record["Capacity"]) == 4
    assert int(record["Allocated_Spots"]) == 1
