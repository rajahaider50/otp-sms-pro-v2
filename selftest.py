"""Poora system bagair phone ke test: python selftest.py   (DRY_RUN + temporary sqlite)"""
import os, sys, tempfile
os.environ.update(DRY_RUN="1", ADMIN_PASSWORD="test-pass", SECRET_KEY="x" * 32, APP_NAME="TestApp",
                  SQLITE_PATH=os.path.join(tempfile.mkdtemp(), "t.db"), RESEND_GAP_SECONDS="0")
import app as A

fails = 0
def step(name, cond, extra=""):
    global fails
    fails += 0 if cond else 1
    print(("[PASS] " if cond else "[FAIL] ") + name, extra)

c = A.app.test_client()
H = {"X-Requested-With": "fetch"}
j = lambda r: r.get_json()
step("healthz", c.get("/healthz").data == b"ok")
step("admin needs login", c.get("/admin/state").status_code == 401)
step("csrf header required", c.post("/admin/login", json={"password": "test-pass"}).status_code == 400)
step("wrong password", c.post("/admin/login", json={"password": "bad"}, headers=H).status_code == 401)
step("login", j(c.post("/admin/login", json={"password": "test-pass"}, headers=H))["ok"])
r = j(c.post("/admin/phones", json={"label": "Owner", "number": "03495031007", "mode": "cloud",
                                    "gw_user": "u", "gw_pass": "secret-pw", "daily_limit": 50}, headers=H))
step("add phone", r["ok"]); pid = r["id"]
st = j(c.get("/admin/state"))
step("phone listed, password hidden", len(st["phones"]) == 1 and "secret-pw" not in str(st))
step("gw password encrypted in db", "secret-pw" not in A.one("SELECT gw_pass FROM phones")["gw_pass"])
r = j(c.post("/admin/keys", json={"name": "site", "phone_id": pid, "hourly_limit": 3, "daily_limit": 10}, headers=H))
step("create api key", r["ok"] and r["key"].startswith("sk_live_")); key = r["key"]
K = {"Authorization": "Bearer " + key}
step("api rejects bad key", c.post("/api/v1/sms/send", json={}, headers={"Authorization": "Bearer nope"}).status_code == 401)
r = c.post("/api/v1/sms/send", json={"to": "03149104112", "message": "hello"}, headers=K)
step("sms send", r.status_code == 200 and A.DRY_LOG[-1]["text"] == "hello")
r = c.post("/api/v1/otp/send", json={"to": "03149104112"}, headers=K)
code = A.DRY_LOG[-1]["text"].split("code is ")[1][:6]
step("otp send (code not in response)", r.status_code == 200 and code not in r.get_data(as_text=True))
step("otp wrong code", c.post("/api/v1/otp/verify", json={"to": "03149104112", "code": "000000" if code != "000000" else "111111"}, headers=K).status_code == 400)
step("otp right code", j(c.post("/api/v1/otp/verify", json={"to": "03149104112", "code": code}, headers=K))["verified"])
step("otp cannot be reused", c.post("/api/v1/otp/verify", json={"to": "03149104112", "code": code}, headers=K).status_code == 400)
step("3rd sms within key limit", c.post("/api/v1/sms/send", json={"to": "03001112222", "message": "x"}, headers=K).status_code == 200)
step("4th sms blocked by key hourly limit (3)", c.post("/api/v1/sms/send", json={"to": "03001113333", "message": "x"}, headers=K).status_code == 429)
step("usage", j(c.get("/api/v1/usage", headers=K))["hourly"]["used"] == 3)
r = j(c.post("/admin/send", json={"phone_id": pid, "to": "03149104112", "message": "direct chat"}, headers=H))
step("direct chat send", r["ok"] and A.DRY_LOG[-1]["text"] == "direct chat")
step("bad number rejected", c.post("/admin/send", json={"phone_id": pid, "to": "123", "message": "x"}, headers=H).status_code == 400)
step("phone delete blocked while key active", c.delete(f"/admin/phones/{pid}", headers=H).status_code == 400)
c.post(f"/admin/keys/{st['phones'] and A.one('SELECT id FROM api_keys')['id']}", json={"active": 0}, headers=H)
step("revoked key rejected", c.post("/api/v1/sms/send", json={"to": "03149104112", "message": "x"}, headers=K).status_code == 401)
step("guide has base url", "http://localhost" in c.get("/guide.md").get_data(as_text=True))
step("guide page", c.get("/guide").status_code == 200 and c.get("/").status_code == 200)
A.housekeeping()
print("\nSab theek!" if not fails else f"\n{fails} test fail")
sys.exit(1 if fails else 0)
