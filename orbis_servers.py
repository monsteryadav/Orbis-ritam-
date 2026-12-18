from primary_memory import PrimaryMemory
from orbis_memory import OrbisMemory
import os, socket, threading
from flask import Flask, send_from_directory, abort
from werkzeug.serving import make_server

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SANDBOX_HTML = "<html><body style='background:#070A13;color:#38BDF8;font-family:sans-serif;padding:24px'><h2>Orbis Live Sandbox (1525)</h2><p>Ready for live HTML/JS preview.</p></body></html>"
BLOCKED = {".env", "users.json", "site_config.json", "orbis_repos.json", ".orbis-memory.json", ".orbis-agents.json", ".orbis-workflows.json"}

def get_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]; s.close(); return ip
    except Exception:
        return "127.0.0.1"

app_2515 = Flask("orbis_2515")
@app_2515.route("/", defaults={"req_path": ""})
@app_2515.route("/<path:req_path>")
def serve_2515(req_path):
    target = os.path.abspath(os.path.join(BASE_DIR, req_path))
    if not target.startswith(BASE_DIR) or os.path.basename(target) in BLOCKED: abort(403)
    if os.path.isdir(target):
        items = [f for f in sorted(os.listdir(target)) if f not in BLOCKED and not f.startswith(".")]
        links = "".join(f'<li><a style="color:#38BDF8" href="/{os.path.join(req_path, f)}">{f}</a></li>' for f in items)
        return f"<html><body style='background:#070A13;color:#F8FAFC;font-family:sans-serif;padding:24px'><h2>Orbis Project Server (2515) · /{req_path}</h2><ul>{links}</ul></body></html>"
    return send_from_directory(os.path.dirname(target), os.path.basename(target))

app_1525 = Flask("orbis_1525")
@app_1525.route("/")
def serve_1525():
    p = os.path.join(BASE_DIR, "sandbox_preview.html")
    return open(p, encoding="utf-8").read() if os.path.exists(p) else SANDBOX_HTML

def set_sandbox_html(html_code):
    open(os.path.join(BASE_DIR, "sandbox_preview.html"), "w", encoding="utf-8").write(html_code)
    OrbisMemory().append({"type": "PREVIEW", "port": 1525, "bytes": len(html_code)})

def start_dual_servers():
    started = {}
    for srv_app, port in ((app_2515, 2515), (app_1525, 1525)):
        try:
            s = make_server("0.0.0.0", port, srv_app, threaded=True)
            threading.Thread(target=s.serve_forever, daemon=True).start()
            started[port] = True
        except (OSError, SystemExit):
            started[port] = False
    return started

if __name__ == "__main__":
    ip = get_lan_ip()
    st = start_dual_servers()
    print(f"✔ Port 2515 (Project Files): http://127.0.0.1:2515 | http://{ip}:2515 -> {st[2515]}")
    print(f"✔ Port 1525 (Live Sandbox):  http://127.0.0.1:1525 | http://{ip}:1525 -> {st[1525]}")
    threading.Event().wait()
