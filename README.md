# 💰 SmartBudget

> Интеллектуальное веб-приложение для ведения личного бюджета, анализа цен, поиска скидок и подсказок с ИИ.

## 🚀 Стек технологий

- **Backend**: FastAPI 0.115+, Python 3.12, Async SQLAlchemy 2.0, asyncpg, Alembic, Pydantic v2
- **Frontend**: Nuxt 3 в режиме совместимости с Nuxt 4 (Vue 3, Composition API, SSR/SSG), Nuxt UI, Tailwind CSS, Pinia
- **Database & Cache**: PostgreSQL 16, Redis 7 (ARQ background tasks)
- **AI**: Google Gemini API (категоризация, проверка цен, персональный коучинг)
- **Deployment**: Docker, Docker Compose

---

## 🌟 Ключевые возможности

1. **Учёт расходов и доходов**:
   - Быстрое добавление покупок с суммами, магазинами, тегами и категориями
   - Иерархические категории трат и доходов
2. **Лимиты и Бюджеты**:
   - Установка лимитов на месяц / неделю / год
   - Индикаторы расхода бюджета (зелёный/жёлтый/красный статус)
3. **ИИ-помощник (Gemini)**:
   - **Автокатегоризация**: определение категории по описанию чека и магазину
   - **Анализ цен**: проверка, выгодна ли покупка товара перед сделкой
   - **Финансовый коуч**: персональные советы и ответы на вопросы по оптимизации расходов
4. **Скидки и выгодные траты**:
   - Лента акций и скидок в магазинах
   - Персональные предложения на основе ваших частых трат
5. **Аналитика**:
   - Структура расходов по категориям
   - Тренды трат по месяцам
   - Норма сбережений и чистая экономия

> **Текущие ограничения.** Лента скидок читает таблицу `deals`, но источника
> данных для неё пока нет: задачи воркера `refresh_deals` и `check_price_drops`
> только пишут в лог, поэтому раздел «Скидки» пуст, пока записи не добавлены
> вручную. Функции ИИ требуют `GEMINI_API_KEY`; без ключа API отвечает 503,
> а учёт операций, бюджеты и аналитика работают как обычно.

---

## 📂 Структура проекта

```text
smartbudget/
├── backend/                  # FastAPI сервис
│   ├── alembic/              # Миграции базы данных
│   ├── src/
│   │   ├── ai/               # Модуль Gemini AI (промпты, анализ цен, коуч)
│   │   ├── analytics/        # Агрегация аналитики и графиков
│   │   ├── auth/             # JWT аутентификация и пользователи
│   │   ├── budgets/          # Управление лимитами бюджетов
│   │   ├── categories/       # Дерево категорий расходов/доходов
│   │   ├── core/             # Конфигурация, async DB engine, безопасность
│   │   ├── deals/            # Скидки, предложения, история цен
│   │   ├── transactions/     # Транзакции, фильтры, репозиторий
│   │   ├── worker.py         # Фоновые задачи ARQ (проверка скидок)
│   │   └── main.py           # Точка входа FastAPI
│   ├── Dockerfile
│   └── pyproject.toml
│
├── frontend/                 # Nuxt 4 приложение
│   ├── app/                  # Исходный код приложения Nuxt 4
│   │   ├── assets/           # Стили Tailwind
│   │   ├── composables/      # useAuth, useTransactions, useBudgets, useAiInsights...
│   │   ├── layouts/          # default.vue (с боковым меню), auth.vue
│   │   └── pages/            # Дашборд, транзакции, бюджеты, скидки, ИИ, настройки
│   ├── shared/types/         # TypeScript интерфейсы
│   ├── nuxt.config.ts        # Конфигурация Nuxt 4 (compatibilityVersion: 4)
│   ├── package.json
│   └── Dockerfile
│
├── docker-compose.yml        # Оркестрация Postgres, Redis, Backend, Frontend, Worker
└── README.md
```

---

## Быстрый старт с Docker на Windows

Запустите Docker Desktop и дождитесь запуска движка. Выполните команды из
корня репозитория в PowerShell. Node.js и Python входят в образы контейнеров.

```powershell
if (!(Test-Path backend/.env)) {
    Copy-Item backend/.env.example backend/.env
    $bytes = New-Object byte[] 48
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $secret = [Convert]::ToBase64String($bytes)
    (Get-Content backend/.env) -replace '^SECRET_KEY=.*', "SECRET_KEY=$secret" |
        Set-Content -Encoding utf8 backend/.env
}
docker compose up --build -d --wait
docker compose ps
```

- Веб-приложение: http://localhost:3001
- Документация API: http://localhost:8000/docs
- Проверка API: http://localhost:8000/health

Если порт 3001 занят, задайте другой перед запуском, например
`$env:SMARTBUDGET_FRONTEND_PORT = '3002'`. Интерфейс обращается к API через
тот же адрес, поэтому отдельная настройка API в браузере не нужна.

