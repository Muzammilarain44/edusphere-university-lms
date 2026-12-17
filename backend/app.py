"""
EduSphere — University Learning Management System
Flask REST API + SQLite. No paid services. Auth: HMAC-signed tokens (stdlib),
passwords hashed with Werkzeug (PBKDF2). RBAC enforced server-side on every route.
Run:  pip install -r requirements.txt && python app.py   -> http://localhost:5000
"""
import os, sqlite3, json, hmac, hashlib, base64, time, csv, io, re, uuid, logging, sys
from functools import wraps
from datetime import datetime, date, timedelta, timezone
from flask import Flask, request, jsonify, g, send_from_directory, Response, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("EDUSPHERE_DB", os.path.join(BASE, "edusphere.db"))
UPLOAD_DIR = os.environ.get("EDUSPHERE_UPLOADS", os.path.join(BASE, "uploads"))
# Persistent-disk deployments (e.g. EDUSPHERE_DB=/var/data/edusphere.db,
# EDUSPHERE_UPLOADS=/var/data/uploads) may point at folders that do not
# exist yet on first boot — create them instead of crashing.
os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)
SECRET = os.environ.get("EDUSPHERE_SECRET", "dev-secret-change-in-production")
app = Flask(__name__, static_folder=os.path.join(BASE, "static"), static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
# Log to stderr so the host (Render/Docker) captures startup + error logs.
logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("edusphere")
STARTED_AT = time.time()
from werkzeug.middleware.proxy_fix import ProxyFix
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
# CORS: the shipped frontend is same-origin, so cross-origin API access is
# opt-in. Set EDUSPHERE_CORS_ORIGIN to a specific origin (or * for a fully
# public read/demo API) only if another website must call this API.
CORS_ORIGIN = os.environ.get("EDUSPHERE_CORS_ORIGIN", "").strip()

# ---------------------------------------------------------------- DB helpers
def connect_db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")   # wait instead of "database is locked"
    conn.execute("PRAGMA journal_mode=WAL")     # readers don't block the writer
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn
def db():
    if "db" not in g:
        g.db = connect_db()
    return g.db
@app.after_request
def cross_device_headers(resp):
    """One central backend for every device/browser: CORS for API clients on
    other origins (auth is a Bearer token, not cookies), security headers,
    and long caching for the hashed static assets."""
    if CORS_ORIGIN and request.path.startswith("/api/"):
        resp.headers["Access-Control-Allow-Origin"] = CORS_ORIGIN
        resp.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
        resp.headers["Vary"] = "Origin"
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.is_secure:  # behind the host's HTTPS (ProxyFix above)
        resp.headers.setdefault("Strict-Transport-Security",
                                "max-age=31536000; includeSubDomains")
    if "/assets/" in request.path:
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    if request.path in ("/sw.js", "/manifest.webmanifest", "/"):
        resp.headers["Cache-Control"] = "no-cache"  # always pick up new app versions
    return resp
@app.route("/api/<path:_any>", methods=["OPTIONS"])
def api_preflight(_any):
    return Response(status=204)

@app.teardown_appcontext
def close_db(_=None):
    d = g.pop("db", None)
    if d: d.close()
def q(sql, args=()): return [dict(r) for r in db().execute(sql, args).fetchall()]
def one(sql, args=()):
    r = db().execute(sql, args).fetchone(); return dict(r) if r else None
def run(sql, args=()):
    cur = db().execute(sql, args); db().commit(); return cur.lastrowid
def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds") + "Z"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
 password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN('admin','teacher','student')),
 department_id INTEGER REFERENCES departments(id), program_id INTEGER REFERENCES programs(id),
 semester_id INTEGER REFERENCES semesters(id), phone TEXT DEFAULT '', avatar TEXT DEFAULT '',
 status TEXT DEFAULT 'active', leaderboard_opt_out INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS faculties(id INTEGER PRIMARY KEY, name TEXT NOT NULL, code TEXT UNIQUE NOT NULL, dean TEXT DEFAULT '', description TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY, name TEXT NOT NULL, code TEXT UNIQUE NOT NULL,
 faculty_id INTEGER REFERENCES faculties(id), head TEXT DEFAULT '', description TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS programs(id INTEGER PRIMARY KEY, name TEXT NOT NULL, code TEXT UNIQUE NOT NULL,
 department_id INTEGER REFERENCES departments(id), degree TEXT DEFAULT 'BS', duration_years INTEGER DEFAULT 4, total_credits INTEGER DEFAULT 130);
CREATE TABLE IF NOT EXISTS academic_sessions(id INTEGER PRIMARY KEY, name TEXT NOT NULL, start_date TEXT, end_date TEXT, is_current INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS semesters(id INTEGER PRIMARY KEY, name TEXT NOT NULL, number INTEGER, session_id INTEGER REFERENCES academic_sessions(id), start_date TEXT, end_date TEXT);
CREATE TABLE IF NOT EXISTS courses(id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
 description TEXT DEFAULT '', credit_hours INTEGER DEFAULT 3, department_id INTEGER REFERENCES departments(id),
 program_id INTEGER REFERENCES programs(id), semester_id INTEGER REFERENCES semesters(id),
 teacher_id INTEGER REFERENCES users(id), prerequisite_id INTEGER REFERENCES courses(id),
 session_id INTEGER REFERENCES academic_sessions(id), capacity INTEGER DEFAULT 60, status TEXT DEFAULT 'active',
 schedule TEXT DEFAULT '', room TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS enrollments(id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES users(id),
 course_id INTEGER REFERENCES courses(id), status TEXT DEFAULT 'enrolled', enrolled_at TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(student_id,course_id));
CREATE TABLE IF NOT EXISTS lessons(id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id),
 title TEXT NOT NULL, content TEXT DEFAULT '', video_url TEXT DEFAULT '', sort_order INTEGER DEFAULT 1, duration_mins INTEGER DEFAULT 45);
CREATE TABLE IF NOT EXISTS resources(id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id),
 lesson_id INTEGER REFERENCES lessons(id), title TEXT NOT NULL, type TEXT DEFAULT 'pdf', url TEXT DEFAULT '', file_name TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS assignments(id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id),
 title TEXT NOT NULL, description TEXT DEFAULT '', due_date TEXT, max_marks INTEGER DEFAULT 100, created_by INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS submissions(id INTEGER PRIMARY KEY, assignment_id INTEGER REFERENCES assignments(id),
 student_id INTEGER REFERENCES users(id), content TEXT DEFAULT '', file_name TEXT DEFAULT '',
 submitted_at TEXT DEFAULT CURRENT_TIMESTAMP, marks REAL, feedback TEXT DEFAULT '', status TEXT DEFAULT 'submitted',
 UNIQUE(assignment_id,student_id));
CREATE TABLE IF NOT EXISTS question_bank(id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id),
 question TEXT NOT NULL, option_a TEXT, option_b TEXT, option_c TEXT, option_d TEXT,
 correct TEXT NOT NULL CHECK(correct IN('A','B','C','D')), marks INTEGER DEFAULT 1, difficulty TEXT DEFAULT 'medium');
CREATE TABLE IF NOT EXISTS quizzes(id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id),
 title TEXT NOT NULL, description TEXT DEFAULT '', duration_mins INTEGER DEFAULT 30, total_marks INTEGER DEFAULT 10,
 due_date TEXT, created_by INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS quiz_questions(id INTEGER PRIMARY KEY, quiz_id INTEGER REFERENCES quizzes(id), question_id INTEGER REFERENCES question_bank(id), UNIQUE(quiz_id,question_id));
CREATE TABLE IF NOT EXISTS quiz_attempts(id INTEGER PRIMARY KEY, quiz_id INTEGER REFERENCES quizzes(id),
 student_id INTEGER REFERENCES users(id), answers TEXT DEFAULT '{}', score REAL DEFAULT 0, total REAL DEFAULT 0,
 attempted_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(quiz_id,student_id));
CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id),
 student_id INTEGER REFERENCES users(id), date TEXT NOT NULL, status TEXT DEFAULT 'present' CHECK(status IN('present','absent','late')),
 UNIQUE(course_id,student_id,date));
CREATE TABLE IF NOT EXISTS grades(id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES users(id),
 course_id INTEGER REFERENCES courses(id), component TEXT DEFAULT 'Final', marks REAL, total REAL DEFAULT 100,
 grade TEXT DEFAULT '', remarks TEXT DEFAULT '', UNIQUE(student_id,course_id,component));
CREATE TABLE IF NOT EXISTS announcements(id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT DEFAULT '',
 audience TEXT DEFAULT 'all', course_id INTEGER REFERENCES courses(id), created_by INTEGER REFERENCES users(id), pinned INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id),
 title TEXT NOT NULL, body TEXT DEFAULT '', is_read INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS timetable(id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id),
 day TEXT NOT NULL, start_time TEXT, end_time TEXT, room TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS certificates(id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES users(id),
 course_id INTEGER REFERENCES courses(id), title TEXT NOT NULL, issued_at TEXT DEFAULT CURRENT_TIMESTAMP, code TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS course_reviews(id INTEGER PRIMARY KEY,
 course_id INTEGER REFERENCES courses(id), student_id INTEGER REFERENCES users(id),
 rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5), comment TEXT DEFAULT '',
 created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(course_id, student_id));
