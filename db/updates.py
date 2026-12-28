"""Telegram updates that already saved something (`app.telegram_updates`)."""
from psycopg import AsyncConnection


async def claim(conn: AsyncConnection, update_id: int) -> bool:
    """
    True for the first copy of an update, False for a repeated one.

    Telegram sends an update again after an error or a timeout. The claim belongs to the caller's
    transaction: a second copy waits here until the first one commits, and takes over if it rolls
    back. An old claim does not count, because Telegram may start its numbering again after a quiet
    week; it keeps an undelivered update for a day at most.
    """
    cur = await conn.execute(
        """
        INSERT INTO app.telegram_updates AS claimed (update_id) VALUES (%s)
        ON CONFLICT (update_id) DO UPDATE SET received_at = now()
        WHERE claimed.received_at < now() - interval '2 days'
        RETURNING update_id;
        """,
        (update_id,),
    )
    return await cur.fetchone() is not None
