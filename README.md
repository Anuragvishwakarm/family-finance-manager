# Family Finance Manager

A private, multi-family money manager for Indian households: income, expenses,
bills, EMIs, budgets, home projects and family support transfers, with reports.
Each family (a **household**) gets its own isolated workspace.

The full design (approved decisions D1–D10) is in the project's design document.
This repository is being built phase by phase.

* **Phase 5 (done):** project skeleton, sign-up and login, email verification,
  household creation, and tenant isolation.
* **Phase 6 (done):** invitations, member management, roles and permission
  switches, family people, household settings, and the activity (audit) log.
* **Phase 7 (done):** categories and payment methods with Indian defaults,
  income, expenses, the combined transactions list, and the dashboard money
  overview.
* **Phase 8 (done):** bills (bill accounts, monthly bills, payments, overdue
  alerts), budgets (monthly and financial-year, overall and per category, with
  80%/100% alerts and budget vs actual), and in-app notifications.
* **Phase 9 (done):** loans & EMI: new or already-running loans, reducing or
  flat rate, the full repayment schedule, EMI payments (with the bank's split if
  it differs), prepayment (fewer EMIs or lower EMI), floating-rate changes,
  foreclosure, undo of the latest payment, EMI reminders in the bell, and a
  dashboard card.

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

### Inviting family members

An Admin types an email address and picks a role. The person gets an email
with a link that works for 7 days. The link holds a random secret; the
database only stores a scrambled copy (a hash), so even someone reading the
database cannot use it. Opening the link shows "Join Sharma Family". If the
person is not logged in, they log in or sign up with that same email, and the
app brings them back to the invitation afterwards. The free plan allows 5
places; pending invitations count as places.

### Permission switches and exceptions

Each member gets a role. On a member's page an Admin can turn single
switches on or off just for that person (an "exception"), for example "Sunita
can also manage budgets". The household always keeps at least one Admin: you
cannot remove, demote or leave as the last Admin.

### Family people

People who matter to the money but do not log in, such as parents receiving
support or children. They will be picked later on expenses and family support
transfers.

### Activity log

Important actions (logins, invitations, role changes, settings changes) are
written to `audit_logs`. The database itself refuses to edit or delete these
rows, so the history cannot be changed, even by a bug in the app.

### Money: one ledger

Every income and expense is one row in the `transactions` table, told apart
by `flow_class` (INCOME, EXPENSE; family support and loans join later).
Amounts are always positive and `direction` says in (+1) or out (-1). Rows
are never deleted: "void" keeps them in history but out of every total. Each
edit carries a `version` number, so if two people edit the same entry at once
the second gets a clear "someone else changed this" message (409).

* **Categories**: two levels (Groceries -> Milk and dairy). Each new household
  gets an Indian default list; Admins add, rename and archive. "Loan interest"
  and "Bank charges" are used by the app itself and cannot be archived.
* **Regular / Extra** comes from the category (Milk = Regular, Sweets = Extra)
  unless the person picks otherwise.
* **Personal expenses** are seen only by the person who added them and Admins,
  unless the household setting shares them. Dashboard totals leave out what
  you cannot see and say so.
* **Duplicates**: before saving an expense the app asks the server whether the
  same amount, category and date was added in the last 10 minutes, or the same
  UPI/UTR reference. It warns; you can still save.
* **Double taps**: money POSTs accept an `Idempotency-Key` header. The same key
  within 24 hours returns the first result instead of saving twice.
* **Net savings** = (income + support received) - (expenses + support sent +
  loan principal), all from one calculation module (`apps/ledger/calculations.py`).

### Bills and budgets

* A **bill account** is a bill you pay every month ("Electricity - BSES, due on
  the 10th, usually Rs 2,450"). When you open the Bills page, the app creates
  this month's bill (and next month's once it is within 35 days) from each
  active account that has a usual amount. No nightly job is needed.
* **Paying a bill** records an expense in the ledger automatically (source
  `BILL_PAYMENT`). Voiding the payment voids that expense too. Paying more than
  the bill is refused unless you tick "includes a late fee", which raises the
  bill amount and logs it.
