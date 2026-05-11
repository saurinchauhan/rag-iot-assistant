from fastapi import APIRouter
from sqlalchemy import text

from backend.app.config import settings
from backend.db.session import get_async_session

router = APIRouter()


@router.get("/health")
async def health():
    async with get_async_session() as session:
        await session.execute(text("SELECT 1"))
    return {"status": "ok", "model": settings.openai_chat_model}
