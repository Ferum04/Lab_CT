from workers import Response, WorkerEntrypoint


# Cloudflare викликає метод fetch на кожен HTTP-запит; self.env.DB є прив'язкою до бази даних D1.
class Default(WorkerEntrypoint):
    async def fetch(self, request):
        # Кількість таблиць у базі даних: запит доводить, що прив'язка DB працює.
        row = await self.env.DB.prepare("SELECT COUNT(*) AS tables FROM sqlite_master WHERE type = 'table'").first()
        return Response.json({"ok": True, "tables": row.tables})
