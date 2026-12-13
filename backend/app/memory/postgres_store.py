from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.chat import Conversation, Message
from typing import List
from app.services.browser_owner import owner_digest

class PostgresMemoryStore:
    """
    Manages long-term archival of conversations in the relational database.
    This provides persistence for the User Dashboard history.
    """
    
    @staticmethod
    async def create_conversation(db: AsyncSession, user_id: str, title: str = "New Conversation") -> Conversation:
        conv = Conversation(user_id=user_id, title=title)
        db.add(conv)
        await db.commit()
        await db.refresh(conv)
        return conv

    @staticmethod
    async def add_message(db: AsyncSession, conversation_id: str, role: str, content: str, tool_calls: dict = None, token_count: int = 0) -> Message:
        msg = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            tool_calls=tool_calls,
            token_count=token_count
        )
        db.add(msg)
        await db.commit()
        await db.refresh(msg)
        return msg

    @staticmethod
    async def get_conversation_history(db: AsyncSession, conversation_id: str) -> List[Message]:
        result = await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
        )
        return result.scalars().all()


    @staticmethod
    async def recent(db, owner, session):
        key = owner_digest(owner + ":" + session)
        rows = await db.scalars(select(Message).where(Message.conversation_id == key)
                                .order_by(Message.created_at.desc()).limit(6))
        return [{"role": m.role, "content": m.content} for m in reversed(rows.all())]

    @staticmethod
    async def archive(db, owner, session, query, reply):
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert
        key = owner_digest(owner + ":" + session)
        insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
        await db.execute(insert(Conversation).values(id=key, user_id=owner_digest(owner))
                         .on_conflict_do_nothing(index_elements=["id"]))
        from datetime import timedelta
        from app.utils.time import utcnow
        # Windows can return the same clock tick for both messages.
        latest = await db.scalar(select(Message.created_at).where(Message.conversation_id == key)
                                 .order_by(Message.created_at.desc()).limit(1))
        stamp = utcnow()
        if latest:
            stamp = max(stamp, latest + timedelta(microseconds=1))
        for role, text in (("user", query), ("assistant", reply)):
            db.add(Message(conversation_id=key, role=role, content=text, created_at=stamp))
            stamp += timedelta(microseconds=1)
            await db.flush()
        return key
