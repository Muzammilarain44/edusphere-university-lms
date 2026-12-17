# EduSphere API Reference (v3.0.1)

Base URL: same origin as the app, e.g. `http://127.0.0.1:5000`.
All responses are JSON unless noted (PDF/CSV downloads). Errors return
`{"error": "message"}` with a 4xx status.

## Authentication
Send `Authorization: Bearer <token>` (from login/register; valid 7 days).

| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | `/api/auth/register` | public | Self-register as a student `{name,email,password}` |
| POST | `/api/auth/login` | public | Login `{email,password}` → `{token,user}` (throttled) |
| GET | `/api/auth/me` | any | Current user |
| PUT | `/api/auth/me` | any | Update name/email/phone |
| POST | `/api/auth/change-password` | any | `{current_password,new_password}` |
| GET | `/api/health` | public | Status + version |
| GET | `/api/docs` | public | Endpoint summary |

## Generic CRUD (22 resources)
Resources: `users, faculties, departments, programs, sessions, semesters,
courses, enrollments, lessons, resources, assignments, submissions,
question-bank, quizzes, quiz-attempts, attendance, grades, announcements,
notifications, timetable, certificates, settings, audit-logs`.

| Method | Path | Notes |
|---|---|---|
| GET | `/api/<resource>` | `?search=&sort=&page=&per_page=` + exact-match filters (e.g. `?course_id=1`) |
| GET | `/api/<resource>/<id>` | Row-level scoping enforced |
| POST | `/api/<resource>` | Validated; role + ownership checks |
| PUT | `/api/<resource>/<id>` | Partial update |
| DELETE | `/api/<resource>/<id>` | Role + ownership checks |

## Learning workflows
| Method | Path | Who | Purpose |
|---|---|---|---|
| GET | `/api/dashboard` | any | Role stats, charts data, upcoming deadlines |
| GET | `/api/courses/<id>/detail` | any | Course page (content locked until enrolled) |
| POST | `/api/courses/<id>/enroll` | student | Enroll (prerequisite + capacity checks) |
| POST | `/api/lessons/<id>/complete` | student | Mark lesson complete |
| POST | `/api/assignments/<id>/submit` | student | `{content,file_name}` |
| GET | `/api/quizzes/<id>/questions` | enrolled | Questions (no answers) |
| POST | `/api/quizzes/<id>/questions` | teacher | Attach `{question_ids:[...]}` |
| POST | `/api/quizzes/<id>/attempt` | enrolled | `{answers:{qid:"A"}}` → auto-graded score |
| POST | `/api/submissions/<id>/grade` | teacher | `{marks,feedback}` + notification |
| POST | `/api/attendance/bulk` | teacher | `{course_id,date,records:[{student_id,status}]}` |
| POST | `/api/courses/<id>/certificate` | student | Claim earned certificate (eligibility checked) |
| GET | `/api/certificates/<id>/pdf` | owner/teacher/admin | Certificate PDF |
| GET | `/api/certificates/verify/<code>` | **public** | Verify a certificate code |

## Student insights
| Method | Path | Purpose |
|---|---|---|
| GET | `/api/my/progress` | Per-course lessons/attendance/grades |
| GET | `/api/my/academic-summary` | GPA, standing, attendance, alerts |
| GET | `/api/my/achievements` | 10 badges with progress |
| GET | `/api/my/transcript.pdf` | Transcript PDF |
| GET | `/api/my/timetable.pdf` | Weekly timetable PDF (all roles, scoped) |
| GET | `/api/calendar?from=&to=` | Classes + deadlines (all roles, scoped) |
| GET | `/api/search?q=` | Global search (all roles, scoped) |
| GET/POST | `/api/my/tasks` | Personal study tasks |
| PUT/DELETE | `/api/my/tasks/<id>` | Complete / delete a task |
| GET/POST | `/api/courses/<id>/reviews` | Course ratings & reviews (post: enrolled students) |

## Communication
| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/api/discussions` | Course forum threads (`?course_id=`) |
| GET/DELETE | `/api/discussions/<id>` | Thread + replies / delete |
| POST/DELETE | `/api/discussions/<id>/replies[/<rid>]` | Reply / delete reply |
| GET | `/api/messages/conversations` | Inbox + unread total |
| GET | `/api/messages/people?q=` | Find people to message |
| GET | `/api/messages/<user_id>` | Thread (marks read) |
| POST | `/api/messages` | Send `{recipient_id,body}` |

## Reports, files, admin
| Method | Path | Who | Purpose |
|---|---|---|---|
| GET | `/api/reports/summary` | admin/teacher | Course performance |
| GET | `/api/reports/at-risk` | admin/teacher | At-risk students + reasons |
| GET | `/api/reports/gradebook.csv` | admin/teacher | Gradebook export |
| GET | `/api/reports/attendance.csv` | admin/teacher | Attendance register |
| GET | `/api/reports/export?format=csv\|pdf` | admin/teacher | Course performance export |
| POST | `/api/upload` | any | Multipart file upload (whitelist, 25 MB) |
| GET | `/api/files/<name>` | public link | Download uploaded file |
| POST | `/api/admin/import-users` | admin | CSV bulk user import |
| GET | `/api/admin/backup` | admin | Download SQLite database backup |
| GET | `/api/admin/system` | admin | Version, DB size, storage, record counts |
| GET | `/api/leaderboard` | any | Top students + your rank |
| GET | `/api/my/export.json` | any | Download all your own data (JSON) |
| GET/PUT | `/api/lessons/<id>/notes` | student | Private lesson notes |
| GET | `/api/my/bookmarks` | any | Bookmarked courses |
| POST | `/api/courses/<id>/bookmark` | any | Toggle course bookmark |
