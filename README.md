# 🎓 EduSphere — University Learning Management System

A complete, working full-stack LMS: **React.js** frontend, **Python Flask REST API**,
**SQLite** database, **Chart.js** analytics. No paid APIs, no subscriptions, no AI APIs.
The React app is pre-built into `backend/static/`, so you only need Python to run it —
ideal from a mobile device (Termux) or any free host.

## Demo accounts (tap-to-login on the sign-in screen)

| Role    | Email                    | Password      |
|---------|--------------------------|---------------|
| Admin   | admin@edusphere.edu      | `Admin@123`   |
| Teacher | teacher@edusphere.edu    | `Teacher@123` |
| Student | student@edusphere.edu    | `Student@123` |

Extra seeded users: `hina@` / `omar@edusphere.edu` (teachers, `Teacher@123`),
`student2@` … `student12@edusphere.edu` (`Student@123`).
Change these passwords before any real deployment (Profile → Change password).

## Highlights (v3.0)

- **Three full roles** (Admin / Teacher / Student) with secure auth, RBAC and
  row-level privacy on **64 API endpoints**.
- **Learning**: courses with prerequisites/capacity, lessons + private notes,
  resources, assignment file uploads, timed auto-graded quizzes, discussions,
  private messaging, calendar, global search, bookmarks, personal tasks.
- **Insight**: GPA + academic standing, at-risk alerts, course analytics,
  gradebook/attendance exports, transcript + timetable PDFs, verifiable
  certificates (public check, demo code `EDU-DEMO2026`).
- **Motivation**: achievement badges, study streaks, leaderboard with privacy
  opt-out, course ratings/reviews.
- **Everywhere**: responsive phone/tablet/desktop, installable PWA, dark mode,
  English/Urdu (RTL), text-size accessibility, offline awareness, keyboard
  shortcuts, in-app Help.
- **Operations**: CSV bulk user import, database backup/restore, system status,
  audit logs, download-my-data export, **44 automated tests** + 19-check smoke
  test, Docker/Render/CI configs. See `CHANGELOG.md` for the full history.

**Final testing/deployment:** see `docs/FINAL_CHECKLIST.md` for the Android
(Termux) run guide, laptop run guide, pre-deployment checklist, and a
5-minute-per-role feature test script.

## Quick start

```bash
# Option A — one command
./run.sh            # Windows: run.bat

# Option B — manual
cd backend
pip install -r requirements.txt
python app.py
```

Open <http://localhost:5000>. On first run the SQLite database (`backend/edusphere.db`)
is created and seeded automatically with faculties, departments, programs, sessions,
semesters, 8 courses, lessons, resources, assignments, quizzes + question bank,
enrollments, grades, attendance, timetable, announcements and a demo certificate.
Delete `edusphere.db` and restart to reset to clean demo data.

### Frontend development (optional, needs Node 18+)

```bash
cd frontend
npm install
npm run dev      # Vite dev server, proxies /api to Flask on :5000
npm run build    # rebuilds into ../backend/static
```

## What each role can do (all wired to the API + database)

- **Admin** — statistics dashboard with charts, user management, courses, faculties,
  departments, degree programs, semesters, academic sessions, enrollments,
  announcements (fan-out to notifications), reports (CSV/PDF export), system
  settings, audit logs.
- **Teacher** — dashboard + course analytics, create/edit own courses, lessons,
  video/PDF resources (+ file upload), assignments, question bank, quizzes
  (attach questions), grading with feedback, bulk attendance marking, grades,
  enrolled-student list, timetable, announcements, certificates.
- **Student** — dashboard, browse & enroll (prerequisite + capacity enforced),
  my courses, semester timetable, lessons with video + mark-complete, resources,
  assignment submission, auto-graded quizzes (one attempt), results/grades,
  attendance, progress tracking, downloadable PDF certificates, notifications,
  profile + password settings. New students can self-register.

Every list screen supports **search, sorting, filtering and pagination**; forms are
validated on both client and server; loading, empty and error states are built in;
the layout is responsive/mobile-first with a collapsible sidebar.

## Cross-platform & responsive design

One responsive web app for every device — no separate mobile/desktop builds.
The same Flask backend + SQLite database serves all clients, so Admin, Teacher
and Student data is identical whether you sign in from a Windows/macOS laptop
(Chrome, Edge, Firefox, Safari) or an Android phone/tablet.

- **Desktop (>1100px):** fixed professional sidebar, multi-column dashboards,
  full data tables, side-by-side charts.
- **Tablet (≤1100px):** narrower sidebar, single-column chart grid.
- **Mobile (≤860px):** hamburger menu with slide-in navigation + backdrop,
  44px touch targets, 16px form inputs (prevents iOS auto-zoom), bottom-sheet
  modals, stacked toolbars, safe-area (notch) padding.
