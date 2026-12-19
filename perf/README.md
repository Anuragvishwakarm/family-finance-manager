# Speed test (design NFR-02)

Goal: with 50,000 entries in one household, API p95 < 300 ms and the
dashboard ready in under 1 second.

```bash
# 1. Make the test household (prints its id). Test data only: never on production.
docker compose exec -T api python manage.py shell < perf/seed_perf.py

# 2. Run Locust on your machine (pip install locust), 25 users for 2 minutes
PERF_HID=<id from step 1> locust -f perf/locustfile.py --host http://localhost:8000 \
  --headless -u 25 -r 5 -t 120s

# 3. Dashboard in a real browser
cd frontend && E2E_PERF_EMAIL=perf@example.com E2E_PERF_PASSWORD=Perf-Test-Password-26 \
  npx playwright test speed
```

Logged-in users are limited to 120 requests a minute. For the load test,
set `API_USER_RATE=100000/min` in `.env` and restart `api`, then put it back.

Result on 18 Dec 2026 (gunicorn, 3 workers): 13,279 requests, 0 failures,
median 89 ms, p95 180 ms; slowest endpoint p95 230 ms (expense search).
Dashboard in Chrome: 0.40–0.56 s.
