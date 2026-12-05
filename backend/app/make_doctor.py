"""Turn an existing PillPal account into a doctor account.

Public signup can only create patients and caregivers. To set up a doctor:
  1. The doctor creates an account and finishes the welcome step as usual.
  2. Run:  uv run python -m app.make_doctor doctor@clinic.example
"""
import sys

from sqlalchemy import func, select

from . import models  # noqa: F401  (registers tables)
from .db import Base, SessionLocal, engine
from .models import Medication, Profile


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Usage: python -m app.make_doctor <email>")
        return 2
    email = argv[0].strip().lower()
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        profile = db.scalars(select(Profile).where(func.lower(Profile.email) == email)).first()
        if profile is None:
            print(f"No account found for {email}. Ask them to sign up and finish the welcome step first.")
            return 1
        if db.scalars(select(Medication.id).where(Medication.patient_id == profile.id)).first():
            print(f"{email} already has medicines as a patient. Use a separate email for the doctor account.")
            return 1
        profile.role = "doctor"
        db.commit()
        print(f"{profile.full_name} ({email}) is now a doctor account.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
