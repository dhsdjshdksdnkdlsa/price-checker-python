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
