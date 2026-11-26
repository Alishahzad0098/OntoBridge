import hashlib
import os
import secrets
import time
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request
from backend.database.models import SessionToken, User
from backend.database.session import database

hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe())
COOKIE = "onto_session"


def check_password(encoded, password):
    try:
        return hasher.verify(encoded, password)
    except VerificationError:
        return False


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue(db, user, response):
    token = secrets.token_urlsafe(32)
    db.add(
        SessionToken(digest=digest(token), user_id=user.id, expires=time.time() + 86400)
    )
    db.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=86400,
        httponly=True,
        samesite="strict",
        secure=os.getenv("ONTO_COOKIE_SECURE", "false").lower() == "true",
    )


def current_user(request: Request, db=Depends(database)):
    row = db.get(SessionToken, digest(request.cookies.get(COOKIE, "")))
    if not row or row.expires < time.time():
        raise HTTPException(401, "Please sign in.")
    return db.get(User, row.user_id)
