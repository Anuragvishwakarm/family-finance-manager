"""Speed test (design NFR-02): 50,000 entries in one household."""
import os
from datetime import date

from locust import HttpUser, between, task

HID = os.environ["PERF_HID"]
H = f"/api/v1/households/{HID}"
TODAY = date.today()
M0 = TODAY.replace(day=1).isoformat()
FY0 = date(TODAY.year if TODAY.month >= 4 else TODAY.year - 1, 4, 1).isoformat()
T = TODAY.isoformat()


_TOKEN = {}


def token(client):
    # One login shared by every simulated user (login is limited to 5 a minute).
    if "t" not in _TOKEN:
        r = client.post("/api/v1/auth/login",
                        json={"email": "perf@example.com", "password": "Perf-Test-Password-26"})
        _TOKEN["t"] = r.json()["access"]
    return _TOKEN["t"]


class FamilyMember(HttpUser):
    wait_time = between(0.5, 1.5)

    def on_start(self):
        self.client.headers["Authorization"] = f"Bearer {token(self.client)}"

    @task(5)
    def dashboard(self):
        # Every call the dashboard screen makes when it opens.
        g = self.client.get
        g(H, name="household")
        g(f"{H}/dashboard/summary?from={M0}&to={T}", name="dashboard: summary")
        g(f"{H}/dashboard/category-breakdown?from={M0}&to={T}&flow=EXPENSE", name="dashboard: breakdown")
        g(f"{H}/dashboard/trend?months=6", name="dashboard: 6-month trend")
        g(f"{H}/transactions?page_size=5", name="dashboard: recent entries")
        g(f"{H}/budgets/current?period_type=MONTH", name="dashboard: budget")
        g(f"{H}/bills/summary", name="dashboard: bills")
        g(f"{H}/loans/summary", name="dashboard: loans")
        g(f"{H}/support/summary?from={M0}&to={T}", name="dashboard: support")
        g(f"{H}/projects?status=active", name="dashboard: projects")
        g(f"{H}/upcoming", name="dashboard: upcoming")
        g(f"{H}/notifications?page_size=20", name="bell")

    @task(3)
    def expenses(self):
        self.client.get(f"{H}/expenses", name="expenses: first page")
        self.client.get(f"{H}/expenses?search=Expense%2012", name="expenses: search")
        self.client.get(f"{H}/expenses?from={FY0}&to={T}&page=5", name="expenses: FY page 5")

    @task(2)
    def reports(self):
        for key in ("monthly", "category", "cash-flow", "savings"):
            self.client.get(f"{H}/reports/{key}?from={FY0}&to={T}", name=f"report: {key} (FY)")
        self.client.get(f"{H}/reports/daily?from={M0}&to={T}", name="report: daily (month)")
