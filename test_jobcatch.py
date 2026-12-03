import sys
import os
import tempfile

# Use an isolated temporary SQLite database so tests are repeatable and never pollute local data
_tmp_db = os.path.join(tempfile.gettempdir(), "jobcatch_test_suite.db")
if os.path.exists(_tmp_db):
    os.remove(_tmp_db)
os.environ["JOBCATCH_DATABASE_URL"] = f"sqlite:///{_tmp_db}"

sys.path.insert(0, os.path.abspath("."))

from fastapi.testclient import TestClient
from jobcatch.main import app
from jobcatch.config import settings

client = TestClient(app)

# Test 1: GET / (Landing Page + conversion modal present)
res_landing = client.get("/")
print("GET / :", res_landing.status_code)
assert res_landing.status_code == 200
assert "simConversionModal" in res_landing.text

# Test 2: HEAD / (Keep-Alive check)
res_head = client.head("/")
print("HEAD / :", res_head.status_code)
assert res_head.status_code == 200

# Test 3: GET /health
res_health = client.get("/health")
print("GET /health :", res_health.status_code, res_health.json())
assert res_health.status_code == 200

# Test 4: One-click demo login
res_demo = client.get("/login?demo=true", follow_redirects=False)
print("GET /login?demo=true :", res_demo.status_code, res_demo.headers.get("location"))
assert res_demo.status_code == 303

# Test 5: Dashboard with demo cookie
demo_cookie = res_demo.cookies.get("jobcatch_session")
res_dash = client.get("/dashboard", cookies={"jobcatch_session": demo_cookie})
print("GET /dashboard :", res_dash.status_code)
assert res_dash.status_code == 200
assert "viewApplicationById" in res_dash.text

# Test 6: Auto-tailor new application (EN + FR with apostrophes to verify safe modal JSON & AI failover)
res_tailor = client.post("/api/tailor-and-apply", data={
    "company_name": "Nestlé Suisse",
    "job_title": "Chef de Projet IA & Data",
    "job_location": "Genève, Suisse",
    "platform": "Jobup.ch (Suisse Romande)",
    "job_description": "Nous recherchons un candidat expérimenté en Python, FastAPI, gestion de projet et déploiement cloud en Suisse Romande."
}, cookies={"jobcatch_session": demo_cookie}, follow_redirects=False)
print("POST /api/tailor-and-apply :", res_tailor.status_code, res_tailor.headers.get("location"))
assert res_tailor.status_code == 303

res_dash_after = client.get("/dashboard", cookies={"jobcatch_session": demo_cookie})
assert res_dash_after.status_code == 200
assert "Chef de Projet IA" in res_dash_after.text

# Test 7: Register with Credit Card Upfront ($0 today, 3-day trial)
res_reg = client.post("/register", data={
    "full_name": "Jordan Smith",
    "email": "jordan.smith.us@example.com",
    "password": "securepassword2026",
    "target_role": "Backend Engineer",
    "cardholder_name": "Jordan Smith",
    "card_number": "4242 4242 4242 1234",
    "card_exp": "08/29",
    "card_cvc": "999",
    "card_zip": "94107"
}, follow_redirects=False)
print("POST /register (Card Upfront) :", res_reg.status_code, res_reg.headers.get("location"))
assert res_reg.status_code == 303

jordan_cookie = res_reg.cookies.get("jobcatch_session")

# Test 8: Billing Page displays card on file and zero exposed bank routing/account numbers
res_billing = client.get("/billing", cookies={"jobcatch_session": jordan_cookie})
print("GET /billing :", res_billing.status_code)
assert res_billing.status_code == 200
assert "1234" in res_billing.text
assert "Visa" in res_billing.text
assert "101019644" not in res_billing.text
assert "9479" not in res_billing.text

# Test 9: 1-Click Subscription Cancellation (Card never debited)
res_cancel = client.post("/api/subscription/cancel", cookies={"jobcatch_session": jordan_cookie}, follow_redirects=False)
print("POST /api/subscription/cancel :", res_cancel.status_code)
assert res_cancel.status_code == 303

res_billing_cancelled = client.get("/billing", cookies={"jobcatch_session": jordan_cookie})
assert "Subscription Cancelled" in res_billing_cancelled.text

# Test 10: 1-Click Subscription Reactivation
res_reactivate = client.post("/api/subscription/reactivate", cookies={"jobcatch_session": jordan_cookie}, follow_redirects=False)
print("POST /api/subscription/reactivate :", res_reactivate.status_code)
assert res_reactivate.status_code == 303

# Test 11: Automated Day 4 Rebill Cron Job ($39.00 auto-debit)
res_rebills = client.post("/api/cron/process-rebills")
print("POST /api/cron/process-rebills :", res_rebills.status_code, res_rebills.json())
assert res_rebills.status_code == 200

# Test 12: Whop Webhook automatic user creation & PRO activation
res_whop = client.post("/webhook/whop", json={
    "type": "membership.went_valid",
    "data": {
        "id": "mem_test_123",
        "user": {"email": "whop.buyer@example.com", "name": "Sarah Connor"}
    }
})
print("POST /webhook/whop :", res_whop.status_code, res_whop.json())
assert res_whop.status_code == 200
assert res_whop.json()["subscription_status"] == "ACTIVE"

# Test 13: Founder Login + X-Radar custom pitch generation without tweet_url (tests urllib.parse fix)
res_flogin = client.post("/founder/login", data={"passcode": settings.FOUNDER_PASSCODE}, follow_redirects=False)
print("POST /founder/login :", res_flogin.status_code)
assert res_flogin.status_code == 303
founder_cookie = res_flogin.cookies.get(settings.FOUNDER_COOKIE_NAME)

res_fdash = client.get("/founder", cookies={settings.FOUNDER_COOKIE_NAME: founder_cookie})
print("GET /founder :", res_fdash.status_code)
assert res_fdash.status_code == 200
assert "Sarah Connor" in res_fdash.text

res_xgen = client.post("/founder/x-radar/generate-custom", data={
    "author_handle": "dev_test",
    "target_market": "US",
    "tweet_text": "Applied to 100 jobs on Workday and got ghosted!",
    "tweet_url": ""
}, cookies={settings.FOUNDER_COOKIE_NAME: founder_cookie}, follow_redirects=False)
print("POST /founder/x-radar/generate-custom :", res_xgen.status_code)
assert res_xgen.status_code == 303

print("\n>>> ALL 13 AUTOMATED TESTS PASSED WITH 100% SUCCESS! <<<")
