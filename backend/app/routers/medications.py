import base64
import binascii
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from ..config import Settings, get_settings
from ..db import get_db
from ..deps import get_now, get_patient
from ..models import DoseEvent, Medication, Profile, ScheduleTime
from ..schemas import LabelIn, LabelOut, LabelPhotoIn, LabelReaderOut, MedicationIn, MedicationOut
from ..services.doses import days_left
from ..services.label import parse_label
from ..services.label_ai import MAX_IMAGE_BYTES, LabelReadError, read_label_photo

router = APIRouter(prefix="/api/medications", tags=["medications"])


def to_out(med: Medication) -> MedicationOut:
    return MedicationOut(
        id=med.id,
        name=med.name,
        dose=med.dose,
        instructions=med.instructions,
        pills_remaining=med.pills_remaining,
        pills_per_dose=med.pills_per_dose,
        times=[st.time_of_day.strftime("%H:%M") for st in med.schedule_times],
        days_of_week=med.schedule_times[0].days_of_week if med.schedule_times else "",
        days_left=days_left(med),
    )


def get_own_med(db: Session, patient: Profile, med_id: int) -> Medication:
    med = db.get(Medication, med_id)
    if med is None or med.patient_id != patient.id or not med.active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Medication not found.")
    return med


def drop_future_pending(db: Session, med_id: int, now: datetime):
    """When a schedule changes, remove doses that haven't happened yet so they regenerate."""
    db.execute(
        delete(DoseEvent).where(
            DoseEvent.medication_id == med_id,
            DoseEvent.status == "pending",
            DoseEvent.scheduled_for > now,
        )
    )


@router.get("", response_model=list[MedicationOut])
def list_meds(patient: Profile = Depends(get_patient), db: Session = Depends(get_db)):
    meds = db.scalars(
        select(Medication)
        .where(Medication.patient_id == patient.id, Medication.active.is_(True))
        .options(selectinload(Medication.schedule_times))
        .order_by(Medication.name)
    ).all()
    return [to_out(m) for m in meds]


@router.post("", response_model=MedicationOut, status_code=status.HTTP_201_CREATED)
def create_med(
    body: MedicationIn, patient: Profile = Depends(get_patient), db: Session = Depends(get_db)
):
    data = body.model_dump(exclude={"times", "days_of_week"})
    med = Medication(patient_id=patient.id, **data)
    med.schedule_times = [
        ScheduleTime(time_of_day=t, days_of_week=body.days_of_week) for t in body.times
    ]
    db.add(med)
    db.commit()
    return to_out(med)


@router.post("/parse-label", response_model=LabelOut)
def read_label(body: LabelIn, patient: Profile = Depends(get_patient)):
    """Turn the text scanned off a prescription label into a draft for the add-medicine form.
    Nothing is saved: the patient reviews the draft and submits the form as usual."""
    return parse_label(body.text)


@router.get("/label-reader", response_model=LabelReaderOut)
def label_reader(patient: Profile = Depends(get_patient), settings: Settings = Depends(get_settings)):
    """Tells the app how label photos are read here, so it can say so before a photo is taken."""
    return LabelReaderOut(photo_reader=settings.label_ai_configured)


@router.post("/scan-label", response_model=LabelOut)
def scan_label(body: LabelPhotoIn, patient: Profile = Depends(get_patient), settings: Settings = Depends(get_settings)):
    """Read a photo of a prescription label (sent to Google Gemini) into a draft for the
    add-medicine form. The photo is not stored, and nothing is saved until the patient submits."""
    if not settings.label_ai_configured:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Photo reading isn't set up on this server.")
    try:
        image = base64.b64decode(body.image_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "That photo couldn't be opened. Try taking it again.")
    if len(image) > MAX_IMAGE_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "That photo is too large. Try taking it again.")
    try:
        return read_label_photo(settings, image, body.mime_type)
    except LabelReadError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "We couldn't read that photo just now.")


@router.get("/{med_id}", response_model=MedicationOut)
def read_med(med_id: int, patient: Profile = Depends(get_patient), db: Session = Depends(get_db)):
    return to_out(get_own_med(db, patient, med_id))


@router.put("/{med_id}", response_model=MedicationOut)
def update_med(
    med_id: int,
    body: MedicationIn,
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    med = get_own_med(db, patient, med_id)
    for key, value in body.model_dump(exclude={"times", "days_of_week"}).items():
        setattr(med, key, value)
    med.schedule_times = [
        ScheduleTime(time_of_day=t, days_of_week=body.days_of_week) for t in body.times
    ]
    drop_future_pending(db, med.id, now)
    db.commit()
    return to_out(med)


@router.delete("/{med_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_med(
    med_id: int,
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    # Soft delete keeps dose history for reports.
    med = get_own_med(db, patient, med_id)
    med.active = False
    drop_future_pending(db, med.id, now)
    db.commit()