- **Small screens (≤700px):** every data table automatically becomes stacked
  labelled cards — no sideways scrolling to read records.
- Charts (Chart.js) resize fluidly with capped axis labels; layout uses
  `100dvh`, fluid grids and `overflow-x: hidden` guards for Safari/Chrome.
- API sends CORS headers so the same central backend can also be consumed by
  a frontend hosted on another origin/device during development.

## Install as an app (PWA)

EduSphere is an installable Progressive Web App on Android and desktop:
open it in Chrome/Edge, then **⋮ menu → Install app / Add to Home screen**
(desktop: install icon in the address bar). It launches full-screen with its
own icon like a native app, loads instantly on repeat visits via a service
worker, and still uses the same central backend/database. API data is never
cached, so grades, attendance and messages are always live. Note: browsers
only offer installation over HTTPS or on `localhost`/`127.0.0.1`.

## Security

- Passwords hashed with Werkzeug PBKDF2; never stored or returned in plain text.
- HMAC-SHA256 signed bearer tokens (7-day expiry), secret via `EDUSPHERE_SECRET` env var.
- Role-based access control **and** row-level scoping enforced server-side on every
  route (e.g. a student cannot read another student's grades; a teacher only sees
  their own courses' submissions).
- Parameterised SQL everywhere (no string-built queries with user input).

## Project structure

```
EduSphere/
├── backend/
│   ├── app.py            # Flask API: auth, RBAC, CRUD, workflows, PDF, seed data
│   ├── requirements.txt  # Flask + gunicorn only
│   ├── static/           # Pre-built React app (served by Flask)
│   └── uploads/          # User-uploaded files
├── frontend/
│   ├── src/App.jsx       # React app: all role screens, charts, CRUD UI
│   ├── src/styles.css    # Design system (responsive, sidebar, cards, tables)
│   └── package.json      # react, chart.js, vite
├── docs/                 # ARCHITECTURE.md · API.md · DATABASE_SCHEMA.md · DEPLOYMENT.md
├── tests/test_api.py     # pytest suite (auth, RBAC, CRUD, workflows, PDF)
├── Dockerfile · Procfile · run.sh · run.bat
└── README.md
```

## Transcripts, gradebook & backups

- **Students:** Grades page → *Download transcript (PDF)*.
- **Teachers/Admin:** Reports page → *Gradebook CSV* (teachers get only their
  own courses; admin gets the whole university).
- **Admin:** Settings page → *Download database backup* (a consistent SQLite
  snapshot). From a terminal: `python scripts/backup.py` saves a timestamped
  copy into `backups/`; `python scripts/restore.py backups/<file>.db`
  restores it (keeps the old database as `.bak`). Back up before upgrades.

## Earned certificates

Students who complete **all lessons** in a course with a **passing grade
average** can tap **🎓 Claim certificate** on the course page to earn a
certificate instantly (with a unique verification code and notification).
If they are not eligible yet, EduSphere tells them exactly what remains.
Teachers/Admin can still issue certificates manually.

Anyone can confirm a certificate is genuine: on the sign-in screen, use
**🔎 Verify a certificate** and enter its code (try the demo code
`EDU-DEMO2026`). Verification is public but reveals only the student's name,
course, university and issue date — never private data.

## Achievements

Students earn 10 badges from real activity — First Steps, Bookworm, Lesson
Explorer/Master, Assignment Pro, Quiz Ace, Always Present, Community Voice,
High Achiever and Certificate Earner — shown on the Progress page with
progress toward each locked badge.

## English / اردو

Tap **اردو** in the top bar to switch the navigation and main labels to Urdu
with a right-to-left layout (sidebar moves to the right, including the mobile
menu); tap **English** to switch back. The choice is remembered per device.
Course content itself stays in whatever language teachers write it.

Verify a running server any time with `python scripts/smoke_test.py`
(11 checks: health, all demo logins/dashboards, search, calendar, GPA, messages).

## GPA, standing & at-risk alerts

Students see a credit-weighted **GPA (4.0 scale)**, academic standing
(Dean's List / Good Standing / Academic Probation), overall attendance and
personal alerts (failing/at-risk grades, attendance below the configured
threshold) on the Progress page. Teachers and Admin get an **At-risk
students** list on the Reports page naming each student, course and reason —
teachers only see their own courses.

## Calendar

The **Calendar** page shows a month view of your classes (weekly timetable
expanded onto real dates) plus assignment and quiz deadlines, colour-coded
with a legend. Tap any day to see its schedule; navigate months or jump back
to Today. Students see their enrolled courses, teachers their own, Admin all.

## Private messaging

**Messages** in the menu (and the top-bar button with its own unread badge)
lets students, teachers and Admin message each other privately: search for a
person, open the conversation, and chat in a mobile-friendly bubble view.
Opening a conversation marks it read; recipients also get a notification.
Conversations are visible only to the two participants. A welcome message
from the CS101 teacher to the demo student is seeded.

## Discussion forums

Every course has a discussion forum (**Discussions** in the menu): students
and the course teacher can start threads and reply, with notifications to
classmates and the teacher on new threads, and to the author on replies.
Authors, the course teacher and Admin can delete threads/replies. Students
only see forums for courses they are enrolled in. Sample threads are seeded
in CS101.

## Course pages & bulk import

Every course has its own page (**Open course** from the course list or search):
description, instructor, credits, prerequisite, timetable, and — for enrolled
students, the course teacher and Admin — lessons (with completion ticks),
resources, assignments and quizzes in one place. Teachers/Admin also see the
enrolled-student list. Students who haven't enrolled yet see the course info
and an **Enroll now** button, but not the course content.

Admin can bulk-create accounts on the Users page with **Import users (CSV)**
(header: `name,email,password,role,phone`). Duplicate or invalid rows are
skipped and reported; valid rows are created immediately.

## Global search & deadlines

Every role has a **Search** page (sidebar / mobile menu) that searches courses,
lessons, assignments, quizzes, announcements and people in one box, respecting
each role's visibility. Dashboards show **Upcoming deadlines** — the next
assignment and quiz due dates for your courses.

## Dark mode & notifications

Use the **🌙 Dark / ☀️ Light** toggle in the top bar — the choice is remembered
on that device and defaults to your system preference. The Notifications
button shows a red badge with your unread count on every screen size.

## Deployment readiness — free online deployment (no laptop needed)

Repository: <https://github.com/Muzammilarain44/edusphere-university-lms>

**Option 1 — Render free tier (recommended public demo, uses `render.yaml`):**

1. Create a free account at <https://render.com> and sign in with GitHub.
2. **New → Blueprint**, select the `edusphere-university-lms` repository.
   Render reads `render.yaml` automatically (free plan, health check
   `/api/health`, `EDUSPHERE_SECRET` generated for you).
3. Click **Apply / Create** and wait for the first deploy to finish.
4. Open the `https://edusphere-….onrender.com` URL Render gives you.
   HTTPS is included, so the installable PWA works fully.
5. Sign in with a demo account (above). Free instances sleep when idle,
   so the first visit after a break can take ~30–60 seconds to wake.

> **Persistence warning (important):** Render's free disk is ephemeral.
> The SQLite database and uploaded files reset to the seeded demo data
> whenever the instance restarts or redeploys. That is ideal for a public
> demo, but do **not** store real university data there. For permanent
> data use a persistent disk/volume and set `EDUSPHERE_DB` +
> `EDUSPHERE_UPLOADS` to paths on it (see `docs/DEPLOYMENT.md`), or
> PythonAnywhere free tier where the SQLite file persists.

**Option 2 — Docker anywhere:** `docker compose up -d --build` (data is
kept in the `edusphere-data` volume; set a real `EDUSPHERE_SECRET` first).

**Environment variables:** `EDUSPHERE_SECRET` (required publicly),
`PORT`, `EDUSPHERE_DB`, `EDUSPHERE_UPLOADS`,
`EDUSPHERE_ADMIN_PASSWORD` / `EDUSPHERE_TEACHER_PASSWORD` /
`EDUSPHERE_STUDENT_PASSWORD` (replace demo passwords on a fresh database),
`EDUSPHERE_CORS_ORIGIN` (only if another site must call the API).
See `.env.example` and `docs/DEPLOYMENT.md`.

**Demo-account safety:** the demo passwords are public by design for the
live demo. Before using EduSphere with real users, override them with the
environment variables above or change them in Profile, and remove demo
accounts you do not need (Admin → Users).

## Testing

```bash
pip install pytest
python -m pytest tests -q     # 44 tests, uses a throwaway database
```

## Documentation

- [Architecture & implementation plan](docs/ARCHITECTURE.md)
- [API reference](docs/API.md) — also live at `GET /api/docs`
- [Database schema](docs/DATABASE_SCHEMA.md)
- [Deployment guide](docs/DEPLOYMENT.md) (free tiers: Render, Railway, PythonAnywhere, Docker, Termux)

## Honest limitations

- Video lessons link to external URLs (e.g. YouTube) rather than hosting/streaming
  video files — uploads are stored as files and downloadable, but there is no
  transcoding or adaptive streaming.
- No email sending (password reset is admin-assisted) and no real-time chat/websockets;
  notifications are in-app.
- SQLite suits a single university/department scale; for multi-server deployment,
  migrate to PostgreSQL (schema is standard SQL) — see deployment guide.
- The PDF generator is a minimal stdlib writer (clean text layout, no images/logos).
