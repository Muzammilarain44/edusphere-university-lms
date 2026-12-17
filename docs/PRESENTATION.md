# EduSphere — Presentation & Demo Script

## One-line pitch
EduSphere is a complete, responsive university Learning Management System —
Admin, Teacher and Student — that runs free on any phone or laptop from a
single Python process, with no paid services.

## Slide outline (10 slides)
1. **Title** — EduSphere LMS · your name · university · date
2. **Problem** — scattered notices, manual attendance/grades, no single
   place for courses, deadlines and results; students live on phones.
3. **Solution** — one cross-platform web app (installable PWA), three roles,
   centralized database, English/Urdu, dark mode.
4. **Architecture** — React frontend (pre-built) + Flask REST API (64 endpoints) + SQLite; one process serves everything; diagram in
   `docs/ARCHITECTURE.md`.
5. **Student experience** — enroll, lessons, timed quizzes, file submissions,
   GPA/standing, achievements, calendar, reminders, certificates.
6. **Teacher experience** — courses, question bank, grading with feedback,
   bulk attendance, analytics, at-risk alerts, announcements.
7. **Admin experience** — university structure, CSV bulk import, reports,
   settings, audit logs, one-click backup.
8. **Security & quality** — hashed passwords, signed tokens, role + row-level
   access control, login throttling, upload whitelist, 43 automated tests,
   smoke-test script, CI.
9. **Demo** — live walkthrough (script below).
10. **Future work** — email notifications, PostgreSQL for multi-server scale,
    hosted video, mobile push notifications. **Questions.**

## 5-minute live demo script
Before: start the server, open the app, keep demo logins ready
(sign-in screen has one-tap demo buttons).

1. **(30s) Sign-in screen** — point out demo accounts + public certificate
   verification: enter `EDU-DEMO2026` → ✅ genuine.
2. **(90s) Student** — tap Student demo → dashboard stats/charts, upcoming
   deadlines, My tasks; open CS101 course page → lessons, reviews (⭐),
   Claim certificate; Progress → GPA, standing, achievement badges;
   Calendar → classes + deadlines; toggle 🌙 dark and اردو (RTL).
3. **(90s) Teacher** — sign out, tap Teacher demo → My Courses; Grading →
   grade a submission with feedback; Attendance → mark whole class;
   Course Analytics → at-risk students + gradebook CSV.
4. **(60s) Admin** — sign out, tap Admin demo → university stats; Users →
   CSV import; Reports; Settings → download database backup; Audit Logs.
5. **(30s) Phone proof** — resize the browser narrow (or show your phone):
   hamburger menu, card tables, installable app. Close with the pitch line.

## Likely questions & answers
- *Why SQLite?* Zero setup, perfect for single-server/department scale;
  schema is relational and migrates to PostgreSQL when needed.
- *Is it secure?* PBKDF2 password hashing, HMAC-signed expiring tokens,
  server-side RBAC + row scoping, throttling, upload whitelist — all tested.
- *Does it need internet/paid APIs?* No. Everything runs locally/free;
  video lessons link out (YouTube etc.) instead of paid streaming.
- *How do I run it?* `./run.sh` (or `python backend/app.py`), open
  `http://127.0.0.1:5000`. On Android: Termux + Python, same command.
- *Can it scale?* One process + gunicorn config + Docker/Render files are
  included; next step for many thousands of users is PostgreSQL + object
  storage, noted honestly in the README limitations.
