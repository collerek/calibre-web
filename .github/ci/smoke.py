"""Starts Calibre-Web with an empty library and opens the main pages. usage: smoke.py <calibre-web folder>"""
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

PAGES = ["/", "/hot/stored", "/rated/stored", "/read/stored", "/unread/stored", "/discover/stored", "/archived/stored",
         "/author", "/series", "/category", "/publisher", "/language", "/ratings", "/formats", "/table", "/advsearch",
         "/search?query=test", "/me", "/tasks", "/stats", "/admin/view", "/admin/config", "/admin/viewconfig",
         "/admin/dbconfig", "/admin/usertable", "/admin/logfile"]
source, work = Path(sys.argv[1]).resolve(), Path(tempfile.mkdtemp())
port = "8083"
url = f"http://127.0.0.1:{port}"
log = work / "calibre-web.log"
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))


def get(path, data=None):
    try:
        with opener.open(url + path, data and urllib.parse.urlencode(data).encode(), timeout=30) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def start():
    process = subprocess.Popen([sys.executable, source / "cps.py", "-p", work / "app.db", "-o", log, "-i", "127.0.0.1"],
                               cwd=work, env={**os.environ, "CALIBRE_PORT": port})
    for _ in range(60):
        try:
            get("/login")
            return process
        except OSError:
            if process.poll() is not None:
                break
            time.sleep(1)
    process.kill()
    sys.exit("Calibre-Web did not start")


def stop(process):
    process.terminate()
    process.wait(30)


shutil.copy(source / "library" / "metadata.db", work)
stop(start())
with sqlite3.connect(work / "app.db") as settings:
    settings.execute("UPDATE settings SET config_calibre_dir = ?", (str(work),))
app = start()
try:
    token = re.search(r'name="csrf_token" value="([^"]+)"', get("/login")[1])[1]
    body = get("/login", {"csrf_token": token, "username": "admin", "password": "admin123", "next": "/"})[1]
    failed = [] if "/logout" in body else ["login"]
    for page in PAGES:
        status, _ = get(page)
        print(status, page)
        if status >= 400:
            failed.append(page)
finally:
    stop(app)
if "Traceback" in log.read_text():
    failed.append("traceback in log")
    print(log.read_text())
sys.exit(f"Failed: {', '.join(failed)}" if failed else 0)
