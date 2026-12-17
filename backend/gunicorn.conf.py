"""Production server settings (gunicorn). One worker + threads suits
SQLite's single-writer model; scale reads via threads, not processes.
Binds 0.0.0.0:$PORT as required by Render and similar hosts."""
import os
bind = f"0.0.0.0:{os.environ.get('PORT', '5000')}"
workers = 1
threads = 8
worker_class = "gthread"
timeout = 120            # kill a worker only if truly stuck >2 min
graceful_timeout = 30    # finish in-flight requests on redeploy/restart
keepalive = 5
max_requests = 1000      # recycle the worker periodically (memory hygiene)
max_requests_jitter = 100
preload_app = True       # import + seed once in the master, faster worker boot
accesslog = "-"
errorlog = "-"
loglevel = "info"
capture_output = True    # app stdout/stderr (incl. startup logs) -> host logs
