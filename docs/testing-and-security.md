# Phase 14: Testing & security audit

Date: 18 Dec 2026. Scope: design parts 13 (testing) and 14 (security and
privacy). Exit gate: **no high-severity findings open. Met.**

## Results at a glance

| Check | Target | Result |
| --- | --- | --- |
| Backend automated tests | all pass | **868 pass** (pytest, run as the restricted `ffm_app` database user) |
| Line coverage, whole backend | – | **96%** |
| Coverage: ledger, loans, support, budgets, recurring, reports | 95% each | 96.9 / 96.7 / 96.3 / 99.4 / 95.5 / 98.2 |
| Every report type × format | all | 17 reports × JSON, PDF, Excel, CSV = 68 checks pass |
| Tenant isolation | 100% of endpoints | **142 household endpoints**: anonymous → 401, outsider → 404, no permission → 403, on every method |
| Row-level security | every household table | every table has FORCE RLS and returns zero rows with no household set |
| Browser journeys (Playwright) | desktop + mobile | **16 of 16 pass** on a 1440 px laptop and a Pixel 7 phone |
| Speed: API under load | p95 < 300 ms | **p95 180 ms** overall, worst endpoint 230 ms (25 users, 50,000 entries) |
| Speed: dashboard in a browser | < 1 s | **0.40–0.56 s** until every number is on screen |
| Python packages (pip-audit) | no known vulnerabilities | none |
| JavaScript packages (npm audit) | no high | 0 vulnerabilities |
| Code scan (Bandit, Semgrep) | no high | none (details below) |

## Findings

| # | Severity | Finding | Status |
| --- | --- | --- | --- |
| F1 | Medium | A suspended or deleted user's access token kept working for up to 15 minutes. | **Fixed.** Every request now checks the account is still active (`apps/accounts/authentication.py`). |
| F2 | Medium | The web app sent no security headers (clickjacking, MIME sniffing). | **Fixed.** CSP, `X-Frame-Options: DENY`, `nosniff`, Referrer-Policy, Permissions-Policy, COOP (`frontend/next.config.ts`). |
| F3 | Medium | No DPDP basics: consent, data export, deletion, grievance contact. | **Fixed.** See "Privacy" below. |
| F4 | Low | Methods a view didn't declare (e.g. PUT) answered 403 instead of 405, and a new view could forget a permission. | **Fixed.** Undeclared methods now return 405; a test fails if any method lacks a permission. |
| F5 | Low | Editing only the amount of a repeating payment rebuilt its timetable and left today's item at the old amount. | **Fixed** (`apps/recurring/serializers.py`), with a test. |
| F6 | Low | Super Admin console: typing in search blanked the table, closing any open menu. | **Fixed** (old rows stay while the new search loads). |
| F7 | Low | Loan edit with a non-number `version` gave a server error. | **Fixed** (returns 409). |
| F8 | Info | `requirements-dev.txt` was out of date (missing report and 2FA packages). | **Fixed** (recompiled). |

### Still open (none high)

| # | Severity | Item | Plan |
| --- | --- | --- | --- |
| R1 | Medium | The CSP allows inline scripts (`'unsafe-inline'`); Next.js needs this without nonces. | Move to nonce-based CSP in Phase 15. |
| R2 | Medium | No manual penetration test by an outside expert yet. Automated scans do not replace one. | Book before public launch. |
| R3 | Medium | Privacy notice is plain-language but not reviewed by a lawyer. | Legal review before launch. |
| R4 | Low | `GRIEVANCE_OFFICER_*` defaults to a placeholder email. | Must be set in production (Phase 15 checklist). |
| R5 | Low | Logged-in rate limit is 120 requests/min; the dashboard makes about 12 calls per visit. Fine for families, tight for shared office IPs. | Watch in production; `API_USER_RATE` can raise it. |
| R6 | Info | OWASP ZAP was not run (its Docker image could not be pulled here). Headers were checked by hand instead. | Run `zap-baseline` against staging in Phase 15. |

### Scanner notes

* **Bandit**: 2 medium "SQL built from strings" hits are false positives: the
  only variable parts are fixed table names from code, never user input.
  Marked `# nosec B608` with a comment.
* **Semgrep** (OWASP + Django + React rules): nothing real. Flags were
  informational (password validators live in serializers, test-only throttle
  settings, a JSON field allowed blank).

## Privacy (India's DPDP Act checklist)

| Requirement | How the app does it |
| --- | --- |
| Consent at sign-up | Required "I have read the privacy notice" box; the date and notice version are stored on the account. |
| Privacy notice | `/privacy`, plain language, linked from every sign-in page. |
| Right to access / portability | Settings → "Download all data" (household: ZIP of JSON + CSV per table); Profile → "Download my data". |
| Right to erasure | Delete household (type its name) or delete account (password). 30-day grace period, cancel any time (logging in cancels an account deletion). After 30 days the nightly job erases the data. |
| Who keeps what after erasure | The audit log keeps "who did what, when" without amounts, as proof of actions. The user row is anonymised ("Deleted user"). |
| Grievance contact | Shown on `/privacy`, set by `GRIEVANCE_OFFICER_NAME/EMAIL/ADDRESS`. |
| Staff access | Super Admin sees counts only; looking inside needs the household Admin's approval, is read-only, at most 72 hours, and every page staff open shows in the household's Activity (journey W14 proves this in a browser). |
| Safety guards | Last Admin of a shared household can't delete their account (hand over first); staff accounts can't self-delete. |

## Test case mapping

* TC-ISO-01..05: `apps/households/tests/test_tenant_isolation.py`, `apps/core/tests/test_endpoint_matrix.py`.
* TC-SEC-01, 02, 04: auth tests; TC-SEC-04 (suspended user locked out at once) in `apps/privacy/tests`.
* TC-SEC-03, TC-SUB-03: **N/A**, the app has no file uploads yet.
* W1, W2, W3, W13, W14 + privacy + "every screen opens and fits": `frontend/e2e/`.
* Every other TC-* listed in the design is covered by the module test files named after it.

## How to repeat these checks (Docker)

```bash
# backend tests with coverage
docker compose exec api python -m pytest --cov=apps --cov-report=term-missing:skip-covered

# browser journeys (needs Chrome or `npx playwright install chromium` on your machine)
cd frontend && npx playwright test

# package audits
docker compose exec api sh -c "pip install -q pip-audit && pip-audit -r requirements.txt"
cd frontend && npm audit
```

The speed test (50,000 entries, Locust) is in `perf/README.md`. CI runs the
tests with a 95% coverage gate, plus pip-audit, Bandit and npm audit, on every push.
