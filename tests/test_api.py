import os, sys, tempfile
os.environ["EDUSPHERE_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
import app as m
c = m.app.test_client()
def login(email, pw):
    r = c.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.json
    return {"Authorization": "Bearer " + r.json["token"]}
ADMIN = login("admin@edusphere.edu", "Admin@123")
TEACHER = login("teacher@edusphere.edu", "Teacher@123")
STUDENT = login("student@edusphere.edu", "Student@123")

def test_health_and_bad_login():
    assert c.get("/api/health").json["status"] == "ok"
    assert c.post("/api/auth/login", json={"email": "admin@edusphere.edu", "password": "wrong"}).status_code == 401
    assert c.get("/api/courses").status_code == 401

def test_rbac():
    assert c.post("/api/courses", json={"code": "X1", "title": "x"}, headers=STUDENT).status_code == 403
    assert c.get("/api/audit-logs", headers=STUDENT).json["total"] == 0
    assert c.get("/api/dashboard", headers=ADMIN).json["stats"]["students"] >= 12

def test_search_pagination_sort():
    d = c.get("/api/courses?search=CS&sort=code&dir=asc&page=1&per_page=2", headers=ADMIN).json
    assert d["total"] >= 3 and len(d["data"]) == 2 and d["pages"] >= 2

def test_admin_crud_and_validation():
    r = c.post("/api/departments", json={"name": "Mathematics", "code": "MATH", "faculty_id": 1}, headers=ADMIN)
    assert r.status_code == 201; did = r.json["data"]["id"]
    assert c.put(f"/api/departments/{did}", json={"head": "Dr. Test"}, headers=ADMIN).json["data"]["head"] == "Dr. Test"
    assert c.post("/api/departments", json={"name": "No code"}, headers=ADMIN).status_code == 422
    assert c.delete(f"/api/departments/{did}", headers=ADMIN).status_code == 200

def test_student_workflows():
    assert c.post("/api/courses/5/enroll", headers=STUDENT).status_code in (201, 409)
    assert c.post("/api/assignments/1/submit", json={"content": "report"}, headers=STUDENT).status_code == 200
    r = c.post("/api/quizzes/3/attempt", json={"answers": {}}, headers=STUDENT)
    assert r.status_code == 200 and r.json["total"] == 4
    assert c.post("/api/quizzes/3/attempt", json={"answers": {}}, headers=STUDENT).status_code == 409
    assert c.get("/api/my/progress", headers=STUDENT).json["data"]

def test_teacher_grading_attendance_pdf():
    subs = c.get("/api/submissions?per_page=5", headers=TEACHER).json["data"]
    assert subs
    assert c.post(f"/api/submissions/{subs[0]['id']}/grade", json={"marks": 90, "feedback": "Good"}, headers=TEACHER).status_code == 200
    r = c.post("/api/attendance/bulk", headers=TEACHER,
               json={"course_id": 1, "date": "2026-12-17", "records": [{"student_id": 5, "status": "present"}]})
    assert r.status_code == 200
    pdf = c.get("/api/certificates/1/pdf", headers=STUDENT)
    assert pdf.status_code == 200 and pdf.data[:4] == b"%PDF"
    assert c.get("/api/reports/export?format=csv", headers=ADMIN).status_code == 200
    assert c.get("/api/reports/export?format=pdf", headers=ADMIN).data[:4] == b"%PDF"

def test_code_review_hardening():
    # teacher cannot edit another teacher's course (course 4 belongs to teacher 3)
    assert c.put("/api/courses/4", json={"title": "Hijacked"}, headers=TEACHER).status_code == 403
    # teacher cannot add a lesson to another teacher's course
    assert c.post("/api/lessons", json={"course_id": 4, "title": "x"}, headers=TEACHER).status_code == 403
    # settings are admin-only; announcement audience is respected
    assert c.get("/api/settings", headers=STUDENT).json["total"] == 0
    titles = [a["title"] for a in c.get("/api/announcements?per_page=50", headers=STUDENT).json["data"]]
    assert "Faculty meeting Friday" not in titles
    # invalid pagination must not 500
    assert c.get("/api/courses?page=abc&per_page=xyz", headers=ADMIN).status_code == 200
    # a brand-new student is not enrolled anywhere: quiz + lesson access blocked
    r = c.post("/api/auth/register", json={"name": "New Kid", "email": "newkid@edusphere.edu", "password": "Student@123"})
    h = {"Authorization": "Bearer " + r.json["token"]}
    assert c.post("/api/quizzes/1/attempt", json={"answers": {}}, headers=h).status_code == 403
    assert c.get("/api/quizzes/1/questions", headers=h).status_code == 403
    assert c.post("/api/lessons/1/complete", json={"completed": True}, headers=h).status_code == 403
    # dangerous upload types are rejected
    import io
    r = c.post("/api/upload", data={"file": (io.BytesIO(b"<script>1</script>"), "evil.html")},
               content_type="multipart/form-data", headers=TEACHER)
    assert r.status_code == 422

def test_pwa_and_responsive_assets():
    import pathlib
    root = pathlib.Path(__file__).parent.parent
    manifest = (root / "frontend/public/manifest.webmanifest").read_text()
    assert '"display": "standalone"' in manifest and "icon-512" in manifest
    sw = (root / "frontend/public/sw.js").read_text()
    assert "/api/" in sw  # API explicitly excluded from caching
    css = (root / "frontend/src/styles.css").read_text()
    for bp in ("1100px", "860px", "700px", "480px"):
        assert bp in css, f"missing responsive breakpoint {bp}"
    assert "data-label" in (root / "frontend/src/App.jsx").read_text()

def test_transcript_gradebook_backup():
    r = c.get("/api/my/transcript.pdf", headers=STUDENT)
    assert r.status_code == 200 and r.data[:4] == b"%PDF"
    assert c.get("/api/my/transcript.pdf", headers=TEACHER).status_code == 403
    r = c.get("/api/reports/gradebook.csv", headers=TEACHER)
    assert r.status_code == 200 and b"course_code" in r.data
    assert c.get("/api/reports/gradebook.csv", headers=STUDENT).status_code == 403
    r = c.get("/api/admin/backup", headers=ADMIN)
    assert r.status_code == 200 and r.data[:15] == b"SQLite format 3"
    assert c.get("/api/admin/backup", headers=STUDENT).status_code == 403

def test_dark_mode_badge_and_deploy_configs():
    import pathlib
    root = pathlib.Path(__file__).parent.parent
    app = (root / "frontend/src/App.jsx").read_text()
    assert "edusphere_theme" in app and "badge" in app
    assert 'data-theme="dark"' in (root / "frontend/src/styles.css").read_text()
    for f in ("render.yaml", "docker-compose.yml", "backend/gunicorn.conf.py",
              ".github/workflows/ci.yml", "scripts/backup.py", "scripts/restore.py"):
        assert (root / f).exists(), f"missing {f}"
    # unread-notification filter used by the badge
    d = c.get("/api/notifications?is_read=0&per_page=1", headers=STUDENT).json
    assert "total" in d

def test_global_search_and_deadlines():
    d = c.get("/api/search?q=CS101", headers=STUDENT).json["results"]
    assert any(r["code"] == "CS101" for r in d["courses"])
    d = c.get("/api/search?q=database", headers=ADMIN).json["results"]
    assert d["courses"], "admin search should find Database Systems"
    # student search must not leak teacher-only announcements
    d = c.get("/api/search?q=Faculty", headers=STUDENT).json["results"]
    assert not any("Faculty meeting" in r["title"] for r in d["announcements"])
    dash = c.get("/api/dashboard", headers=STUDENT).json
    assert "upcoming" in dash and isinstance(dash["upcoming"], list)

def test_course_detail_and_csv_import():
    d = c.get("/api/courses/1/detail", headers=STUDENT).json
    assert d["course"]["code"] == "CS101" and d["enrolled"] and d["lessons"]
    assert d["students"] == []  # students don't see the class list
    d = c.get("/api/courses/1/detail", headers=TEACHER).json
    assert d["students"], "teacher sees enrolled students"
    # a new student can view course info but not its content before enrolling
    r = c.post("/api/auth/register", json={"name": "Guest Kid", "email": "guest@edusphere.edu", "password": "Student@123"})
    h = {"Authorization": "Bearer " + r.json["token"]}
    d = c.get("/api/courses/1/detail", headers=h).json
    assert d["course"]["code"] == "CS101" and not d["can_view_content"] and d["lessons"] == []
    import io
    csv_data = ("name,email,password,role,phone\n"
                "Imported One,imp1@edusphere.edu,Student@123,student,0300\n"
                "Dupe,student@edusphere.edu,Student@123,student,\n"
                "Bad Row,not-an-email,short,student,\n")
    r = c.post("/api/admin/import-users",
               data={"file": (io.BytesIO(csv_data.encode()), "users.csv")},
               content_type="multipart/form-data", headers=ADMIN)
    assert r.json["created"] == 1 and r.json["skipped"] == 2
    assert c.post("/api/auth/login", json={"email": "imp1@edusphere.edu", "password": "Student@123"}).status_code == 200
    r = c.post("/api/admin/import-users",
               data={"file": (io.BytesIO(csv_data.encode()), "users.csv")},
               content_type="multipart/form-data", headers=STUDENT)
    assert r.status_code == 403

def test_discussions():
    rows = c.get("/api/discussions", headers=STUDENT).json["data"]
    assert rows and any("Welcome to CS101" in r["title"] for r in rows)
    r = c.post("/api/discussions", json={"course_id": 1, "title": "Test thread",
                                         "body": "Hello class"}, headers=STUDENT)
    assert r.status_code == 201; did = r.json["data"]["id"]
    r = c.post(f"/api/discussions/{did}/replies", json={"body": "Welcome!"}, headers=TEACHER)
    assert r.status_code == 201
    d = c.get(f"/api/discussions/{did}", headers=STUDENT).json
    assert len(d["replies"]) == 1
    # a student not enrolled in course 7 cannot post in its forum
    r = c.post("/api/auth/register", json={"name": "Out Sider", "email": "outsider@edusphere.edu", "password": "Student@123"})
    h = {"Authorization": "Bearer " + r.json["token"]}
    assert c.post("/api/discussions", json={"course_id": 1, "title": "Sneaky", "body": "hi"},
                  headers=h).status_code == 403
    assert c.get(f"/api/discussions/{did}", headers=h).status_code == 403
    # author can delete own thread
    assert c.delete(f"/api/discussions/{did}", headers=STUDENT).status_code == 200

def test_private_messaging():
    convs = c.get("/api/messages/conversations", headers=STUDENT).json
    assert any(cv["name"] == "Dr. Ali Raza" for cv in convs["data"])
    r = c.post("/api/messages", json={"recipient_id": 2, "body": "Sir, one question about Week 2."},
               headers=STUDENT)
    assert r.status_code == 201
    thread = c.get("/api/messages/5", headers=TEACHER).json
    assert any("Week 2" in m["body"] for m in thread["data"])
    # opening the thread marks messages read
    convs = c.get("/api/messages/conversations", headers=TEACHER).json
    assert convs["unread_total"] == 0
    # privacy: a third user cannot see this thread (only own conversations exist)
    r = c.post("/api/auth/register", json={"name": "Nosy User", "email": "nosy@edusphere.edu", "password": "Student@123"})
    h = {"Authorization": "Bearer " + r.json["token"]}
    assert c.get("/api/messages/conversations", headers=h).json["data"] == []
    assert c.get("/api/messages/2", headers=h).json["data"] == []
    # validation
    assert c.post("/api/messages", json={"recipient_id": 5, "body": ""}, headers=STUDENT).status_code == 422
    assert c.post("/api/messages", json={"recipient_id": 5, "body": "to self"}, headers=STUDENT).status_code == 422

def test_calendar():
    # January 2027 contains seeded assignment (20th) and quiz (25th) deadlines
    d = c.get("/api/calendar?from=2027-01-01&to=2027-01-31", headers=STUDENT).json["data"]
    kinds = {e["kind"] for e in d}
    assert "class" in kinds and "assignment" in kinds and "quiz" in kinds
    assert any(e["date"] == "2027-01-20" and e["kind"] == "assignment" for e in d)
    # classes only on their timetable weekdays (Mon/Wed in seed)
    from datetime import date
    for e in d:
        if e["kind"] == "class":
            assert date.fromisoformat(e["date"]).weekday() in (0, 2)
    # invalid range params fall back safely instead of 500
    assert c.get("/api/calendar?from=banana&to=xyz", headers=ADMIN).status_code == 200

def test_gpa_and_at_risk():
    d = c.get("/api/my/academic-summary", headers=STUDENT).json
    assert d["gpa"] is not None and 0 <= d["gpa"] <= 4.0
    assert d["standing"] in ("Dean's List", "Good Standing", "Academic Probation")
    assert d["attendance_pct"] is not None and d["courses"]
    assert all("grade_points" in r for r in d["courses"])
    assert c.get("/api/my/academic-summary", headers=TEACHER).status_code == 403
    # create a clearly at-risk record, then check the teacher report finds it
    c.post("/api/grades", json={"student_id": 6, "course_id": 1, "component": "Final",
                                "marks": 20, "total": 100, "grade": "F"}, headers=TEACHER)
    risk = c.get("/api/reports/at-risk", headers=TEACHER).json["data"]
    assert any(r["student_id"] == 6 and "grade" in r["reasons"] for r in risk)
    assert c.get("/api/reports/at-risk", headers=STUDENT).status_code == 403

def test_version_and_upload_roundtrip():
    assert c.get("/api/health").json["version"] == "3.0.2"
    import io
    r = c.post("/api/upload", data={"file": (io.BytesIO(b"%PDF-fake"), "report.pdf")},
               content_type="multipart/form-data", headers=STUDENT)
    assert r.status_code == 200
    name = r.json["file_name"]
    r = c.post("/api/assignments/2/submit", json={"content": "", "file_name": name}, headers=STUDENT)
    assert r.status_code == 200
    r = c.get(f"/api/files/{name}")
    assert r.status_code == 200 and b"%PDF" in r.data
    # quiz timer is present in the frontend source
    import pathlib
    src = (pathlib.Path(__file__).parent.parent / "frontend/src/App.jsx").read_text()
    assert "Time remaining" in src and "submittedRef" in src

def test_timetable_and_attendance_exports():
    r = c.get("/api/my/timetable.pdf", headers=STUDENT)
    assert r.status_code == 200 and r.data[:4] == b"%PDF"
    r = c.get("/api/reports/attendance.csv", headers=TEACHER)
    assert r.status_code == 200 and b"attendance_pct" in r.data
    assert c.get("/api/reports/attendance.csv", headers=STUDENT).status_code == 403
    import pathlib
    assert (pathlib.Path(__file__).parent.parent / "docs/USER_GUIDE.md").exists()

def test_urdu_and_smoke_script():
    import pathlib
    root = pathlib.Path(__file__).parent.parent
    src = (root / "frontend/src/App.jsx").read_text()
    assert "اردو" in src and "edusphere_lang" in src and "'rtl'" in src
    assert (root / "scripts/smoke_test.py").exists()

def test_certificate_claim():
    # demo student: CS101 lessons completed in seed + passing grades
    r = c.post("/api/courses/1/certificate", json={}, headers=STUDENT)
    assert r.status_code in (200, 201) and r.json["certificate"]["code"].startswith("EDU-")
    # idempotent
    r2 = c.post("/api/courses/1/certificate", json={}, headers=STUDENT)
    assert r2.json["certificate"]["id"] == r.json["certificate"]["id"]
    # fresh student: not enrolled -> 403 ; enrolled but incomplete -> 400
    tok = c.post("/api/auth/register", json={"name": "Cert Tester",
                 "email": "cert@test.edu", "password": "Student@123"}).json["token"]
    H = {"Authorization": "Bearer " + tok}
    assert c.post("/api/courses/8/certificate", json={}, headers=H).status_code == 403
    c.post("/api/courses/6/enroll", json={}, headers=H)
    r = c.post("/api/courses/6/certificate", json={}, headers=H)
    assert r.status_code == 400 and "Not eligible" in r.json["error"]

def test_certificate_verification():
    r = c.get("/api/certificates/verify/EDU-DEMO2026")  # public, no auth
    assert r.status_code == 200 and r.json["valid"] is True and r.json["student"]
    assert "email" not in r.json  # no private data leaked
    r = c.get("/api/certificates/verify/edu-demo2026")  # case-insensitive
    assert r.json["valid"] is True
    r = c.get("/api/certificates/verify/FAKE-123")
    assert r.status_code == 404 and r.json["valid"] is False

def test_achievements():
    d = c.get("/api/my/achievements", headers=STUDENT).json
    assert d["total"] == 10 and 0 <= d["earned"] <= 10
    names = {b["name"]: b for b in d["data"]}
    assert names["First Steps"]["earned"] is True       # demo student is enrolled
    assert names["Certificate Earner"]["earned"] is True  # seeded demo certificate
    assert c.get("/api/my/achievements", headers=TEACHER).status_code == 403

def test_course_reviews():
    d = c.get("/api/courses/1/reviews", headers=STUDENT).json
    assert d["count"] >= 2 and d["average"] >= 4  # seeded reviews
    r = c.post("/api/courses/1/reviews", json={"rating": 5, "comment": "Loved it"}, headers=STUDENT)
    assert r.status_code == 200
    d = c.get("/api/courses/1/reviews", headers=STUDENT).json
    assert d["my_review"]["rating"] == 5
    # update in place, no duplicate
    c.post("/api/courses/1/reviews", json={"rating": 4, "comment": "Good"}, headers=STUDENT)
    d2 = c.get("/api/courses/1/reviews", headers=STUDENT).json
    assert d2["count"] == d["count"] and d2["my_review"]["rating"] == 4
    assert c.post("/api/courses/1/reviews", json={"rating": 9}, headers=STUDENT).status_code == 400
    tok = c.post("/api/auth/register", json={"name": "Rev Tester", "email": "rev@test.edu",
                 "password": "Student@123"}).json["token"]
    assert c.post("/api/courses/1/reviews", json={"rating": 5},
                  headers={"Authorization": "Bearer " + tok}).status_code == 403

def test_personal_tasks():
    r = c.post("/api/my/tasks", json={"title": "Revise CS201 notes", "due_date": "2027-01-15"},
               headers=STUDENT)
    assert r.status_code == 201
    tid = r.json["id"]
    d = c.get("/api/my/tasks", headers=STUDENT).json
    assert any(t["id"] == tid and not t["done"] for t in d["data"]) and d["open"] >= 1
    c.put(f"/api/my/tasks/{tid}", json={"done": True}, headers=STUDENT)
    d = c.get("/api/my/tasks", headers=STUDENT).json
    assert [t for t in d["data"] if t["id"] == tid][0]["done"] == 1
    # private: teacher cannot see or delete the student's task
    assert all(t["id"] != tid for t in c.get("/api/my/tasks", headers=TEACHER).json["data"])
    assert c.delete(f"/api/my/tasks/{tid}", headers=TEACHER).status_code == 404
    assert c.post("/api/my/tasks", json={"title": " "}, headers=STUDENT).status_code == 400
    assert c.delete(f"/api/my/tasks/{tid}", headers=STUDENT).status_code == 200

def test_deadline_reminders():
    from datetime import date, timedelta
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    c.post("/api/assignments", json={"course_id": 1, "title": "Reminder Test Assignment",
           "description": "x", "due_date": tomorrow, "max_marks": 10}, headers=TEACHER)
    c.get("/api/dashboard", headers=STUDENT)  # triggers reminder generation
    notes = c.get("/api/notifications?per_page=100", headers=STUDENT).json["data"]
    hits = [n for n in notes if "Reminder Test Assignment" in (n["body"] or "")]
    assert len(hits) == 1 and "due tomorrow" in hits[0]["title"]
    c.get("/api/dashboard", headers=STUDENT)  # again: no duplicate
    notes = c.get("/api/notifications?per_page=100", headers=STUDENT).json["data"]
    assert len([n for n in notes if "Reminder Test Assignment" in (n["body"] or "")]) == 1

def test_presentation_and_shortcuts():
    import pathlib
    root = pathlib.Path(__file__).parent.parent
    doc = (root / "docs/PRESENTATION.md").read_text()
    assert "demo script" in doc.lower() and "EDU-DEMO2026" in doc
    src = (root / "frontend/src/App.jsx").read_text()
    assert "Keyboard shortcuts" in src and "'/': 'search'" in src

def test_data_export():
    r = c.get("/api/my/export.json", headers=STUDENT)
    assert r.status_code == 200
    d = r.get_json()
    assert d["profile"]["email"] == "student@edusphere.edu"
    assert d["enrollments"] and d["grades"] and d["certificates"]
    assert b"password" not in r.data.lower() or b"password_hash" not in r.data.lower()
    assert c.get("/api/my/export.json").status_code == 401

def test_leaderboard():
    d = c.get("/api/leaderboard", headers=STUDENT).json
    assert d["data"] and d["total_students"] >= 12
    points = [r["points"] for r in d["data"]]
    assert points == sorted(points, reverse=True)
    assert d["your_rank"] is not None
    assert all("email" not in r for r in d["data"])
    assert c.get("/api/leaderboard").status_code == 401

def test_system_status():
    d = c.get("/api/admin/system", headers=ADMIN).json
    assert d["version"] == "3.0.2" and d["database_bytes"] > 0
    assert d["counts"]["users"] >= 16 and d["counts"]["courses"] >= 8
    assert isinstance(d["secret_is_default"], bool)
    assert c.get("/api/admin/system", headers=STUDENT).status_code == 403
    assert c.get("/api/admin/system", headers=TEACHER).status_code == 403

def test_lesson_notes():
    r = c.put("/api/lessons/1/notes", json={"note": "Variables store values."}, headers=STUDENT)
    assert r.status_code == 200
    assert c.get("/api/lessons/1/notes", headers=STUDENT).json["note"] == "Variables store values."
    # private: another student sees their own (empty) note, teacher blocked
    tok = c.post("/api/auth/login", json={"email": "student2@edusphere.edu",
                 "password": "Student@123"}).json["token"]
    assert c.get("/api/lessons/1/notes",
                 headers={"Authorization": "Bearer " + tok}).json["note"] == ""
    assert c.put("/api/lessons/1/notes", json={"note": "x"}, headers=TEACHER).status_code == 403
    assert c.put("/api/lessons/9999/notes", json={"note": "x"}, headers=STUDENT).status_code == 404

def test_bookmarks():
    r = c.post("/api/courses/3/bookmark", json={}, headers=STUDENT)
    assert r.json["bookmarked"] is True
    rows = c.get("/api/my/bookmarks", headers=STUDENT).json["data"]
    assert any(x["id"] == 3 for x in rows)
    r = c.post("/api/courses/3/bookmark", json={}, headers=STUDENT)
    assert r.json["bookmarked"] is False
    assert all(x["id"] != 3 for x in c.get("/api/my/bookmarks", headers=STUDENT).json["data"])
    assert c.post("/api/courses/9999/bookmark", json={}, headers=STUDENT).status_code == 404
    assert c.get("/api/my/bookmarks").status_code == 401

def test_help_page():
    import pathlib
    src = (pathlib.Path(__file__).parent.parent / "frontend/src/App.jsx").read_text()
    assert "function HelpPage" in src and "['help','Help']" in src and "مدد" in src
    assert src.count("['help','Help']") == 3  # all three roles

def test_text_size_setting():
    import pathlib
    src = (pathlib.Path(__file__).parent.parent / "frontend/src/App.jsx").read_text()
    assert "edusphere_font" in src and "Increase text size" in src and "Decrease text size" in src

def test_offline_banner():
    import pathlib
    src = (pathlib.Path(__file__).parent.parent / "frontend/src/App.jsx").read_text()
    assert "You are offline" in src and "Back online" in src and "addEventListener('offline'" in src

def test_study_streak():
    r = c.get("/api/my/achievements", headers=STUDENT)
    assert r.status_code == 200
    assert r.json["streak_days"] >= 1 and r.json["active_days"] >= 1
    c.post("/api/lessons/2/complete", json={"completed": True}, headers=STUDENT)
    assert c.get("/api/my/achievements", headers=STUDENT).json["streak_days"] >= 1

def test_leaderboard_opt_out():
    me = c.get("/api/auth/me", headers=STUDENT).json["user"]
    r = c.put("/api/auth/me", json={**me, "leaderboard_opt_out": 1}, headers=STUDENT)
    assert r.json["user"]["leaderboard_opt_out"] == 1
    board = c.get("/api/leaderboard", headers=STUDENT).json
    assert board["opted_out"] is True and board["your_rank"] is None
    assert all(not row["is_you"] for row in board["data"])
    # restore visibility for other tests/users
    c.put("/api/auth/me", json={**me, "leaderboard_opt_out": 0}, headers=STUDENT)
    assert c.get("/api/leaderboard", headers=STUDENT).json["opted_out"] is False

def test_pinned_announcements():
    r = c.post("/api/announcements", json={"title": "Pinned notice", "body": "Important",
               "audience": "all", "pinned": 1}, headers=ADMIN)
    assert r.status_code == 201 and r.json["data"]["pinned"] == 1
    dash = c.get("/api/dashboard", headers=STUDENT).json
    assert dash["announcements"][0]["title"] == "Pinned notice"
    assert dash["announcements"][0]["pinned"] == 1
    # students cannot pin/create announcements
    assert c.post("/api/announcements", json={"title": "x", "pinned": 1},
                  headers=STUDENT).status_code == 403

def test_recently_viewed():
    import pathlib
    src = (pathlib.Path(__file__).parent.parent / "frontend/src/App.jsx").read_text()
    assert "edusphere_recent" in src and "Recently viewed" in src and "RecentCourses" in src

def test_dashboard_greeting():
    import pathlib
    src = (pathlib.Path(__file__).parent.parent / "frontend/src/App.jsx").read_text()
    assert "Good morning" in src and "صبح بخیر" in src and "toLocaleDateString" in src

def test_avatar_initials():
    import pathlib
    root = pathlib.Path(__file__).parent.parent
    src = (root / "frontend/src/App.jsx").read_text()
    css = (root / "frontend/src/styles.css").read_text()
    assert 'className="avatar"' in src and ".avatar{" in css
    assert "#dc2626" in src and "#059669" in src  # role colours

def test_app_footer():
    import pathlib
    src = (pathlib.Path(__file__).parent.parent / "frontend/src/App.jsx").read_text()
    assert "EduSphere University LMS{version" in src and "/api/health" in src
    assert c.get("/api/health").json["version"] == "3.0.2"

def test_back_to_top():
    import pathlib
    root = pathlib.Path(__file__).parent.parent
    src = (root / "frontend/src/App.jsx").read_text()
    css = (root / "frontend/src/styles.css").read_text()
    assert "Back to top" in src and "scrollY > 600" in src and ".to-top{" in css

def test_deployment_security_hardening():
    import pathlib
    root = pathlib.Path(__file__).parent.parent
    src = (root / "backend/app.py").read_text()
    r = c.get("/api/health")
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert "camera=()" in r.headers.get("Permissions-Policy", "")
    # CORS is opt-in now: no wildcard header by default
    assert r.headers.get("Access-Control-Allow-Origin") is None
    assert "EDUSPHERE_CORS_ORIGIN" in src and "ProxyFix" in src
    assert "EDUSPHERE_UPLOADS" in src and "EDUSPHERE_ADMIN_PASSWORD" in src
    assert (root / "render.yaml").exists() and (root / "Dockerfile").exists()

def test_stability_health_and_logging():
    import pathlib
    root = pathlib.Path(__file__).parent.parent
    src = (root / "backend/app.py").read_text()
    r = c.get("/api/health")
    body = r.get_json()
    assert r.status_code == 200 and body["database"] == "ok"
    assert isinstance(body["uptime_seconds"], int)
    assert "busy_timeout" in src and "journal_mode=WAL" in src
    assert "errorhandler(500)" in src and "log.exception" in src
    gun = (root / "backend/gunicorn.conf.py").read_text()
    assert "graceful_timeout" in gun and "max_requests" in gun and "0.0.0.0" in gun
