"""Avvio locale del server uvicorn nella cartella del backend."""

import os
import subprocess
import sys
import time

backend_dir = os.path.dirname(os.path.abspath(__file__))
proc = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
    cwd=backend_dir,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
)
print("Started PID:", proc.pid)
time.sleep(3)