CREATE TABLE IF NOT EXISTS personal_tasks(id INTEGER PRIMARY KEY,
 user_id INTEGER REFERENCES users(id), title TEXT NOT NULL, due_date TEXT,
 done INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS lesson_notes(id INTEGER PRIMARY KEY,
 lesson_id INTEGER REFERENCES lessons(id), student_id INTEGER REFERENCES users(id),
 note TEXT DEFAULT '', updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(lesson_id, student_id));
CREATE TABLE IF NOT EXISTS bookmarks(id INTEGER PRIMARY KEY,
 user_id INTEGER REFERENCES users(id), course_id INTEGER REFERENCES courses(id),
 created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(user_id, course_id));
CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, value TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY, user_id INTEGER, action TEXT, entity TEXT, entity_id INTEGER, details TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS discussions(id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id),
 author_id INTEGER REFERENCES users(id), title TEXT NOT NULL, body TEXT DEFAULT '',
 created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS discussion_replies(id INTEGER PRIMARY KEY,
 discussion_id INTEGER REFERENCES discussions(id) ON DELETE CASCADE,
 author_id INTEGER REFERENCES users(id), body TEXT NOT NULL,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,
 sender_id INTEGER REFERENCES users(id), recipient_id INTEGER REFERENCES users(id),
 body TEXT NOT NULL, is_read INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS lesson_progress(id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES users(id),
 lesson_id INTEGER REFERENCES lessons(id), completed INTEGER DEFAULT 0, completed_at TEXT, UNIQUE(student_id,lesson_id));
"""

def audit(action, entity, entity_id=None, details=""):
    try: run("INSERT INTO audit_logs(user_id,action,entity,entity_id,details) VALUES(?,?,?,?,?)",
             (getattr(g, "user", {}).get("id") if hasattr(g, "user") else None, action, entity, entity_id, details))
    except Exception: pass
def notify(user_ids, title, body=""):
    for uid in set(user_ids):
        run("INSERT INTO notifications(user_id,title,body) VALUES(?,?,?)", (uid, title, body))

# ---------------------------------------------------------------- Auth
def make_token(user):
    payload = base64.urlsafe_b64encode(json.dumps(
        {"id": user["id"], "role": user["role"], "exp": int(time.time()) + 7*86400}).encode()).decode().rstrip("=")
    sig = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"
def parse_token(tok):
    try:
        payload, sig = tok.rsplit(".", 1)
        if not hmac.compare_digest(sig, hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()): return None
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        return data if data["exp"] > time.time() else None
    except Exception: return None
def auth(*roles):
    def deco(fn):
        @wraps(fn)
        def wrap(*a, **kw):
            tok = (request.headers.get("Authorization", "")).replace("Bearer ", "")
            data = parse_token(tok)
            if not data: return jsonify(error="Authentication required"), 401
            user = one("SELECT * FROM users WHERE id=? AND status='active'", (data["id"],))
            if not user: return jsonify(error="User not found or inactive"), 401
            if roles and user["role"] not in roles: return jsonify(error="Forbidden for your role"), 403
            g.user = user; return fn(*a, **kw)
        return wrap
    return deco
def public(u): return {k: v for k, v in u.items() if k != "password_hash"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_login_fails = {}  # (email, ip) -> [timestamps]; simple in-memory throttle
def login_throttled(email):
    key=(email, request.remote_addr or "?"); cutoff=time.time()-600
    _login_fails[key]=[t for t in _login_fails.get(key,[]) if t>cutoff]
    return len(_login_fails[key])>=10
def login_failed(email):
    _login_fails.setdefault((email, request.remote_addr or "?"),[]).append(time.time())

@app.post("/api/auth/login")
def login():
    d = request.get_json(force=True, silent=True) or {}
    if not EMAIL_RE.match(d.get("email", "")) or not d.get("password"):
        return jsonify(error="Valid email and password are required"), 422
    email = d["email"].lower().strip()
    if login_throttled(email):
        return jsonify(error="Too many failed attempts. Wait 10 minutes and try again."), 429
    u = one("SELECT * FROM users WHERE email=?", (email,))
    if not u or not check_password_hash(u["password_hash"], d["password"]):
        login_failed(email)
        return jsonify(error="Invalid email or password"), 401
    _login_fails.pop((email, request.remote_addr or "?"), None)
    if u["status"] != "active": return jsonify(error="Account is inactive"), 403
    g.user = u; audit("login", "users", u["id"])
    return jsonify(token=make_token(u), user=public(u))

@app.post("/api/auth/register")
def register():
    d = request.get_json(force=True, silent=True) or {}
    if len(d.get("name", "")) < 2 or not EMAIL_RE.match(d.get("email", "")) or len(d.get("password", "")) < 8:
        return jsonify(error="Name, valid email and a password of 8+ characters are required"), 422
    if one("SELECT id FROM users WHERE email=?", (d["email"].lower(),)):
        return jsonify(error="Email already registered"), 409
    try:
        uid = run("INSERT INTO users(name,email,password_hash,role,department_id,program_id,semester_id) VALUES(?,?,?,'student',?,?,?)",
                  (d["name"].strip(), d["email"].lower().strip(), generate_password_hash(d["password"]),
                   d.get("department_id"), d.get("program_id"), d.get("semester_id")))
    except sqlite3.IntegrityError:
        return jsonify(error="Invalid department/program/semester selection"), 422
    u = one("SELECT * FROM users WHERE id=?", (uid,))
    return jsonify(token=make_token(u), user=public(u)), 201

@app.get("/api/auth/me")
@auth()
def me(): return jsonify(user=public(g.user))
@app.put("/api/auth/me")
@auth()
def update_me():
    d = request.get_json(force=True, silent=True) or {}
    if d.get("email") and not EMAIL_RE.match(d["email"]): return jsonify(error="Invalid email"), 422
    try:
        run("UPDATE users SET name=?,email=?,phone=?,leaderboard_opt_out=? WHERE id=?",
            (d.get("name", g.user["name"]), (d.get("email") or g.user["email"]).lower(),
             d.get("phone", g.user["phone"]),
             int(bool(d["leaderboard_opt_out"])) if "leaderboard_opt_out" in d
             else (g.user.get("leaderboard_opt_out") or 0), g.user["id"]))
    except sqlite3.IntegrityError:
        return jsonify(error="That email is already in use"), 409
    return jsonify(user=public(one("SELECT * FROM users WHERE id=?", (g.user["id"],))))
@app.post("/api/auth/change-password")
@auth()
def change_pw():
    d = request.get_json(force=True, silent=True) or {}
    if not check_password_hash(g.user["password_hash"], d.get("current", "")):
        return jsonify(error="Current password is incorrect"), 422
    if len(d.get("new", "")) < 8: return jsonify(error="New password must be 8+ characters"), 422
    run("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(d["new"]), g.user["id"]))
    return jsonify(message="Password updated")

# ---------------------------------------------------------------- Generic CRUD
# resource -> (table, writable fields, roles allowed to write, searchable cols)
RES = {
 "users": ("users", ["name","email","role","department_id","program_id","semester_id","phone","status"], ["admin"], ["name","email","role"]),
 "faculties": ("faculties", ["name","code","dean","description"], ["admin"], ["name","code"]),
 "departments": ("departments", ["name","code","faculty_id","head","description"], ["admin"], ["name","code"]),
 "programs": ("programs", ["name","code","department_id","degree","duration_years","total_credits"], ["admin"], ["name","code"]),
 "sessions": ("academic_sessions", ["name","start_date","end_date","is_current"], ["admin"], ["name"]),
 "semesters": ("semesters", ["name","number","session_id","start_date","end_date"], ["admin"], ["name"]),
 "courses": ("courses", ["code","title","description","credit_hours","department_id","program_id","semester_id","teacher_id","prerequisite_id","session_id","capacity","status","schedule","room"], ["admin","teacher"], ["code","title"]),
 "enrollments": ("enrollments", ["student_id","course_id","status"], ["admin"], ["status"]),
 "lessons": ("lessons", ["course_id","title","content","video_url","sort_order","duration_mins"], ["admin","teacher"], ["title"]),
 "resources": ("resources", ["course_id","lesson_id","title","type","url","file_name"], ["admin","teacher"], ["title","type"]),
 "assignments": ("assignments", ["course_id","title","description","due_date","max_marks"], ["admin","teacher"], ["title"]),
 "submissions": ("submissions", ["assignment_id","student_id","content","file_name","marks","feedback","status"], ["admin","teacher","student"], ["status"]),
 "question-bank": ("question_bank", ["course_id","question","option_a","option_b","option_c","option_d","correct","marks","difficulty"], ["admin","teacher"], ["question"]),
 "quizzes": ("quizzes", ["course_id","title","description","duration_mins","total_marks","due_date"], ["admin","teacher"], ["title"]),
 "quiz-attempts": ("quiz_attempts", ["quiz_id","student_id","score","total"], ["admin"], []),
 "attendance": ("attendance", ["course_id","student_id","date","status"], ["admin","teacher"], ["status","date"]),
 "grades": ("grades", ["student_id","course_id","component","marks","total","grade","remarks"], ["admin","teacher"], ["component","grade"]),
 "announcements": ("announcements", ["title","body","audience","course_id","pinned"], ["admin","teacher"], ["title","body"]),
 "notifications": ("notifications", ["user_id","title","body","is_read"], ["admin"], ["title"]),
 "timetable": ("timetable", ["course_id","day","start_time","end_time","room"], ["admin","teacher"], ["day","room"]),
 "certificates": ("certificates", ["student_id","course_id","title"], ["admin","teacher"], ["title","code"]),
 "settings": ("settings", ["key","value"], ["admin"], ["key"]),
 "audit-logs": ("audit_logs", [], [], ["action","entity"]),
}
JOINS = {  # enrich list rows with readable names
 "users": ("LEFT JOIN departments d ON d.id=t.department_id", ", d.name AS department_name"),
 "departments": ("LEFT JOIN faculties f ON f.id=t.faculty_id", ", f.name AS faculty_name"),
 "programs": ("LEFT JOIN departments d ON d.id=t.department_id", ", d.name AS department_name"),
 "semesters": ("LEFT JOIN academic_sessions s ON s.id=t.session_id", ", s.name AS session_name"),
 "courses": ("LEFT JOIN users u ON u.id=t.teacher_id LEFT JOIN departments d ON d.id=t.department_id LEFT JOIN semesters sem ON sem.id=t.semester_id LEFT JOIN courses p ON p.id=t.prerequisite_id",
             ", u.name AS teacher_name, d.name AS department_name, sem.name AS semester_name, p.code AS prerequisite_code, (SELECT COUNT(*) FROM enrollments e WHERE e.course_id=t.id) AS enrolled_count"),
 "enrollments": ("LEFT JOIN users u ON u.id=t.student_id LEFT JOIN courses c ON c.id=t.course_id", ", u.name AS student_name, c.title AS course_title, c.code AS course_code"),
 "lessons": ("LEFT JOIN courses c ON c.id=t.course_id", ", c.title AS course_title, c.code AS course_code"),
 "resources": ("LEFT JOIN courses c ON c.id=t.course_id", ", c.title AS course_title"),
 "assignments": ("LEFT JOIN courses c ON c.id=t.course_id", ", c.title AS course_title, c.code AS course_code, (SELECT COUNT(*) FROM submissions s WHERE s.assignment_id=t.id) AS submission_count"),
 "submissions": ("LEFT JOIN users u ON u.id=t.student_id LEFT JOIN assignments a ON a.id=t.assignment_id LEFT JOIN courses c ON c.id=a.course_id",
                 ", u.name AS student_name, a.title AS assignment_title, a.max_marks, c.title AS course_title, c.teacher_id"),
 "question-bank": ("LEFT JOIN courses c ON c.id=t.course_id", ", c.title AS course_title"),
 "quizzes": ("LEFT JOIN courses c ON c.id=t.course_id", ", c.title AS course_title, (SELECT COUNT(*) FROM quiz_questions qq WHERE qq.quiz_id=t.id) AS question_count"),
 "quiz-attempts": ("LEFT JOIN users u ON u.id=t.student_id LEFT JOIN quizzes z ON z.id=t.quiz_id", ", u.name AS student_name, z.title AS quiz_title"),
 "attendance": ("LEFT JOIN users u ON u.id=t.student_id LEFT JOIN courses c ON c.id=t.course_id", ", u.name AS student_name, c.title AS course_title"),
 "grades": ("LEFT JOIN users u ON u.id=t.student_id LEFT JOIN courses c ON c.id=t.course_id", ", u.name AS student_name, c.title AS course_title, c.code AS course_code"),
 "announcements": ("LEFT JOIN users u ON u.id=t.created_by LEFT JOIN courses c ON c.id=t.course_id", ", u.name AS author_name, c.title AS course_title"),
 "timetable": ("LEFT JOIN courses c ON c.id=t.course_id LEFT JOIN users u ON u.id=c.teacher_id", ", c.title AS course_title, c.code AS course_code, u.name AS teacher_name"),
 "certificates": ("LEFT JOIN users u ON u.id=t.student_id LEFT JOIN courses c ON c.id=t.course_id", ", u.name AS student_name, c.title AS course_title"),
 "audit-logs": ("LEFT JOIN users u ON u.id=t.user_id", ", u.name AS user_name"),
}
def scope_where(resource):
    """Row-level scoping so students/teachers only see what belongs to them where it matters."""
    u, role = g.user, g.user["role"]
    if role == "admin": return "", []
    if resource == "notifications": return "t.user_id=?", [u["id"]]
    if resource == "audit-logs": return "1=0", []
    if resource == "settings": return "1=0", []  # system settings are admin-only
    if role == "student":
        mine_courses = "(SELECT course_id FROM enrollments WHERE student_id=?)"
        m = {"enrollments": ("t.student_id=?", [u["id"]]), "submissions": ("t.student_id=?", [u["id"]]),
             "quiz-attempts": ("t.student_id=?", [u["id"]]), "attendance": ("t.student_id=?", [u["id"]]),
             "grades": ("t.student_id=?", [u["id"]]), "certificates": ("t.student_id=?", [u["id"]]),
             "lessons": (f"t.course_id IN {mine_courses}", [u["id"]]), "resources": (f"t.course_id IN {mine_courses}", [u["id"]]),
             "assignments": (f"t.course_id IN {mine_courses}", [u["id"]]), "quizzes": (f"t.course_id IN {mine_courses}", [u["id"]]),
             "timetable": (f"t.course_id IN {mine_courses}", [u["id"]]),
             "question-bank": ("1=0", []), "users": ("t.id=? OR t.role='teacher'", [u["id"]]),
             "announcements": ("t.audience IN ('all','students')", [])}
        return m.get(resource, ("1=1", []))
    if role == "teacher":
        my = "(SELECT id FROM courses WHERE teacher_id=?)"
        m = {"courses": ("t.teacher_id=?", [u["id"]]), "lessons": (f"t.course_id IN {my}", [u["id"]]),
             "resources": (f"t.course_id IN {my}", [u["id"]]), "assignments": (f"t.course_id IN {my}", [u["id"]]),
             "question-bank": (f"t.course_id IN {my}", [u["id"]]), "quizzes": (f"t.course_id IN {my}", [u["id"]]),
             "attendance": (f"t.course_id IN {my}", [u["id"]]), "grades": (f"t.course_id IN {my}", [u["id"]]),
             "enrollments": (f"t.course_id IN {my}", [u["id"]]), "timetable": (f"t.course_id IN {my}", [u["id"]]),
             "submissions": (f"t.assignment_id IN (SELECT id FROM assignments WHERE course_id IN {my})", [u["id"]]),
             "quiz-attempts": (f"t.quiz_id IN (SELECT id FROM quizzes WHERE course_id IN {my})", [u["id"]]),
             "certificates": (f"t.course_id IN {my}", [u["id"]]),
             "users": ("t.id=? OR t.role IN ('student','teacher')", [u["id"]]),
             "announcements": ("t.audience IN ('all','teachers') OR t.created_by=?", [u["id"]])}
        return m.get(resource, ("1=1", []))
    return "1=1", []

@app.get("/api/<resource>")
@auth()
def list_resource(resource):
    if resource not in RES: abort(404)
    table, fields, _, searchable = RES[resource]
    join, extra = JOINS.get(resource, ("", ""))
    where, args = [], []
    sw, sa = scope_where(resource)
    if sw: where.append(sw); args += sa
    search = request.args.get("search", "").strip()
    if search and searchable:
        where.append("(" + " OR ".join(f"t.{c} LIKE ?" for c in searchable) + ")")
        args += [f"%{search}%"] * len(searchable)
    for k, v in request.args.items():  # exact-match filters on real columns
        if k in fields and v not in ("", None):
            where.append(f"t.{k}=?"); args.append(v)
    sort = request.args.get("sort", "id"); direction = "DESC" if request.args.get("dir") == "desc" else "ASC"
    if sort not in fields + ["id", "created_at", "enrolled_at", "submitted_at", "attempted_at", "issued_at", "date"]: sort = "id"
    def _int(name, default):
        try: return int(request.args.get(name, default))
        except (TypeError, ValueError): return default
    page = max(1, _int("page", 1)); per = min(100, max(1, _int("per_page", 20)))
    wsql = (" WHERE " + " AND ".join(where)) if where else ""
    total = one(f"SELECT COUNT(*) n FROM {table} t {join}{wsql}", args)["n"]
    rows = q(f"SELECT t.*{extra} FROM {table} t {join}{wsql} ORDER BY t.{sort} {direction} LIMIT ? OFFSET ?",
             args + [per, (page-1)*per])
    if resource == "users": rows = [public(r) for r in rows]
    return jsonify(data=rows, total=total, page=page, per_page=per, pages=max(1, (total+per-1)//per))

@app.get("/api/<resource>/<int:rid>")
@auth()
def get_resource(resource, rid):
    if resource not in RES: abort(404)
    table = RES[resource][0]; join, extra = JOINS.get(resource, ("", ""))
    sw, sa = scope_where(resource)
    row = one(f"SELECT t.*{extra} FROM {table} t {join} WHERE t.id=? AND ({sw or '1=1'})", [rid] + sa)
    if not row: return jsonify(error="Not found"), 404
    return jsonify(data=public(row) if resource == "users" else row)

COURSE_OWNED = {"lessons","resources","assignments","question-bank","quizzes",
                "attendance","grades","timetable","certificates"}
def teacher_owns(resource, data):
    """Teachers may only write to their own courses / own announcements."""
    if g.user["role"] != "teacher": return True
    if resource == "courses":
        return data.get("teacher_id") in (None, g.user["id"], str(g.user["id"]))
    if resource == "announcements":
        return data.get("created_by") in (None, g.user["id"])
    if resource in COURSE_OWNED:
        cid = data.get("course_id")
        if cid in (None, ""): return True  # required-field validation reports it
        c = one("SELECT teacher_id FROM courses WHERE id=?", (cid,))
        return bool(c) and c["teacher_id"] == g.user["id"]
    return True
def validate(resource, d, creating):
    table, fields, _, _ = RES[resource]
    required = {"users": ["name","email","role"], "courses": ["code","title"], "faculties": ["name","code"],
                "departments": ["name","code"], "programs": ["name","code"], "lessons": ["course_id","title"],
                "assignments": ["course_id","title"], "quizzes": ["course_id","title"],
                "question-bank": ["course_id","question","correct"], "announcements": ["title"],
                "resources": ["course_id","title"], "timetable": ["course_id","day"],
                "grades": ["student_id","course_id"], "attendance": ["course_id","student_id","date"],
                "certificates": ["student_id","course_id","title"], "settings": ["key"]}
    if creating:
        for f in required.get(resource, []):
            if d.get(f) in (None, ""): return f"'{f}' is required"
    if resource == "users" and d.get("email") and not EMAIL_RE.match(d["email"]): return "Invalid email"
    if resource == "users" and d.get("role") and d["role"] not in ("admin","teacher","student"): return "Invalid role"
    if resource == "courses" and d.get("credit_hours") not in (None, ""):
        try:
            if not (1 <= int(d["credit_hours"]) <= 6): return "Credit hours must be 1–6"
        except (TypeError, ValueError): return "Credit hours must be a number"
    return None

@app.post("/api/<resource>")
@auth()
def create_resource(resource):
    if resource not in RES: abort(404)
    table, fields, writers, _ = RES[resource]
    if g.user["role"] not in writers: return jsonify(error="Forbidden for your role"), 403
    d = request.get_json(force=True, silent=True) or {}
    err = validate(resource, d, True)
    if err: return jsonify(error=err), 422
    if not teacher_owns(resource, d):
        return jsonify(error="You can only add records to your own courses"), 403
    cols = [f for f in fields if f in d and d[f] != ""]
    vals = [d[c] for c in cols]
    if resource == "users":
        if len(d.get("password", "")) < 8: return jsonify(error="Password must be 8+ characters"), 422
        cols.append("password_hash"); vals.append(generate_password_hash(d["password"]))
        vals[cols.index("email")] = vals[cols.index("email")].lower()
    if resource == "courses" and g.user["role"] == "teacher":
        if "teacher_id" in cols: vals[cols.index("teacher_id")] = g.user["id"]
        else: cols.append("teacher_id"); vals.append(g.user["id"])
    if resource in ("assignments", "quizzes", "announcements"):
        cols.append("created_by"); vals.append(g.user["id"])
    if resource == "certificates":
        cols.append("code"); vals.append("EDU-" + uuid.uuid4().hex[:8].upper())
    try:
        rid = run(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?'*len(cols))})", vals)
    except sqlite3.IntegrityError as e:
        return jsonify(error=f"Could not save: {e}"), 409
    audit("create", resource, rid)
    if resource == "announcements":
        aud = d.get("audience", "all")
        ids = [r["id"] for r in q("SELECT id FROM users WHERE status='active' AND (?='all' OR role=?)", (aud, aud.rstrip("s")))]
        if d.get("course_id"):
            ids = [r["student_id"] for r in q("SELECT student_id FROM enrollments WHERE course_id=?", (d["course_id"],))]
        notify(ids, "Announcement: " + d["title"], d.get("body", "")[:200])
    row = one(f"SELECT * FROM {table} WHERE id=?", (rid,))
    return jsonify(data=public(row) if resource == "users" else row), 201

@app.put("/api/<resource>/<int:rid>")
@auth()
def update_resource(resource, rid):
    if resource not in RES: abort(404)
    table, fields, writers, _ = RES[resource]
    # students may only update their own notification read-state / submission content
    if resource == "notifications" and g.user["role"] != "admin":
        d = request.get_json(force=True, silent=True) or {}
        run("UPDATE notifications SET is_read=? WHERE id=? AND user_id=?", (int(bool(d.get("is_read", 1))), rid, g.user["id"]))
        return jsonify(data=one("SELECT * FROM notifications WHERE id=?", (rid,)))
    if g.user["role"] not in writers: return jsonify(error="Forbidden for your role"), 403
    d = request.get_json(force=True, silent=True) or {}
    err = validate(resource, d, False)
    if err: return jsonify(error=err), 422
    existing = one(f"SELECT * FROM {table} WHERE id=?", (rid,))
    if not existing: return jsonify(error="Not found"), 404
    if not teacher_owns(resource, existing) or not teacher_owns(resource, {**existing, **d}):
        return jsonify(error="You can only edit your own courses and their records"), 403
    cols = [f for f in fields if f in d]; vals = [d[c] if d[c] != "" else None for c in cols]
    if resource == "users" and d.get("password"):
        if len(d["password"]) < 8: return jsonify(error="Password must be 8+ characters"), 422
        cols.append("password_hash"); vals.append(generate_password_hash(d["password"]))
    if not cols: return jsonify(error="Nothing to update"), 422
    try: run(f"UPDATE {table} SET {','.join(c+'=?' for c in cols)} WHERE id=?", vals + [rid])
    except sqlite3.IntegrityError as e: return jsonify(error=f"Could not save: {e}"), 409
    audit("update", resource, rid)
    row = one(f"SELECT * FROM {table} WHERE id=?", (rid,))
    if not row: return jsonify(error="Not found"), 404
    return jsonify(data=public(row) if resource == "users" else row)

@app.delete("/api/<resource>/<int:rid>")
@auth()
def delete_resource(resource, rid):
    if resource not in RES: abort(404)
    table, _, writers, _ = RES[resource]
    if resource == "enrollments" and g.user["role"] == "student":
        run("DELETE FROM enrollments WHERE id=? AND student_id=?", (rid, g.user["id"]))
        return jsonify(message="Unenrolled")
    if g.user["role"] not in writers: return jsonify(error="Forbidden for your role"), 403
    if resource == "users" and rid == g.user["id"]: return jsonify(error="You cannot delete your own account"), 422
    existing = one(f"SELECT * FROM {table} WHERE id=?", (rid,))
    if existing and not teacher_owns(resource, existing):
        return jsonify(error="You can only delete records from your own courses"), 403
    try: run(f"DELETE FROM {table} WHERE id=?", (rid,))
    except sqlite3.IntegrityError: return jsonify(error="Record is referenced by other data; deactivate it instead"), 409
    audit("delete", resource, rid)
    return jsonify(message="Deleted")

# ---------------------------------------------------------------- Workflows
@app.post("/api/courses/<int:cid>/enroll")
@auth("student")
def enroll(cid):
    c = one("SELECT * FROM courses WHERE id=? AND status='active'", (cid,))
    if not c: return jsonify(error="Course not found"), 404
    if c["prerequisite_id"]:
        done = one("SELECT 1 x FROM grades WHERE student_id=? AND course_id=? AND marks>=50", (g.user["id"], c["prerequisite_id"]))
        if not done:
            pre = one("SELECT code FROM courses WHERE id=?", (c["prerequisite_id"],))
            return jsonify(error=f"Prerequisite {pre['code']} must be passed first"), 422
    n = one("SELECT COUNT(*) n FROM enrollments WHERE course_id=?", (cid,))["n"]
    if n >= (c["capacity"] or 60): return jsonify(error="Course is full"), 422
    try: rid = run("INSERT INTO enrollments(student_id,course_id) VALUES(?,?)", (g.user["id"], cid))
    except sqlite3.IntegrityError: return jsonify(error="Already enrolled"), 409
    notify([c["teacher_id"]] if c["teacher_id"] else [], "New enrollment", f"{g.user['name']} joined {c['code']}")
    audit("enroll", "courses", cid); return jsonify(message="Enrolled", id=rid), 201

@app.post("/api/assignments/<int:aid>/submit")
@auth("student")
def submit(aid):
    a = one("SELECT * FROM assignments WHERE id=?", (aid,))
    if not a: return jsonify(error="Assignment not found"), 404
    if not one("SELECT 1 x FROM enrollments WHERE student_id=? AND course_id=?", (g.user["id"], a["course_id"])):
        return jsonify(error="You are not enrolled in this course"), 403
    d = request.get_json(force=True, silent=True) or {}
    if not d.get("content", "").strip() and not d.get("file_name"):
        return jsonify(error="Write your submission or attach a file name"), 422
    run("""INSERT INTO submissions(assignment_id,student_id,content,file_name) VALUES(?,?,?,?)
           ON CONFLICT(assignment_id,student_id) DO UPDATE SET content=excluded.content,
           file_name=excluded.file_name, submitted_at=CURRENT_TIMESTAMP, status='submitted'""",
        (aid, g.user["id"], d.get("content", ""), d.get("file_name", "")))
    return jsonify(message="Submission saved")

@app.post("/api/submissions/<int:sid>/grade")
@auth("admin", "teacher")
def grade_submission(sid):
    s = one("SELECT s.*, a.max_marks, a.title, c.teacher_id FROM submissions s JOIN assignments a ON a.id=s.assignment_id JOIN courses c ON c.id=a.course_id WHERE s.id=?", (sid,))
    if not s: return jsonify(error="Submission not found"), 404
    if g.user["role"] == "teacher" and s["teacher_id"] != g.user["id"]: return jsonify(error="Not your course"), 403
    d = request.get_json(force=True, silent=True) or {}
    try: marks = float(d.get("marks", -1))
    except (TypeError, ValueError): return jsonify(error="Marks must be a number"), 422
    if not (0 <= marks <= s["max_marks"]): return jsonify(error=f"Marks must be 0–{s['max_marks']}"), 422
    run("UPDATE submissions SET marks=?,feedback=?,status='graded' WHERE id=?", (marks, d.get("feedback", ""), sid))
    notify([s["student_id"]], "Assignment graded", f"{s['title']}: {marks}/{s['max_marks']}")
    audit("grade", "submissions", sid); return jsonify(message="Graded")

@app.get("/api/quizzes/<int:qid>/questions")
@auth()
def quiz_questions(qid):
    quiz = one("SELECT * FROM quizzes WHERE id=?", (qid,))
    if not quiz: return jsonify(error="Quiz not found"), 404
    if g.user["role"] == "student" and not one(
            "SELECT 1 x FROM enrollments WHERE student_id=? AND course_id=?", (g.user["id"], quiz["course_id"])):
        return jsonify(error="You are not enrolled in this course"), 403
    rows = q("""SELECT qb.id,qb.question,qb.option_a,qb.option_b,qb.option_c,qb.option_d,qb.marks
                FROM quiz_questions qq JOIN question_bank qb ON qb.id=qq.question_id WHERE qq.quiz_id=?""", (qid,))
    if g.user["role"] in ("admin", "teacher"):  # teachers see answers in question bank, not here
        pass
    return jsonify(data=rows)

@app.post("/api/quizzes/<int:qid>/questions")
@auth("admin", "teacher")
def attach_questions(qid):
    quiz = one("SELECT * FROM quizzes WHERE id=?", (qid,))
    if not quiz: return jsonify(error="Quiz not found"), 404
    if not teacher_owns("quizzes", quiz):
        return jsonify(error="You can only edit quizzes in your own courses"), 403
    d = request.get_json(force=True, silent=True) or {}
    for qid_q in d.get("question_ids", []):
        run("INSERT OR IGNORE INTO quiz_questions(quiz_id,question_id) VALUES(?,?)", (qid, qid_q))
    total = one("SELECT COALESCE(SUM(qb.marks),0) t FROM quiz_questions qq JOIN question_bank qb ON qb.id=qq.question_id WHERE qq.quiz_id=?", (qid,))["t"]
    run("UPDATE quizzes SET total_marks=? WHERE id=?", (total, qid))
    return jsonify(message="Questions attached", total_marks=total)

@app.post("/api/quizzes/<int:qid>/attempt")
@auth("student")
def attempt_quiz(qid):
    quiz = one("SELECT * FROM quizzes WHERE id=?", (qid,))
    if not quiz: return jsonify(error="Quiz not found"), 404
    if not one("SELECT 1 x FROM enrollments WHERE student_id=? AND course_id=?", (g.user["id"], quiz["course_id"])):
        return jsonify(error="You are not enrolled in this course"), 403
    if one("SELECT 1 x FROM quiz_attempts WHERE quiz_id=? AND student_id=?", (qid, g.user["id"])):
        return jsonify(error="You have already attempted this quiz"), 409
    answers = (request.get_json(force=True, silent=True) or {}).get("answers", {})
    if not isinstance(answers, dict): return jsonify(error="answers must be an object"), 422
    rows = q("""SELECT qb.* FROM quiz_questions qq JOIN question_bank qb ON qb.id=qq.question_id WHERE qq.quiz_id=?""", (qid,))
    score = sum(r["marks"] for r in rows if answers.get(str(r["id"])) == r["correct"])
    total = sum(r["marks"] for r in rows)
    run("INSERT INTO quiz_attempts(quiz_id,student_id,answers,score,total) VALUES(?,?,?,?,?)",
        (qid, g.user["id"], json.dumps(answers), score, total))
    return jsonify(score=score, total=total, percent=round(100*score/total, 1) if total else 0)

@app.post("/api/attendance/bulk")
@auth("admin", "teacher")
def bulk_attendance():
    d = request.get_json(force=True, silent=True) or {}
    if not d.get("course_id") or not d.get("date") or not isinstance(d.get("records"), list):
        return jsonify(error="course_id, date and records[] are required"), 422
    if not teacher_owns("attendance", {"course_id": d["course_id"]}):
        return jsonify(error="You can only mark attendance for your own courses"), 403
    enrolled = {r["student_id"] for r in q("SELECT student_id FROM enrollments WHERE course_id=?", (d["course_id"],))}
    for r in d["records"]:
        if r.get("status") not in ("present", "absent", "late"): continue
        if r.get("student_id") not in enrolled: continue  # ignore non-enrolled ids
        run("""INSERT INTO attendance(course_id,student_id,date,status) VALUES(?,?,?,?)
               ON CONFLICT(course_id,student_id,date) DO UPDATE SET status=excluded.status""",
            (d["course_id"], r["student_id"], d["date"], r["status"]))
    audit("attendance", "courses", d["course_id"], d["date"])
    return jsonify(message=f"Attendance saved for {len(d['records'])} students")

@app.post("/api/lessons/<int:lid>/complete")
@auth("student")
def complete_lesson(lid):
    lesson = one("SELECT * FROM lessons WHERE id=?", (lid,))
    if not lesson: return jsonify(error="Lesson not found"), 404
    if not one("SELECT 1 x FROM enrollments WHERE student_id=? AND course_id=?", (g.user["id"], lesson["course_id"])):
        return jsonify(error="You are not enrolled in this course"), 403
    d = request.get_json(force=True, silent=True) or {}
    done = int(bool(d.get("completed", True)))
    run("""INSERT INTO lesson_progress(student_id,lesson_id,completed,completed_at)
           VALUES(?,?,?,CASE WHEN ?=1 THEN CURRENT_TIMESTAMP END)
           ON CONFLICT(student_id,lesson_id) DO UPDATE SET completed=excluded.completed,
             completed_at=CASE WHEN excluded.completed=1 THEN CURRENT_TIMESTAMP END""",
        (g.user["id"], lid, done, done))
    return jsonify(message="Progress updated")

@app.get("/api/my/progress")
@auth("student")
def my_progress():
    rows = q("""SELECT c.id,c.code,c.title,
      (SELECT COUNT(*) FROM lessons l WHERE l.course_id=c.id) lessons,
      (SELECT COUNT(*) FROM lesson_progress lp JOIN lessons l ON l.id=lp.lesson_id
        WHERE l.course_id=c.id AND lp.student_id=? AND lp.completed=1) done,
      (SELECT ROUND(100.0*SUM(status='present')/COUNT(*),1) FROM attendance a WHERE a.course_id=c.id AND a.student_id=?) attendance_pct,
      (SELECT ROUND(AVG(100.0*marks/total),1) FROM grades gr WHERE gr.course_id=c.id AND gr.student_id=?) grade_pct
      FROM enrollments e JOIN courses c ON c.id=e.course_id WHERE e.student_id=?""",
      (g.user["id"],)*4)
    for r in rows: r["progress_pct"] = round(100*r["done"]/r["lessons"], 1) if r["lessons"] else 0
    return jsonify(data=rows)

def generate_reminders(user):
    """Create deadline reminder notifications (once per deadline) for a
    student: assignments/quizzes due within 3 days that are not yet
    submitted/attempted, plus personal tasks due within 1 day."""
    if user["role"] != "student": return
    uid, today = user["id"], date.today()
    horizon = (today + timedelta(days=3)).isoformat()
    items = q("""SELECT 'assignment' kind, a.title, a.due_date, c.code FROM assignments a
                 JOIN courses c ON c.id=a.course_id
                 JOIN enrollments e ON e.course_id=c.id AND e.student_id=?
                 WHERE a.due_date BETWEEN ? AND ?
                 AND NOT EXISTS (SELECT 1 FROM submissions s
                                 WHERE s.assignment_id=a.id AND s.student_id=?)
                 UNION ALL
                 SELECT 'quiz', z.title, z.due_date, c.code FROM quizzes z
                 JOIN courses c ON c.id=z.course_id
                 JOIN enrollments e ON e.course_id=c.id AND e.student_id=?
                 WHERE z.due_date BETWEEN ? AND ?
                 AND NOT EXISTS (SELECT 1 FROM quiz_attempts t
                                 WHERE t.quiz_id=z.id AND t.student_id=?)""",
              (uid, today.isoformat(), horizon, uid, uid, today.isoformat(), horizon, uid))
    for it in items:
        days = (date.fromisoformat(it["due_date"]) - today).days
        when = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
        title = f"⏰ {it['kind'].title()} due {when}: {it['code']}"
        body_text = f"{it['title']} is due on {it['due_date']}."
        if not one("SELECT id FROM notifications WHERE user_id=? AND title=? AND body=?",
                   (uid, title, body_text)):
            notify([uid], title, body_text)
    for t in q("""SELECT title,due_date FROM personal_tasks WHERE user_id=? AND done=0
                   AND due_date BETWEEN ? AND ?""",
               (uid, today.isoformat(), (today + timedelta(days=1)).isoformat())):
        title, body_text = "✅ Task due soon", f"{t['title']} is due on {t['due_date']}."
        if not one("SELECT id FROM notifications WHERE user_id=? AND title=? AND body=?",
                   (uid, title, body_text)):
            notify([uid], title, body_text)

@app.get("/api/dashboard")
@auth()
def dashboard():
    u, role = g.user, g.user["role"]
    generate_reminders(u)
    def n(sql, a=()): return one(sql, a)["n"]
    if role == "admin":
        stats = {"students": n("SELECT COUNT(*) n FROM users WHERE role='student'"),
                 "teachers": n("SELECT COUNT(*) n FROM users WHERE role='teacher'"),
                 "courses": n("SELECT COUNT(*) n FROM courses"), "departments": n("SELECT COUNT(*) n FROM departments"),
                 "enrollments": n("SELECT COUNT(*) n FROM enrollments"), "faculties": n("SELECT COUNT(*) n FROM faculties")}
        charts = {"enrollments_by_department": q("SELECT d.name label, COUNT(e.id) value FROM departments d LEFT JOIN courses c ON c.department_id=d.id LEFT JOIN enrollments e ON e.course_id=c.id GROUP BY d.id"),
                  "users_by_role": q("SELECT role label, COUNT(*) value FROM users GROUP BY role"),
                  "attendance": q("SELECT status label, COUNT(*) value FROM attendance GROUP BY status")}
    elif role == "teacher":
        stats = {"my_courses": n("SELECT COUNT(*) n FROM courses WHERE teacher_id=?", (u["id"],)),
                 "students": n("SELECT COUNT(DISTINCT e.student_id) n FROM enrollments e JOIN courses c ON c.id=e.course_id WHERE c.teacher_id=?", (u["id"],)),
                 "assignments": n("SELECT COUNT(*) n FROM assignments a JOIN courses c ON c.id=a.course_id WHERE c.teacher_id=?", (u["id"],)),
                 "ungraded": n("SELECT COUNT(*) n FROM submissions s JOIN assignments a ON a.id=s.assignment_id JOIN courses c ON c.id=a.course_id WHERE c.teacher_id=? AND s.marks IS NULL", (u["id"],)),
                 "quizzes": n("SELECT COUNT(*) n FROM quizzes z JOIN courses c ON c.id=z.course_id WHERE c.teacher_id=?", (u["id"],))}
        charts = {"students_per_course": q("SELECT c.code label, COUNT(e.id) value FROM courses c LEFT JOIN enrollments e ON e.course_id=c.id WHERE c.teacher_id=? GROUP BY c.id", (u["id"],)),
                  "avg_grade_per_course": q("SELECT c.code label, ROUND(AVG(100.0*gr.marks/gr.total),1) value FROM courses c LEFT JOIN grades gr ON gr.course_id=c.id WHERE c.teacher_id=? GROUP BY c.id", (u["id"],)),
                  "attendance": q("SELECT a.status label, COUNT(*) value FROM attendance a JOIN courses c ON c.id=a.course_id WHERE c.teacher_id=? GROUP BY a.status", (u["id"],))}
    else:
        stats = {"enrolled_courses": n("SELECT COUNT(*) n FROM enrollments WHERE student_id=?", (u["id"],)),
                 "assignments_due": n("SELECT COUNT(*) n FROM assignments a JOIN enrollments e ON e.course_id=a.course_id WHERE e.student_id=? AND a.id NOT IN (SELECT assignment_id FROM submissions WHERE student_id=?)", (u["id"], u["id"])),
                 "quizzes_taken": n("SELECT COUNT(*) n FROM quiz_attempts WHERE student_id=?", (u["id"],)),
                 "certificates": n("SELECT COUNT(*) n FROM certificates WHERE student_id=?", (u["id"],)),
                 "unread_notifications": n("SELECT COUNT(*) n FROM notifications WHERE user_id=? AND is_read=0", (u["id"],))}
        charts = {"grades_by_course": q("SELECT c.code label, ROUND(AVG(100.0*gr.marks/gr.total),1) value FROM grades gr JOIN courses c ON c.id=gr.course_id WHERE gr.student_id=? GROUP BY c.id", (u["id"],)),
                  "attendance": q("SELECT status label, COUNT(*) value FROM attendance WHERE student_id=? GROUP BY status", (u["id"],)),
                  "quiz_scores": q("SELECT z.title label, ROUND(100.0*qa.score/qa.total,1) value FROM quiz_attempts qa JOIN quizzes z ON z.id=qa.quiz_id WHERE qa.student_id=?", (u["id"],))}
    recent = q("SELECT * FROM announcements ORDER BY COALESCE(pinned,0) DESC, id DESC LIMIT 5")
    # Upcoming deadlines, scoped per role
    if role == "student":
        scope, sargs = "a.course_id IN (SELECT course_id FROM enrollments WHERE student_id=?)", [u["id"]]
        qscope, qargs = "z.course_id IN (SELECT course_id FROM enrollments WHERE student_id=?)", [u["id"]]
    elif role == "teacher":
        scope, sargs = "c.teacher_id=?", [u["id"]]
        qscope, qargs = "c.teacher_id=?", [u["id"]]
    else:
        scope, sargs, qscope, qargs = "1=1", [], "1=1", []
    upcoming = q(f"""SELECT 'assignment' kind, a.title, a.due_date, c.code course_code
                     FROM assignments a JOIN courses c ON c.id=a.course_id
                     WHERE {scope} AND a.due_date >= date('now')
                     UNION ALL
                     SELECT 'quiz', z.title, z.due_date, c.code
                     FROM quizzes z JOIN courses c ON c.id=z.course_id
                     WHERE {qscope} AND z.due_date >= date('now')
                     ORDER BY due_date LIMIT 8""", sargs + qargs)
    return jsonify(stats=stats, charts=charts, announcements=recent, upcoming=upcoming)

@app.get("/api/reports/summary")
@auth("admin", "teacher")
def report_summary():
    return jsonify(
      course_performance=q("""SELECT c.code,c.title,u.name teacher,COUNT(DISTINCT e.student_id) students,
        ROUND(AVG(100.0*gr.marks/gr.total),1) avg_grade FROM courses c LEFT JOIN users u ON u.id=c.teacher_id
        LEFT JOIN enrollments e ON e.course_id=c.id LEFT JOIN grades gr ON gr.course_id=c.id GROUP BY c.id"""),
      department_summary=q("SELECT d.name, COUNT(DISTINCT c.id) courses, COUNT(DISTINCT e.student_id) students FROM departments d LEFT JOIN courses c ON c.department_id=d.id LEFT JOIN enrollments e ON e.course_id=c.id GROUP BY d.id"))

# ---------------------------------------------------------------- Files & PDF
@app.post("/api/upload")
@auth("admin", "teacher", "student")
def upload():
    f = request.files.get("file")
    if not f or not f.filename: return jsonify(error="No file provided"), 422
    allowed = {".pdf",".png",".jpg",".jpeg",".gif",".webp",".txt",".md",".csv",
               ".doc",".docx",".ppt",".pptx",".xls",".xlsx",".zip",".mp4",".mp3"}
    if os.path.splitext(f.filename)[1].lower() not in allowed:
        return jsonify(error="File type not allowed. Upload a document, image, PDF or media file."), 422
    name = f"{uuid.uuid4().hex[:8]}-{secure_filename(f.filename)}"
    f.save(os.path.join(UPLOAD_DIR, name))
    return jsonify(file_name=name, url=f"/api/files/{name}")
@app.get("/api/files/<name>")
def get_file(name):
    return send_from_directory(UPLOAD_DIR, secure_filename(name), as_attachment=True)

def make_pdf(lines, title="EduSphere"):
    """Minimal valid PDF (stdlib only) — landscape certificate / portrait report text."""
    def esc(s): return str(s).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content, y = [], 760
    for text, size in lines:
        content.append(f"BT /F1 {size} Tf 60 {y} Td ({esc(text)}) Tj ET"); y -= size + 14
    stream = "\n".join(content).encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out)); out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode()
    for off in offsets: out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer << /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out

@app.get("/api/certificates/<int:cid>/pdf")
@auth()
def certificate_pdf(cid):
    c = one("""SELECT cert.*, u.name student, co.title course, co.code FROM certificates cert
               JOIN users u ON u.id=cert.student_id JOIN courses co ON co.id=cert.course_id WHERE cert.id=?""", (cid,))
    if not c: return jsonify(error="Certificate not found"), 404
    if g.user["role"] == "student" and c["student_id"] != g.user["id"]: return jsonify(error="Forbidden"), 403
    if g.user["role"] == "teacher" and not teacher_owns("certificates", c):
        return jsonify(error="Forbidden"), 403
    uni = one("SELECT value FROM settings WHERE key='university_name'")
    pdf = make_pdf([(uni["value"] if uni else "EduSphere University", 26), ("Certificate of Achievement", 20),
                    ("This is to certify that", 13), (c["student"], 22),
                    (f"has successfully completed {c['code']} - {c['course']}", 14),
                    (c["title"], 13), (f"Issued: {str(c['issued_at'])[:10]}    Verification code: {c['code']}", 11)])
    return Response(pdf, mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=certificate-{c['code']}.pdf"})

@app.get("/api/reports/export")
@auth("admin", "teacher")
def export_report():
    fmt = request.args.get("format", "csv")
    rows = q("""SELECT c.code,c.title,u.name teacher,COUNT(DISTINCT e.student_id) students,
                ROUND(AVG(100.0*gr.marks/gr.total),1) avg_grade FROM courses c
                LEFT JOIN users u ON u.id=c.teacher_id LEFT JOIN enrollments e ON e.course_id=c.id
                LEFT JOIN grades gr ON gr.course_id=c.id GROUP BY c.id""")
    if fmt == "pdf":
        lines = [("EduSphere - Course Performance Report", 20), (f"Generated {date.today()}", 11), ("", 11)]
        lines += [(f"{r['code']}  {r['title']}  |  {r['teacher'] or '-'}  |  students: {r['students']}  |  avg grade: {r['avg_grade'] or '-'}%", 11) for r in rows]
        return Response(make_pdf(lines), mimetype="application/pdf",
                        headers={"Content-Disposition": "attachment; filename=edusphere-report.pdf"})
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=["code","title","teacher","students","avg_grade"])
    w.writeheader(); w.writerows(rows)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=edusphere-report.csv"})

@app.get("/api/my/transcript.pdf")
@auth("student")
def transcript_pdf():
    rows = q("""SELECT c.code,c.title,c.credit_hours,gr.component,gr.marks,gr.total,gr.grade
                FROM grades gr JOIN courses c ON c.id=gr.course_id
                WHERE gr.student_id=? ORDER BY c.code, gr.component""", (g.user["id"],))
    uni = one("SELECT value FROM settings WHERE key='university_name'")
    lines = [(uni["value"] if uni else "EduSphere University", 24),
             ("Official Transcript", 18),
             (f"Student: {g.user['name']}  ({g.user['email']})", 12),
             (f"Generated: {date.today()}", 11), ("", 11)]
    if rows:
        lines += [(f"{r['code']}  {r['title']} ({r['credit_hours']} cr) - {r['component']}: "
                   f"{r['marks']}/{r['total']}  {r['grade'] or ''}", 11) for r in rows]
        avg = sum(100*r["marks"]/r["total"] for r in rows if r["total"]) / len(rows)
        lines += [("", 11), (f"Overall average: {avg:.1f}%", 13)]
    else:
        lines.append(("No grades recorded yet.", 12))
    return Response(make_pdf(lines), mimetype="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=transcript.pdf"})

@app.get("/api/reports/gradebook.csv")
@auth("admin", "teacher")
def gradebook_csv():
    where, args = ("", []) if g.user["role"] == "admin" else ("WHERE c.teacher_id=?", [g.user["id"]])
    rows = q(f"""SELECT u.name student, u.email, c.code course_code, c.title course,
                 gr.component, gr.marks, gr.total, gr.grade, gr.remarks
                 FROM grades gr JOIN users u ON u.id=gr.student_id
                 JOIN courses c ON c.id=gr.course_id {where} ORDER BY c.code, u.name""", args)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["student","email","course_code","course","component","marks","total","grade","remarks"])
    w.writeheader(); w.writerows(rows)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=gradebook.csv"})

@app.get("/api/admin/backup")
@auth("admin")
def admin_backup():
    """Download a consistent snapshot of the whole SQLite database."""
    import tempfile
    fd, path = tempfile.mkstemp(suffix=".db"); os.close(fd)
    dest = sqlite3.connect(path)
    try: db().backup(dest)
    finally: dest.close()
    with open(path, "rb") as fh: data = fh.read()
    os.unlink(path); audit("backup", "system")
    return Response(data, mimetype="application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename=edusphere-backup-{date.today()}.db"})

@app.get("/api/search")
@auth()
def global_search():
    """One search box for the whole LMS, respecting each role's visibility."""
    term = request.args.get("q", "").strip()
    if len(term) < 2:
        return jsonify(results={k: [] for k in
                       ("courses","lessons","assignments","quizzes","announcements","people")})
    like = f"%{term}%"; u, role = g.user, g.user["role"]
    enrolled = "(SELECT course_id FROM enrollments WHERE student_id=?)"
    mine = "(SELECT id FROM courses WHERE teacher_id=?)"
    if role == "student":
        course_scope, ca = "1=1", []
        child_scope, cha = "IN " + enrolled, [u["id"]]
        people_scope, pa = "(id=? OR role='teacher')", [u["id"]]
        ann_scope = "audience IN ('all','students')"
    elif role == "teacher":
        course_scope, ca = "teacher_id=?", [u["id"]]
        child_scope, cha = "IN " + mine, [u["id"]]
        people_scope, pa = "role IN ('student','teacher')", []
        ann_scope = "audience IN ('all','teachers')"
    else:
        course_scope, ca, child_scope, cha = "1=1", [], "IS NOT NULL", []
        people_scope, pa, ann_scope = "1=1", [], "1=1"
    results = {
      "courses": q(f"SELECT id,code,title FROM courses WHERE {course_scope} AND (code LIKE ? OR title LIKE ?) LIMIT 8", ca+[like,like]),
      "lessons": q(f"SELECT l.id,l.title,c.code course_code FROM lessons l JOIN courses c ON c.id=l.course_id WHERE l.course_id {child_scope} AND l.title LIKE ? LIMIT 8", cha+[like]),
      "assignments": q(f"SELECT a.id,a.title,a.due_date,c.code course_code FROM assignments a JOIN courses c ON c.id=a.course_id WHERE a.course_id {child_scope} AND a.title LIKE ? LIMIT 8", cha+[like]),
      "quizzes": q(f"SELECT z.id,z.title,z.due_date,c.code course_code FROM quizzes z JOIN courses c ON c.id=z.course_id WHERE z.course_id {child_scope} AND z.title LIKE ? LIMIT 8", cha+[like]),
      "announcements": q(f"SELECT id,title FROM announcements WHERE {ann_scope} AND (title LIKE ? OR body LIKE ?) LIMIT 8", [like,like]),
      "people": q(f"SELECT id,name,email,role FROM users WHERE {people_scope} AND (name LIKE ? OR email LIKE ?) LIMIT 8", pa+[like,like]),
    }
    return jsonify(results=results)

@app.get("/api/courses/<int:cid>/detail")
@auth()
def course_detail(cid):
    c = one("""SELECT c.*, u.name teacher_name, d.name department_name, sem.name semester_name,
               pr.name program_name, p.code prerequisite_code
               FROM courses c LEFT JOIN users u ON u.id=c.teacher_id
               LEFT JOIN departments d ON d.id=c.department_id
               LEFT JOIN semesters sem ON sem.id=c.semester_id
               LEFT JOIN programs pr ON pr.id=c.program_id
               LEFT JOIN courses p ON p.id=c.prerequisite_id WHERE c.id=?""", (cid,))
    if not c: return jsonify(error="Course not found"), 404
    enrolled = bool(one("SELECT 1 x FROM enrollments WHERE student_id=? AND course_id=?",
                        (g.user["id"], cid))) if g.user["role"] == "student" else False
    can_view_content = (g.user["role"] == "admin" or enrolled or
                        (g.user["role"] == "teacher" and c["teacher_id"] == g.user["id"]))
    data = {"course": c, "enrolled": enrolled, "can_view_content": can_view_content,
            "lessons": [], "resources": [], "assignments": [], "quizzes": [],
            "students": [], "timetable": q("SELECT * FROM timetable WHERE course_id=? ORDER BY day,start_time", (cid,))}
    if can_view_content:
        data["lessons"] = q("SELECT * FROM lessons WHERE course_id=? ORDER BY sort_order,id", (cid,))
        if g.user["role"] == "student":
            done = {r["lesson_id"] for r in q(
                "SELECT lesson_id FROM lesson_progress WHERE student_id=? AND completed=1", (g.user["id"],))}
            for l in data["lessons"]: l["completed"] = l["id"] in done
        data["resources"] = q("SELECT * FROM resources WHERE course_id=? ORDER BY id", (cid,))
        data["assignments"] = q("SELECT * FROM assignments WHERE course_id=? ORDER BY due_date", (cid,))
        data["quizzes"] = q("SELECT * FROM quizzes WHERE course_id=? ORDER BY due_date", (cid,))
    if g.user["role"] in ("admin", "teacher") and can_view_content:
        data["students"] = q("""SELECT u.id,u.name,u.email,e.status,e.enrolled_at
                                FROM enrollments e JOIN users u ON u.id=e.student_id
                                WHERE e.course_id=? ORDER BY u.name""", (cid,))
    data["student_count"] = one("SELECT COUNT(*) n FROM enrollments WHERE course_id=?", (cid,))["n"]
    return jsonify(data)

@app.post("/api/admin/import-users")
@auth("admin")
def import_users():
    """Bulk-create users from CSV: name,email,password,role[,phone].
    Existing/invalid rows are skipped and reported, never fatal."""
    f = request.files.get("file")
    if not f or not f.filename.lower().endswith(".csv"):
        return jsonify(error="Upload a .csv file with header: name,email,password,role,phone"), 422
    try: text = f.read().decode("utf-8-sig")
    except UnicodeDecodeError: return jsonify(error="CSV must be UTF-8 text"), 422
    created, skipped, errors = 0, 0, []
    for i, row in enumerate(csv.DictReader(io.StringIO(text)), start=2):
        name = (row.get("name") or "").strip(); email = (row.get("email") or "").strip().lower()
        password = row.get("password") or ""; role = (row.get("role") or "student").strip().lower()
        if not name or not EMAIL_RE.match(email) or len(password) < 8 or role not in ("admin","teacher","student"):
            skipped += 1; errors.append(f"Row {i}: invalid name/email/password/role"); continue
        if one("SELECT id FROM users WHERE email=?", (email,)):
            skipped += 1; errors.append(f"Row {i}: {email} already exists"); continue
        run("INSERT INTO users(name,email,password_hash,role,phone) VALUES(?,?,?,?,?)",
            (name, email, generate_password_hash(password), role, (row.get("phone") or "").strip()))
        created += 1
    audit("import-users", "users", None, f"created={created} skipped={skipped}")
    return jsonify(created=created, skipped=skipped, errors=errors[:20],
                   message=f"Imported {created} users, skipped {skipped}")

def can_access_course(cid):
    if g.user["role"] == "admin": return True
    if g.user["role"] == "teacher":
        c = one("SELECT teacher_id FROM courses WHERE id=?", (cid,))
        return bool(c) and c["teacher_id"] == g.user["id"]
    return bool(one("SELECT 1 x FROM enrollments WHERE student_id=? AND course_id=?",
                    (g.user["id"], cid)))

@app.get("/api/discussions")
@auth()
def list_discussions():
    cid = request.args.get("course_id")
    if cid:
        if not can_access_course(cid):
            return jsonify(error="You do not have access to this course forum"), 403
        where, args = "d.course_id=?", [cid]
    elif g.user["role"] == "admin": where, args = "1=1", []
    elif g.user["role"] == "teacher":
        where, args = "c.teacher_id=?", [g.user["id"]]
    else:
        where, args = "d.course_id IN (SELECT course_id FROM enrollments WHERE student_id=?)", [g.user["id"]]
    rows = q(f"""SELECT d.*, u.name author_name, u.role author_role, c.code course_code,
                 (SELECT COUNT(*) FROM discussion_replies r WHERE r.discussion_id=d.id) reply_count
                 FROM discussions d JOIN users u ON u.id=d.author_id
                 JOIN courses c ON c.id=d.course_id WHERE {where}
                 ORDER BY d.id DESC LIMIT 100""", args)
    return jsonify(data=rows)

@app.post("/api/discussions")
@auth()
def create_discussion():
    d = request.get_json(force=True, silent=True) or {}
    if not d.get("course_id") or len(d.get("title", "").strip()) < 3 or not d.get("body", "").strip():
        return jsonify(error="Course, a title and a message are required"), 422
    if not can_access_course(d["course_id"]):
        return jsonify(error="You do not have access to this course forum"), 403
    rid = run("INSERT INTO discussions(course_id,author_id,title,body) VALUES(?,?,?,?)",
              (d["course_id"], g.user["id"], d["title"].strip(), d["body"].strip()))
    course = one("SELECT code,teacher_id FROM courses WHERE id=?", (d["course_id"],))
    others = [r["student_id"] for r in q(
        "SELECT student_id FROM enrollments WHERE course_id=? AND student_id!=?",
        (d["course_id"], g.user["id"]))]
    if course and course["teacher_id"] and course["teacher_id"] != g.user["id"]:
        others.append(course["teacher_id"])
    notify(others, f"New discussion in {course['code'] if course else 'course'}", d["title"].strip()[:160])
    return jsonify(data=one("SELECT * FROM discussions WHERE id=?", (rid,))), 201

@app.get("/api/discussions/<int:did>")
@auth()
def get_discussion(did):
    d = one("""SELECT d.*, u.name author_name, u.role author_role, c.code course_code
               FROM discussions d JOIN users u ON u.id=d.author_id
               JOIN courses c ON c.id=d.course_id WHERE d.id=?""", (did,))
    if not d: return jsonify(error="Discussion not found"), 404
    if not can_access_course(d["course_id"]):
        return jsonify(error="You do not have access to this course forum"), 403
    replies = q("""SELECT r.*, u.name author_name, u.role author_role
                   FROM discussion_replies r JOIN users u ON u.id=r.author_id
                   WHERE r.discussion_id=? ORDER BY r.id""", (did,))
    return jsonify(data=d, replies=replies)

@app.post("/api/discussions/<int:did>/replies")
@auth()
def reply_discussion(did):
    d = one("SELECT * FROM discussions WHERE id=?", (did,))
    if not d: return jsonify(error="Discussion not found"), 404
    if not can_access_course(d["course_id"]):
        return jsonify(error="You do not have access to this course forum"), 403
    body = (request.get_json(force=True, silent=True) or {}).get("body", "").strip()
    if not body: return jsonify(error="Write a reply first"), 422
    rid = run("INSERT INTO discussion_replies(discussion_id,author_id,body) VALUES(?,?,?)",
              (did, g.user["id"], body))
    if d["author_id"] != g.user["id"]:
        notify([d["author_id"]], "New reply to your discussion", d["title"][:160])
    return jsonify(data=one("SELECT * FROM discussion_replies WHERE id=?", (rid,))), 201

@app.delete("/api/discussions/<int:did>")
@auth()
def delete_discussion(did):
    d = one("SELECT * FROM discussions WHERE id=?", (did,))
    if not d: return jsonify(error="Discussion not found"), 404
    course = one("SELECT teacher_id FROM courses WHERE id=?", (d["course_id"],))
    allowed = (g.user["role"] == "admin" or d["author_id"] == g.user["id"] or
               (course and course["teacher_id"] == g.user["id"]))
    if not allowed: return jsonify(error="You cannot delete this discussion"), 403
    run("DELETE FROM discussion_replies WHERE discussion_id=?", (did,))
    run("DELETE FROM discussions WHERE id=?", (did,))
    return jsonify(message="Discussion deleted")

@app.delete("/api/discussions/<int:did>/replies/<int:rid>")
@auth()
def delete_reply(did, rid):
    r = one("SELECT * FROM discussion_replies WHERE id=? AND discussion_id=?", (rid, did))
    if not r: return jsonify(error="Reply not found"), 404
    d = one("SELECT * FROM discussions WHERE id=?", (did,))
    course = one("SELECT teacher_id FROM courses WHERE id=?", (d["course_id"],)) if d else None
    allowed = (g.user["role"] == "admin" or r["author_id"] == g.user["id"] or
               (course and course["teacher_id"] == g.user["id"]))
    if not allowed: return jsonify(error="You cannot delete this reply"), 403
    run("DELETE FROM discussion_replies WHERE id=?", (rid,))
    return jsonify(message="Reply deleted")

@app.get("/api/messages/conversations")
@auth()
def conversations():
    rows = q("""SELECT u.id user_id, u.name, u.email, u.role,
                (SELECT body FROM messages m WHERE (m.sender_id=u.id AND m.recipient_id=?)
                    OR (m.sender_id=? AND m.recipient_id=u.id) ORDER BY m.id DESC LIMIT 1) last_message,
                (SELECT MAX(created_at) FROM messages m WHERE (m.sender_id=u.id AND m.recipient_id=?)
                    OR (m.sender_id=? AND m.recipient_id=u.id)) last_at,
                (SELECT COUNT(*) FROM messages m WHERE m.sender_id=u.id
                    AND m.recipient_id=? AND m.is_read=0) unread
                FROM users u WHERE u.id!=? AND u.status='active'
                AND EXISTS (SELECT 1 FROM messages m WHERE (m.sender_id=u.id AND m.recipient_id=?)
                    OR (m.sender_id=? AND m.recipient_id=u.id))
                ORDER BY last_at DESC""", (g.user["id"],)*8)
    unread_total = one("SELECT COUNT(*) n FROM messages WHERE recipient_id=? AND is_read=0",
                       (g.user["id"],))["n"]
    return jsonify(data=rows, unread_total=unread_total)

@app.get("/api/messages/<int:other_id>")
@auth()
def message_thread(other_id):
    other = one("SELECT id,name,email,role FROM users WHERE id=? AND status='active'", (other_id,))
    if not other or other_id == g.user["id"]:
        return jsonify(error="User not found"), 404
    run("UPDATE messages SET is_read=1 WHERE sender_id=? AND recipient_id=?",
        (other_id, g.user["id"]))
    rows = q("""SELECT m.*, u.name sender_name FROM messages m
                JOIN users u ON u.id=m.sender_id
                WHERE (m.sender_id=? AND m.recipient_id=?)
                   OR (m.sender_id=? AND m.recipient_id=?)
                ORDER BY m.id LIMIT 200""",
             (g.user["id"], other_id, other_id, g.user["id"]))
    return jsonify(other=other, data=rows)

@app.post("/api/messages")
@auth()
def send_message():
    d = request.get_json(force=True, silent=True) or {}
    body = (d.get("body") or "").strip()
    recipient = one("SELECT id,name FROM users WHERE id=? AND status='active'",
                    (d.get("recipient_id"),))
    if not recipient or recipient["id"] == g.user["id"]:
        return jsonify(error="Choose a valid recipient"), 422
    if not body: return jsonify(error="Write a message first"), 422
    if len(body) > 4000: return jsonify(error="Message is too long (max 4000 characters)"), 422
    rid = run("INSERT INTO messages(sender_id,recipient_id,body) VALUES(?,?,?)",
              (g.user["id"], recipient["id"], body))
    notify([recipient["id"]], f"New message from {g.user['name']}", body[:160])
    return jsonify(data=one("SELECT * FROM messages WHERE id=?", (rid,))), 201

@app.get("/api/messages/people")
@auth()
def message_people():
    term = request.args.get("q", "").strip()
    rows = q("""SELECT id,name,email,role FROM users
                WHERE id!=? AND status='active' AND (name LIKE ? OR email LIKE ?)
                ORDER BY role,name LIMIT 30""",
             (g.user["id"], f"%{term}%", f"%{term}%"))
    return jsonify(data=rows)

@app.get("/api/calendar")
@auth()
def calendar_events():
    """Classes (weekly timetable expanded to dates) + assignment/quiz
    deadlines in a date range, scoped to the caller's courses."""
    from datetime import timedelta as _td
    def parse(name, default):
        try: return date.fromisoformat(request.args.get(name, ""))
        except ValueError: return default
    start = parse("from", date.today().replace(day=1))
    end = parse("to", start + _td(days=41))
    if end < start: start, end = end, start
    if (end - start).days > 92: end = start + _td(days=92)
    u, role = g.user, g.user["role"]
    if role == "student":
        scope, args = "c.id IN (SELECT course_id FROM enrollments WHERE student_id=?)", [u["id"]]
    elif role == "teacher":
        scope, args = "c.teacher_id=?", [u["id"]]
    else:
        scope, args = "1=1", []
    events = []
    slots = q(f"""SELECT t.day,t.start_time,t.end_time,t.room,c.code,c.title
                  FROM timetable t JOIN courses c ON c.id=t.course_id WHERE {scope}""", args)
    day_names = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
    d = start
    while d <= end:
        for slot in slots:
            if slot["day"] == day_names[d.weekday()]:
                events.append({"date": d.isoformat(), "kind": "class",
                               "title": f"{slot['code']} — {slot['title']}",
                               "time": f"{slot['start_time'] or ''}–{slot['end_time'] or ''}",
                               "detail": slot["room"] or ""})
        d += _td(days=1)
    for kind, table in (("assignment", "assignments"), ("quiz", "quizzes")):
        for r in q(f"""SELECT x.title,x.due_date,c.code FROM {table} x
                       JOIN courses c ON c.id=x.course_id
                       WHERE {scope} AND x.due_date BETWEEN ? AND ?""",
                   args + [start.isoformat(), end.isoformat()]):
            events.append({"date": r["due_date"], "kind": kind,
                           "title": f"{r['code']} — {r['title']}", "time": "", "detail": "Due date"})
    events.sort(key=lambda e: (e["date"], e["time"], e["title"]))
    return jsonify(data=events, **{"from": start.isoformat(), "to": end.isoformat()})

def grade_points(pct):
    """Percent -> 4.0-scale grade points (common university scale)."""
    for threshold, points in [(85,4.0),(80,3.7),(75,3.3),(70,3.0),(65,2.7),
                              (60,2.3),(55,2.0),(50,1.0)]:
        if pct >= threshold: return points
    return 0.0

@app.get("/api/my/academic-summary")
@auth("student")
def academic_summary():
    rows = q("""SELECT c.code,c.title,c.credit_hours,
                ROUND(AVG(100.0*gr.marks/gr.total),1) pct
                FROM grades gr JOIN courses c ON c.id=gr.course_id
                WHERE gr.student_id=? GROUP BY c.id ORDER BY c.code""", (g.user["id"],))
    credits = sum(r["credit_hours"] or 0 for r in rows)
    gpa = (round(sum(grade_points(r["pct"]) * (r["credit_hours"] or 0) for r in rows) / credits, 2)
           if credits else None)
    for r in rows: r["grade_points"] = grade_points(r["pct"])
    att = one("""SELECT COUNT(*) total, SUM(status='present') present,
                 SUM(status='late') late FROM attendance WHERE student_id=?""", (g.user["id"],))
    attendance_pct = (round(100.0 * (att["present"] or 0) / att["total"], 1)
                      if att["total"] else None)
    threshold_row = one("SELECT value FROM settings WHERE key='attendance_threshold'")
    threshold = float(threshold_row["value"]) if threshold_row else 75.0
    alerts = []
    for r in rows:
        if r["pct"] < 50: alerts.append(f"{r['code']}: grade {r['pct']}% is below passing (50%)")
        elif r["pct"] < 60: alerts.append(f"{r['code']}: grade {r['pct']}% needs improvement")
    if attendance_pct is not None and attendance_pct < threshold:
        alerts.append(f"Attendance {attendance_pct}% is below the required {threshold:g}%")
    standing = ("No grades yet" if gpa is None else
                "Dean's List" if gpa >= 3.5 else "Good Standing" if gpa >= 2.0
                else "Academic Probation")
    return jsonify(gpa=gpa, standing=standing, graded_credits=credits,
                   attendance_pct=attendance_pct, attendance_threshold=threshold,
                   courses=rows, alerts=alerts)

@app.get("/api/reports/at-risk")
@auth("admin", "teacher")
def at_risk():
    """Students below passing grade or attendance threshold, per course."""
    where, args = ("1=1", []) if g.user["role"] == "admin" else ("c.teacher_id=?", [g.user["id"]])
    threshold_row = one("SELECT value FROM settings WHERE key='attendance_threshold'")
    threshold = float(threshold_row["value"]) if threshold_row else 75.0
    rows = q(f"""SELECT u.id student_id, u.name student, u.email, c.code course_code,
                 c.title course,
                 (SELECT ROUND(AVG(100.0*gr.marks/gr.total),1) FROM grades gr
                  WHERE gr.student_id=u.id AND gr.course_id=c.id) grade_pct,
                 (SELECT ROUND(100.0*SUM(a.status='present')/COUNT(*),1) FROM attendance a
                  WHERE a.student_id=u.id AND a.course_id=c.id) attendance_pct
                 FROM enrollments e JOIN users u ON u.id=e.student_id
                 JOIN courses c ON c.id=e.course_id WHERE {where}""", args)
    risky = []
    for r in rows:
        reasons = []
        if r["grade_pct"] is not None and r["grade_pct"] < 50:
            reasons.append(f"grade {r['grade_pct']}%")
        if r["attendance_pct"] is not None and r["attendance_pct"] < threshold:
            reasons.append(f"attendance {r['attendance_pct']}%")
        if reasons: risky.append({**r, "reasons": ", ".join(reasons)})
    risky.sort(key=lambda r: (r["grade_pct"] if r["grade_pct"] is not None else 100))
    return jsonify(data=risky, attendance_threshold=threshold)

@app.get("/api/my/timetable.pdf")
@auth()
def timetable_pdf():
    u, role = g.user, g.user["role"]
    if role == "student":
        scope, args = "c.id IN (SELECT course_id FROM enrollments WHERE student_id=?)", [u["id"]]
    elif role == "teacher":
        scope, args = "c.teacher_id=?", [u["id"]]
    else:
        scope, args = "1=1", []
    rows = q(f"""SELECT t.day,t.start_time,t.end_time,t.room,c.code,c.title,u.name teacher
                 FROM timetable t JOIN courses c ON c.id=t.course_id
                 LEFT JOIN users u ON u.id=c.teacher_id WHERE {scope}""", args)
    order = {d: i for i, d in enumerate(
        ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"])}
    rows.sort(key=lambda r: (order.get(r["day"], 9), r["start_time"] or ""))
    uni = one("SELECT value FROM settings WHERE key='university_name'")
    lines = [(uni["value"] if uni else "EduSphere University", 24),
             ("Weekly Timetable", 18),
             (f"{u['name']} ({role})  -  generated {date.today()}", 12), ("", 11)]
    current = None
    for r in rows:
        if r["day"] != current:
            current = r["day"]; lines.append(("", 6)); lines.append((current, 15))
        lines.append((f"  {r['start_time'] or ''}-{r['end_time'] or ''}  {r['code']} {r['title']}"
                      f"  |  {r['room'] or ''}  |  {r['teacher'] or ''}", 11))
    if not rows: lines.append(("No classes scheduled yet.", 12))
    return Response(make_pdf(lines), mimetype="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=timetable.pdf"})

@app.get("/api/reports/attendance.csv")
@auth("admin", "teacher")
def attendance_csv():
    where, args = ("1=1", []) if g.user["role"] == "admin" else ("c.teacher_id=?", [g.user["id"]])
    rows = q(f"""SELECT u.name student, u.email, c.code course_code, c.title course,
                 COUNT(a.id) sessions, SUM(a.status='present') present,
                 SUM(a.status='absent') absent, SUM(a.status='late') late,
                 ROUND(100.0*SUM(a.status='present')/COUNT(a.id),1) attendance_pct
                 FROM enrollments e JOIN users u ON u.id=e.student_id
                 JOIN courses c ON c.id=e.course_id
                 LEFT JOIN attendance a ON a.student_id=u.id AND a.course_id=c.id
                 WHERE {where} GROUP BY u.id, c.id ORDER BY c.code, u.name""", args)
    buf = io.StringIO()
    fields = ["student","email","course_code","course","sessions","present","absent","late","attendance_pct"]
    w = csv.DictWriter(buf, fieldnames=fields); w.writeheader(); w.writerows(rows)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=attendance-register.csv"})

@app.post("/api/courses/<int:cid>/certificate")
@auth("student")
def claim_certificate(cid):
    """Auto-earned certificate: enrolled + all lessons complete (if any)
    + passing grade average (if graded). Idempotent."""
    course = one("SELECT * FROM courses WHERE id=?", (cid,))
    if not course: return jsonify(error="Course not found"), 404
    if not one("SELECT id FROM enrollments WHERE student_id=? AND course_id=?", (g.user["id"], cid)):
        return jsonify(error="Enroll in this course first"), 403
    existing = one("SELECT * FROM certificates WHERE student_id=? AND course_id=?",
                   (g.user["id"], cid))
    if existing:
        return jsonify(message="Certificate already issued", certificate=existing)
    total = one("SELECT COUNT(*) n FROM lessons WHERE course_id=?", (cid,))["n"]
    done = one("""SELECT COUNT(*) n FROM lesson_progress lp JOIN lessons l ON l.id=lp.lesson_id
                  WHERE lp.student_id=? AND l.course_id=? AND lp.completed=1""",
               (g.user["id"], cid))["n"]
    grade = one("""SELECT ROUND(AVG(100.0*marks/total),1) pct FROM grades
                   WHERE student_id=? AND course_id=?""", (g.user["id"], cid))["pct"]
    reasons = []
    if total and done < total: reasons.append(f"complete all lessons ({done}/{total} done)")
    if grade is not None and grade < 50: reasons.append(f"reach a passing grade (now {grade}%)")
    if not total and grade is None:
        reasons.append("finish course activities first (no lessons or grades yet)")
    if reasons:
        return jsonify(error="Not eligible yet: " + "; ".join(reasons)), 400
    code = f"EDU-{cid:03d}-{g.user['id']:04d}-{uuid.uuid4().hex[:6].upper()}"
    cert_id = run("INSERT INTO certificates(student_id,course_id,title,code) VALUES(?,?,?,?)",
                  (g.user["id"], cid,
                   f"Certificate of Completion — {course['code']} {course['title']}", code))
    notify([g.user["id"]], "🎓 Certificate earned",
           f"You earned a certificate for {course['code']} {course['title']}.")
    audit("certificate_earned", "certificates", cert_id, code)
    return jsonify(message="🎓 Certificate earned!", certificate=one(
        "SELECT * FROM certificates WHERE id=?", (cert_id,))), 201

@app.get("/api/certificates/verify/<code>")
def verify_certificate(code):
    """Public verification: anyone with a certificate code can confirm it
    is genuine. Returns only certificate facts, never private data."""
    row = one("""SELECT cert.title, cert.code, cert.issued_at, u.name student,
                 c.code course_code, c.title course
                 FROM certificates cert JOIN users u ON u.id=cert.student_id
                 LEFT JOIN courses c ON c.id=cert.course_id
                 WHERE UPPER(cert.code)=UPPER(?)""", (code.strip(),))
    if not row:
        return jsonify(valid=False, error="No certificate found with that code"), 404
    uni = one("SELECT value FROM settings WHERE key='university_name'")
    return jsonify(valid=True, university=uni["value"] if uni else "EduSphere University", **row)

@app.get("/api/my/achievements")
@auth("student")
def achievements():
    uid = g.user["id"]
    def n(sql, args=(uid,)): return one(sql, args)["n"]
    enrolled = n("SELECT COUNT(*) n FROM enrollments WHERE student_id=?")
    lessons = n("SELECT COUNT(*) n FROM lesson_progress WHERE student_id=? AND completed=1")
    submissions = n("SELECT COUNT(*) n FROM submissions WHERE student_id=?")
    best_quiz = one("""SELECT MAX(100.0*score/total) pct FROM quiz_attempts
                       WHERE student_id=? AND total>0""", (uid,))["pct"] or 0
    att = one("""SELECT COUNT(*) total, SUM(status='present') present
                 FROM attendance WHERE student_id=?""", (uid,))
    att_pct = 100.0 * (att["present"] or 0) / att["total"] if att["total"] else 0
    certs = n("SELECT COUNT(*) n FROM certificates WHERE student_id=?")
    posts = n("""SELECT (SELECT COUNT(*) FROM discussions WHERE author_id=?)
                 + (SELECT COUNT(*) FROM discussion_replies WHERE author_id=?) n""", (uid, uid))
    avg_grade = one("""SELECT AVG(100.0*marks/total) pct FROM grades
                       WHERE student_id=?""", (uid,))["pct"] or 0
    badges = [
        ("🌱", "First Steps", "Enroll in your first course", enrolled >= 1, f"{enrolled} course(s)"),
        ("📚", "Bookworm", "Enroll in 3 or more courses", enrolled >= 3, f"{enrolled}/3 courses"),
        ("🎬", "Lesson Explorer", "Complete 5 lessons", lessons >= 5, f"{lessons}/5 lessons"),
        ("🏆", "Lesson Master", "Complete 15 lessons", lessons >= 15, f"{lessons}/15 lessons"),
        ("✍️", "Assignment Pro", "Submit 3 assignments", submissions >= 3, f"{submissions}/3 submissions"),
        ("❓", "Quiz Ace", "Score 80% or more on a quiz", best_quiz >= 80, f"best {best_quiz:.0f}%"),
        ("⏰", "Always Present", "Keep attendance at 90% or above", att["total"] >= 5 and att_pct >= 90,
         f"{att_pct:.0f}% attendance"),
        ("💬", "Community Voice", "Post 3 times in discussions", posts >= 3, f"{posts}/3 posts"),
        ("⭐", "High Achiever", "Reach an 85% average grade", avg_grade >= 85, f"{avg_grade:.0f}% average"),
        ("🎓", "Certificate Earner", "Earn a course certificate", certs >= 1, f"{certs} certificate(s)"),
    ]
    data = [{"icon": i, "name": name, "description": desc, "earned": bool(e), "progress": prog}
            for i, name, desc, e, prog in badges]
    days = {r["d"] for r in q("""SELECT DISTINCT substr(completed_at,1,10) d FROM lesson_progress
              WHERE student_id=? AND completed=1 AND completed_at IS NOT NULL
            UNION SELECT DISTINCT substr(submitted_at,1,10) FROM submissions WHERE student_id=?
            UNION SELECT DISTINCT substr(attempted_at,1,10) FROM quiz_attempts WHERE student_id=?
            UNION SELECT DISTINCT substr(created_at,1,10) FROM discussions WHERE author_id=?""",
            (uid, uid, uid, uid)) if r["d"]}
    from datetime import date, timedelta
    streak, cursor = 0, date.today()
    if cursor.isoformat() not in days: cursor -= timedelta(days=1)
    while cursor.isoformat() in days:
        streak += 1; cursor -= timedelta(days=1)
    return jsonify(data=data, earned=sum(b["earned"] for b in data), total=len(data),
                   streak_days=streak, active_days=len(days))

@app.get("/api/courses/<int:cid>/reviews")
@auth()
def list_reviews(cid):
    if not one("SELECT id FROM courses WHERE id=?", (cid,)):
        return jsonify(error="Course not found"), 404
    rows = q("""SELECT r.id,r.rating,r.comment,r.created_at,u.name student
                FROM course_reviews r JOIN users u ON u.id=r.student_id
                WHERE r.course_id=? ORDER BY r.created_at DESC""", (cid,))
    avg = round(sum(r["rating"] for r in rows) / len(rows), 1) if rows else None
    mine = one("SELECT rating,comment FROM course_reviews WHERE course_id=? AND student_id=?",
               (cid, g.user["id"]))
    return jsonify(data=rows, average=avg, count=len(rows), my_review=mine)

@app.post("/api/courses/<int:cid>/reviews")
@auth("student")
def add_review(cid):
    d = request.get_json(silent=True) or {}
    try: rating = int(d.get("rating"))
    except (TypeError, ValueError): return jsonify(error="Rating must be 1-5 stars"), 400
    if not 1 <= rating <= 5: return jsonify(error="Rating must be 1-5 stars"), 400
    if not one("SELECT id FROM courses WHERE id=?", (cid,)):
        return jsonify(error="Course not found"), 404
    if not one("SELECT id FROM enrollments WHERE student_id=? AND course_id=?",
               (g.user["id"], cid)):
        return jsonify(error="Only enrolled students can review this course"), 403
    run("""INSERT INTO course_reviews(course_id,student_id,rating,comment) VALUES(?,?,?,?)
           ON CONFLICT(course_id,student_id)
           DO UPDATE SET rating=excluded.rating, comment=excluded.comment,
                         created_at=CURRENT_TIMESTAMP""",
        (cid, g.user["id"], rating, str(d.get("comment") or "")[:1000]))
    return jsonify(message="Thanks for your review! ⭐")

@app.get("/api/my/tasks")
@auth()
def list_tasks():
    rows = q("""SELECT * FROM personal_tasks WHERE user_id=?
                ORDER BY done, due_date IS NULL, due_date, id""", (g.user["id"],))
    return jsonify(data=rows, open=sum(1 for r in rows if not r["done"]))

@app.post("/api/my/tasks")
@auth()
def add_task():
    d = request.get_json(force=True, silent=True) or {}
    title = str(d.get("title") or "").strip()
    if not title: return jsonify(error="Task title is required"), 400
    due = str(d.get("due_date") or "").strip() or None
    if due:
        try: date.fromisoformat(due)
        except ValueError: return jsonify(error="Due date must be YYYY-MM-DD"), 400
    tid = run("INSERT INTO personal_tasks(user_id,title,due_date) VALUES(?,?,?)",
              (g.user["id"], title[:200], due))
    return jsonify(message="Task added", id=tid), 201

@app.put("/api/my/tasks/<int:tid>")
@auth()
def toggle_task(tid):
    d = request.get_json(force=True, silent=True) or {}
    if not one("SELECT id FROM personal_tasks WHERE id=? AND user_id=?", (tid, g.user["id"])):
        return jsonify(error="Task not found"), 404
    run("UPDATE personal_tasks SET done=? WHERE id=?", (1 if d.get("done") else 0, tid))
    return jsonify(message="Task updated")

@app.delete("/api/my/tasks/<int:tid>")
@auth()
def delete_task(tid):
    if not one("SELECT id FROM personal_tasks WHERE id=? AND user_id=?", (tid, g.user["id"])):
        return jsonify(error="Task not found"), 404
    run("DELETE FROM personal_tasks WHERE id=?", (tid,))
    return jsonify(message="Task deleted")

@app.get("/api/my/export.json")
@auth()
def export_my_data():
    """Download everything EduSphere holds about you (privacy/portability).
    Never includes password hashes or other people's private data."""
    u, uid = g.user, g.user["id"]
    data = {
        "exported_at": now(), "service": "EduSphere",
        "profile": {k: u.get(k) for k in ("id", "name", "email", "role", "phone", "created_at")},
        "enrollments": q("""SELECT c.code,c.title,e.enrolled_at FROM enrollments e
                            JOIN courses c ON c.id=e.course_id WHERE e.student_id=?""", (uid,)),
        "grades": q("""SELECT c.code,gr.component,gr.marks,gr.total,gr.grade FROM grades gr
                       JOIN courses c ON c.id=gr.course_id WHERE gr.student_id=?""", (uid,)),
        "attendance": q("""SELECT c.code,a.date,a.status FROM attendance a
                           JOIN courses c ON c.id=a.course_id WHERE a.student_id=?""", (uid,)),
        "submissions": q("""SELECT a.title assignment,s.content,s.file_name,s.marks,s.feedback,s.submitted_at
                            FROM submissions s JOIN assignments a ON a.id=s.assignment_id
                            WHERE s.student_id=?""", (uid,)),
        "quiz_attempts": q("""SELECT z.title quiz,t.score,t.total,t.attempted_at FROM quiz_attempts t
                              JOIN quizzes z ON z.id=t.quiz_id WHERE t.student_id=?""", (uid,)),
        "certificates": q("SELECT title,code,issued_at FROM certificates WHERE student_id=?", (uid,)),
        "reviews": q("""SELECT c.code,r.rating,r.comment,r.created_at FROM course_reviews r
                        JOIN courses c ON c.id=r.course_id WHERE r.student_id=?""", (uid,)),
        "tasks": q("SELECT title,due_date,done FROM personal_tasks WHERE user_id=?", (uid,)),
        "notifications": q("SELECT title,body,is_read,created_at FROM notifications WHERE user_id=?", (uid,)),
        "messages_sent": q("""SELECT u.name recipient,m.body,m.created_at FROM messages m
                              JOIN users u ON u.id=m.recipient_id WHERE m.sender_id=?""", (uid,)),
        "courses_teaching": q("SELECT code,title FROM courses WHERE teacher_id=?", (uid,)),
    }
    return Response(json.dumps(data, indent=2, default=str), mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=edusphere-my-data.json"})

@app.get("/api/leaderboard")
@auth()
def leaderboard():
    """Top students by a transparent points score: average grade % +
    2 per completed lesson + 10 per certificate + 1 per discussion post.
    Shows names and scores only — never emails or private data."""
    rows = q("""SELECT u.id, u.name,
        ROUND(COALESCE((SELECT AVG(100.0*marks/total) FROM grades WHERE student_id=u.id),0),1) avg_grade,
        (SELECT COUNT(*) FROM lesson_progress WHERE student_id=u.id AND completed=1) lessons,
        (SELECT COUNT(*) FROM certificates WHERE student_id=u.id) certificates,
        (SELECT COUNT(*) FROM discussions WHERE author_id=u.id)
          + (SELECT COUNT(*) FROM discussion_replies WHERE author_id=u.id) posts
        FROM users u WHERE u.role='student' AND COALESCE(u.leaderboard_opt_out,0)=0""")
    for r in rows:
        r["points"] = round(r["avg_grade"] + 2 * r["lessons"]
                            + 10 * r["certificates"] + r["posts"], 1)
        r["is_you"] = r["id"] == g.user["id"]
    rows.sort(key=lambda r: -r["points"])
    your_rank = next((i + 1 for i, r in enumerate(rows) if r["is_you"]), None)
    return jsonify(data=rows[:10], your_rank=your_rank, total_students=len(rows),
                   opted_out=bool(g.user.get("leaderboard_opt_out")))

@app.get("/api/admin/system")
@auth("admin")
def system_status():
    tables = ["users","courses","enrollments","lessons","assignments","submissions",
              "quizzes","quiz_attempts","grades","attendance","announcements",
              "notifications","messages","discussions","certificates","audit_logs"]
    counts = {t: one(f"SELECT COUNT(*) n FROM {t}")["n"] for t in tables}
    uploads_dir = os.path.join(BASE, "uploads")
    uploads = [f for f in os.listdir(uploads_dir) if not f.startswith(".")] \
        if os.path.isdir(uploads_dir) else []
    return jsonify(
        version="3.0.2", server_time=now(),
        database_bytes=os.path.getsize(DB_PATH) if os.path.exists(DB_PATH) else 0,
        upload_files=len(uploads),
        upload_bytes=sum(os.path.getsize(os.path.join(uploads_dir, f)) for f in uploads),
        secret_is_default=SECRET == "dev-secret-change-in-production",
        counts=counts)

@app.get("/api/lessons/<int:lid>/notes")
@auth("student")
def get_lesson_note(lid):
    row = one("SELECT note,updated_at FROM lesson_notes WHERE lesson_id=? AND student_id=?",
              (lid, g.user["id"]))
    return jsonify(note=row["note"] if row else "", updated_at=row["updated_at"] if row else None)

@app.put("/api/lessons/<int:lid>/notes")
@auth("student")
def save_lesson_note(lid):
    lesson = one("SELECT course_id FROM lessons WHERE id=?", (lid,))
    if not lesson: return jsonify(error="Lesson not found"), 404
    if not one("SELECT id FROM enrollments WHERE student_id=? AND course_id=?",
               (g.user["id"], lesson["course_id"])):
        return jsonify(error="Enroll in this course to take notes"), 403
    d = request.get_json(force=True, silent=True) or {}
    note = str(d.get("note") or "")[:5000]
    run("""INSERT INTO lesson_notes(lesson_id,student_id,note) VALUES(?,?,?)
           ON CONFLICT(lesson_id,student_id)
           DO UPDATE SET note=excluded.note, updated_at=CURRENT_TIMESTAMP""",
        (lid, g.user["id"], note))
    return jsonify(message="Note saved 📝")

@app.get("/api/my/bookmarks")
@auth()
def list_bookmarks():
    rows = q("""SELECT c.id,c.code,c.title,c.credit_hours,u.name teacher_name
                FROM bookmarks b JOIN courses c ON c.id=b.course_id
                LEFT JOIN users u ON u.id=c.teacher_id
                WHERE b.user_id=? ORDER BY b.created_at DESC""", (g.user["id"],))
    return jsonify(data=rows)

@app.post("/api/courses/<int:cid>/bookmark")
@auth()
def toggle_bookmark(cid):
    if not one("SELECT id FROM courses WHERE id=?", (cid,)):
        return jsonify(error="Course not found"), 404
    existing = one("SELECT id FROM bookmarks WHERE user_id=? AND course_id=?",
                   (g.user["id"], cid))
    if existing:
        run("DELETE FROM bookmarks WHERE id=?", (existing["id"],))
        return jsonify(bookmarked=False, message="Bookmark removed")
    run("INSERT INTO bookmarks(user_id,course_id) VALUES(?,?)", (g.user["id"], cid))
    return jsonify(bookmarked=True, message="Bookmarked 🔖")

@app.get("/api/health")
def health():
    """Liveness + readiness: verifies the DB answers, so the host's health
    check fails (and restarts/alerts) if storage is broken, instead of
    reporting ok while every data request errors."""
    try:
        db().execute("SELECT 1").fetchone()
        db_status = "ok"
    except Exception:
        log.exception("health check: database unavailable")
        return jsonify(status="error", service="EduSphere API", version="3.0.2",
                       database="unavailable", time=now()), 503
    return jsonify(status="ok", service="EduSphere API", version="3.0.2",
                   database=db_status, uptime_seconds=int(time.time() - STARTED_AT),
                   time=now())
@app.get("/api/docs")
def api_docs():
    return jsonify(name="EduSphere API", auth="Bearer token from POST /api/auth/login",
        endpoints=["POST /api/auth/login|register", "GET/PUT /api/auth/me", "POST /api/auth/change-password",
                   "GET /api/dashboard", "GET /api/search?q=", "GET|POST /api/<resource>?search=&sort=&dir=&page=&per_page=&<field>=<value>",
                   "GET|PUT|DELETE /api/<resource>/<id>", "POST /api/courses/<id>/enroll",
                   "POST /api/assignments/<id>/submit", "POST /api/submissions/<id>/grade",
                   "GET|POST /api/quizzes/<id>/questions", "POST /api/quizzes/<id>/attempt",
                   "POST /api/attendance/bulk", "POST /api/lessons/<id>/complete", "GET /api/my/progress",
                   "POST /api/upload", "GET /api/my/transcript.pdf", "GET /api/reports/gradebook.csv", "GET /api/admin/backup", "GET /api/certificates/<id>/pdf", "GET /api/reports/summary|export?format=csv|pdf"],
        resources=sorted(RES.keys()))
@app.errorhandler(500)
def internal_error(err):
    log.exception("unhandled server error on %s %s", request.method, request.path)
    if request.path.startswith("/api/"):
        return jsonify(error="Internal server error. Please try again."), 500
    return send_from_directory(app.static_folder, "index.html"), 500
@app.errorhandler(413)
def too_large(_):
    return jsonify(error="File too large (max 25 MB)."), 413
@app.errorhandler(404)
def not_found(_):
    if request.path.startswith("/api/"): return jsonify(error="Not found"), 404
    return send_from_directory(app.static_folder, "index.html")
@app.route("/")
def index(): return send_from_directory(app.static_folder, "index.html")

# ---------------------------------------------------------------- Seed
def seed():
    conn = connect_db()
    conn.executescript(SCHEMA)
    for ddl in ("ALTER TABLE lesson_progress ADD COLUMN completed_at TEXT",
                "ALTER TABLE users ADD COLUMN leaderboard_opt_out INTEGER DEFAULT 0",
                "ALTER TABLE announcements ADD COLUMN pinned INTEGER DEFAULT 0"):
        try: conn.execute(ddl)
        except sqlite3.OperationalError: pass
    conn.commit()
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]: conn.close(); return
    _cache = {}
    def pw(p):  # hash each distinct demo password once (fast first-run seeding)
        if p not in _cache: _cache[p] = generate_password_hash(p)
        return _cache[p]
    cur = conn.cursor()
    cur.executemany("INSERT INTO faculties(name,code,dean,description) VALUES(?,?,?,?)", [
        ("Faculty of Computing","FC","Dr. Sara Iqbal","Computer science, software and AI"),
        ("Faculty of Business","FB","Dr. Omar Farooq","Management, finance and marketing"),
        ("Faculty of Engineering","FE","Dr. Nadia Khan","Electrical and civil engineering")])
    cur.executemany("INSERT INTO departments(name,code,faculty_id,head) VALUES(?,?,?,?)", [
        ("Computer Science","CS",1,"Dr. Ali Raza"),("Software Engineering","SE",1,"Dr. Hina Shah"),
        ("Business Administration","BBA",2,"Dr. Omar Farooq"),("Electrical Engineering","EE",3,"Dr. Nadia Khan")])
    cur.executemany("INSERT INTO programs(name,code,department_id,degree,total_credits) VALUES(?,?,?,?,?)", [
        ("BS Computer Science","BSCS",1,"BS",130),("BS Software Engineering","BSSE",2,"BS",132),
        ("BBA","BBA",3,"BBA",124),("BS Electrical Engineering","BSEE",4,"BS",136)])
    cur.execute("INSERT INTO academic_sessions(name,start_date,end_date,is_current) VALUES('2026-27','2026-09-01','2027-06-30',1)")
    cur.executemany("INSERT INTO semesters(name,number,session_id,start_date,end_date) VALUES(?,?,?,?,?)", [
        ("Fall 2026 - Semester 1",1,1,"2026-09-01","2027-01-15"),("Spring 2027 - Semester 2",2,1,"2027-02-01","2027-06-15"),
        ("Fall 2026 - Semester 5",5,1,"2026-09-01","2027-01-15")])
    # Demo passwords are for the public demo only. Override them on a real
    # deployment (before first boot / on a fresh database) with
    # EDUSPHERE_ADMIN_PASSWORD / EDUSPHERE_TEACHER_PASSWORD /
    # EDUSPHERE_STUDENT_PASSWORD, or change them in Profile after login.
    admin_pw = os.environ.get("EDUSPHERE_ADMIN_PASSWORD", "Admin@123")
    teacher_pw = os.environ.get("EDUSPHERE_TEACHER_PASSWORD", "Teacher@123")
    student_pw = os.environ.get("EDUSPHERE_STUDENT_PASSWORD", "Student@123")
    users = [("System Admin","admin@edusphere.edu",pw(admin_pw),"admin",None,None,None),
             ("Dr. Ali Raza","teacher@edusphere.edu",pw(teacher_pw),"teacher",1,1,1),
             ("Dr. Hina Shah","hina@edusphere.edu",pw(teacher_pw),"teacher",2,2,1),
             ("Dr. Omar Farooq","omar@edusphere.edu",pw(teacher_pw),"teacher",3,3,1),
             ("Ayesha Khan","student@edusphere.edu",pw(student_pw),"student",1,1,1)]
    names = ["Bilal Ahmed","Fatima Noor","Usman Tariq","Zainab Ali","Hassan Raza","Maryam Asif","Ali Hamza",
             "Noor Fatima","Shahzaib Khan","Iqra Bibi","Danish Iqbal"]
    for i, n in enumerate(names, 2):
        users.append((n, f"student{i}@edusphere.edu", pw(student_pw), "student", 1+(i%3), 1+(i%3), 1))
    cur.executemany("INSERT INTO users(name,email,password_hash,role,department_id,program_id,semester_id) VALUES(?,?,?,?,?,?,?)", users)
    # ids: 1 admin, 2-4 teachers, 5-16 students
    courses = [
        ("CS101","Introduction to Programming","Python fundamentals, problem solving and logic.",3,1,1,1,2,None,1,60,"Mon/Wed 09:00","Lab 1"),
        ("CS201","Data Structures","Arrays, trees, graphs and algorithmic thinking.",3,1,1,3,2,1,1,50,"Tue/Thu 11:00","Room 204"),
        ("CS301","Database Systems","Relational modelling, SQL and transactions.",3,1,1,3,2,2,1,50,"Mon/Fri 13:00","Room 305"),
        ("SE210","Web Engineering","HTML, CSS, JavaScript, React and REST APIs.",3,2,2,3,3,1,1,55,"Wed/Fri 10:00","Lab 3"),
        ("SE320","Software Project Management","Agile planning, estimation and risk.",2,2,2,3,3,None,1,45,"Thu 14:00","Room 210"),
        ("MGT101","Principles of Management","Planning, organising and leadership.",3,3,3,1,4,None,1,70,"Mon/Wed 12:00","Hall A"),
        ("MKT201","Digital Marketing","SEO, social media and analytics.",3,3,3,3,4,6,1,60,"Tue 15:00","Room 118"),
        ("EE150","Circuit Analysis","DC/AC circuits and network theorems.",4,4,4,1,4,None,1,40,"Tue/Thu 09:00","EE Lab")]
    cur.executemany("""INSERT INTO courses(code,title,description,credit_hours,department_id,program_id,semester_id,
        teacher_id,prerequisite_id,session_id,capacity,schedule,room) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", courses)
    for cid in range(1, 9):
        for j, t in enumerate(["Welcome & course roadmap","Core concepts deep-dive","Hands-on workshop","Assessment review"], 1):
            cur.execute("INSERT INTO lessons(course_id,title,content,video_url,sort_order,duration_mins) VALUES(?,?,?,?,?,?)",
                        (cid, f"Week {j}: {t}", f"Study material for week {j}. Read, watch, then attempt the practice task.",
                         "https://www.youtube.com/watch?v=aqz-KE-bpKQ", j, 45))
            cur.execute("INSERT INTO resources(course_id,lesson_id,title,type,url) VALUES(?,?,?,?,?)",
                        (cid, cur.lastrowid, f"Week {j} slides (PDF)", "pdf", "https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf"))
        cur.execute("INSERT INTO assignments(course_id,title,description,due_date,max_marks,created_by) VALUES(?,?,?,?,?,2)",
                    (cid, "Assignment 1: Applied project", "Apply this unit's concepts to a real scenario. Submit a written report.", "2027-01-20", 100))
        cur.execute("INSERT INTO quizzes(course_id,title,description,duration_mins,total_marks,due_date,created_by) VALUES(?,?,?,?,?,?,2)",
                    (cid, "Quiz 1: Fundamentals", "Auto-graded multiple choice quiz.", 20, 4, "2027-01-25"))
        qz = cur.lastrowid
        for k in range(4):
            cur.execute("""INSERT INTO question_bank(course_id,question,option_a,option_b,option_c,option_d,correct,marks)
                           VALUES(?,?,?,?,?,?,?,1)""",
                        (cid, f"[{courses[cid-1][0]}] Which option best describes key concept {k+1} of this course?",
                         "It is the correct core concept", "An unrelated idea", "The opposite of the concept", "None of these", "A"))
            cur.execute("INSERT INTO quiz_questions(quiz_id,question_id) VALUES(?,?)", (qz, cur.lastrowid))
        for day, st, en in [("Monday","09:00","10:30"),("Wednesday","11:00","12:30")]:
            cur.execute("INSERT INTO timetable(course_id,day,start_time,end_time,room) VALUES(?,?,?,?,?)",
                        (cid, day, st, en, courses[cid-1][-1]))
    # enrollments: demo student in 4 courses, others spread out
    for sid in range(5, 17):
        for cid in [(sid % 8) + 1, ((sid+2) % 8) + 1, 1]:
            cur.execute("INSERT OR IGNORE INTO enrollments(student_id,course_id) VALUES(?,?)", (sid, cid))
    for cid in (2, 3, 4):
        cur.execute("INSERT OR IGNORE INTO enrollments(student_id,course_id) VALUES(5,?)", (cid,))
    # grades, attendance, submissions, attempts, progress
    for sid in range(5, 17):
        for cid in (1, 2):
            cur.execute("INSERT OR IGNORE INTO grades(student_id,course_id,component,marks,total,grade) VALUES(?,?, 'Midterm',?,100,?)",
                        (sid, cid, 55 + (sid*7+cid*3) % 45, "A" if (sid+cid) % 3 == 0 else "B"))
        for d in range(1, 9):
            cur.execute("INSERT OR IGNORE INTO attendance(course_id,student_id,date,status) VALUES(1,?,?,?)",
                        (sid, f"2026-12-{d:02d}", "absent" if (sid+d) % 7 == 0 else "present"))
    cur.execute("INSERT INTO submissions(assignment_id,student_id,content,marks,feedback,status) VALUES(1,5,'My applied project report...',88,'Strong analysis.','graded')")
    cur.execute("INSERT INTO submissions(assignment_id,student_id,content) VALUES(1,6,'Draft submission for review.')")
    cur.execute("INSERT INTO quiz_attempts(quiz_id,student_id,answers,score,total) VALUES(1,5,'{}',3,4)")
    for lid in (1, 2, 3):
        cur.execute("INSERT INTO lesson_progress(student_id,lesson_id,completed,completed_at) VALUES(5,?,1,CURRENT_TIMESTAMP)", (lid,))
    cur.executemany("INSERT OR IGNORE INTO course_reviews(course_id,student_id,rating,comment) VALUES(?,?,?,?)", [
        (1,6,5,"Excellent course — the examples made programming click for me."),
        (1,7,4,"Very good, assignments are challenging but fair."),
        (2,6,5,"Data structures explained beautifully with visuals.")])  # seed reviews
    cur.executemany("INSERT INTO announcements(title,body,audience,created_by) VALUES(?,?,?,1)", [
        ("Welcome to EduSphere","The Fall 2026 semester is live. Check your timetable and course pages.","all"),
        ("Library hours extended","The central library now stays open until 10 PM on weekdays.","students"),
        ("Faculty meeting Friday","All teaching staff: curriculum review at 3 PM in Hall B.","teachers")])
    for uid in range(1, 17):
        cur.execute("INSERT INTO notifications(user_id,title,body) VALUES(?,?,?)",
                    (uid, "Welcome to EduSphere", "Your account is ready. Explore your dashboard."))
    cur.execute("INSERT INTO certificates(student_id,course_id,title,code) VALUES(5,1,'Course Completion Certificate','EDU-DEMO2026')")
    cur.executemany("INSERT INTO settings(key,value) VALUES(?,?)", [
        ("university_name","EduSphere University"),("academic_year","2026-27"),
        ("support_email","support@edusphere.edu"),("grading_scale","A>=85, B>=70, C>=55, D>=50, F<50"),
        ("attendance_threshold","75")])
    cur.execute("INSERT INTO discussions(course_id,author_id,title,body) VALUES(1,2,?,?)",
                ("Welcome to CS101 — introduce yourself",
                 "Assalam-o-Alaikum everyone! Tell us your name, city, and one thing you want to build with programming this semester."))
    cur.execute("INSERT INTO discussion_replies(discussion_id,author_id,body) VALUES(1,5,?)",
                ("Wa-Alaikum-Assalam! I am Ayesha from Karachi. I want to build a small app for my family's shop.",))
    cur.execute("INSERT INTO discussions(course_id,author_id,title,body) VALUES(1,5,?,?)",
                ("Help: loops vs recursion for Assignment 1?",
                 "For the applied project, is a loop or recursion better for processing the list? What did others choose?"))
    cur.execute("INSERT INTO messages(sender_id,recipient_id,body) VALUES(2,5,?)",
                ("Welcome to CS101, Ayesha! If you get stuck on Assignment 1, message me here or post in the course discussion.",))
    cur.execute("INSERT INTO messages(sender_id,recipient_id,body,is_read) VALUES(5,2,?,1)",
                ("Thank you, Sir! I will start with the Week 1 lesson today.",))
    cur.execute("INSERT INTO audit_logs(user_id,action,entity,details) VALUES(1,'seed','system','Demo data created')")
    conn.commit(); conn.close()

try:
    seed()
    log.info("EduSphere ready: db=%s uploads=%s", DB_PATH, UPLOAD_DIR)
except Exception:
    log.exception("FATAL: database initialization/seed failed (db=%s)", DB_PATH)
    raise
if SECRET == "dev-secret-change-in-production":
    print("WARNING: using the default EDUSPHERE_SECRET — set a long random "
          "EDUSPHERE_SECRET environment variable before deploying publicly.")
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("DEBUG", "").strip().lower() in ("1", "true", "yes"))
