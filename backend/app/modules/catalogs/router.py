from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.account import get_account_id
from app.core.db import get_db_session
from app.modules.catalogs.models import Rule
from app.modules.catalogs.schemas import RuleResponse

router = APIRouter(
    prefix="/catalogs", tags=["Catalogs"], dependencies=[Depends(get_account_id)]
)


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
        ).order_by(Rule.id)
    )
    return [
        RuleResponse.model_validate(row, from_attributes=True)
        for row in result.mappings().all()
    ]
