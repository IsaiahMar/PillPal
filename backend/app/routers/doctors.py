"""Doctor access.

Patients share their records with a doctor by email and can stop sharing at any time.
Doctors only ever see patients who shared with them, and everything they see is read-only.
Doctor accounts can't be created through public signup: see `python -m app.make_doctor`.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..config import Settings, get_settings
from ..db import get_db
from ..deps import get_doctor, get_now, get_patient
from ..models import DoctorLink, Medication, Profile
from ..schemas import DoctorOut, DoctorShareIn, PatientRecord, PatientSummary
from ..services import doses as svc
from . import doses as dose_routes
from . import medications as med_routes

LOW_SUPPLY_DAYS = 7

# ------------------------------------------------------------------ patient side

patient_router = APIRouter(prefix="/api/doctors", tags=["doctors (patient)"])


@patient_router.get("", response_model=list[DoctorOut])
def list_my_doctors(patient: Profile = Depends(get_patient), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Profile, DoctorLink.created_at)
        .join(DoctorLink, DoctorLink.doctor_id == Profile.id)
        .where(DoctorLink.patient_id == patient.id)
        .order_by(Profile.full_name)
    ).all()
    return [DoctorOut(id=d.id, full_name=d.full_name, email=d.email, shared_at=at) for d, at in rows]


@patient_router.post("", response_model=DoctorOut, status_code=status.HTTP_201_CREATED)
def share_with_doctor(
    body: DoctorShareIn, patient: Profile = Depends(get_patient), db: Session = Depends(get_db)
):
    email = body.email.strip().lower()
    doctor = db.scalars(
        select(Profile).where(func.lower(Profile.email) == email, Profile.role == "doctor")
    ).first()
    if doctor is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "No doctor account uses that email. Ask your doctor which email they use for PillPal.",
        )
    link = db.scalars(
        select(DoctorLink).where(DoctorLink.patient_id == patient.id, DoctorLink.doctor_id == doctor.id)
    ).first()
    if link is None:
        link = DoctorLink(patient_id=patient.id, doctor_id=doctor.id)
        db.add(link)
        db.commit()
    return DoctorOut(id=doctor.id, full_name=doctor.full_name, email=doctor.email, shared_at=link.created_at)


@patient_router.delete("/{doctor_id}", status_code=status.HTTP_204_NO_CONTENT)
def stop_sharing(doctor_id: str, patient: Profile = Depends(get_patient), db: Session = Depends(get_db)):
    link = db.scalars(
        select(DoctorLink).where(DoctorLink.patient_id == patient.id, DoctorLink.doctor_id == doctor_id)
    ).first()
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "You aren't sharing with that doctor.")
    db.delete(link)
    db.commit()


# ------------------------------------------------------------------- doctor side

doctor_router = APIRouter(prefix="/api/doctor", tags=["doctor portal"])


def _summary_fields(db: Session, patient: Profile, shared_at: datetime, now: datetime, settings: Settings):
    tz = ZoneInfo(patient.timezone)
    events = svc.ensure_today_events(db, patient, now)
    doses = [dose_routes.to_out(e, tz, now, settings) for e in events]
    counts = {k: 0 for k in ("taken", "due", "missed", "upcoming")}
    for d in doses:
        counts[d.status] += 1
    meds = db.scalars(
        select(Medication)
        .where(Medication.patient_id == patient.id, Medication.active.is_(True))
        .options(selectinload(Medication.schedule_times))
        .order_by(Medication.name)
    ).all()
    med_out = [med_routes.to_out(m) for m in meds]
    low = sum(1 for m in med_out if m.days_left is not None and m.days_left <= LOW_SUPPLY_DAYS)
    fields = dict(
        id=patient.id,
        full_name=patient.full_name,
        email=patient.email,
        counts=counts,
        needs_review=counts["missed"] > 0,
        low_supply=low,
        shared_at=shared_at,
    )
    return fields, doses, med_out


def _linked_patient(db: Session, doctor: Profile, patient_id: str) -> tuple[Profile, datetime]:
    row = db.execute(
        select(Profile, DoctorLink.created_at)
        .join(DoctorLink, DoctorLink.patient_id == Profile.id)
        .where(DoctorLink.doctor_id == doctor.id, Profile.id == patient_id, Profile.role == "patient")
    ).first()
    if row is None:
        # Same answer whether the patient doesn't exist or hasn't shared, so nothing leaks.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found.")
    return row[0], row[1]


@doctor_router.get("/patients", response_model=list[PatientSummary])
def my_patients(
    doctor: Profile = Depends(get_doctor),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    rows = db.execute(
        select(Profile, DoctorLink.created_at)
        .join(DoctorLink, DoctorLink.patient_id == Profile.id)
        .where(DoctorLink.doctor_id == doctor.id, Profile.role == "patient")
        .order_by(Profile.full_name)
    ).all()
    return [PatientSummary(**_summary_fields(db, p, at, now, settings)[0]) for p, at in rows]


@doctor_router.get("/patients/{patient_id}", response_model=PatientRecord)
def patient_record(
    patient_id: str,
    doctor: Profile = Depends(get_doctor),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    patient, shared_at = _linked_patient(db, doctor, patient_id)
    fields, doses, meds = _summary_fields(db, patient, shared_at, now, settings)
    local_date, _, _ = svc.local_day_bounds(ZoneInfo(patient.timezone), now)
    return PatientRecord(
        **fields,
        timezone=patient.timezone,
        date=local_date,
        doses=doses,
        medications=meds,
        adherence=svc.adherence_days(db, patient, now, 7),
    )
