# EduSphere — Code Review Notes

## Reviewed areas
Auth & RBAC, row-level data scoping, teacher ownership on writes, student
enrollment checks, input validation / error handling, file uploads, frontend
session handling and form typing, responsive layout (see README).

## Findings fixed
1. **Teacher write ownership** — a teacher could previously edit/delete records
   belonging to another teacher's course via the generic CRUD API. Writes to
   courses and course-owned records (lessons, resources, assignments, question
   bank, quizzes, attendance, grades, timetable, certificates) and quiz
   question attachment / bulk attendance now require course ownership.
2. **Student enrollment checks** — quiz questions, quiz attempts and lesson
   completion now require enrollment in the course (assignment submission
   already did).
3. **Data scoping** — system settings are admin-only; announcements respect
   their audience (students no longer receive teacher announcements via API);
   teachers' user list no longer includes admin accounts.
4. **Login throttling** — 10 failed attempts per email+IP in 10 minutes → 429.
5. **Upload safety** — extension whitelist (documents/images/PDF/media);
   uploaded files download as attachments instead of rendering inline.
6. **Error handling** — invalid pagination, non-numeric marks/credit hours,
   duplicate emails and bad foreign keys return 4xx JSON instead of 500s.
7. **Frontend** — expired token (401) returns the user to the login screen;
   select fields send numeric IDs; blank password on user edit keeps the
   current password; modals close with the Escape key.
8. **Bulk attendance** ignores student IDs not enrolled in the course.

## Verified
`python -m pytest tests -q` — 7 tests, including regression tests for every
fix above (`test_code_review_hardening`).

## Known remaining limitations
See README "Honest limitations" (external video links, no email reset/chat,
SQLite single-server scale, text-layout PDFs). Login throttling is in-memory
(resets on restart; use a shared store if scaling to multiple instances).
