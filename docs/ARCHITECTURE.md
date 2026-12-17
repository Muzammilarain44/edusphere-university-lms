# EduSphere — Architecture & Implementation Plan

## Phases (as built)
1. **Architecture & folders** — monorepo: `backend/` (Flask+SQLite), `frontend/` (React+Vite),
   `docs/`, `tests/`. React build output lands in `backend/static/` so one Python process
   serves everything (mobile-friendly, single free-tier dyno/container).
2. **Database & backend** — relational SQLite schema (24 tables, foreign keys, unique
   constraints), idempotent seed with realistic demo data, HMAC token auth, PBKDF2
   password hashing, server-side RBAC + row-level scoping, generic validated CRUD
   (search/sort/filter/pagination) plus workflow endpoints (enroll, submit, grade,
   quiz attempt with auto-grading, bulk attendance, lesson progress, PDF generation).
3. **Frontend** — React SPA: auth screens with demo login, role-based sidebar navigation,
   dashboards with Chart.js, a config-driven CRUD screen generator (columns/forms per
   resource) so every entity is manageable, workflow modals (submit/grade/quiz/attendance),
   progress + reports pages, profile settings. Responsive, accessible labels/focus states.
4. **Integration** — Vite dev proxy to Flask; production build served by Flask; file
   uploads; announcement → notification fan-out; audit logging on mutations.
5. **Testing & docs** — pytest API suite (auth, RBAC, CRUD, search/pagination, student &
   teacher workflows, PDF export); README, API, schema and deployment docs.

## Request flow
Browser (React SPA) → `Authorization: Bearer <token>` → Flask route → RBAC check →
row-scope filter → parameterised SQLite query → JSON. Errors return `{error: "..."}`
with 401/403/404/409/422 as appropriate; the UI surfaces them as toasts/inline alerts.

## Design decisions
- **No paid services**: stdlib token signing + PDF generation; only Flask (+gunicorn)
  on the backend, React + Chart.js on the frontend.
- **Config-driven CRUD**: one well-tested code path for 22 resources instead of 22
  hand-written copies — consistent validation, pagination and security.
- **Pre-built frontend**: running the app needs only Python; Node is only for
  frontend development.
