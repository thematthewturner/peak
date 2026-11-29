"""/api/timed: the W1 <-> W2 contract (docs/V2.md). Every route enforces ownership via the authenticated user."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import timed
from .auth import authenticate
from .db import get_db
from .models import Session

router = APIRouter(prefix="/api/timed")


def _own(db, user, module_id: str) -> Session:
    s = db.get(Session, module_id)
    if not s or s.user_id != user.id or not timed.is_module(s):  # ownership: never reveal that it exists
        raise HTTPException(404, "Module not found")
    return s


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except timed.TimedError as error:
        raise HTTPException(error.status, error.detail) from None


@router.get("/ladder")
def get_ladder(user=Depends(authenticate), db=Depends(get_db)):
    return timed.ladder(db, user.id)


class ModuleIn(BaseModel):
    section: Literal["math", "rw"]
    kind: Literal["paced", "micro", "module", "hard_m2"]
    size: int | None = None


@router.post("/modules", status_code=201)
def create_module(body: ModuleIn, user=Depends(authenticate), db=Depends(get_db)):
    s = _call(timed.create, db, user.id, body.section, body.kind, body.size)
    return timed.view(db, s)


@router.get("/modules/active")
def active_module(user=Depends(authenticate), db=Depends(get_db)):
    s = timed.active(db, user.id)
    return timed.view(db, s) if s else None


@router.get("/modules/{module_id}")
def get_module(module_id: str, user=Depends(authenticate), db=Depends(get_db)):
    s = timed.settle(db, _own(db, user, module_id))
    return timed.view(db, s)


class ResponseIn(BaseModel):
    answer: str | None = Field(default=None, max_length=40)
    flagged: bool = False
    eliminated: list[Annotated[str, Field(max_length=4)]] = Field(default_factory=list, max_length=10)
    elapsed_ms: int = Field(default=0, ge=0, le=86_400_000)
    changes: int = Field(default=0, ge=0, le=100_000)


class SaveIn(BaseModel):
    seq: int = Field(ge=0, le=2_147_483_647)  # a counter: 1, 2, 3, ... (stored in an Integer column)
    responses: dict[str, ResponseIn] = Field(default_factory=dict, max_length=60)


@router.put("/modules/{module_id}/responses")
def save_responses(module_id: str, body: SaveIn, user=Depends(authenticate), db=Depends(get_db)):
    s = _own(db, user, module_id)
    responses = {k: v.model_dump() for k, v in body.responses.items()}
    return {"saved_seq": _call(timed.save, db, s, body.seq, responses)}


class SubmitIn(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=80)


@router.post("/modules/{module_id}/submit")
def submit_module(module_id: str, body: SubmitIn, user=Depends(authenticate), db=Depends(get_db)):
    s = _own(db, user, module_id)
    return _call(timed.submit, db, s, key=body.idempotency_key)


class DesmosIn(BaseModel):
    item_id: str = Field(min_length=1, max_length=80)


@router.post("/modules/{module_id}/desmos")
def desmos_used(module_id: str, body: DesmosIn, user=Depends(authenticate), db=Depends(get_db)):
    s = _own(db, user, module_id)
    _call(timed.record_desmos, db, s, body.item_id)
    return {}
