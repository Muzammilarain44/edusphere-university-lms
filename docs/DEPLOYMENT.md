# EduSphere Deployment Guide (free options)

Set `EDUSPHERE_SECRET` to a long random string in production. The database file is
`backend/edusphere.db` (override with `EDUSPHERE_DB`); back it up like any file.

## 1. Local / mobile (Termux on Android)
```bash
pkg install python git
git clone <your-repo> && cd EduSphere
./run.sh            # then open http://localhost:5000
```

## 2. Render / Railway / Fly.io (free tiers)
- Build: `pip install -r backend/requirements.txt`
- Start: `cd backend && gunicorn app:app --bind 0.0.0.0:$PORT` (a `Procfile` is included)
- Add a persistent disk/volume for `backend/edusphere.db` + `backend/uploads/`,
  or data resets on redeploy. Set `EDUSPHERE_SECRET`.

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
