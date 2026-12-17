import hmac
import json
import re
from urllib.parse import urlparse, parse_qs

from workers import Response, WorkerEntrypoint   # вбудований модуль Python Workers

PAGE_SIZE = 10   # «На сторінці» з таблиці варіантів (В15)
MAX_AGE = 30     # «max-age» з таблиці варіантів (В15)

SPECIES = ("кіт", "пес", "птах", "гризун")   # дозволені види з предметної області В19

# Поля тіла POST і їхні типи.
PATIENT = {"name": "string", "species": "species", "birth_date": "date",
           "weight_kg": "number", "chipped": "boolean", "owner_phone": "string"}
VISIT = {"visited_on": "date", "diagnosis": "string", "cost": "number", "paid": "boolean"}
# Межі числових полів з предметної області.
RANGES = {"weight_kg": (0.05, 90), "cost": (0, 50000)}

# Перевірка значення для кожного типу; bool є підкласом int, тому true числом не вважається.
CHECKS = {
    "string": lambda value: isinstance(value, str) and value.strip() != "",
    "date": lambda value: isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is not None,
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "species": lambda value: isinstance(value, str) and value in SPECIES,
}


# Відповідь JSON з кодом стану й заголовками; ensure_ascii=False лишає кирилицю як є.
def reply(data, status=200, headers=None):
    # Код 200 мають лише відповіді на GET: їх браузер може кешувати MAX_AGE секунд.
    cache = {"cache-control": f"max-age={MAX_AGE}"} if status == 200 else {}
    return Response(json.dumps(data, ensure_ascii=False), status=status,
                    headers={"content-type": "application/json", **cache, **(headers or {})})


# Перше поле тіла, якого немає, яке не того типу чи поза межами; None, якщо всі поля правильні.
def bad_fields(body, fields):
    if not isinstance(body, dict):
        return "тіло має бути об'єктом JSON"
    for name, kind in fields.items():
        value = body.get(name)
        if not CHECKS[kind](value):
            return f"поле {name}: {kind}"
        if name in RANGES:
            low, high = RANGES[name]
            if not low <= value <= high:
                return f"поле {name}: від {low} до {high}"
    return None


# Рядки результату D1 (об'єкти JavaScript) як список словників Python.
def rows(result):
    return result.results.to_py()


