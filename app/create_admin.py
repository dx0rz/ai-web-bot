"""Provision an administrator over an authorized DB connection, never a public bootstrap route."""
import argparse
from getpass import getpass

from email_validator import validate_email

from app.main import ensure_indexes, hash_password, users_col, utc_now


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("--username", default="admin")
    args = parser.parse_args()
    email = validate_email(args.email, check_deliverability=False).normalized.lower()
    ensure_indexes()
    if users_col.find_one({"role": "admin"}):
        parser.error("An administrator already exists. Use the authenticated admin settings.")
    if users_col.find_one({"$or": [{"email": email}, {"username": args.username}]}):
        parser.error("That account already exists. This command never promotes a pre-existing login.")
    password = getpass("Admin password (8–72 bytes): ")
    if password != getpass("Confirm admin password: "):
        parser.error("Passwords do not match.")
    users_col.insert_one({"email": email, "username": args.username, "password_hash": hash_password(password),
                          "role": "admin", "created_at": utc_now(), "updated_at": utc_now()})
    print("Administrator created.")


if __name__ == "__main__":
    main()