Миграции PostgreSQL выполняются при старте API. Текущую версию можно проверить
командой `docker compose exec backend alembic current`. Данные PostgreSQL
хранятся в томе Compose и сохраняются при остановке или пересборке контейнеров.

Для раздела «ИИ Ассистент» добавьте свой `GEMINI_API_KEY` в локальный файл
`backend/.env` и обновите контейнеры командой `docker compose up -d`. По умолчанию
используется `gemini-3.5-flash-lite`. Регистрация, операции, бюджеты и статистика
доступны без ключа Gemini.

### Восстановление пароля по электронной почте

Письма отправляет сервис `worker`. Укажите параметры в серверном `backend/.env` для API и worker. Используйте действующий HTTPS-адрес SmartBudget и подтверждённый адрес отправителя.

```dotenv
PASSWORD_RESET_BASE_URL=https://budget.example.com
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_FROM_EMAIL=notifications@example.com
SMTP_USERNAME=notifications@example.com
SMTP_PASSWORD=provider-issued-smtp-credential
```

Для SMTP с шифрованием от момента подключения задайте `SMTP_SECURITY=ssl` и порт провайдера. Для доверенного SMTP-реле без логина оставьте `SMTP_USERNAME` и `SMTP_PASSWORD` пустыми. Если отправитель использует Gmail, параметры и требования указаны в [инструкции Google Workspace](https://knowledge.workspace.google.com/admin/gmail/send-email-from-a-printer-scanner-or-app?hl=en).

После настройки выполните `docker compose up -d --build backend worker frontend`. API применит миграцию `0006`, а worker начнёт обрабатывать очередь. Если `SMTP_HOST` пуст, форма показывает одинаковое сообщение о недоступности отправки для всех адресов и запросы в очередь не попадают. После подключения SMTP оформите новый запрос со своего зарегистрированного адреса. Храните SMTP-пароль на сервере вне репозитория.

### Источники для карты и сравнения цен

- Карта и список филиалов используют OpenStreetMap. Поиск адресов работает через Photon.
  Адреса провайдеров можно задать в `backend/.env` через `SMARTBUDGET_STORES_URL`
  (совместимый Overpass API, несколько адресов через запятую) и `SMARTBUDGET_GEOCODER_URL`
  (Photon API). Определение текущего местоположения в браузере требует HTTPS или localhost.
- `SMARTBUDGET_ROUTE_URL` — базовый URL OSRM. Если он задан, при выборе филиала
  интерфейс показывает дорожное расстояние и время. Оценка затрат на дорогу в сравнении
  использует прямое расстояние в обе стороны и введённую пользователем стоимость километра.
- `SMARTBUDGET_PRICE_FEED_URL` — URL доверенного каталога магазинов в тенге. Ответ
  содержит массив `offers`. У каждой записи есть `name`, `store`, `branch`,
  `package_price`, `date` (`YYYY-MM-DD`), `source_name`, `source_url`. Дополнительно
  поддерживаются `barcode`, `brand`, `variant`, `fat_percent`, `package_size`,
  `package_unit`, `address`, `lat`, `lon`, `available` и `condition`. Значения
  `fat_percent` и `package_size` передаются строками. Дата источника определяет,
  можно ли показывать цену и наличие как сегодняшние. Цены из личных чеков
  остаются историческими и видны только владельцу.

После обновления с версии до миграции `0004` заполните данные для сравнения по
ранее сохранённым чекам командой `docker compose exec backend python -m scripts.backfill_receipt_items`.

## Сценарий демонстрации

1. Создайте отдельную учётную запись. Для новых аккаунтов интерфейса используется тенге.
2. В разделе «Транзакции» добавьте доход 50 000 ₸ и расход 8 000 ₸, выбрав
   категории для обеих операций.
3. Откройте дашборд. Баланс за месяц должен увеличиться на 42 000 ₸.
   Обновите страницу и убедитесь, что обе операции сохранились.
4. На вкладке «Бюджеты» создайте общий лимит 20 000 ₸. Расход 8 000 ₸
   составляет 40% лимита, остаток 12 000 ₸. В «Аналитике» этот расход
   отобразится в выбранной категории.

Бюджет учитывает расходы только в пределах своих дат: лимит, который ещё не
начался или уже закончился, показывает 0. Категория операции должна совпадать
с её типом (доход или расход), а категория бюджета должна быть категорией расходов.

## Автотесты и проверка миграций

Для запуска миграций (up/down/up + `alembic check`) и интеграционных тестов API на изолированной временной базе PostgreSQL (без затрагивания рабочих данных):

```powershell
docker compose -p smartbudget_test -f docker-compose.test.yml run --rm --build tests
docker compose -p smartbudget_test -f docker-compose.test.yml down -v
```