* Consumer numbers are never sent back in full: lists show `••••7890`.
* A **budget** is for a month or a financial year (April-March by default). It
  can have an overall limit, category limits, or both. Spending counts every
  non-void household expense in that period, including personal ones.
* **Alerts**: when spending crosses a warning level (Settings, default 80% and
  100%) everyone with `budget.view` gets one in-app notification per level.
  Overdue bills notify `bill.view` members once. Each person sees only their own
  notifications (a database rule enforces it). Email and WhatsApp reminders come
  in a later phase.

### Loans and EMI

* **Formula** (`apps/loans/calc.py`): reducing-balance EMI =
  P·r·(1+r)^n / ((1+r)^n − 1) with r = annual rate ÷ 1200; flat-rate interest
  = P × rate × years. Every amount is rounded to paise and the last EMI absorbs
  the remainder, so the balance ends at exactly 0.00. Check: ₹10,00,000 at 9%
  for 240 months gives EMI ₹8,997.26 and first-month interest ₹7,500.00.
* **Paying an EMI** posts two ledger rows: interest (+ charges) as an EXPENSE in
  "Loan interest", principal as LOAN_PRINCIPAL. Only the interest is an expense;
  the principal still reduces net savings (the money left the account) and is
  shown as "loans repaid" (`debt_reduced`). Loan money received is LOAN_RECEIVED
  and is never income.
* **Changing the future** (prepayment, rate change, or a bank split that differs
  from ours) marks the unpaid instalments SUPERSEDED and adds a new schedule
  version. Paid instalments never change. Each of these shows a preview first
  (`"preview": true`).
* **Undo**: only the most recent payment, and it also undoes the schedule change
  it caused. Flat-rate loans cannot be part-prepaid or re-rated (they can be
  closed early).

### Home projects

* A project has an estimate (one total, or material / labour / other lines) and
  optional payment stages (for example 40 / 40 / 20).
* **A payment is an ordinary EXPENSE** in the project's category (default
  "Home maintenance") tagged with the project, line and stage. So "spent on the
  project" and "spent on Home maintenance" come from the same rows and can never
  disagree or double-count. Voiding a project payment voids its expense.
* The first payment moves a PLANNED project to IN_PROGRESS. A completed or
  cancelled project takes no payments until reopened.

### Family support

* **People** (`family_contributors`): everyone who sends or receives family
  money, including yourselves.
* **Money received (INBOUND)** counts only when someone confirms it arrived.
  Each confirmation (full or partial) posts one SUPPORT_IN ledger row on the
  date it arrived. Undoing a confirmation voids that row.
* **Money sent (OUTBOUND)** posts one SUPPORT_OUT row on the sent date once it
  is SENT. Planned transfers (PENDING) post nothing until marked sent.
* **Within the family here (INTERNAL)** never touches the ledger.
* Family money is never income, never an expense and never in a budget. It
  does change net savings. The dashboard shows it as `support_in` / `support_out`.
* The same UPI / UTR reference on the same method is refused with 409
  `duplicate_reference`. Reports by month use the month the money was *for*
  (`applicable_month`); cash flow uses the real date.

### Reports and exports

* **One report, four ways to see it.** The server builds a report once
  (`apps/reports/builders.py`) as a title, summary figures and tables. The
  Reports page, the PDF, the Excel file and the CSV all draw that same object,
  so the numbers on screen and in a file can never differ.
* **17 reports:** monthly, yearly, daily, by category, regular vs extra, by
  person, expense and income listings, savings, cash flow, loans, EMIs, home
  projects, and four family-support reports (by month, by year, by sender, by
  receiver). Totals come from the same ledger sums as the dashboard.
* **Savings %** is left blank (not 0) when nothing came in that month.
* **Cash flow** = opening balance + money in (income, family money, loan money
  received) − money out (expenses, family money sent, loan principal).
* **Family support by month** groups by the month the money was *for*; switch
  to "on the date it moved" to group by the real date.
* **Files:** CSV is UTF-8 with a BOM (Excel shows ₹ correctly). Any text that
  starts with `= + - @` gets a `'` in front, so a spreadsheet never runs it as a
  formula. Excel uses Indian digit grouping (₹1,23,456.00). PDFs use the DejaVu
  font (installed in the Docker image) so ₹ prints.
