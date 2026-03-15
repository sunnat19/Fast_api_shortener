# URL Shortener

Сервис для сокращения ссылок на **FastAPI** с аналитикой, кэшированием и управлением пользователями.

## Стек технологий

| Компонент | Технология |
|---|---|
| Backend | FastAPI (Python 3.11) |
| БД | PostgreSQL 16 |
| Кэш | Redis 7 |
| Аутентификация | JWT (HS256) + bcrypt |
| Контейнеризация | Docker & Docker Compose |

---

## Запуск

```bash
# Клонировать репозиторий
git clone <repo-url>
cd Fast_api

# Запустить все сервисы
docker-compose up --build -d

# Открыть Swagger UI
# http://localhost:8000/docs
```

Для остановки:

```bash
docker-compose down
```

---

## API Endpoints

### Health Check

| Метод | Путь | Описание |
|---|---|---|
| GET | `/` | Проверка работоспособности |

### Аутентификация (`/auth`)

| Метод | Путь | Описание |
|---|---|---|
| POST | `/auth/register` | Регистрация нового пользователя |
| POST | `/auth/login` | Вход → JWT токен |

### Ссылки (`/links`)

| Метод | Путь | Авторизация | Описание |
|---|---|---|---|
| POST | `/links/shorten` | Опционально | Создать короткую ссылку |
| GET | `/links/search?original_url=` | — | Поиск по оригинальному URL |
| GET | `/links/expired` | — | Список истёкших ссылок |
| POST | `/links/cleanup` | Требуется | Деактивация неиспользуемых ссылок |
| GET | `/links/{short_code}` | — | Информация о ссылке |
| PUT | `/links/{short_code}` | Требуется | Обновить URL |
| DELETE | `/links/{short_code}` | Требуется | Удалить ссылку |
| GET | `/links/{short_code}/stats` | — | Статистика переходов |

### Редирект

| Метод | Путь | Описание |
|---|---|---|
| GET | `/{short_code}` | Перенаправление на оригинальный URL (307) |

---

## Примеры запросов

### Регистрация

```bash
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username": "Xolmad", "password": "Xolmad10"}'
```

**Ответ (201):**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "username": "Xolmad",
  "created_at": "2026-03-10T00:00:00Z"
}
```

### Вход

```bash
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "Xolmad", "password": "Xolmad10"}'
```

**Ответ (200):**
```json
{"access_token": "eyJhbGciOiJIUzI1NiIs...", "token_type": "bearer"}
```

### Создание короткой ссылки

```bash
# Без авторизации (анонимно)
curl -X POST http://localhost:8000/links/shorten \
  -H "Content-Type: application/json" \
  -d '{"original_url": "https://example.com/very/long/path"}'

# С авторизацией + кастомный alias + TTL
curl -X POST http://localhost:8000/links/shorten \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{
    "original_url": "https://example.com/page",
    "custom_alias": "my-link",
    "expires_at": "2026-12-31T23:59:00Z"
  }'
```

**Ответ (201):**
```json
{
  "id": "...",
  "short_code": "my-link",
  "original_url": "https://example.com/page",
  "created_at": "2026-03-08T00:00:00Z",
  "expires_at": "2026-12-31T23:59:00Z",
  "is_active": true
}
```

### Перенаправление

```bash
curl -L http://localhost:8000/my-link
# → 307 Redirect → https://example.com/page
```

### Статистика

```bash
curl http://localhost:8000/links/my-link/stats
```

**Ответ:**
```json
{
  "short_code": "my-link",
  "original_url": "https://example.com/page",
  "created_at": "2026-03-08T00:00:00Z",
  "access_count": 42,
  "last_accessed_at": "2026-03-08T12:34:00Z"
}
```

### Обновление ссылки

```bash
curl -X PUT http://localhost:8000/links/my-link \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{"original_url": "https://new-example.com"}'
```

### Удаление ссылки

```bash
curl -X DELETE http://localhost:8000/links/my-link \
  -H "Authorization: Bearer <token>"
# → 204 No Content
```

### Поиск по URL

```bash
curl "http://localhost:8000/links/search?original_url=https://example.com/page"
```

### Очистка неиспользуемых ссылок

```bash
curl -X POST http://localhost:8000/links/cleanup \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{"days": 30}'
```

---

## Тестирование

Проект покрыт масштабируемым набором тестов (Unit- и Integration-тесты) с использованием `pytest`. Общее покрытие кода тестами составляет **96%**.

### Как запустить тесты

Универсальная команда для запуска всех тестов:
```bash
python -m pytest tests/ -v
```

Запуск тестов с проверкой покрытия (Coverage):
```bash
python -m pytest tests/ --cov=app --cov-report=term-missing
```

Генерация интерактивного HTML отчёта:
```bash
python -m pytest tests/ --cov=app --cov-report=html:htmlcov
```

*Статический отчёт о покрытии тестами на русском языке уже сгенерирован в корне проекта — откройте файл `coverage_report_ru.html` в любом браузере.*

---

## Описание БД

### Таблица `users`

| Поле | Тип | Описание |
|---|---|---|
| `id` | UUID (PK) | Уникальный идентификатор |
| `username` | VARCHAR(50), UNIQUE | Имя пользователя |
| `hashed_password` | VARCHAR(255) | Хэш пароля (bcrypt) |
| `created_at` | TIMESTAMP WITH TZ | Дата регистрации |

### Таблица `links`

| Поле | Тип | Описание |
|---|---|---|
| `id` | UUID (PK) | Уникальный идентификатор |
| `short_code` | VARCHAR(20), UNIQUE, INDEX | Короткий код |
| `original_url` | TEXT, INDEX | Оригинальный URL |
| `user_id` | UUID (FK → users.id), NULL | Владелец (NULL = анонимный) |
| `created_at` | TIMESTAMP WITH TZ | Дата создания |
| `expires_at` | TIMESTAMP WITH TZ, NULL | Время жизни |
| `last_accessed_at` | TIMESTAMP WITH TZ, NULL | Последний переход |
| `access_count` | INTEGER | Количество переходов |
| `is_active` | BOOLEAN | Активна ли ссылка |

### Кэширование (Redis)

- Ключ: `link:{short_code}` → JSON (`original_url`, `expires_at`, `is_active`)
- TTL: 1 час (или до `expires_at`, если раньше)
- Инвалидация при обновлении / удалении ссылки

---

## Переменные окружения

| Переменная | По умолчанию | Описание |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@db:5432/url_shortener` | URL базы данных |
| `REDIS_URL` | `redis://redis:6379/0` | URL Redis |
| `SECRET_KEY` | `super-secret-key-change-me-in-production` | Секретный ключ JWT |
