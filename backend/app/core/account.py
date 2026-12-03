from uuid import UUID

from fastapi import Header, HTTPException


async def get_account_id(
    x_account_id: UUID | None = Header(default=None, alias="X-Account-ID"),
) -> UUID:
    if x_account_id is None:
        raise HTTPException(status_code=401, detail="Session account is required")
    return x_account_id
