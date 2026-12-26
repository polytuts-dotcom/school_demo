# Gyan Pravah International School – Digital Campus

A FastAPI + Jinja2 + SQLAlchemy school website and role-based portal prototype customized using public information currently displayed on https://gpischandauli.in/.

## Included

- Refreshed public school website for Nursery–Class XII with school profile, principal message, academics, facilities, contact details, admission enquiry form, public announcements and mandatory public disclosure page.
- Admin portal: teacher accounts, employee directory, student directory, public website CMS, school-wide announcements, admission enquiry pipeline, school events/calendar. Fees management is intentionally not included.
- Teacher portal: assigned-class student and parent account management, daily student-wise attendance, month-wise attendance review, academic-year (April–March) percentage, class notices, homework/assignments, Periodic Test and Final Exam subject-wise marks.
- Parent portal: linked children, current/previous month attendance, month-wise attendance percentage, academic-year attendance, last 30 days daily attendance, class homework, two exam result sections and school/class notices.
- Role checks are enforced on server routes. Teacher class access is checked server-side. Parent views are restricted to linked students.
- Passwords are hashed. Newly created accounts must change their password at first login.

## Important database / hosting note

This project is configured for PostgreSQL using `DATABASE_URL`. Render Free Web Services have an ephemeral filesystem, so SQLite is only a local-development fallback. Do **not** use SQLite on Render if you need data to survive redeploys/restarts.

Render's own Free PostgreSQL expires after 30 days, so it is not a persistent free database for an ongoing demo. Use an external PostgreSQL provider (for example, a PostgreSQL project from Neon or Supabase) and place its connection string in Render's `DATABASE_URL`, or choose a paid persistent Render PostgreSQL database. Provider quotas and availability may change. Render Free web services sleep after 15 minutes without traffic.

## Local run

1. Python 3.13.4 recommended.
2. `python -m venv .venv`
3. Activate the virtual environment.
4. `pip install -r requirements.txt`
5. Optional: set `DATABASE_URL` to a PostgreSQL URL. Without it, local SQLite `smartschool.db` is used.
6. Set `SECRET_KEY`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD` before first run.
7. `uvicorn app:app --reload`
8. Open `http://127.0.0.1:8000`.

## Render deployment

1. Create a PostgreSQL database with a provider that supports persistent storage. Copy its connection string.
2. Push the contents of this folder to the root of a GitHub repository.
3. In Render choose **New → Blueprint** and connect the repository, or create a Python Web Service with the commands below.
4. Set these environment variables in Render before first deploy:
   - `DATABASE_URL`: PostgreSQL connection URL (the app converts `postgres://` and `postgresql://` to psycopg driver URLs).
   - `ADMIN_EMAIL`: initial administrator email.
   - `ADMIN_PASSWORD`: strong initial administrator password (at least 8 characters).
   - `SECRET_KEY`: long random secret (Blueprint generates one).
   - `SEED_DEMO_USERS=true` for sample teacher/parent accounts; set false after the demo if not needed.
5. Build command: `pip install -r requirements.txt`
6. Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
7. After first login, Admin, Teacher and Parent demo accounts are forced to change their passwords.

## Demo credentials

Only use these in a non-production demo. The first login requires password change.

| Role | Email | Initial password |
|---|---|---|
| Admin (fallback if env vars omitted) | admin@gpischandauli.in | ChangeMe@2026 |
| Teacher | teacher.demo@gpischandauli.in | Teacher@123 |
| Parent | parent.demo@gpischandauli.in | Parent@123 |

Admin credentials should be configured using environment variables before first deployment. Do not share production passwords in a public repository.

## Workflow

- Admin creates teacher accounts and assigns classes using comma-separated values such as `Nursery-A,LKG-A,5-A,10-A`.
- Teachers create students and individual parent logins for their assigned classes. The same parent email can be linked to multiple children.
- Teachers publish class notices and homework only to assigned classes. These do not appear on the public homepage.
- Admin announcements appear on the public homepage and parent portal.
- Attendance records are retained for the full academic session; the teacher and parent UI shows daily/monthly detail and April–March annual percentage. Daily history is not deleted after 30 days.
- Results are limited to Periodic Test and Final Exam. Marks are stored per student, subject and academic session; resubmitting the same subject/exam updates that record.

## Public facts and content validation

The initial school details were taken from the school's official website and its Mandatory Public Disclosure page. Items shown there as “To be updated” remain explicitly marked pending in this prototype; no affiliation number, staff counts or certificates have been invented. The website's published student/educator counts are labelled as figures requiring confirmation. Replace the illustrative campus image with a current school-approved campus photo and upload verified official documents before public launch. The public disclosure page links to the currently published 2026–27 fee PDF; fee collection/management remains intentionally absent from the portal.

## Production checklist (before real student data)

- Configure a persistent PostgreSQL database and backups.
- Replace initial passwords; set a strong `SECRET_KEY`; set `SEED_DEMO_USERS=false` to stop creating demo accounts on future fresh databases, and deactivate/delete already-seeded demo users before production.
- Add CSRF protection, login throttling, audit logs, secure password reset and account recovery.
- Configure managed object storage for school gallery/documents; Render Free filesystem is ephemeral.
- Integrate WhatsApp Business Platform only after school consent, approved templates and provider setup. The current WhatsApp functionality is click-to-chat/share, not automated bulk delivery.
- Review privacy, consent, retention, child-data access and statutory disclosure with school management.
- Have the school verify every public fact, image, staff profile and certificate before launch.

## Health check

`GET /health` returns application status.
