# EduSphere v3.0 — Final Testing & Free Deployment Checklist

## 1. Run on an Android phone (Termux, free)
1. Install **Termux** from F-Droid (not the Play Store version).
2. Extract `EduSphere.zip` (Files app → Downloads → Extract).
3. In Termux:
   ```bash
   termux-setup-storage
   pkg update -y && pkg install -y python unzip
   cd ~/storage/downloads
   unzip EduSphere.zip
   cd EduSphere/backend
   pip install -r requirements.txt
   python app.py
   ```
4. Keep Termux open, open Chrome to <http://127.0.0.1:5000>.
5. Test the three demo logins (see README), then change demo passwords.
6. Stop the server with Ctrl+C. Reset demo data by deleting
   `backend/edusphere.db` and restarting.

## 2. Run on a laptop/desktop (Windows/macOS/Linux)
```bash
./run.sh        # Windows: run.bat
```
Then open <http://localhost:5000>. Other devices on the same Wi-Fi can use
`http://<computer-ip>:5000`.

## 3. Before real use / free deployment
- [ ] Set a strong `EDUSPHERE_SECRET` environment variable (see `.env.example`).
      Admin → Settings warns while the default secret is in use.
- [ ] Change all demo passwords; create real Admin/Teacher/Student accounts
      (Admin → Users, or CSV bulk import).
- [ ] Use persistent storage for `backend/edusphere.db` and `backend/uploads/`
      (free tiers with ephemeral disks lose data on restart — see
      `docs/DEPLOYMENT.md` for Render/Docker options).
- [ ] Serve over HTTPS so the installable PWA and secure cookies work fully.
- [ ] Schedule database backups (Admin → Settings → Download backup, or
      `python scripts/backup.py`; restore with `scripts/restore.py`).
- [ ] Run `python scripts/smoke_test.py` against the deployed URL
      (set `EDUSPHERE_URL`) and confirm all checks pass.

## 4. Feature test script (5 minutes per role)
- **Admin**: dashboard charts → create user → CSV import → pin an
  announcement → Reports exports → system status → audit logs → backup.
- **Teacher**: create course → lesson + resource → assignment → grade a
  submission → question bank → timed quiz → bulk attendance → analytics.
- **Student**: enroll → complete lesson + private note → submit assignment
  with file → timed quiz → GPA/badges/streak/leaderboard → claim and
  verify certificate → transcript PDF → download my data.
- **All roles**: search, calendar, discussions, messages, notifications,
  dark mode, Urdu toggle, text size, Help page, offline banner.
