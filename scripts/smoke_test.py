#!/usr/bin/env python3
"""One-command health check against a running EduSphere server.

Usage:  python scripts/smoke_test.py [base_url]   (default http://127.0.0.1:5000)
Checks health, all three demo logins, dashboards, search, calendar and GPA.
"""
import json, sys, urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000").rstrip("/")

def call(path, token=None, body=None):
    req = urllib.request.Request(BASE + path,
        data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json",
                 **({"Authorization": "Bearer " + token} if token else {})},
        method="POST" if body else "GET")
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status, json.loads(r.read() or b"{}")

checks = []
def check(name, fn):
    try:
        fn(); checks.append((name, True, ""))
    except Exception as e:  # noqa: BLE001
        checks.append((name, False, str(e)))

check("health endpoint", lambda: (_ for _ in ()).throw(AssertionError("bad status"))
      if call("/api/health")[1].get("status") != "ok" else None)
tokens = {}
for role, email, pw in [("admin", "admin@edusphere.edu", "Admin@123"),
                        ("teacher", "teacher@edusphere.edu", "Teacher@123"),
                        ("student", "student@edusphere.edu", "Student@123")]:
    def login(role=role, email=email, pw=pw):
        _, d = call("/api/auth/login", body={"email": email, "password": pw})
        tokens[role] = d["token"]
    check(f"{role} login", login)
    check(f"{role} dashboard", lambda role=role: call("/api/dashboard", tokens[role]))
check("global search", lambda: call("/api/search?q=programming", tokens["student"]))
check("calendar", lambda: call("/api/calendar", tokens["student"]))
check("student GPA", lambda: call("/api/my/academic-summary", tokens["student"]))
check("achievements", lambda: call("/api/my/achievements", tokens["student"]))
check("course reviews", lambda: call("/api/courses/1/reviews", tokens["student"]))
check("personal tasks", lambda: call("/api/my/tasks", tokens["student"]))
check("leaderboard", lambda: call("/api/leaderboard", tokens["student"]))
check("data export", lambda: call("/api/my/export.json", tokens["student"]))
check("admin system status", lambda: call("/api/admin/system", tokens["admin"]))
check("bookmarks", lambda: call("/api/my/bookmarks", tokens["student"]))
check("lesson notes", lambda: call("/api/lessons/1/notes", tokens["student"]))
check("messages", lambda: call("/api/messages/conversations", tokens["teacher"]))

failed = 0
for name, ok, err in checks:
    print(("PASS" if ok else "FAIL"), name, err)
    failed += not ok
print(f"\n{len(checks) - failed}/{len(checks)} checks passed against {BASE}")
sys.exit(1 if failed else 0)