# Cloudflare викликає метод fetch на кожен HTTP-запит; self.env містить прив'язку DB і секрет ADMIN_TOKEN.
class Default(WorkerEntrypoint):
    # Запит SQL зі значеннями замість знаків ? по порядку.
    async def query(self, sql, *args):
        return await self.env.DB.prepare(sql).bind(*args).all()

    # Запит 1: нечиповані пацієнти заданого виду, від найважчого.
    async def list_patients(self, p):
        species = p.get("species")                        # параметр адреси або None
        if not species:
            return reply({"error": "потрібен species"}, 400)
        try:
            limit = int(p.get("limit", PAGE_SIZE))        # без параметра розмір сторінки з таблиці
            offset = int(p.get("offset", 0))
        except ValueError:                                # limit чи offset не ціле число
            return reply({"error": "limit 1…100, offset від 0"}, 400)
        if not (1 <= limit <= 100 and offset >= 0):
            return reply({"error": "limit 1…100, offset від 0"}, 400)
        # id DESC упорядковує пацієнтів з однаковою масою, щоб сторінки не перетиналися.
        r = await self.query(
            """SELECT * FROM patients WHERE chipped = 0 AND species = ?
               ORDER BY weight_kg DESC, id DESC LIMIT ? OFFSET ?""",
            species, limit, offset)
        items = rows(r)
        # Повна сторінка означає, що далі можуть бути ще записи.
        next_offset = offset + limit if len(items) == limit else None
        return reply({"items": items, "next_offset": next_offset}, 200,
                     {"x-read-count": str(r.meta.rows_read)})

    # Запит 2: середня маса пацієнтів заданого виду (і їхня кількість).
    async def stats(self, p):
        species = p.get("species")
        if not species:
            return reply({"error": "потрібен species"}, 400)
        # AVG порожньої вибірки дає NULL, тобто null у JSON; ROUND округлює до сотих.
        r = await self.query(
            "SELECT COUNT(*) AS patients, ROUND(AVG(weight_kg), 2) AS avg_weight_kg FROM patients WHERE species = ?",
            species)
        return reply(rows(r)[0])

    # Один пацієнт або None, якщо такого id немає.
    async def get_patient(self, patient_id):
        found = rows(await self.query("SELECT * FROM patients WHERE id = ?", patient_id))
        return found[0] if found else None

    # Запит 3: неоплачені візити пацієнта, від найдорожчого.
    async def list_visits(self, patient_id):
        r = await self.query(
            "SELECT * FROM visits WHERE patient_id = ? AND paid = 0 ORDER BY cost DESC, id DESC",
            patient_id)
        return reply({"items": rows(r)})

    # RETURNING * повертає створений рядок разом з id, який призначила база даних.
    async def create_patient(self, b):
        r = await self.query(
            """INSERT INTO patients (name, species, birth_date, weight_kg, chipped, owner_phone)
               VALUES (?, ?, ?, ?, ?, ?) RETURNING *""",
            b["name"], b["species"], b["birth_date"], b["weight_kg"], b["chipped"], b["owner_phone"])
        return reply(rows(r)[0], 201)

    async def create_visit(self, patient_id, b):
        r = await self.query(
            "INSERT INTO visits (patient_id, visited_on, diagnosis, cost, paid) VALUES (?, ?, ?, ?, ?) RETURNING *",
            patient_id, b["visited_on"], b["diagnosis"], b["cost"], b["paid"])
        return reply(rows(r)[0], 201)

    # Токен з заголовка збігається з секретом. compare_digest порівнює за однаковий час,
    # тож за часом відповіді не можна вгадувати токен посимвольно.
    def authorized(self, request):
        token = getattr(self.env, "ADMIN_TOKEN", None)
        if not token:                                     # без секрету запис вимкнено
            return False
        header = request.headers.get("authorization") or ""
        return hmac.compare_digest(header.encode(), f"Bearer {token}".encode())

    async def fetch(self, request):
        url = urlparse(request.url)
        # "/api/patients/5/visits" → "api", "patients", "5", "visits"; відсутні частини стають None.
        segments = url.path.split("/")[1:] + [None, None, None]
        api, resource, patient_id, sub = segments[:4]
        p = {name: values[0] for name, values in parse_qs(url.query).items()}   # параметри після ? як словник
        if api != "api" or resource != "patients":
            return reply({"error": "немає такого маршруту"}, 404)

        if request.method == "GET":
            if not patient_id:                                # /api/patients
                return await self.list_patients(p)
            if patient_id == "stats":                         # /api/patients/stats
                return await self.stats(p)
            patient = await self.get_patient(patient_id)
            if not patient:
                return reply({"error": "пацієнта немає"}, 404)
            if not sub:                                       # /api/patients/5
                return reply(patient)
            if sub == "visits":                               # /api/patients/5/visits
                return await self.list_visits(patient_id)
            return reply({"error": "немає такого маршруту"}, 404)

        if request.method == "POST":
            if not self.authorized(request):
                return reply({"error": "потрібен токен"}, 401)
            try:
                body = json.loads(await request.text())
            except ValueError:                                # тіло не JSON → None → 400 нижче
                body = None
            if not patient_id:                                # POST /api/patients
                bad = bad_fields(body, PATIENT)
                return reply({"error": bad}, 400) if bad else await self.create_patient(body)
            if sub == "visits":                               # POST /api/patients/5/visits
                if not await self.get_patient(patient_id):
                    return reply({"error": "пацієнта немає"}, 404)
                bad = bad_fields(body, VISIT)
                return reply({"error": bad}, 400) if bad else await self.create_visit(patient_id, body)
        return reply({"error": "метод не підтримується"}, 405)
