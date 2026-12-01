"""Typed vitals (BP, temperature, pulse, weight, sugar) per patient, so the
doctor can see how they change from visit to visit. Values are entered by
hand; nothing is read from images or lab reports.
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

import database as db
from middleware.auth import get_approved_doctor
from models.common import new_id, utcnow
from models.doctor import Doctor

router = APIRouter(prefix="/api/patients", tags=["vitals"])


class VitalsCreate(BaseModel):
    systolic: int | None = Field(default=None, ge=40, le=300)
    diastolic: int | None = Field(default=None, ge=20, le=200)
    temperature_c: float | None = Field(default=None, ge=30, le=45)
    pulse: int | None = Field(default=None, ge=20, le=250)
    weight_kg: float | None = Field(default=None, ge=1, le=400)
    sugar_mgdl: int | None = Field(default=None, ge=20, le=900)
    sugar_type: Literal["fasting", "random", "post-meal"] | None = None
    session_id: str | None = None

    @model_validator(mode="after")
    def _something_entered(self):
        if (self.systolic is None) != (self.diastolic is None):
            raise ValueError("Enter both the upper and lower blood pressure numbers")
        if self.systolic is not None and self.diastolic is not None and self.diastolic >= self.systolic:
            raise ValueError("Lower blood pressure must be less than the upper number")
        if all(
            v is None
            for v in (self.systolic, self.temperature_c, self.pulse, self.weight_kg, self.sugar_mgdl)
        ):
            raise ValueError("Enter at least one value")
        return self


class Vitals(VitalsCreate):
    id: str = Field(default_factory=new_id)
    patient_id: str
    doctor_id: str
    recorded_at: datetime = Field(default_factory=utcnow)


async def _check_patient(patient_id: str, doctor_id: str) -> None:
    if await db.patients().find_one({"id": patient_id, "doctor_id": doctor_id}, {"id": 1}) is None:
        raise HTTPException(status_code=404, detail="Patient not found")


@router.get("/{patient_id}/vitals", response_model=list[Vitals])
async def list_vitals(patient_id: str, current: Doctor = Depends(get_approved_doctor)):
    await _check_patient(patient_id, current.id)
    docs = (
        await db.vitals()
        .find({"patient_id": patient_id, "doctor_id": current.id})
        .sort("recorded_at", 1)
        .to_list(500)
    )
    return [Vitals(**d) for d in docs]


@router.post("/{patient_id}/vitals", response_model=Vitals, status_code=201)
async def add_vitals(
    patient_id: str, payload: VitalsCreate, current: Doctor = Depends(get_approved_doctor)
):
    await _check_patient(patient_id, current.id)
    v = Vitals(patient_id=patient_id, doctor_id=current.id, **payload.model_dump())
    await db.vitals().insert_one(v.model_dump())
    return v


@router.delete("/{patient_id}/vitals/{vitals_id}", status_code=204)
async def delete_vitals(
    patient_id: str, vitals_id: str, current: Doctor = Depends(get_approved_doctor)
) -> None:
    await _check_patient(patient_id, current.id)
    res = await db.vitals().delete_one(
        {"id": vitals_id, "patient_id": patient_id, "doctor_id": current.id}
    )
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Entry not found")
