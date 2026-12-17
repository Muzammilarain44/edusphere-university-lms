"""Production server settings (gunicorn). One worker + threads suits
SQLite's single-writer model; scale reads via threads, not processes."""
import os
bind = f"0.0.0.0:{os.environ.get('PORT', '5000')}"
workers = 1
threads = 8
timeout = 120
accesslog = "-"
errorlog = "-"
