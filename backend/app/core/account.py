from uuid import UUID

from fastapi import Depends, Request

from app.modules.auth.sessions import WebSession


async def get_web_session(request: Request) -> WebSession:
    return await request.app.state.sessions.read(request)


async def get_account_id(session: WebSession = Depends(get_web_session)) -> UUID:
    return session.account_id
