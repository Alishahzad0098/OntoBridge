from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from backend.auth.service import (
    COOKIE,
    check_password,
    current_user,
    digest,
    dummy_hash,
    hasher,
    issue,
)
from backend.database.models import SessionToken, User, Workspace
from backend.database.session import database
from backend.workspaces.access import workspace

router = APIRouter()
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class Register(Login):
    name: Name
    password: str = Field(min_length=10, max_length=256)


class WorkspaceInput(BaseModel):
    name: Name


class Preferences(BaseModel):
    record_limit: int = Field(ge=1, le=1000)
    chunk_size: int = Field(ge=100, le=4000)


def profile(u):
    return {"id": u.id, "name": u.name, "email": u.email}


def project(w):
    return {
        "id": w.id,
        "name": w.name,
        "record_limit": w.record_limit,
        "chunk_size": w.chunk_size,
    }


@router.post("/auth/register", status_code=201)
def register(body: Register, response: Response, db=Depends(database)):
    user = User(
        name=body.name,
        email=str(body.email).lower(),
        password=hasher.hash(body.password),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email is already registered.")
    db.add(Workspace(owner=user.id, name="My workspace"))
    issue(db, user, response)
    return profile(user)


@router.post("/auth/login")
def login(body: Login, response: Response, db=Depends(database)):
    user = db.scalar(select(User).where(User.email == str(body.email).lower()))
    valid = check_password(user.password if user else dummy_hash, body.password)
    if not valid or not user:
        raise HTTPException(401, "Invalid email or password.")
    issue(db, user, response)
    return profile(user)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db=Depends(database)):
    token = db.get(SessionToken, digest(request.cookies.get(COOKIE, "")))
    if token:
        db.delete(token)
        db.commit()
    response.delete_cookie(COOKIE)


@router.get("/users/me")
def me(user=Depends(current_user)):
    return profile(user)


@router.get("/workspaces")
def projects(user=Depends(current_user), db=Depends(database)):
    return [
        project(w)
        for w in db.scalars(
            select(Workspace).where(Workspace.owner == user.id).order_by(Workspace.name)
        )
    ]


@router.post("/workspaces", status_code=201)
def create(body: WorkspaceInput, user=Depends(current_user), db=Depends(database)):
    ws = Workspace(owner=user.id, name=body.name)
    db.add(ws)
    db.commit()
    return project(ws)


@router.patch("/workspaces/{wid}")
def rename(body: WorkspaceInput, ws=Depends(workspace), db=Depends(database)):
    ws.name = body.name
    db.commit()
    return project(ws)


@router.put("/workspaces/{wid}/settings")
def settings(body: Preferences, ws=Depends(workspace), db=Depends(database)):
    ws.record_limit, ws.chunk_size = body.record_limit, body.chunk_size
    db.commit()
    return project(ws)


@router.delete("/workspaces/{wid}", status_code=204)
def delete(ws=Depends(workspace), db=Depends(database)):
    db.delete(ws)
    db.commit()
