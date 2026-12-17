// Заповнює базу даних через API: node --env-file=.dev.vars seed.mjs <адреса API> <кількість пацієнтів>
const base = process.argv[2];                     // перший аргумент після назви скрипту
const count = Number(process.argv[3] ?? 15);      // другий аргумент; без нього 15 («Записів» з В15)
const SPECIES = ["кіт", "пес", "птах", "гризун"];
const NAMES = ["Мурчик", "Рекс", "Кеша", "Хома", "Барсик", "Бім", "Чижик", "Пухнастик"];
const DIAGNOSES = ["огляд", "вакцинація", "отит", "дерматит", "травма лапи", "зуби"];
// Реалістичні межі маси для кожного виду, кг (усі в межах 0,05…90).
const WEIGHT = { "кіт": [2.5, 7], "пес": [3, 45], "птах": [0.05, 1.5], "гризун": [0.05, 1] };
const two = (n) => String(n).padStart(2, "0");    // 3 → "03"
const round2 = (x) => Math.round(x * 100) / 100;  // до сотих

// POST з токеном з .dev.vars; будь-яка відповідь, крім 201, зупиняє скрипт з текстом помилки.
async function post(path, body) {
  const r = await fetch(base + path, {
    method: "POST",
    headers: { authorization: `Bearer ${process.env.ADMIN_TOKEN}`, "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  if (r.status !== 201) throw new Error(`${path}: ${r.status} ${await r.text()}`);
  return r.json();                                // створений запис разом з id
}

// Значення обчислюються з номера запису i (% дає остачу від ділення), тож дані щоразу однакові.
for (let i = 1; i <= count; i++) {
  const species = SPECIES[i % 4];                 // види по колу
  const [low, high] = WEIGHT[species];
  const patient = await post("/api/patients", {
    name: `${NAMES[i % NAMES.length]} ${i}`,
    species,
    birth_date: `${2014 + (i % 11)}-${two(1 + (i % 12))}-${two(1 + (i % 28))}`,
    weight_kg: round2(low + (((i * 37) % 100) / 100) * (high - low)),
    chipped: i % 3 === 0,                         // кожен третій чипований, решта ні
    owner_phone: `+38067${String(1000000 + ((i * 7919) % 9000000))}`,
  });
  for (let k = 0; k < 3; k++) {                   // три візити на пацієнта
    await post(`/api/patients/${patient.id}/visits`, {
      visited_on: `2026-${two(1 + ((i + k) % 12))}-${two(10 + k)}`,
      diagnosis: DIAGNOSES[(i + k) % DIAGNOSES.length],
      cost: 200 + (((i * 131 + k * 57) % 30) * 100),   // 200…3100 грн
      paid: (i + k) % 2 === 0,                     // у кожного пацієнта 1–2 неоплачені візити
    });
  }
}
console.log(`створено ${count} пацієнтів і ${count * 3} візитів`);
