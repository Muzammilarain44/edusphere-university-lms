# EduSphere Database Schema (SQLite, foreign keys ON)

University structure: `faculties 1─n departments 1─n programs`; `academic_sessions 1─n semesters`.
`courses` belongs to department/program/semester/session, is taught by a `users` row
(role=teacher), has `credit_hours`, `capacity`, `schedule`, `room` and a self-referencing
`prerequisite_id → courses.id`.

| Table | Key columns & relationships |
|---|---|
| users | id, name, email UNIQUE, password_hash, role(admin/teacher/student), department_id→departments, program_id→programs, semester_id→semesters, phone, status |
| faculties | id, name, code UNIQUE, dean, description |
| departments | id, name, code UNIQUE, faculty_id→faculties, head |
| programs | id, name, code UNIQUE, department_id→departments, degree, duration_years, total_credits |
| academic_sessions | id, name, start/end_date, is_current |
| semesters | id, name, number, session_id→academic_sessions, start/end_date |
| courses | id, code UNIQUE, title, credit_hours, department/program/semester/session FKs, teacher_id→users, prerequisite_id→courses, capacity, status, schedule, room |
| enrollments | student_id→users, course_id→courses, status, UNIQUE(student,course) |
| lessons | course_id→courses, title, content, video_url, sort_order, duration_mins |
| resources | course_id, lesson_id→lessons, title, type(pdf/video/link/…), url, file_name |
| assignments | course_id, title, description, due_date, max_marks, created_by→users |
| submissions | assignment_id, student_id, content, file_name, marks, feedback, status, UNIQUE(assignment,student) |
| question_bank | course_id, question, option_a–d, correct(A–D), marks, difficulty |
| quizzes / quiz_questions | course_id, title, duration, total_marks / quiz_id+question_id UNIQUE |
| quiz_attempts | quiz_id, student_id, answers JSON, score, total, UNIQUE(quiz,student) |
| attendance | course_id, student_id, date, status(present/absent/late), UNIQUE(course,student,date) |
| grades | student_id, course_id, component, marks, total, grade, UNIQUE(student,course,component) |
| announcements / notifications | title, body, audience, course_id, created_by / user_id, is_read |
| timetable | course_id, day, start_time, end_time, room |
| certificates | student_id, course_id, title, issued_at, code UNIQUE |
| messages | sender_id, recipient_id, body, is_read, created_at |
| discussions / discussion_replies | course_id, author_id, title, body / discussion_id, author_id, body |
| lesson_progress | student_id, lesson_id, completed, UNIQUE(student,lesson) |
| settings / audit_logs | key UNIQUE+value / user_id, action, entity, entity_id, details, created_at |

Full DDL lives in `backend/app.py` (`SCHEMA`) and is applied + seeded on first run.
