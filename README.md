# 🎂 Telegram Birthday Reminder Bot

[![CI](https://github.com/Kasen69/birthdays/actions/workflows/ci.yml/badge.svg)](https://github.com/Kasen69/birthdays/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![aiogram 3](https://img.shields.io/badge/aiogram-3.x-2CA5E0.svg)](https://docs.aiogram.dev/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-asyncpg-336791.svg)](https://magicstack.github.io/asyncpg/)
[![SQLite](https://img.shields.io/badge/SQLite-aiosqlite-003B57.svg)](https://aiosqlite.omnilib.dev/)
[![Code style: Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED.svg)](Dockerfile)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

An asynchronous, multi-chat Telegram bot for birthday reminders delivered **strictly via direct messages (DM-only)** — zero spam in group chats. Built with **Python 3.12**, **aiogram 3**, **PostgreSQL (`asyncpg`)** for production, and **SQLite (`aiosqlite`)** fallback for local development and unit tests, designed for containerized and cloud deployments with idempotent reminder delivery.

> **Note:** The codebase, architecture, tests, and documentation are in English; the Telegram bot UI and date/age pluralization are localized in Ukrainian.

---

## ✨ Key Features

- **DM-Only Reminders (Zero Group Spam)**
  - Configurable reminder intervals per chat (`7`, `3`, `1`, and `0` days before birthday) and delivery hour (default `09:00 Europe/Kyiv`).
  - **Self-exclusion:** celebrants never receive reminders about their own birthday.
  - **Cross-chat deduplication:** if a recipient shares multiple groups with the celebrant, reminders are grouped into a single message listing all shared chats.
  - **Idempotent delivery:** backed by a composite primary key in `sent_reminders` so container restarts or retries never send duplicate notifications.
  - **Day-0 greeting button:** attaches a `💌 Написати привітання` button (`https://t.me/<username>` or `tg://user?id=<id>`, with automatic fallback on `BUTTON_USER_PRIVACY_RESTRICTED`).
- **Unified User Profile (Fill Once for All Chats)**
  - Display name (defaults to Telegram full name, editable anytime).
  - Flexible date parsing (`DD.MM` or `DD.MM.YYYY`), leap-year handling (`29.02` celebrated on `28.02` in non-leap years), and accurate Ukrainian age declension (`21 рік`, `22 роки`, `25 років`).
  - Optional **🎁 Wishlist** (gift ideas, links, notes) automatically injected into `D-7` and `D-3` reminders and visible in upcoming birthday lists.
- **Seamless Group Onboarding & Lifecycle Sync**
  - Group admins run `/setup` to post an onboarding card with a deep-link button (`t.me/<bot>?start=join_<chat_id>`).
  - Users click once to link the chat and optionally complete a guided FSM profile wizard.
  - Automatic unsubscription when a member leaves or is removed from a group via Telegram `chat_member` updates.
- **Per-Chat Admin Panel (RBAC via Telegram `getChatMember`)**
  - Admin privileges are verified live against Telegram's `getChatMember` API on every action.
  - View all chat birthdays (self-registered + manual entries), toggle intervals (`7 / 3 / 1 / 0`), and change the delivery hour (`00:00`–`23:00`).
  - Full CRUD for **manual birthday entries** (for teammates who haven't started the bot yet).
  - **Automatic profile merge:** when a manually added person later starts the bot under the same `@username`, their manual entry is atomically merged into their unified profile (inside a single DB transaction with row locks in PostgreSQL, including birthday, wishlist, chat membership, and migrated `sent_reminders` keys) with zero duplicates.
  - **Admin statistics (`/stats`):** RBAC-protected dashboard computing active chats, unique users, users with birthdays, manual entries, and sent reminders in a single SQL query.
- **Dual-Backend Persistence (`PostgreSQL` + `SQLite` fallback)**
  - When `DATABASE_URL` (`postgresql://` / `postgres://`) is configured, connects via an `asyncpg` connection pool (`min_size=2`, `max_size=10`) using native `$1/$2` parameterized queries, `BIGINT` Telegram IDs, `TIMESTAMPTZ`, and `ON DELETE CASCADE`.
  - When `DATABASE_URL` is omitted, falls back seamlessly to local SQLite (`aiosqlite`, WAL mode) with zero external services required.

---

## 🏗 Architecture

```mermaid
flowchart LR
    TG["Telegram Bot API"] <--> Handlers["Handlers & FSM\n(group, onboarding, birthdays, admin)"]
    Handlers --> Permissions["RBAC Permissions\n(getChatMember)"]
    Handlers --> Services["Domain Services\n(dates, formatting)"]
    Scheduler["Async Reminder Scheduler\n(dedup + idempotency)"] --> Services
    Scheduler --> TG
    Handlers --> Repo["Repository Facade\n(SQLite / PostgreSQL)"]
    Scheduler --> Repo
    Repo --> DB[("PostgreSQL (asyncpg)\nor SQLite (aiosqlite)")]
```

### Database Schema

```mermaid
erDiagram
    chats ||--o{ chat_members : "has subscribers"
    users ||--o{ chat_members : "belongs to"
    chats ||--o{ manual_birthdays : "contains"

    chats {
        INTEGER chat_id PK
        TEXT title
        TEXT reminder_days
        INTEGER reminder_hour
        TEXT timezone
        INTEGER is_active
    }

    users {
        INTEGER user_id PK
        TEXT username
        TEXT display_name
        INTEGER birth_day
        INTEGER birth_month
        INTEGER birth_year
        TEXT wishlist
        INTEGER is_blocked
    }

    chat_members {
        INTEGER chat_id PK, FK
        INTEGER user_id PK, FK
        INTEGER notifications_enabled
        TEXT joined_at
    }

    manual_birthdays {
        INTEGER id PK
        INTEGER chat_id FK
        TEXT name
        TEXT username
        INTEGER birth_day
        INTEGER birth_month
        INTEGER birth_year
        TEXT wishlist
        INTEGER created_by
    }

    sent_reminders {
        INTEGER recipient_id PK
        TEXT target_key PK
        INTEGER days_before PK
        INTEGER sent_year PK
    }
```

---

## 📁 Project Structure

```text
.
├── bot/
│   ├── config.py              # Environment-based configuration
│   ├── main.py                # Application entrypoint, command scopes, lifecycle
│   ├── db/
│   │   ├── models.py          # Shared domain dataclasses & normalization helpers
│   │   ├── base.py            # Abstract BaseDatabase & BaseRepository contracts
│   │   ├── sqlite.py          # SQLiteDatabase (aiosqlite) & SQLiteRepository
│   │   ├── postgres.py        # PostgresDatabase (asyncpg pool) & PostgresRepository
│   │   ├── database.py        # Database factory (selects Postgres vs SQLite via config)
│   │   └── repository.py      # Unified Repository facade delegating to active backend
│   ├── handlers/
│   │   ├── common.py          # Shared pagination, safe message editing & user auto-merge helpers
│   │   ├── group.py           # Group commands (/setup, /birthdays, /profile, /admin), chat_member sync
│   │   ├── onboarding.py      # /start deep links (join/profile/admin/menu), unified profile FSM
│   │   ├── birthdays.py       # Upcoming birthdays viewer with chat filter
│   │   └── admin.py           # Admin panel, interval/hour settings, manual CRUD FSM
│   ├── keyboards/
│   │   ├── callbacks.py       # Strongly typed aiogram CallbackData factories
│   │   └── inline.py          # Inline keyboard builders
│   ├── services/
│   │   ├── dates.py           # Date parsing, leap years, countdown & UK pluralization
│   │   ├── formatting.py      # Safe HTML rendering & pagination
│   │   ├── permissions.py     # Live getChatMember admin & membership checks
│   │   └── scheduler.py       # Background reminder engine with grouping & retry logic
│   └── states/
│       └── forms.py           # FSM state definitions
├── tests/
│   ├── conftest.py            # Dual-backend fixtures (SQLite + optional real PostgreSQL)
│   ├── test_config.py         # DATABASE_URL validation & SQLite fallback tests
│   ├── test_dates.py          # Date parsing, leap years, year boundaries, UK declension
│   ├── test_repository.py     # Settings, auto-merge, stats, cascade & idempotency
│   └── test_scheduler.py      # Shared-chat grouping, wishlists, Day-0 CTA, blocked users
├── Dockerfile
├── docker-compose.yml         # Bot + PostgreSQL 16 (healthcheck + pg_data volume)
├── Procfile                   # Buildpack entrypoint (Koyeb / Railway / Render)
├── .python-version
├── requirements.txt
└── .github/workflows/ci.yml   # GitHub Actions CI (Ruff lint, SQLite + Postgres 16 pytest)
```

---

## 🤖 Bot Commands

Commands are automatically registered per scope on startup (`BotCommandScopeAllPrivateChats` and `BotCommandScopeAllGroupChats`):

| Command | Scope | Description |
| :--- | :--- | :--- |
| `/start` | Private / Group | Open main menu, handle deep links (`join_`, `profile_`, `admin_`, `menu`), or connect a group |
| `/menu` | Private / Group | Return to the main menu (in groups, links to DM) |
| `/profile` | Private / Group | View and edit unified profile (in groups, opens DM profile via deep link) |
| `/birthdays` | Private / Group | Browse upcoming birthdays and wishlists (in groups, lists that chat's birthdays) |
| `/admin` | Private / Group | Open chat admin panel (in groups, verifies admin via `getChatMember` and links to DM) |
| `/stats` | Private / Group | View aggregated bot statistics (admins only, via existing RBAC) |
| `/setup` | Group | Bind the group and publish the onboarding button (admins only) |
| `/help` | Private / Group | Show usage guide |
| `/cancel` | Private | Cancel an active input flow |

---

## ⚙️ Configuration

All settings are loaded from environment variables (or a local `.env` file based on [.env.example](.env.example)):

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `BOT_TOKEN` | Yes | — | Telegram bot token from [@BotFather](https://t.me/BotFather) |
| `DATABASE_URL` | No | — | PostgreSQL DSN (`postgresql://...` or `postgres://...`). If unset, falls back to SQLite |
| `DB_POOL_MIN_SIZE` | No | `2` | Minimum `asyncpg` connection pool size (PostgreSQL only) |
| `DB_POOL_MAX_SIZE` | No | `10` | Maximum `asyncpg` connection pool size (PostgreSQL only) |
| `POSTGRES_DB` | No | `birthdays` | Database name for the bundled `postgres:16-alpine` Docker service |
| `POSTGRES_USER` | No | `birthdays` | Username for the bundled `postgres:16-alpine` Docker service |
| `POSTGRES_PASSWORD` | No | `birthdays` | Password for the bundled `postgres:16-alpine` Docker service |
| `DB_PATH` | No | `data/birthdays.db` | Path to the SQLite database file (used when `DATABASE_URL` is unset) |
| `DEFAULT_TIMEZONE` | No | `Europe/Kyiv` | Default IANA timezone for newly configured chats |
| `DEFAULT_REMINDER_HOUR` | No | `9` | Default local delivery hour (`0`–`23`) |
| `DEFAULT_REMINDER_DAYS` | No | `7,3,1,0` | Comma-separated default lead days before birthday |
| `SCHEDULER_POLL_SECONDS` | No | `60` | Scheduler tick interval in seconds (min `10`) |
| `LOG_LEVEL` | No | `INFO` | Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |

---

## 🚀 Quick Start

### 1. Docker Compose with PostgreSQL 16 (Recommended)

```bash
cp .env.example .env
# Set BOT_TOKEN (and optionally custom POSTGRES_PASSWORD) in .env
docker compose up -d --build
```

Docker Compose launches `postgres:16-alpine` with a `pg_isready` healthcheck and a persistent `pg_data` volume, waits until PostgreSQL is healthy, and starts the bot connected via `asyncpg`.

### 2. Local Development (Python 3.12+, Zero-Config SQLite Fallback)

```bash
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
# Set BOT_TOKEN in .env (leave DATABASE_URL commented out for SQLite fallback)

python -m bot.main
```

### 3. Cloud PaaS (Koyeb / Railway / Render)

The repository includes both [Dockerfile](Dockerfile) and [Procfile](Procfile) + [.python-version](.python-version) for Buildpack deployments. Set `BOT_TOKEN` and `DATABASE_URL` (e.g., Neon, Supabase, Railway Postgres, or Koyeb Postgres) in your platform's environment variables.

> **Telegram Group Tip:** Promote the bot to **Administrator** in your group (no extra permissions required) so Telegram delivers `chat_member` events for automatic unsubscription when members leave, then run `/setup`.

---

## 🧪 Testing & Code Quality

```bash
ruff check bot tests
pytest -v
```

By default, unit tests run against an in-memory SQLite database (`:memory:`). To also run the full repository and scheduler test suite against a real PostgreSQL instance, set `TEST_DATABASE_URL`:

```bash
TEST_DATABASE_URL=postgresql://birthdays:birthdays@localhost:5432/birthdays pytest -v
```

GitHub Actions CI automatically runs both SQLite tests and a live `postgres:16-alpine` service container test job, covering:
- Configuration & backend selection (`DATABASE_URL` validation, SQLite fallback);
- Date validation (`DD.MM`, `DD.MM.YYYY`, leap years, year-boundary countdowns, Ukrainian age declension);
- Repository integrity (chat settings, `chat_member` removal, `ON DELETE CASCADE`, idempotent `sent_reminders`, atomic `@username` manual-to-user auto-merge, and single-query `/stats`);
- Scheduler behavior (cross-chat grouping, self-exclusion, `D-7`/`D-3` wishlist injection, Day-0 greeting button + `user_id` fallback, restart idempotency, and blocked-user detection).

---

## 📄 License

Distributed under the MIT License. See [LICENSE](LICENSE) for details.
