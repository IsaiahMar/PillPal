from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_patient
from ..models import EmergencyContact, Profile
from ..schemas import ContactIn, ContactOut

router = APIRouter(prefix="/api/contacts", tags=["emergency contacts"])


@router.get("", response_model=list[ContactOut])
def list_contacts(patient: Profile = Depends(get_patient), db: Session = Depends(get_db)):
    return db.scalars(
        select(EmergencyContact)
        .where(EmergencyContact.patient_id == patient.id)
        .order_by(EmergencyContact.id)
    ).all()


@router.post("", response_model=ContactOut, status_code=status.HTTP_201_CREATED)
def add_contact(
    body: ContactIn, patient: Profile = Depends(get_patient), db: Session = Depends(get_db)
):
    contact = EmergencyContact(patient_id=patient.id, **body.model_dump())
    db.add(contact)
    db.commit()
    return contact


@router.delete("/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_contact(
    contact_id: int, patient: Profile = Depends(get_patient), db: Session = Depends(get_db)
):
    contact = db.get(EmergencyContact, contact_id)
    if contact is None or contact.patient_id != patient.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Contact not found.")
    db.delete(contact)
    db.commit()
