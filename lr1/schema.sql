-- Ветклініка (В19). Повторний запуск видаляє таблиці з даними й створює їх заново; дочірня видаляється першою.
DROP TABLE IF EXISTS visits;
DROP TABLE IF EXISTS patients;

CREATE TABLE patients (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,   -- номер запису; призначає база даних
  name        TEXT    NOT NULL,                    -- кличка
  species     TEXT    NOT NULL,                    -- вид: кіт, пес, птах, гризун
  birth_date  TEXT    NOT NULL,                    -- дата народження рядком РРРР-ММ-ДД
  weight_kg   REAL    NOT NULL,                    -- маса, кг (0,05…90)
  chipped     INTEGER NOT NULL,                    -- чипований: 1 або 0
  owner_phone TEXT    NOT NULL                     -- телефон власника
);

CREATE TABLE visits (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  patient_id INTEGER NOT NULL REFERENCES patients(id),  -- зв'язок: пацієнт, якому належить візит
  visited_on TEXT    NOT NULL,                          -- дата візиту РРРР-ММ-ДД
  diagnosis  TEXT    NOT NULL,                          -- діагноз
  cost       REAL    NOT NULL,                          -- вартість, грн (0…50 000)
  paid       INTEGER NOT NULL                           -- оплачено: 1 або 0
);

-- Індекс для запиту 1 (етап 4.4). Спершу заміри БЕЗ нього, потім прибери "-- " на початку рядка нижче,
-- виконай схему знову й повтори заміри.
-- CREATE INDEX patients_q1 ON patients (species, chipped, weight_kg);
