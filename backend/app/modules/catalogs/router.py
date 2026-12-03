from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db_session
from app.modules.catalogs.models import Rule
from app.modules.catalogs.schemas import RuleResponse

router = APIRouter(prefix="/catalogs", tags=["Catalogs"])


@router.get("/rules", response_model=list[RuleResponse])
async def list_rules(db: AsyncSession = Depends(get_db_session)) -> list[RuleResponse]:
    result = await db.execute(
        select(
            Rule.id,
            Rule.code,
            Rule.name,
            Rule.description,
            Rule.timeout_seconds,
            Rule.enabled,
        )
        .where(Rule.enabled.is_(True))
        .order_by(Rule.id)
    )
    return [
        RuleResponse.model_validate(row, from_attributes=True)
        for row in result.mappings().all()
    ]