* **Downloads** use a signed link that works for 15 minutes, without a login.
  Files are kept 7 days. More than 5,000 lines: the file is made in the
  background (Celery) and the bell tells you when it is ready.
* `report.view` sees reports; `report.export` (members and admins, not
  viewers) makes files. Each export is written to the activity log.

### Repeating payments and reminders

* **Repeating payments** (`apps/recurring`): a rule like "Maid salary, ₹4,000,
  every month on the 1st" or "Milk, ₹136, every day". Daily, weekly, monthly or
  yearly, with "every N" (e.g. every 2 months). Monthly on the 31st uses the
  last day of shorter months; yearly on 29 Feb uses 28 Feb in other years.
* The rule creates **upcoming items** about 35 days ahead. They are only
  reminders: never money, never in a total. **Confirm** creates exactly one
  income or expense entry (you can change the amount and date); **Skip**
  creates nothing. Unique (rule, due date) means the job can run twice safely.
* **Pause** drops the forecast after today; **Resume** starts again from today,
  so nothing is created for the paused weeks. **Stop for good** ends the rule.
* Bills keep their own monthly cycle from the bill account (Phase 8), so a rule
  is for income and expenses only. That avoids a bill being counted twice.
* **The nightly job** (Celery Beat, 00:30 India time, `apps/notifications/jobs.py`)
  goes through every household: makes bills due in the next 35 days, tops up
  repeating payments, and sends reminders for bills due soon / today / overdue,
  EMIs and repeating payments. Run it by hand with
  `python manage.py run_daily_jobs [--date YYYY-MM-DD]`.
* RLS hides all households from the app user, so the job asks a small database
  function, `ffm_household_directory()`, for household ids and time zones only.
* **Reminders** arrive a few days before (household setting, default 3) and
  again on the day. Each has a dedupe key, so there is one per item per stage.
  Only members who can see that module get them (no `bill.view`, no bill
  alerts). Reminders disappear from the bell when the item is paid or skipped.
* **My notifications** (Settings): each person chooses, per kind of reminder,
  in the app and/or by email. Emails never show amounts unless the household
  turns on "Show amounts in reminder emails" (off by default). Each email is
  sent once, however often the job runs.

### Help chat

