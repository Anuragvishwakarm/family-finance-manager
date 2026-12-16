# Family Finance Manager

A private, multi-family money manager for Indian households: income, expenses,
bills, EMIs, budgets, home projects and family support transfers, with reports.
Each family (a **household**) gets its own isolated workspace.

The full design (approved decisions D1–D10) is in the project's design document.
This repository is being built phase by phase. **Phase 5 is done:** project
skeleton, sign-up and login, email verification, household creation, and
tenant isolation.

## What is in the repo

```
family-finance-manager/
├── backend/                Django + Django REST Framework API
│   ├── config/             settings (base / dev / test / prod), URLs, Celery
│   └── apps/
│       ├── core/           shared building blocks: UUIDv7 ids, base models,
│       │                   tenant context (SET LOCAL), RLS helpers, error format
│       ├── accounts/       users, register, verify email, login, JWT, passwords
│       └── households/     households, members, roles, permissions,
│                           the tenant gate, and the RLS migration
├── frontend/               Next.js (App Router) + TypeScript + Tailwind + shadcn/ui
│   └── src/
│       ├── app/(public)/   login, register, check-email, verify-email
│       ├── app/(app)/      onboarding (create household), household home
│       ├── components/     shared UI (shadcn-style Button, Input, Card…)
│       └── lib/            API client, auth state, Zod form rules
├── infra/postgres/init/    creates the two database users on first start
├── docker-compose.yml      the whole stack in one command
└── .github/workflows/ci.yml  tests + lint + build on every push
```

## Run it

You need Docker Desktop.

```bash
cp .env.example .env
docker compose up --build
```

| Open | What it is |
| --- | --- |
| http://localhost:3000 | the web app |
| http://localhost:8000/api/docs/ | interactive API documentation |
| http://localhost:8025 | Mailpit: catches every email (your verification links are here) |

Try it: create an account, open the verification email in Mailpit, click the
link, create your household.

Run the backend tests:

```bash
docker compose exec api python -m pytest
```

## How it works, in plain words

### Logging in (JWT)

* When you log in, the API gives you two keys.
  * An **access token** that lasts 15 minutes. The website keeps it only in
    memory and sends it with every request.
  * A **refresh token** that lasts 14 days, stored in an **HttpOnly cookie**.
    JavaScript cannot read this cookie, so a malicious script cannot steal it.
* When the access token expires, the website quietly asks for a new one
  (`/auth/refresh`). Each refresh gives a brand-new refresh token and throws
  the old one away (**rotation**).
* If an old, thrown-away refresh token is ever used again, someone may have
  stolen it, so we **log that user out on every device**.
* Passwords are hashed with Argon2, must be 10+ characters, not common and not
  similar to your email. Five wrong passwords in 15 minutes locks login for 15
  minutes.
* "Forgot password" and "resend verification" always give the same answer, so
  nobody can use them to find out which emails have accounts.

### Email verification

The email link contains a value **signed** with the server's secret key, so it
cannot be faked, and it expires after 48 hours. Nothing is stored in the
database. You can log in before verifying, but you cannot create or open a
household until you verify.

Emails are sent by **Celery**, a background worker, so the website answers
instantly even if the email server is slow.

### Households and roles

Creating a household also creates its settings (INR, Asia/Kolkata, financial
year from April) and three roles: **Household Admin** (you), **Family Member**
and **Viewer**. A role is a bundle of permission switches like `expense.add`.
Permissions are read from the database on every request, so a change works
immediately.

### Keeping families apart: two locks

All families share one PostgreSQL database. Every private row has a
`household_id`. Two independent locks stop one family seeing another's data:

1. **Lock 1, the Python code.** Every household URL looks like
   `/api/v1/households/{household_id}/…`. Before any code runs, the "tenant
   gate" (`apps/households/access.py`) checks that you are an active member of
   that household. If you are not, you get **404 Not Found**, not 403, so an
   outsider cannot even learn that the household exists. Views also filter by
   household in their queries.
2. **Lock 2, PostgreSQL Row-Level Security (RLS).** After the gate passes, we
   run `SET LOCAL app.household_id = '…'`. Every household table has a policy
   that says "only rows whose household_id equals app.household_id". So even
   if a developer forgets a filter, the database itself hides other families'
   rows and refuses to write into them.

Three details make lock 2 safe:

* **`SET LOCAL` + one transaction per request.** The setting disappears when
  the request's transaction ends, so it can never leak to the next request on
  a reused database connection. If nothing is set, policies match **zero
  rows**: a bug fails closed.
* **Two database users.** `ffm_owner` owns the tables and only runs
  migrations. The API runs as `ffm_app`, which is not the owner, not a
  superuser, and cannot bypass RLS. Tables also use `FORCE ROW LEVEL SECURITY`.
* **Composite foreign keys.** A member's role must belong to the same
  household (`(role_id, household_id)` → `roles(id, household_id)`), so the
  database rejects cross-household links.

Background jobs use `household_context(household_id)` from
`apps/core/tenancy.py` to set the same value.

### The cross-household tests

`backend/apps/households/tests/test_tenant_isolation.py` is the most important
test file. Tests run as the restricted `ffm_app` user, exactly like production.
They prove that:

* an outsider gets 404 for another household (view, edit, member list),
* a removed member loses access immediately,
* with no household set, every table returns zero rows,
* RLS hides other households even when the code forgets to filter,
* RLS blocks inserting or updating rows of another household,
* a member cannot point at another household's role,
* the household setting is gone after the request finishes,
* the app user is not the owner, not a superuser, and cannot bypass RLS,
* every API view resets the tenant context.

## API so far

All under `/api/v1`. Paths have no trailing slash.

| Method and path | Who | What |
| --- | --- | --- |
| `POST /auth/register` | anyone | create an account, sends verification email |
| `POST /auth/verify-email` | anyone | confirm email with the link's token |
| `POST /auth/resend-verification` | anyone | send the link again |
| `POST /auth/login` | anyone | returns access token, sets refresh cookie |
| `POST /auth/refresh` | refresh cookie | new access token (rotates the cookie) |
| `POST /auth/logout` | refresh cookie | ends the session |
| `POST /auth/password/forgot` | anyone | emails a reset link |
| `POST /auth/password/reset` | link holder | sets a new password, logs out all devices |
| `GET/PATCH /me` | logged in | your profile |
| `POST /me/change-password` | logged in | change password |
| `GET /me/households` | logged in | households you belong to |
| `POST /households` | verified | create a household (you become Admin) |
| `GET /households/{id}` | `household.view` | household details and your permissions |
| `PATCH /households/{id}` | `household.manage` | change settings |
| `GET /households/{id}/members` | `member.view` | member list |

Errors always look like
`{"error": {"code": "validation_error", "message": "…", "fields": {…}}}`.

## Next phase

Invitations and member management, family people (people without logins),
categories and payment methods with Indian defaults, then income and expenses.

## Running without Docker (optional)

Backend: Python 3.13, PostgreSQL 16 and Redis. Run
`infra/postgres/init/01-roles.sh` once against your Postgres, then:

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
DB_USER=ffm_owner DB_PASSWORD=ffm_owner_password python manage.py migrate
python manage.py runserver          # runs as ffm_app
celery -A config worker -l info     # in a second terminal
python -m pytest                    # tests
```

Frontend: Node 22.

```bash
cd frontend
npm install
npm run dev
```
