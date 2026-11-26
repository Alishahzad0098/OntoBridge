from fastapi import Depends, HTTPException
from sqlalchemy import select
from backend.auth.service import current_user
from backend.database.models import Workspace, Source
from backend.database.session import database


def workspace(wid: str, db=Depends(database), user=Depends(current_user)):
    item = db.scalar(
        select(Workspace).where(Workspace.id == wid, Workspace.owner == user.id)
    )
    if item is None:
        raise HTTPException(404, "Workspace not found.")
    return item


def source(sid: str, ws=Depends(workspace), db=Depends(database)):
    item = db.scalar(
        select(Source).where(Source.id == sid, Source.workspace_id == ws.id)
    )
    if item is None:
        raise HTTPException(404, "Source not found.")
    return item