* A round **Help** button (bottom right of every household page) opens a small
  chat. Anyone in the household can ask how to do something ("how do I add a
  bill?", "bijli bill kaise pay kare") and gets a short answer with a button
  that opens the right page. Unknown questions get a list of topics.
* **No AI service, no API key, no cost**: answers come from the written help
  topics in `backend/apps/assistant/topics.py`, matched by keywords (English
  and common Hinglish words). To add or change an answer, edit that file:
  each topic has a title, keywords, the answer and the page it links to.
* It never reads or stores your money data or your questions. People only see
  topics for pages they are allowed to open. Limited to 20 questions a minute
  per person.

### Money accounts (optional, switched off by default)

* **Switched off by default** to keep the app simple: Income, Expenses,
  Budgets, Reports and the Dashboard never use accounts, and every entry
  already has a **Payment method** (UPI, cash, card…) that shows how it was paid.
  To switch it on, put `FEATURE_ACCOUNTS=true` in `.env` and run
  `docker compose up -d --build`. Switching it off only hides it (menu item,
  the account box on the expense form, the plan limit and the API, which
  answers 403); no table, row or role switch is changed, so switching it on
  again brings everything back. The switch lives in `apps/core/modules.py`.

* **Accounts** (menu → Accounts, `apps/moneyaccounts`) are the places money
  sits: a bank account, cash at home, a UPI wallet, a credit card, or other.
  You give each one a name, an opening balance and the date of that balance
  (start with today's balance: old entries don't need re-entering).
* When you add income or an expense you can pick **From account / Into
  account**. The app remembers the last one you used.
* **Balances are worked out, never typed in**: opening balance + money in −
  money out + transfers in − transfers out, counting only entries on or after
  the opening date. So editing or voiding an entry fixes the balance by itself.
* **Credit cards**: the opening balance is what you owe. Spending on the card
  raises the amount owed; "Pay card bill" moves money from a bank account to
  the card and lowers it.
* **Move money** between your own accounts (ATM withdrawal, paying a card,
  topping up a wallet). A transfer is not income or an expense, so your
  monthly totals and reports don't change. A wrong transfer can be undone.
* Each account has a **statement**: every entry and transfer with the running
  balance after it. An account with entries can be archived (hidden, kept for
  history) but not deleted; an empty one can be deleted.
* Permissions: `account.view` (Admin, Member, Viewer) and `account.manage`
  (Admin). Free plan: 10 accounts; Premium: no limit.

### Plans & pricing, and upgrading to Premium

* Everyone in a household can open **Plans & pricing** (menu, or Settings →
  Plan & usage → "See plans & upgrade") and compare Free and Premium, monthly
  or yearly.
* There is no card or online payment inside the app yet. Upgrading works like
  this:
  1. A household Admin presses **Upgrade to Premium**, picks monthly or yearly
     and (optionally) a phone number and note. This makes an **upgrade
     request**; only one can be waiting at a time and it can be cancelled.
  2. The page shows **how to pay** (UPI ID / bank details from the server
     settings below). The family pays and types the UPI reference.
  3. The **Super Admin** sees it in the console's **Upgrades** tab, checks the
     money arrived, and presses **Approve** (Premium starts at once, for one
     month or one year; renewing early adds to the current end date) or
     **Decline** with a reason. The family gets a notification either way and
     everything is in the Activity log.
* Set these in `.env` so the page shows where to pay:
  `PAYMENT_UPI_ID`, `PAYMENT_PAYEE_NAME`, `PAYMENT_BANK_DETAILS`,
  `PAYMENT_CONTACT_EMAIL`. Prices are changed in the console's **Plans** tab.
* Later, an online gateway such as Razorpay can replace steps 2 and 3; the
  request and approval code stays the same.

### Plans, Super Admin and support access

* **Plans are data** (`apps/subscriptions`): a plan is a list of feature codes,
  each with a limit (a number, empty = no limit) or an on/off switch. Free:
  5 members, 1 household you can create, 500 MB, 20 exports a month, 5 active
  loans, 3 active home projects, 30 repeating payments, 10 money accounts (when
  that module is on),
  email reminders on.
  Premium (₹99 a month or ₹999 a year) removes those limits. Every household always has exactly
  one current subscription; a new household starts on Free.
* **Limits** are checked when something new is added (member invite, loan,
  project, repeating payment, export, new household). Moving to a smaller plan
  never deletes data: it only blocks new items above the limit (error code
  `plan_limit`). When a paid plan ends (7 days' grace if payment is due) the
  household moves back to Free by itself.
* **Settings → Plan & usage** shows the plan and how much of each limit is used.
* **Console layout**: a dark sidebar (Overview, Households, Upgrades with a
  waiting count, Users, Plans, Activity; a slide-in menu on phones) and a top bar
  with the section name, a "Secure session" badge and Refresh. The Overview shows
  KPI cards, 12-month charts of new users, new households and entries recorded
  (counts only, each with a Table view), the plan mix, a "Needs attention" list
  that jumps to the right section, and recent platform activity. Households and
  Users have search, filter chips with counts, plan filter, sorting and pages.
* **Super Admin console** (`/admin-console`, `apps/platform`): only for users
  with the platform flag, and only after a 6-digit code from an authenticator
  app (two-factor login; 5 wrong codes lock it for 15 minutes). The code gives a
  60-minute admin session. The console shows **metadata only** (names, counts,
  plans, statuses, never amounts): overview numbers, households (suspend /
  reactivate, change plan, support access), upgrade requests (approve /
  decline), users (suspend / reactivate: logs them out everywhere), plans
  (edit limits and prices) and platform activity. Every action
  needs a reason and is audited.
* **Support access**: staff cannot look inside a household unless they ask
  and a household Admin approves in **Settings → Support access** (4 to 72
  hours). It is read-only (any change is refused with `support_read_only`),
  the Admin can end it at any time, and every page staff open is written to the
  household's Activity log.
* RLS still hides every household from the app. The console reads metadata
  through three small database functions (`ffm_admin_households()`,
  `ffm_admin_memberships()`, `ffm_admin_audit()`).
* **Make a Super Admin**: `python manage.py createsuperuser` (or, in Docker,
  `docker compose exec api python manage.py createsuperuser`). Log in as
  that person, open the account menu → **Super Admin console**, and scan the QR
  code with Google Authenticator or similar the first time.

### Privacy: your data, your choice

* **Consent.** Sign-up needs the "I have read the privacy notice" box. The
  notice is at `/privacy` in plain language, with the grievance officer's
  contact (set `GRIEVANCE_OFFICER_NAME`, `GRIEVANCE_OFFICER_EMAIL`,
  `GRIEVANCE_OFFICER_ADDRESS` in `.env` before going live).
* **Download.** Settings → *Download all data* gives a ZIP with every table
  as JSON and CSV (opens in Excel). Profile → *Download my data* gives your
  own account data.
* **Delete.** Deleting a household (type its name) or your account (type your
  password) waits **30 days**. Anyone can cancel in that time; logging in
  cancels an account deletion. After 30 days the nightly job erases it. The
  activity log keeps "who did what, when" (no amounts) as a record.
* **Suspended means out now.** A suspended or deleted account is refused on
  its very next request, not when its 15-minute token runs out.

### Testing and security (Phase 14)

Full report: [`docs/testing-and-security.md`](docs/testing-and-security.md).
In short: 868 backend tests, 96% coverage, every one of the 142 household
endpoints checked for isolation, 16 browser journeys on laptop and phone,
API p95 180 ms with 50,000 entries, no known vulnerable packages, no high
findings open.

```bash
# backend tests with coverage
docker compose exec api python -m pytest --cov=apps --cov-report=term-missing:skip-covered

# browser journeys (run on your machine with the app up; first time: npx playwright install chromium)
cd frontend
npx playwright test
```

The speed test is in [`perf/README.md`](perf/README.md).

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
| `GET /households/{id}/settings`, `PATCH` | `household.view` / `household.manage` | reminder and alert settings |
| `POST /households/{id}/leave` | member | leave the household |
| `GET /households/{id}/members` | `member.view` | member list (`?status=all` for former members) |
| `GET/PATCH/DELETE /households/{id}/members/{mid}` | `member.view` / `member.permissions` / `member.remove` | details, change role, remove |
| `PUT /households/{id}/members/{mid}/permissions` | `member.permissions` | set permission exceptions |
| `GET/POST /households/{id}/roles`, `PATCH /roles/{rid}` | `member.view` / `member.permissions` | list, create and edit roles |
| `GET /permissions` | logged in | the list of all permission switches |
| `GET/POST /households/{id}/invitations` | `member.invite` | pending invitations, invite someone |
| `DELETE /households/{id}/invitations/{iid}` | `member.invite` | cancel an invitation |
| `POST /households/{id}/invitations/{iid}/resend` | `member.invite` | new link, new 7 days |
| `GET /invitations/{token}` | anyone with the link | who invited you, to which household |
| `POST /invitations/{token}/accept` | verified, same email | join the household |
| `GET/POST /households/{id}/people`, `PATCH /people/{pid}` | `household.view` / `people.manage` | family people |
| `GET /households/{id}/audit-logs` | `audit.view` | activity log, newest first |
| `GET/POST /households/{id}/categories`, `PATCH /categories/{cid}` | `household.view` / `category.manage` | category tree (flat list) |
| `POST /households/{id}/categories/{cid}/archive`, `/restore` | `category.manage` | archive or restore (with subcategories) |
| `GET/POST /households/{id}/payment-methods`, `PATCH /payment-methods/{mid}` | `household.view` / `payment_method.manage` | payment methods |
| `GET/POST /households/{id}/expenses` | `expense.view` / `expense.add` | list (filters, `total_amount`) and add |
| `GET/PATCH /households/{id}/expenses/{tid}`, `POST …/void` | `expense.edit_own` or `expense.edit_any` | edit or void |
| `POST /households/{id}/expenses/check-duplicate` | `expense.add` | probable duplicates |
| `GET/POST /households/{id}/income` (+ `/{tid}`, `/{tid}/void`) | `income.*` | same as expenses |
| `GET /households/{id}/transactions` | `dashboard.view` | income and expenses together |
| `GET /households/{id}/dashboard/summary`, `/category-breakdown`, `/trend` | `dashboard.view` | dashboard numbers |
| `GET/POST /households/{id}/bill-accounts`, `PATCH /bill-accounts/{aid}` | `bill.view` / `bill.manage` | bill accounts |
| `GET/POST /households/{id}/bills` (`?month=&status=due/overdue/paid/all`) | `bill.view` / `bill.manage` | bills for a month, add one by hand |
| `GET/PATCH /households/{id}/bills/{bid}` | `bill.view` / `bill.manage` | bill details, change amount |
| `POST /households/{id}/bills/{bid}/payments`, `/payments/{pid}/void`, `/cancel` | `bill.pay` / `bill.manage` | pay, undo a payment, cancel |
| `GET /households/{id}/bills/summary` | `bill.view` | this month: totals, counts, next due |
| `GET/POST /households/{id}/budgets`, `GET/PATCH/DELETE /budgets/{bid}` | `budget.view` / `budget.manage` | budgets with lines |
| `GET /households/{id}/budgets/current?period_type=&date=` | `budget.view` | budget covering a day, with progress |
| `POST /households/{id}/budgets/{bid}/copy`, `GET /budgets/{bid}/progress` | `budget.manage` / `budget.view` | copy to another period, progress |
| `GET /households/{id}/budgets/compare?months=6` | `budget.view` | budget vs actual by month |
| `GET/POST /households/{id}/loans`, `GET/PATCH /loans/{lid}` | `loan.view` / `loan.manage` | loans with figures, payments and rate changes |
| `POST /households/{id}/loans/schedule-preview` | `loan.view` | EMI, total interest and schedule before saving |
| `GET /households/{id}/loans/{lid}/schedule` (`?all=true`) | `loan.view` | current schedule (or every version) |
| `POST /households/{id}/loans/{lid}/payments`, `/payments/{pid}/void` | `loan.pay` | pay an EMI, undo the latest payment |
| `POST /households/{id}/loans/{lid}/prepayments`, `/rate-changes`, `/close` | `loan.manage` | with `"preview": true` to see the effect first |
| `GET /households/{id}/loans/summary` | `loan.view` | outstanding, this month's EMIs, FY interest, next EMI |
| `GET/POST /households/{id}/projects` (`?status=active/completed/all`), `GET/PATCH /projects/{pid}` | `project.view` / `project.manage` | projects with summary and payments |
| `GET/POST /households/{id}/projects/{pid}/cost-lines`, `/milestones`; `PATCH/DELETE …/{item}` | `project.view` / `project.manage` | estimate lines and payment stages |
| `POST /households/{id}/projects/{pid}/payments`, `/payments/{tid}/void`; `GET /projects/{pid}/summary` | `project.manage` / `project.view` | pay, void, estimate vs actual |
| `GET/POST /households/{id}/contractors`, `PATCH /contractors/{cid}` | `project.view` / `project.manage` | contractors |
| `GET/POST /households/{id}/support/contributors`, `PATCH …/{cid}` | `support.view` / `support.add` / `support.manage` | people |
| `GET/POST /households/{id}/support/transfers`, `GET/PATCH …/{tid}` | `support.view` / `support.add` / `support.manage` | transfers (`?direction=&status=open/pending/…&month=&from=&to=&person=`) |
| `POST …/support/transfers/{tid}/receipts`, `/receipts/{rid}/void` | `support.confirm` | confirm money arrived, undo |
| `POST …/support/transfers/{tid}/mark-sent`, `/cancel` | `support.add` / `support.manage` | send a planned transfer, cancel |
| `GET /households/{id}/support/summary?from=&to=` | `support.view` | received, sent, on its way, 12 months, by person |
| `GET /households/{id}/reports` | `report.view` | list of reports you can open |
| `GET /households/{id}/reports/{type}?from=&to=` (`&flow=income`, `&opening=`, `&by=date`) | `report.view` (+ module view) | one report as JSON |
| `GET/POST /households/{id}/exports`, `GET /exports/{eid}` | `report.export` | make a PDF / XLSX / CSV, list my recent files |
| `GET /downloads/{token}` | signed link | download a file (15 minutes) |
| `GET/POST /households/{id}/recurring-rules`, `GET/PATCH …/{rid}` | `recurring.manage` (+ module view) | repeating payments |
| `POST …/recurring-rules/{rid}/pause`, `/resume`, `/end` | `recurring.manage` | pause, resume, stop |
| `GET /households/{id}/upcoming?from=&to=&status=` | `recurring.confirm` or `.manage` | what is due (late + next 35 days) |
| `POST /households/{id}/upcoming/{iid}/confirm`, `/skip` | `recurring.confirm` (+ `expense.add` / `income.add`) | create the real entry, or skip |
| `GET/PUT /households/{id}/notification-preferences` | member (own only) | my reminder choices, in app / email |
| `GET /households/{id}/notifications`, `POST /notifications/{nid}/read`, `/read-all` | member | my notifications |
| `GET /households/{id}/subscription` | `household.view` | plan, limits and usage |
| `GET /plans` | logged in | plans on offer |
| `GET /households/{id}/support-access`, `POST …/{gid}/approve` (`hours`), `/reject`, `/revoke` | `support_access.grant` | support requests |
| `GET/POST /admin/2fa`, `POST /admin/2fa/verify` | platform admin | two-factor setup and code → admin session |
| `GET /admin/metrics` (incl. 12-month `trend`), `/admin/households?q=`, `/admin/users?q=`, `/admin/audit-logs?page=` | admin session | console lists (metadata only) |
| `POST /admin/households/{id}/suspend`, `/reactivate`; `PATCH /admin/households/{id}/subscription` | admin session | suspend, change plan (with reason) |
| `GET/POST /admin/households/{id}/support-access` | admin session | ask to look inside |
| `POST /admin/users/{uid}/suspend`, `/reactivate`; `GET /admin/plans`, `PATCH /admin/plans/{pid}` | admin session | users and plans |
| `GET/POST /households/{id}/accounts?include_archived=`, `GET/PATCH/DELETE …/{aid}` | `account.view` / `account.manage` | money accounts with balances |
| `GET /households/{id}/accounts/summary`, `GET …/accounts/{aid}/statement?from=&to=` | `account.view` | totals; statement with running balance |
| `GET/POST /households/{id}/account-transfers?account=`, `POST …/{tid}/void` | `account.view` / `account.manage` | move money between accounts, undo |
| `GET/POST /households/{id}/subscription/upgrade-requests`, `POST …/{rid}/cancel` | `household.view` / `subscription.manage` | ask for Premium, how to pay |
| `GET /admin/upgrade-requests?status=`, `POST /admin/households/{hid}/upgrade-requests/{rid}/approve`, `/decline` | admin session | approve or decline upgrades |
| `GET/POST /households/{id}/assistant` (`question`) | `household.view` | help chat: starter topics; answer + link |
| `GET /legal` | public | privacy notice version, grievance officer |
| `GET /households/{hid}/data-export` | `household.manage` | ZIP of all household data (JSON + CSV) |
| `POST /households/{hid}/delete-request`, `/delete-cancel` | `household.manage` | 30-day household deletion, and cancel |
| `GET /me/data-export`; `POST /me/delete-account` | logged in | your own data; 30-day account deletion |

Errors always look like
`{"error": {"code": "validation_error", "message": "…", "fields": {…}}}`.

## Going live (production)

Step-by-step guide for GitHub and a Hostinger VPS: **[docs/deploy-hostinger.md](docs/deploy-hostinger.md)**.

* `docker-compose.prod.yml`: production stack (Caddy with automatic HTTPS,
  gunicorn, Next.js production build, daily database backups, auto-restart;
  database and Redis not reachable from the internet).
* `.env.production.example`: every setting the server needs. Copy it to
  `.env` **on the server only**; `.env` is never committed.

Still to do before inviting real families: see `docs/testing-and-security.md`
(outside penetration test, legal review of the privacy notice).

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
