# EduSphere Deployment Guide (free options)

Set `EDUSPHERE_SECRET` to a long random string in production. The database file is
`backend/edusphere.db` (override with `EDUSPHERE_DB`); uploads live in
`backend/uploads/` (override with `EDUSPHERE_UPLOADS`). Point both at a
persistent disk/volume in production and back them up like any files.
Optional env vars: `EDUSPHERE_ADMIN_PASSWORD` / `EDUSPHERE_TEACHER_PASSWORD` /
`EDUSPHERE_STUDENT_PASSWORD` (demo passwords on a fresh DB),
`EDUSPHERE_CORS_ORIGIN` (cross-origin API access; unset = same-origin only).

## 1. Local / mobile (Termux on Android)
```bash
pkg install python git
git clone <your-repo> && cd EduSphere
./run.sh            # then open http://localhost:5000
```

## 2. Render (free tier, recommended demo) / Railway / Fly.io
Render: **New → Blueprint** → select the GitHub repo. `render.yaml` sets the
free plan, build/start commands, `/api/health` health check, and a generated
`EDUSPHERE_SECRET`. No laptop is needed after that; every push to `main`
redeploys automatically.
- **Free-tier persistence:** Render free disks are ephemeral — the database
  and uploads reset to seeded demo data on restart/redeploy. Fine for a
  public demo; not for real data. For permanent data attach a persistent
  disk (paid on Render) mounted at `/var/data` and set
  `EDUSPHERE_DB=/var/data/edusphere.db`,
  `EDUSPHERE_UPLOADS=/var/data/uploads`.
- Railway/Fly.io: build `pip install -r backend/requirements.txt`, start
  `cd backend && gunicorn -c gunicorn.conf.py app:app` (a `Procfile` is also
  included), set `EDUSPHERE_SECRET`, and attach a volume for the DB/uploads.

## 3. PythonAnywhere (free)
Upload the folder, create a Flask web app pointing at `backend/app.py` (`app` object),
install requirements in a virtualenv. SQLite file persists on the free tier.

## 4. Docker (any VPS / home server)
```bash
docker build -t edusphere .
docker run -p 5000:5000 -e EDUSPHERE_SECRET=change-me \
  -v edusphere-data:/app/backend edusphere
```
(Note: the volume keeps the DB/uploads; rebuild the image to update code.)

## 5. Scaling beyond SQLite
Schema is standard SQL. For multi-instance hosting, port `SCHEMA` to PostgreSQL,
swap `sqlite3` for `psycopg`, and store uploads in object storage. The API and
frontend need no changes.

## Frontend rebuild (only if you change React code)
```bash
cd frontend && npm install && npm run build   # outputs to backend/static
```
