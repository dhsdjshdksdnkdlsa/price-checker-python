import json


class CampaignStore:
    def __init__(self, database) -> None:
        self.database = database

    async def get(self, tracker: str, campaign_id: str) -> dict | None:
        async with await self.database.connect() as db:
            cursor = await db.execute(
                """SELECT tracker,campaign_id,status,verified,payload
                   FROM campaigns WHERE tracker=? AND campaign_id=?""",
                (tracker, campaign_id),
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            return {
                "tracker": row["tracker"],
                "campaign_id": row["campaign_id"],
                "status": row["status"],
                "verified": bool(row["verified"]),
                "payload": json.loads(row["payload"]),
            }

    async def list_verified(self, tracker: str, statuses: tuple[str, ...]) -> list[dict]:
        if not statuses:
            return []
        placeholders = ",".join("?" for _ in statuses)
        async with await self.database.connect() as db:
            cursor = await db.execute(
                f"""SELECT campaign_id,status,payload FROM campaigns
                    WHERE tracker=? AND verified=1 AND status IN ({placeholders})""",
                (tracker, *statuses),
            )
            rows = await cursor.fetchall()
            return [
                {
                    "campaign_id": row["campaign_id"],
                    "status": row["status"],
                    "payload": json.loads(row["payload"]),
                }
                for row in rows
            ]
