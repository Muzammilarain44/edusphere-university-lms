# EduSphere Changelog

## 3.0.2 — Render production stability
- /api/health now verifies the database and returns 503 if storage is
  unavailable (plus uptime), so host health checks are meaningful.
- SQLite: WAL mode, 30s busy timeout, synchronous=NORMAL — concurrent
  threaded requests wait instead of failing with "database is locked".
- Structured stderr logging (startup, seed failures, unhandled 500s);
  JSON 500/413 responses for API clients instead of HTML error pages.
- Gunicorn: gthread worker, graceful timeout, keepalive, periodic worker
  recycling, preload, captured app output in host logs.
- Frontend API calls: 90s timeout (cold-start friendly), one automatic
  GET retry, clear "server waking up" error instead of hanging.
- Service-worker cache version bumped so phones drop stale app shells.

## 3.0.1 — deployment readiness audit
- CORS is now opt-in via EDUSPHERE_CORS_ORIGIN (was wildcard); added
  X-Frame-Options, Permissions-Policy, and HSTS behind HTTPS (ProxyFix).
- EDUSPHERE_UPLOADS env var; DB/upload parent folders auto-created for
  persistent-disk deployments.
- Demo account passwords overridable via EDUSPHERE_ADMIN_PASSWORD /
  EDUSPHERE_TEACHER_PASSWORD / EDUSPHERE_STUDENT_PASSWORD on a fresh DB.
- Fixed DEBUG=0 enabling debug mode. Dockerfile: non-root user +
  healthcheck. docker-compose persists only the data volume (was mounting
  over the whole backend). render.yaml documents ephemeral-disk limits.

## 3.0.0 — final release
- Back-to-top button; full audit (no TODOs/placeholders/debug leftovers,
  no duplicate project files; PWA assets intentionally mirrored in
  frontend/public and the pre-built backend/static).
- docs/FINAL_CHECKLIST.md: Android/Termux run guide, laptop run guide,
  pre-deployment checklist, and a 5-minute-per-role feature test script.
- 64 API endpoints, 42 automated tests, 19 smoke checks.

## 2.5.0
- App footer with live version + Help/Profile shortcuts.
- 64 API endpoints, 41 automated tests, 19 smoke checks.

## 2.4.0
- Role-coloured avatar initials in the sidebar.
- 64 API endpoints, 40 automated tests, 19 smoke checks.

## 2.3.0
- Time-aware dashboard greeting + date (English/Urdu).
- 64 API endpoints, 39 automated tests, 19 smoke checks.

## 2.2.0
- Recently viewed courses on every dashboard.
- 64 API endpoints, 38 automated tests, 19 smoke checks.

## 2.1.0
- Pinned announcements (📌 first on dashboards).
- 64 API endpoints, 37 automated tests, 19 smoke checks.

## 2.0.0 — milestone release
- Consolidates v1.0-v1.9: full LMS for Admin/Teacher/Student, discussions,
  messaging, calendar, search, GPA/at-risk, certificates + public verification,
  achievements, streaks, leaderboard + privacy, reviews, tasks, reminders,
  notes, bookmarks, Help, dark mode, Urdu RTL, text-size, offline awareness,
  PWA, exports, backups, system status.
- README highlights refreshed. 64 API endpoints, 36 automated tests,
  19 smoke checks, all green.

## 1.9.0
- Leaderboard privacy opt-out (Profile -> Privacy).
- 64 API endpoints, 36 automated tests, 19 smoke checks.

## 1.8.0
- Student study streaks from real activity (lessons, submissions, quizzes, discussions).
- 64 API endpoints, 35 automated tests, 19 smoke checks.

## 1.7.0
- Offline banner + back-online toast for connection drops.
- 64 API endpoints, 34 automated tests, 19 smoke checks.

## 1.6.0
- Text-size accessibility (A-/A+, 85%-130%, remembered per device).
- 64 API endpoints, 33 automated tests, 19 smoke checks.

## 1.5.0
- In-app Help page for every role (مدد in Urdu) with guides + FAQ.
- 64 API endpoints, 32 automated tests, 19 smoke checks.

## 1.4.0
- Private per-lesson student notes (synced, teacher-blocked).
- Course bookmarks with dashboard section for quick access.
- 64 API endpoints, 31 automated tests, 19 smoke checks.

## 1.3.0
- Download-my-data JSON export (privacy/portability, no password hashes).
- Student leaderboard with transparent points formula + your rank.
- Admin system status: version, database/storage size, record counts,
  default-secret warning. 60 API endpoints, 29 tests, 17 smoke checks.

## 1.2.0
- Course ratings & reviews with star picker (enrolled students only).
- Personal study tasks on every dashboard (private, synced, overdue flags).
- Automatic deadline reminder notifications (once per deadline, no spam).
- Presentation pack: slide outline, 5-minute demo script, examiner Q&A.
- Keyboard shortcuts (/ d c m n ?). 26 automated tests, 14 smoke checks.

## 1.1.0
- Printable timetable PDF, attendance-register CSV, plain-language user guide.
- English/Urdu toggle with RTL layout; one-command smoke test script.
- Auto-earned certificates with eligibility feedback + public verification.
- Student achievements (10 badges from real activity).
- Complete API reference for all 51 endpoints. 22 automated tests.

## 1.0.0 — First complete release
- Full LMS: Admin / Teacher / Student roles, RBAC + row-level scoping,
  faculties/departments/programs/semesters/courses with prerequisites.
- Lessons, resources, assignments (text + file upload), question bank,
  auto-graded timed quizzes, grading, attendance, grades, certificates (PDF),
  transcripts (PDF), gradebook/report exports (CSV/PDF).
- Responsive cross-platform UI (desktop sidebar, mobile navigation, card
  tables), dark/light mode, installable PWA, global search, calendar,
  upcoming deadlines, course pages, discussion forums, private messaging,
  notifications with unread badges, GPA/standing/at-risk analytics.
- Admin: user management + CSV bulk import, structure management,
  announcements, settings, audit logs, database backup/restore.
- Security: hashed passwords, signed tokens, login throttling, upload
  whitelist, teacher-ownership and enrollment checks, CORS/security headers.
- Deployment: Render/Docker/Procfile configs, gunicorn tuning, GitHub
  Actions CI, backup/restore scripts. 16 automated tests.
