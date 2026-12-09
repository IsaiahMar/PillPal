"""Conversation and review access is checked against the live sharing link on every request."""
from datetime import date
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_profile, get_patient, get_doctor, get_now
from ..models import Conversation, Message, Medication, DoctorLink, DoctorNote, DoctorReview, Profile
from .doctors import _linked_patient

router = APIRouter(prefix="/api", tags=["messages and follow-ups"])

class TextIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    body: str = Field(min_length=1, max_length=4000)

class ConversationIn(TextIn):
    doctor_id: str
    medication_id: int | None = None
    subject: str = Field(min_length=1, max_length=120)

class NoteIn(TextIn):
    body: str = Field(min_length=1, max_length=2000)

class ReviewIn(BaseModel):
    follow_up: date | None = None

class ReadIn(BaseModel):
    through_id: int = Field(ge=1)

def private(response: Response):
    response.headers["Cache-Control"] = "no-store"

def conversation(db, user, ident):
    c = db.get(Conversation, ident)
    if user.role not in ("patient", "doctor") or c is None or user.id not in (c.patient_id, c.doctor_id):
        raise HTTPException(404, "Conversation not found.")
    link = db.scalar(select(DoctorLink).where(DoctorLink.patient_id == c.patient_id, DoctorLink.doctor_id == c.doctor_id))
    if not link:
        raise HTTPException(404, "Conversation no longer available. Record sharing may have ended.")
    return c

def message_out(m, db):
    return dict(id=m.id, body=m.body, sender_id=m.sender_id, sender_name=db.get(Profile, m.sender_id).full_name, created_at=m.created_at)

@router.get("/conversations")
def inbox(response: Response, user=Depends(get_profile), db: Session=Depends(get_db)):
    private(response)
    if user.role not in ("patient", "doctor"):
        raise HTTPException(403, "Messaging is for patients and their doctors.")
    field = Conversation.patient_id if user.role == "patient" else Conversation.doctor_id
    rows = db.scalars(select(Conversation).join(DoctorLink, (DoctorLink.patient_id == Conversation.patient_id) & (DoctorLink.doctor_id == Conversation.doctor_id)).where(field == user.id).order_by(Conversation.id.desc())).all()
    result = []
    for c in rows:
        msgs = db.scalars(select(Message).where(Message.conversation_id == c.id)).all()
        other = db.get(Profile, c.doctor_id if user.role == "patient" else c.patient_id)
        med = db.get(Medication, c.medication_id) if c.medication_id else None
        result.append(dict(id=c.id, subject=c.subject, person=other.full_name, medication=med.name if med else None, unread=sum(m.sender_id != user.id and m.read_at is None for m in msgs)))
    return result

@router.post("/conversations", status_code=201)
def start(body: ConversationIn, user=Depends(get_patient), db: Session=Depends(get_db), now=Depends(get_now)):
    doctor = db.get(Profile, body.doctor_id)
    if doctor is None or doctor.role != "doctor":
        raise HTTPException(404, "Doctor not found.")
    _linked_patient(db, doctor, user.id)
    if body.medication_id is not None:
        med = db.get(Medication, body.medication_id)
        if med is None or med.patient_id != user.id or not med.active:
            raise HTTPException(404, "Medication not found.")
    c = Conversation(patient_id=user.id, doctor_id=doctor.id, medication_id=body.medication_id, subject=body.subject, created_at=now)
    db.add(c)
    db.flush()
    db.add(Message(conversation_id=c.id, sender_id=user.id, body=body.body, created_at=now))
    db.commit()
    return {"id": c.id}

@router.get("/conversations/{ident}")
def history(ident: int, response: Response, user=Depends(get_profile), db: Session=Depends(get_db)):
    private(response)
    c = conversation(db, user, ident)
    return dict(id=c.id, subject=c.subject, messages=[message_out(m, db) for m in db.scalars(select(Message).where(Message.conversation_id == ident).order_by(Message.id)).all()])

@router.post("/conversations/{ident}/reply", status_code=201)
def reply(ident: int, body: TextIn, user=Depends(get_profile), db: Session=Depends(get_db), now=Depends(get_now)):
    conversation(db, user, ident)
    m = Message(conversation_id=ident, sender_id=user.id, body=body.body, created_at=now)
    db.add(m)
    db.commit()
    return message_out(m, db)

@router.post("/conversations/{ident}/read")
def read(ident: int, body: ReadIn, user=Depends(get_profile), db: Session=Depends(get_db), now=Depends(get_now)):
    conversation(db, user, ident)
    # Only acknowledge messages actually displayed; a concurrent reply stays unread.
    db.execute(update(Message).where(Message.conversation_id == ident, Message.id <= body.through_id, Message.sender_id != user.id, Message.read_at.is_(None)).values(read_at=now))
    db.commit()
    return {"ok": True}

@router.get("/doctor/patients/{patient_id}/follow-up")
def follow_up(patient_id: str, response: Response, doctor=Depends(get_doctor), db: Session=Depends(get_db)):
    private(response)
    _linked_patient(db, doctor, patient_id)
    notes = db.scalars(select(DoctorNote).where(DoctorNote.patient_id == patient_id, DoctorNote.doctor_id == doctor.id).order_by(DoctorNote.id.desc())).all()
    review = db.get(DoctorReview, (patient_id, doctor.id))
    return dict(notes=[dict(id=n.id, body=n.body, created_at=n.created_at) for n in notes], reviewed_at=review.reviewed_at if review else None, follow_up=review.follow_up if review else None)

@router.post("/doctor/patients/{patient_id}/notes", status_code=201)
def note(patient_id: str, body: NoteIn, doctor=Depends(get_doctor), db: Session=Depends(get_db), now=Depends(get_now)):
    _linked_patient(db, doctor, patient_id)
    db.add(DoctorNote(patient_id=patient_id, doctor_id=doctor.id, body=body.body, created_at=now))
    db.commit()
    return {"ok": True}

@router.put("/doctor/patients/{patient_id}/review")
def review(patient_id: str, body: ReviewIn, doctor=Depends(get_doctor), db: Session=Depends(get_db), now=Depends(get_now)):
    patient, _ = _linked_patient(db, doctor, patient_id)
    if body.follow_up and body.follow_up < now.astimezone(ZoneInfo(patient.timezone)).date():
        raise HTTPException(422, "Choose today or a future follow-up date.")
    row = db.get(DoctorReview, (patient_id, doctor.id))
    if row is None:
        row = DoctorReview(patient_id=patient_id, doctor_id=doctor.id)
        db.add(row)
    row.reviewed_at = now
    row.follow_up = body.follow_up.isoformat() if body.follow_up else None
    db.commit()
    return {"ok": True}
