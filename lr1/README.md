# ЛР1. Безсерверний HTTP API: ветеринарна клініка

- Предметна область: **В19 «Ветеринарна клініка»** (пацієнти й візити)
- Параметри ЛР1: **В15** — Cloudflare D1, 15 записів, 10 на сторінці, `max-age` 30 с
- Платформа: Cloudflare Workers + Cloudflare D1
- Мова: Python (Python Workers)
- Адреса API: `https://lr1-vet.<піддомен>.workers.dev` ← вписати після `npx wrangler deploy`

## Сутності

`patients` (пацієнт): `id`, `name` рядок, `species` перелік (кіт, пес, птах, гризун), `birth_date` дата `РРРР-ММ-ДД`,
`weight_kg` дійсне 0,05…90, `chipped` логічне, `owner_phone` рядок.

`visits` (візит), зв'язок `patient_id → patients.id`: `id`, `visited_on` дата `РРРР-ММ-ДД`, `diagnosis` рядок,
`cost` дійсне 0…50 000, `paid` логічне.

Логічні поля в D1 зберігаються як `1` / `0`, тому у відповідях `chipped` і `paid` мають значення `1` або `0`.

## Маршрути

| Метод й адреса | Що робить | Коди |
|---|---|---|
| `GET /api/patients?species=…&limit=…&offset=…` | запит 1, сторінка списку | 200, 400 |
| `GET /api/patients/stats?species=…` | запит 2 | 200, 400 |
| `GET /api/patients/:id` | один пацієнт | 200, 404 |
| `GET /api/patients/:id/visits` | запит 3 | 200, 404 |
| `POST /api/patients` | створити пацієнта (лише з токеном) | 201, 400, 401 |
| `POST /api/patients/:id/visits` | створити візит пацієнта (лише з токеном) | 201, 400, 401, 404 |
| `PUT`, `PATCH`, `DELETE` | не підтримуються | 405 |

Запис можливий лише із заголовком `Authorization: Bearer <ADMIN_TOKEN>`. Тіло POST перевіряється: кожне поле має бути
присутнє, мати свій тип, `species` має бути одним із чотирьох видів, дати мають формат `РРРР-ММ-ДД`, `weight_kg` і `cost`
мають бути в межах предметної області; інакше 400 з назвою поля.

Успішні відповіді GET (код 200) мають заголовок `Cache-Control: max-age=30`.

## Запит 1. Нечиповані пацієнти заданого виду, від найважчого

`GET /api/patients?species=пес&limit=2&offset=0`

- `species` — обов'язковий; без нього 400;
- `limit` — розмір сторінки 1…100, за замовчуванням 10; `offset` — скільки записів пропустити, за замовчуванням 0;
- умова `chipped = 0 AND species = ?`, порядок `weight_kg` за спаданням (за однакової маси `id` за спаданням);
- `next_offset` — `offset` наступної сторінки, `null` означає кінець;
- заголовок `x-read-count` — кількість рядків, прочитаних D1 (`meta.rows_read`).

```json
{"items": [{"id": 5, "name": "Бім 5", "species": "пес", "birth_date": "2019-06-06", "weight_kg": 38.7, "chipped": 0, "owner_phone": "+380671039595"}, …], "next_offset": 2}
```

## Запит 2. Середня маса пацієнтів заданого виду

`GET /api/patients/stats?species=пес`

- `species` — обов'язковий; без нього 400;
- `patients` — кількість пацієнтів цього виду; `avg_weight_kg` — середня маса, кг, округлена до сотих.

```json
{"patients": 4, "avg_weight_kg": 27.78}
```

Для виду без пацієнтів: `{"patients": 0, "avg_weight_kg": null}`.

## Запит 3. Неоплачені візити пацієнта, від найдорожчого

`GET /api/patients/1/visits`

- параметрів немає: «неоплачені» — стала умова `paid = 0`;
- порядок `cost` за спаданням (за однакової вартості `id` за спаданням); 404, якщо пацієнта немає.

```json
{"items": [{"id": 1, "patient_id": 1, "visited_on": "2026-02-10", "diagnosis": "вакцинація", "cost": 1300, "paid": 0}, …]}
```

## Тлумачення формулювань варіанта

- «нечиповані» — `chipped = 0`;
- «заданого виду» — параметр адреси `species`, точний збіг рядка;
- «середня маса» — `AVG(weight_kg)` усіх пацієнтів виду, незалежно від чипування;
- «від найдорожчого» — `ORDER BY cost DESC`.

## Запуск

```bash
npm install
npx wrangler d1 execute lr1-db --local --file=schema.sql
npx wrangler dev
node --env-file=.dev.vars seed.mjs http://localhost:8787 15
node req.mjs GET "http://localhost:8787/api/patients?species=пес&limit=2"
```

Секрети (`.dev.vars`) у репозиторій не додаються (`.gitignore`); у хмарі вони задаються командою `npx wrangler secret bulk .dev.vars`.
