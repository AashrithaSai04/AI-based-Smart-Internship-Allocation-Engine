import getpass
import os
import sqlite3
import sys

os.environ.setdefault("SKIP_MODEL_LOAD", "1")

from app import DATABASE_PATH, generate_password_hash, get_db_connection, initialize_database


def main():
    initialize_database()
    email = input("Admin email: ").strip().lower()
    name = input("Admin name: ").strip()
    password = getpass.getpass("Admin password: ")
    confirmation = getpass.getpass("Confirm password: ")

    if not email or not name:
        print("Email and name are required.", file=sys.stderr)
        return 1
    if len(password) < 8:
        print("Password must be at least 8 characters.", file=sys.stderr)
        return 1
    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 1

    try:
        with get_db_connection() as connection:
            connection.execute(
                """
                INSERT INTO users (name, email, password_hash, role)
                VALUES (?, ?, ?, 'admin')
                """,
                (name, email, generate_password_hash(password)),
            )
    except sqlite3.IntegrityError:
        print("An account with that email already exists.", file=sys.stderr)
        return 1

    print(f"Admin account created in {DATABASE_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
