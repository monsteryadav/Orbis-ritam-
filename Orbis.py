import importlib.machinery, importlib.util, io, json, os, secrets, subprocess, threading, traceback
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timedelta
from flask import Flask, request, redirect, render_template, render_template_string, session, Response, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.serving import make_server
from orbis_memory import OrbisMemory
import orbis_servers
from primary_memory import PrimaryMemory
from orbis_twin_router import check_master_command, ask_twin
from orbis_automation import AgentRegistry, WorkflowQueue, _write as _auto_write

if os.path.exists(".env"):
    with open(".env", encoding="utf-8") as _ef:
        for _line in _ef:
            if "=" in _line and not _line.strip().startswith("#"):
                _k, _v = _line.strip().split("=", 1)
                os.environ.setdefault(_k, _v)

_spec = importlib.util.spec_from_loader("orbis_intel", importlib.machinery.SourceFileLoader("orbis_intel", "Orbis.intelligence"))
orbis_intel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(orbis_intel)

app = Flask(__name__)
import pathlib
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_DIR = pathlib.Path(PROJECT_DIR)
app.secret_key = os.environ.get("ORBIS_SECRET_KEY") or secrets.token_hex(32)
DATA_FILE, CONFIG_FILE, REPOS_FILE = "users.json", "site_config.json", "orbis_repos.json"
ADMIN_EMAIL = os.environ.get("ORBIS_ADMIN_EMAIL", "admin@northstar.com")
ADMIN_PASS = os.environ.get("ORBIS_ADMIN_PASS", "").strip()
ADMIN_NAME = os.environ.get("ORBIS_ADMIN_NAME", "Orbis Admin")
AUDIT_LOGS, RITAM_LOGS, INTEL_CHAT = [], [], []
EMP_LEVELS = {1: "L1 • Associate", 2: "L2 • Lead", 3: "L3 • Director"}
orbis_memory = OrbisMemory(".orbis-memory.json")
agent_registry = AgentRegistry(".orbis-agents.json")
workflow_queue = WorkflowQueue(".orbis-workflows.json")

THEMES = {
    "midnight": {"name": "Midnight Obsidian", "bg": "#0B0F19", "card": "#111827", "panel": "#0B0F19", "border": "#1E293B", "text": "#F8FAFC", "muted": "#94A3B8", "hero": "linear-gradient(135deg,#0B0F19 0%,#1E1B4B 100%)", "input_bg": "#060913", "gold": "#F59E0B"},
    "daylight": {"name": "Clean Daylight", "bg": "#F1F5F9", "card": "#FFFFFF", "panel": "#F8FAFC", "border": "#CBD5E1", "text": "#0F172A", "muted": "#475569", "hero": "linear-gradient(135deg,#1E1B4B 0%,#312E81 100%)", "input_bg": "#FFFFFF", "gold": "#D97706"},
    "emerald": {"name": "Emerald Carbon", "bg": "#070D09", "card": "#0D1512", "panel": "#070D09", "border": "#1A2E26", "text": "#ECFDF5", "muted": "#6EE7B7", "hero": "linear-gradient(135deg,#070D09 0%,#064E3B 100%)", "input_bg": "#040806", "gold": "#FBBF24"}
}
BRAND_SVG = """<svg width="28" height="28" style="flex-shrink:0;display:block" viewBox="0 0 100 100" fill="none" xmlns="http://w3.org"><circle cx="50" cy="50" r="44" stroke="#4F46E5" stroke-width="3"/><circle cx="50" cy="50" r="37" stroke="#4F46E5" stroke-width="1.5" stroke-dasharray="6 4"/><ellipse cx="50" cy="50" rx="30" ry="13" transform="rotate(-42 50 50)" stroke="#22D3EE" stroke-width="4.5"/><ellipse cx="50" cy="50" rx="30" ry="13" transform="rotate(42 50 50)" stroke="#3B82F6" stroke-width="4.5"/><circle cx="50" cy="50" r="8" fill="#F59E0B"/></svg>"""

DEFAULT_CONFIG = {"login_hero": "Order in\nevery cycle.", "login_title": "Welcome to Orbis Ritam", "login_sub": "Sign in to access your unified developer runtime.", "login_btn": "Sign in", "signup_hero": "Deterministic\nintelligence.", "signup_title": "Initialize Workspace", "signup_sub": "Provision your @orbis/ritam developer credentials.", "signup_btn": "Create account", "admin_hero": "Hello,\nSatyam.", "user_tasks_title": "Active Cycles & Tasks", "user_btn": "Add", "accent_color": "#6366F1", "default_theme": "daylight", "signup_locked": False, "broadcast": "", "emergency_until": ""}
BRAND_SVG = """<svg width="28" height="28" viewBox="0 0 64 64" fill="none" xmlns="http://w3.org"><circle cx="32" cy="32" r="26" stroke="#6366F1" stroke-width="3" stroke-dasharray="6 4"/><circle cx="32" cy="32" r="19" stroke="#818CF8" stroke-width="3"/><path d="M10 38C18 22 46 42 54 26" stroke="#6366F1" stroke-width="3.5" stroke-linecap="round"/><circle cx="32" cy="32" r="5.5" fill="#F59E0B"/></svg>"""
SHARED_HEAD = """<link rel="preconnect" href="https://googleapis.com"><link href="https://googleapis.com" rel="stylesheet">"""

def log_audit(actor, action):
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "local").split(",")[0].strip()
    AUDIT_LOGS.insert(0, {"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "actor": actor, "action": action, "ip": ip}); PrimaryMemory().record("APP_EVENT", f"{actor}: {action}"); orbis_memory.append({"type": "EVENT", "actor": actor, "action": action})
    del AUDIT_LOGS[30:]

def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f: json.dump(cfg, f, indent=2)

def load_config():
    if not os.path.exists(CONFIG_FILE): save_config(DEFAULT_CONFIG); return dict(DEFAULT_CONFIG)
    with open(CONFIG_FILE, "r", encoding="utf-8") as f: data = json.load(f)
    m = dict(DEFAULT_CONFIG); m.update(data); return m

def load_users():
    users = json.load(open(DATA_FILE, "r", encoding="utf-8")) if os.path.exists(DATA_FILE) else {}
    users.pop(ADMIN_EMAIL, None)
    for u in users.values():
        u.setdefault("suspended", False); u.setdefault("theme", "daylight"); u.setdefault("reset_token", "")
        u.setdefault("is_employee", False); u.setdefault("emp_level", 0); u.setdefault("emp_offer", 0); u.setdefault("tasks", [])
    return users

def save_users(users):
    with open(DATA_FILE, "w", encoding="utf-8") as f: json.dump({k: v for k, v in users.items() if k != ADMIN_EMAIL}, f, indent=2)

def load_repos():
    if not os.path.exists(REPOS_FILE):
        s = {"orbis-starter": {"owner": ADMIN_EMAIL, "commits": [{"ts": datetime.now().strftime("%Y-%m-%d %H:%M"), "msg": "Initial commit"}], "files": {"index.html": "<body style='background:#0B0F19;color:#F8FAFC;font-family:sans-serif;text-align:center;padding:40px;'><h1 style='color:#6366F1;'>Orbis Local Test Server (2515)</h1><p>Live preview active!</p></body>", "app.py": "print('Orbis Runtime Active')"}}}
        save_repos(s); return s
    return json.load(open(REPOS_FILE, "r", encoding="utf-8"))

def save_repos(repos):
    with open(REPOS_FILE, "w", encoding="utf-8") as f: json.dump(repos, f, indent=2)

def verify_pw(stored, plain):
    return check_password_hash(stored, plain) if stored.startswith(("pbkdf2:", "scrypt:")) else stored == plain

def active_theme(cfg, u=None):
    k = session.get("theme") or (u.get("theme") if u else None) or cfg.get("default_theme", "daylight")
    return THEMES.get(k, THEMES["daylight"]), k

test_app = Flask("orbis_test_server")

def _render_repo_file(repo_name, filepath="index.html"):
    repo = load_repos().get(repo_name)
    if not repo: return Response("<h3>Repository not found on Port 2515.</h3>", status=404, mimetype="text/html")
    files = repo.get("files", {})
    content = files.get(filepath) or files.get("index.html") or next(iter(files.values()), "Empty repo.")
    mime = "text/html" if filepath.endswith(".html") else ("text/css" if filepath.endswith(".css") else ("application/javascript" if filepath.endswith(".js") else "text/plain"))
    return Response(content, mimetype=mime)

@test_app.route("/")
def test_root():
    links = "".join([f"<li><a href='/ritam/host/2515/{r}/' style='color:#818CF8;'>ritam/host//2515 ({r})</a></li>" for r in load_repos()])
    return f"<body style='background:#0B0F19;color:#F8FAFC;font-family:sans-serif;padding:30px;'><h2>Orbis Local Test Server • Port 2515</h2><ul>{links}</ul></body>"

@test_app.route("/ritam/host/2515/<repo>/")
@test_app.route("/ritam/host/2515/<repo>/<path:filepath>")
def test_host_route(repo, filepath="index.html"): return _render_repo_file(repo, filepath)

@test_app.route("/ritam/<server_id>/2515/<repo>/")
@test_app.route("/ritam/<server_id>/2515/<repo>/<path:filepath>")
def test_net_route(server_id, repo, filepath="index.html"): return _render_repo_file(repo, filepath)

@app.route("/ritam/host/2515/<repo>/")
@app.route("/ritam/host/2515/<repo>/<path:filepath>")
def main_host_preview(repo, filepath="index.html"): return _render_repo_file(repo, filepath)

@app.route("/ritam/<server_id>/2515/<repo>/")
@app.route("/ritam/<server_id>/2515/<repo>/<path:filepath>")
def main_net_preview(server_id, repo, filepath="index.html"): return _render_repo_file(repo, filepath)

def start_port_2515():
    try: make_server("0.0.0.0", 25150, test_app, threaded=True).serve_forever()
    except Exception as e: print(f"[Port 2515] {e}")

AUTH_HTML = """<!DOCTYPE html><html><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Orbis Ritam</title>""" + SHARED_HEAD + """<style>
*{box-sizing:border-box;margin:0;padding:0}body{font-family:'Plus Jakarta Sans',sans-serif;background:{{ t.bg }};color:{{ t.text }};display:flex;justify-content:center;align-items:center;min-height:100vh;padding:16px;overflow-x:hidden}
.bg-spin{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;pointer-events:none;z-index:0}.bg-spin svg{width:min(85vw,640px);height:min(85vw,640px);opacity:0.18;animation:orbRot 80s linear infinite}@keyframes orbRot{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}
.card{position:relative;z-index:2;width:100%;max-width:420px;background:{{ t.card }};border:1px solid {{ t.border }};border-radius:20px;overflow:hidden;box-shadow:0 24px 48px rgba(0,0,0,0.4)}
.hero{background:{{ t.hero }};border-bottom:1px solid {{ t.border }};color:{{ t.hero_text }};padding:24px}.hero-top{display:flex;justify-content:space-between;align-items:center;margin-bottom:16px}
.orb-link{display:inline-flex;align-items:center;gap:9px;text-decoration:none;color:{{ t.hero_text }};font-weight:800;font-size:0.95rem;padding:5px 11px;border-radius:99px;background:rgba(99,102,241,0.2);border:1px solid rgba(99,102,241,0.45)}.orb-link svg{animation:orbRot 20s linear infinite}
.hero h1{font-size:1.9rem;line-height:1.15;white-space:pre-line;font-weight:700}main{padding:24px}.field{margin-bottom:13px}label{display:block;font-size:0.8rem;color:{{ t.muted }};margin-bottom:5px}
input{width:100%;padding:11px 13px;border:1px solid {{ t.border }};border-radius:10px;background:{{ t.input_bg }};color:{{ t.text }}}.btn{width:100%;padding:12px;background:{{ cfg.accent_color }};color:#fff;border:none;border-radius:10px;font-weight:700;cursor:pointer;margin-top:6px}
.err{background:rgba(239,68,68,0.14);color:#F87171;padding:9px;border-radius:9px;font-size:0.82rem;margin-bottom:12px}a{color:{{ cfg.accent_color }};text-decoration:none;font-weight:600}
</style></head><body><div class="bg-spin">""" + BRAND_SVG + """</div><div class="card"><header class="hero"><div class="hero-top">
<a href="/orbis" class="orb-link" title="Open Orbis Intelligence">""" + BRAND_SVG + """<span>ORBIS ✦</span></a>
<div style="display:flex;gap:6px;"><a href="/set-theme/midnight">🌑</a><a href="/set-theme/daylight">☀️</a><a href="/set-theme/emerald">🌲</a></div></div>
<h1>{{ cfg.signup_hero if is_signup else cfg.login_hero }}</h1></header><main>
<h2 style="margin-bottom:4px;">{{ cfg.signup_title if is_signup else cfg.login_title }}</h2><p style="color:{{ t.muted }};font-size:0.85rem;margin-bottom:16px;">{{ cfg.signup_sub if is_signup else cfg.login_sub }}</p>
{% if msg %}<div style="color:#34D399;font-size:0.82rem;margin-bottom:10px;">✓ {{ msg }}</div>{% endif %}{% if error %}<div class="err">{{ error }}</div>{% endif %}
<form action="{{ '/signup' if is_signup else '/login' }}" method="POST">
{% if is_signup %}<div class="field"><label>Developer Name</label><input name="name" required></div>{% endif %}
<div class="field"><label>Email</label><input name="username" type="email" required></div>
<div class="field"><label>Password</label><input name="password" type="password" required></div>
<button type="submit" class="btn">{{ cfg.signup_btn if is_signup else cfg.login_btn }}</button></form>
<p style="margin-top:16px;text-align:center;font-size:0.84rem;color:{{ t.muted }};">{% if is_signup %}Already initialized? <a href="/">Sign in</a>{% else %}New here? <a href="/signup">Create account</a> • <a href="/orbis">Ask Orbis ✦</a>{% endif %}</p>
</main></div></body></html>"""

SHARED_CSS = """*{box-sizing:border-box;margin:0;padding:0}body{font-family:'Plus Jakarta Sans',sans-serif;background:#0B0F19;color:#F8FAFC;display:flex;justify-content:center;padding:16px;min-height:100vh}
.shell{width:100%;max-width:1100px;background:rgba(17,24,39,0.78);backdrop-filter:blur(12px);border:1px solid #1E293B;border-radius:20px;overflow:hidden;box-shadow:0 24px 48px rgba(0,0,0,0.4)}
.topbar{background:rgba(11,15,25,0.94);border-bottom:1px solid #1E293B;padding:12px 18px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px}
.orb-btn{display:flex;align-items:center;gap:9px;text-decoration:none;color:#F8FAFC;font-weight:800;font-size:0.9rem;padding:5px 11px;border-radius:12px;border:1px solid rgba(99,102,241,0.4);background:rgba(99,102,241,0.14)}.orb-btn svg{animation:spin 22s linear infinite}@keyframes spin{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}
.nav{display:flex;gap:6px;flex-wrap:wrap}.nb{background:transparent;border:1px solid #1E293B;color:#CBD5E1;padding:7px 11px;border-radius:9px;font-size:0.78rem;font-weight:700;cursor:pointer;text-decoration:none}.nb.active{background:#6366F1;border-color:#6366F1;color:#fff}
main{padding:20px}.panel{background:rgba(11,15,25,0.78);border:1px solid #1E293B;border-radius:14px;padding:16px;margin-bottom:14px}.panel h3{font-size:0.94rem;margin-bottom:10px;display:flex;justify-content:space-between;align-items:center}
.btn{padding:8px 13px;background:#6366F1;color:#fff;border:none;border-radius:8px;font-weight:700;font-size:0.78rem;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:5px}.btn-gold{background:#F59E0B;color:#0B0F19}.btn-danger{background:rgba(239,68,68,0.18);border:1px solid rgba(239,68,68,0.45);color:#F87171}
input,select,textarea{width:100%;padding:9px 11px;background:#060911;border:1px solid #334155;border-radius:8px;color:#F8FAFC;font-size:0.84rem}textarea.mono{font-family:'JetBrains Mono',monospace}
.modal-bg{display:none;position:fixed;inset:0;background:rgba(3,6,14,0.85);z-index:99;align-items:center;justify-content:center;padding:16px}.modal-bg.open{display:flex}.modal-box{width:100%;max-width:500px;background:#111827;border:1px solid #334155;border-radius:18px;padding:20px}.lcard{background:#060911;border:1px solid #1E293B;border-radius:10px;padding:11px;margin-top:10px}"""

def topbar_html(active, is_admin, u=None, mode="user"):
    extra = '<a href="/admin/export" class="nb" style="border-color:#F59E0B;color:#F59E0B;">⬇ Export</a>' if is_admin else (f'<form action="/user/switch-role" method="POST" style="margin:0;"><button class="nb" style="border-color:#F59E0B;color:#F59E0B;">{"👤 User" if mode=="employee" else "💼 Emp"}</button></form>' if (u and u.get("is_employee")) else "")
    return f'<nav class="topbar"><a href="/orbis" class="orb-btn" title="Open Orbis Intelligence">{BRAND_SVG}<span>ORBIS ✦</span></a><div class="nav"><a href="/node" class="nb {"active" if active=="node" else ""}">🌐 Orbis Node</a>{'<a href="/git" class="nb {"active" if active=="git" else ""}">📦 Orbis Git</a>' if is_admin else ''}{'<a href="/ritam" class="nb {"active" if active=="ritam" else ""}">💻 Ritam Terminal</a>' if is_admin else ''}<a href="/servers" class="nb {'active' if active=='servers' else ''}">🖥 Servers</a>{extra}<a href="/node?tab=settings" class="nb {"active" if active=="settings" else ""}">⚙</a><a href="/logout" class="nb" style="color:#F87171;">Exit</a></div></nav>'

def modal_html(ip, repo="orbis-starter"):
    return f'<div id="srvModal" class="modal-bg" onclick="if(event.target===this)this.classList.remove(\'open\')"><div class="modal-box"><div style="display:flex;justify-content:space-between;align-items:center;"><h3>🔗 Local Testing Server (2515)</h3><button onclick="document.getElementById(\'srvModal\').classList.remove(\'open\')" class="btn btn-danger" style="padding:4px 9px;">✕</button></div><p style="font-size:0.8rem;color:#94A3B8;margin-top:6px;">Select and copy the link format for your device:</p><div class="lcard"><div style="font-size:0.7rem;color:#F59E0B;font-weight:700;">1. SAME DEVICE BROWSER</div><code style="display:block;color:#34D399;margin:6px 0;font-family:monospace;">ritam/host//2515</code><div style="display:flex;gap:8px;"><button class="btn" onclick="navigator.clipboard.writeText(\'ritam/host//2515\');this.textContent=\'✓ Copied!\'">Copy Link</button><a href="/ritam/host/2515/{repo}/" target="_blank" class="btn btn-gold">Open Live ↗</a></div></div><div class="lcard"><div style="font-size:0.7rem;color:#818CF8;font-weight:700;">2. OTHER DEVICES (SERVER IP: {ip})</div><code style="display:block;color:#34D399;margin:6px 0;font-family:monospace;">ritam//{ip}//2515</code><div style="display:flex;gap:8px;"><button class="btn" onclick="navigator.clipboard.writeText(\'ritam//{ip}//2515\');this.textContent=\'✓ Copied!\'">Copy Link</button><a href="http://{ip}:2515/ritam/{ip}/2515/{repo}/" target="_blank" class="btn btn-gold">Open Network ↗</a></div></div></div></div>'

ORBIS_AI_HTML = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Orbis AI</title><style>
*{box-sizing:border-box;margin:0;padding:0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}
body{background:#070A13;color:#F8FAFC;min-height:100vh;display:flex;flex-direction:column;overflow-x:hidden}
.top{display:flex;align-items:center;justify-content:space-between;padding:14px 16px;border-bottom:1px solid rgba(99,102,241,.18);background:rgba(7,10,19,.94);backdrop-filter:blur(12px);position:sticky;top:0;z-index:20}
.brand{display:inline-flex;align-items:center;gap:14px;font-weight:700;font-size:18px;color:#F8FAFC;text-decoration:none;flex-shrink:0}
.brand svg{width:28px;height:28px;flex-shrink:0;animation:spin 24s linear infinite}
.nav-acts{display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:flex-end}
.pill-btn{padding:6px 11px;border-radius:999px;border:1px solid #1E293B;background:#0F172A;color:#CBD5E1;font-size:12px;text-decoration:none;cursor:pointer;white-space:nowrap}
.pill-btn:hover{border-color:#6366F1;color:#FFF}
.stage{position:relative;flex:1;max-width:760px;width:100%;margin:0 auto;padding:24px 16px 110px;display:flex;flex-direction:column;justify-content:flex-start;padding-top:20px}
.bg-orb{position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);width:280px;height:280px;opacity:.22;pointer-events:none;z-index:0}
.bg-orb svg{width:100%;height:100%;animation:spin 40s linear infinite;filter:drop-shadow(0 0 28px rgba(56,189,248,.45))}
.hero{position:relative;z-index:1;text-align:center;margin:8px 0 20px}
.hero h1{font-size:28px;font-weight:700;letter-spacing:-.02em;margin-bottom:6px}
.hero p{color:#94A3B8;font-size:14px}
.chips{position:relative;z-index:1;display:flex;flex-wrap:wrap;justify-content:center;gap:10px;margin-bottom:28px}
.chip{padding:8px 14px;border-radius:999px;border:1px solid rgba(99,102,241,.35);background:rgba(15,23,42,.85);color:#E2E8F0;font-size:13px;cursor:pointer}
.chip:hover{background:#1E1B4B;border-color:#818CF8}
.chat{position:relative;z-index:1;display:flex;flex-direction:column;gap:14px}
.msg{max-width:88%;padding:13px 16px;border-radius:18px;font-size:14px;line-height:1.55;white-space:pre-wrap;word-break:break-word}
.msg.user{align-self:flex-end;background:linear-gradient(135deg,#312E81,#1E1B4B);border:1px solid rgba(129,140,248,.35);color:#F8FAFC;border-bottom-right-radius:4px}
.msg.bot{align-self:flex-start;background:rgba(15,23,42,.88);border:1px solid #1E293B;color:#E2E8F0;border-bottom-left-radius:4px;width:100%}
.bot-hdr{display:flex;align-items:center;gap:6px;font-size:12px;color:#38BDF8;font-weight:600;margin-bottom:6px}
.code-wrap{background:#050811;border:1px solid #1E293B;border-radius:12px;margin-top:10px;overflow:hidden}
.code-wrap pre{padding:12px;overflow-x:auto;font-family:ui-monospace,monospace;font-size:12.5px;color:#A5F3FC}
.code-acts{display:flex;gap:8px;padding:8px 12px;background:#0B1020;border-top:1px solid #1E293B}
.dock{position:fixed;bottom:0;left:0;right:0;padding:12px 16px 18px;background:linear-gradient(to top,#070A13 75%,transparent);z-index:20}
.dock form{max-width:760px;margin:0 auto;display:flex;align-items:center;gap:8px;background:#0F172A;border:1px solid rgba(99,102,241,.4);border-radius:999px;padding:6px 8px 6px 18px;box-shadow:0 8px 30px rgba(0,0,0,.6)}
.dock input{flex:1;background:transparent;border:none;outline:none;color:#F8FAFC;font-size:15px}
.ask-btn{padding:10px 18px;border-radius:999px;border:none;background:linear-gradient(135deg,#6366F1,#4F46E5);color:#FFF;font-weight:600;font-size:14px;cursor:pointer}
@keyframes spin{to{transform:rotate(360deg)}}
</style></head><body>
<div class="top">
  <a href="/orbis" class="brand">{{ brand|safe }}<span>Orbis</span></a>
  <div class="nav-acts">
    {% if logged_in %}
      <a href="/dashboard" class="pill-btn">Dashboard</a>
      <a href="/company" class="pill-btn">Company OS</a>
      <a href="/orbis/clear" class="pill-btn">Clear</a>
    {% else %}
      <a href="/orbis/clear" class="pill-btn">Clear</a>
      <a href="/" class="pill-btn" style="border-color:#6366F1;color:#FFF">Sign In</a>
    {% endif %}
  </div>
</div>
<div class="stage">
  <div class="bg-orb">{{ brand|safe }}</div>
  <div class="hero">
    <h1>Hello, {{ user_name or 'Guest' }}.</h1>
    <p>Ask Orbis for code generation, debugging, or templates.</p>
  </div>
  <div class="chips">
    <button type="button" class="chip" onclick="sendChip('Write a Flask route with JSON validation')">⚡ Flask Route</button>
    <button type="button" class="chip" onclick="sendChip('Create a dark obsidian HTML dashboard card')">🎨 HTML Template</button>
    <button type="button" class="chip" onclick="sendChip('Debug this Python function for edge cases')">🔍 Debug Code</button>
    <button type="button" class="chip" onclick="sendChip('@ritam Summarize all registered AI agents and pending workflows')">◈ @ritam Agents</button>
    
  </div>
  <div class="chat" id="chatBox">
    {% for m in chat %}
      {% if m.role == 'user' %}
        <div class="msg user">{{ m.text or m.prompt or m.content }}</div>
      {% else %}
        <div class="msg bot"><div class="bot-hdr">✦ Orbis Intelligence</div><div class="bot-body">{{ m.text or m.content or m.reply or "Orbis Intelligence ready." }}</div></div>
      {% endif %}
    {% endfor %}
  </div>
</div>
<div class="dock">
  <form method="POST" action="/orbis" id="askForm">
    <input type="text" name="prompt" id="promptInput" placeholder="Ask Orbis anything..." autocomplete="off" required>
    <button type="submit" class="ask-btn">Ask ↑</button>
  </form>
</div>
<script>
function sendChip(t){const i=document.getElementById('promptInput');i.value=t;document.getElementById('askForm').submit();}
document.querySelectorAll('.bot-body').forEach(el=>{
  const raw=el.textContent;
  const parts=raw.split(/```([a-zA-Z0-9_-]*)
([\\w\\W]*?)```/g);
  if(parts.length>1){
    el.innerHTML='';
    for(let i=0;i<parts.length;i+=3){
      if(parts[i])el.appendChild(document.createTextNode(parts[i]));
      if(parts[i+2]!==undefined){
        const w=document.createElement('div');w.className='code-wrap';
        const pre=document.createElement('pre');pre.textContent=parts[i+2].trim();
        const bar=document.createElement('div');bar.className='code-acts';
        const cBtn=document.createElement('button');cBtn.className='pill-btn';cBtn.textContent='Copy Code';
        cBtn.onclick=()=>{navigator.clipboard.writeText(pre.textContent);cBtn.textContent='Copied!';setTimeout(()=>cBtn.textContent='Copy Code',1500);};
        const rBtn=document.createElement('a');rBtn.className='pill-btn';rBtn.href='/ritam';rBtn.textContent='⚡ Run Test';
        const dBtn=document.createElement('button');dBtn.className='pill-btn';dBtn.textContent='⚡ Deploy 1525';dBtn.onclick=async()=>{const r=await fetch('/api/v1/servers/sandbox',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({html:pre.textContent})});dBtn.textContent=r.ok?'✔ Live on 1525':'Admin Only';setTimeout(()=>dBtn.textContent='⚡ Deploy 1525',1800);};bar.append(cBtn,rBtn,dBtn);w.append(pre,bar);el.appendChild(w);
      }
    }
  }
});
window.scrollTo(0,document.body.scrollHeight);
</script></body></html>"""
@app.route("/set-theme/<k>")
def set_theme(k):
    if k in THEMES: session["theme"] = k
    return redirect(request.referrer or "/orbis")

@app.route("/")
def home():
    if "user" in session: return redirect("/node")
    cfg = load_config(); t, tk = active_theme(cfg)
    return render_template_string(AUTH_HTML, is_signup=False, cfg=cfg, t=t, t_key=tk, msg=session.pop("msg", None), error=None)

@app.route("/login", methods=["POST"])
def login():
    cfg = load_config(); t, tk = active_theme(cfg)
    e, p = request.form.get("username","").strip().lower(), request.form.get("password","")
    if ADMIN_PASS and e == ADMIN_EMAIL and secrets.compare_digest(p, ADMIN_PASS):
        session["user"], session["is_admin"], session["role"] = ADMIN_EMAIL, True, "admin"; log_audit(ADMIN_EMAIL, "Admin login"); return redirect("/node")
    u = load_users()
    if e in u and verify_pw(u[e]["password"], p):
        if u[e].get("suspended"): return render_template_string(AUTH_HTML, is_signup=False, cfg=cfg, t=t, t_key=tk, msg=None, error="Account suspended.")
        session["user"], session["is_admin"], session["role_mode"] = e, False, "user"; log_audit(e, "Member login"); return redirect("/node")
    return render_template_string(AUTH_HTML, is_signup=False, cfg=cfg, t=t, t_key=tk, msg=None, error="Invalid credentials.")

@app.route("/signup", methods=["GET", "POST"])
def signup():
    cfg = load_config(); t, tk = active_theme(cfg)
    if request.method == "GET": return render_template_string(AUTH_HTML, is_signup=True, cfg=cfg, t=t, t_key=tk, msg=None, error=None)
    if cfg.get("signup_locked"): return render_template_string(AUTH_HTML, is_signup=True, cfg=cfg, t=t, t_key=tk, msg=None, error="Signups locked.")
    n, e, p = request.form.get("name","").strip(), request.form.get("username","").strip().lower(), request.form.get("password","")
    u = load_users()
    if not n or len(n) > 100 or not e or len(e) > 254 or len(p) < 10 or len(p) > 256:
        return render_template_string(AUTH_HTML, is_signup=True, cfg=cfg, t=t, t_key=tk, msg=None, error="Provide a name, valid email, and a password of at least 10 characters.")
    if e == ADMIN_EMAIL or e in u: return render_template_string(AUTH_HTML, is_signup=True, cfg=cfg, t=t, t_key=tk, msg=None, error="Email already registered.")
    u[e] = {"name": n or "Developer", "password": generate_password_hash(p), "tasks": ["Explore @orbis/ritam"], "suspended": False, "theme": tk, "reset_token": "", "is_employee": False, "emp_level": 0, "emp_offer": 0}
    save_users(u); session["user"], session["is_admin"], session["role_mode"] = e, False, "user"; return redirect("/node")

@app.route("/orbis/login", methods=["POST"])
def orbis_ai_login():
    u = load_users(); em = request.form.get("email","").strip().lower(); pw = request.form.get("password","")
    if ADMIN_PASS and em == ADMIN_EMAIL and secrets.compare_digest(pw, ADMIN_PASS): session["orbis_ai_user"], session["user"], session["is_admin"] = ADMIN_EMAIL, ADMIN_EMAIL, True
    elif em in u and check_password_hash(u[em]["password"], pw): session["orbis_ai_user"] = em
    return redirect("/orbis")
@app.route("/orbis/logout", methods=["POST"])
def orbis_ai_logout(): session.pop("orbis_ai_user", None); return redirect("/orbis")

def _safe_ask_twin(q, **kw):
    from orbis_admin_ext import _smart_local_ai
    try:
        res = ask_twin(q, **kw) if 'ask_twin' in globals() else ''
    except Exception as e:
        res = str(e)
    if not res or any(x in str(res) for x in ['Gemini API error', 'API key not valid', 'INVALID_ARGUMENT', '400', '403']):
        return _smart_local_ai(q)
    return res

@app.route("/orbis", methods=["GET", "POST"])
@app.route("/orbis-intelligence", methods=["GET", "POST"])
def orbis_ai_route():
    usr = session.get("orbis_ai_user"); logged_in = bool(usr); adm = (usr == ADMIN_EMAIL)
    u = load_users() if logged_in else {}
    name = "Satyam" if (adm or session.get("is_master")) else (u.get(usr, {}).get("name", "Developer") if logged_in else "Guest")
    chat_list = u[usr].setdefault("orbis_chat", []) if logged_in and usr in u else session.setdefault("guest_chat", [])
    if request.method == "POST":
        q = request.form.get("prompt", "").strip()
        if q:
            handled, ans = check_master_command(q, session)
            if not handled:
                ans = _safe_ask_twin(q, default_sibling="orbis", is_master=bool(adm or session.get("is_master")), memory_file=os.getenv("ORBIS_MEMORY_FILE", str(_PROJECT_DIR / ".orbis-memory.json")))
            chat_list.extend([{"role": "user", "text": q}, {"role": "assistant", "text": ans}]); del chat_list[:-40]
            if logged_in and usr in u: save_users(u)
            else: session.modified = True
    return render_template_string(ORBIS_AI_HTML, brand=BRAND_SVG, is_admin=adm, logged_in=logged_in, name=name, chat=chat_list, theme=session.get("theme", "daylight"))

@app.route("/orbis/clear", methods=["GET", "POST"])
def orbis_ai_clear():
    u=load_users(); usr=session.get("orbis_ai_user"); (u[usr].update({"orbis_chat":[]}) or save_users(u)) if usr in u else session.pop("guest_chat",None); return redirect("/orbis")

# ----------------------- Orbis backend API -----------------------
def _api_user():
    """Return the authenticated identity, or None. Both legacy login paths work."""
    email = session.get("user") or session.get("orbis_ai_user")
    if not email: return None
    if email == ADMIN_EMAIL and session.get("is_admin"): return {"email": email, "admin": True}
    users = load_users()
    account = users.get(email)
    if not account or account.get("suspended"): return None
    return {"email": email, "admin": False}

@app.get("/api/v1/health")
def api_health():
    try:
        memory_count = len(OrbisMemory(_PROJECT_DIR / ".orbis-memory.json").load())
        memory_ok = True
    except Exception:
        memory_count, memory_ok = 0, False
    return {"ok": True, "service": "orbis-ritam", "version": "2.1.0",
            "gemini_configured": bool(os.getenv("GEMINI_API_KEY") or os.getenv("ORBIS_API_KEY")),
            "memory": {"available": memory_ok, "records": memory_count}}

@app.route("/api/v1/memory", methods=["GET", "POST"])
def api_memory():
    user = _api_user()
    if not user: return {"error": "authentication_required"}, 401
    store = OrbisMemory(_PROJECT_DIR / ".orbis-memory.json")
    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        content = str(body.get("content", "")).strip()
        if not content or len(content) > 4000: return {"error": "content_required_max_4000"}, 400
        record = store.append({"type": "CHAT_FACT", "source": "api", "author": user["email"], "content": content})
        return {"saved": True, "record": record}, 201
    if not user["admin"]: return {"error": "admin_required"}, 403
    query = request.args.get("q", "")[:200]
    return {"records": store.search(query, limit=50) if query else store.load()[-50:]}



@app.route("/company-os")

def get_current_role():
    if session.get("is_admin") or session.get("role") == "admin" or session.get("user") == ADMIN_EMAIL:
        return "admin"
    u = load_users().get(session.get("user"), {})
    r = (u.get("role") or session.get("role") or "user").lower()
    return r if r in ("admin", "employee", "user") else "user"

def run_approved_target(wf):
    import pathlib
    base = pathlib.Path(__file__).resolve().parent
    t = (wf.get("payload") or {}).get("target", "").strip()
    if not t: return None
    if t in ("ritam.json", "ritam"):
        cli = base / "bin" / "orbis-ritam.js"
        if not cli.exists(): return {"ok": False, "error": "bin/orbis-ritam.js not found"}
        r = subprocess.run(["node", str(cli), "run"], cwd=str(base), capture_output=True, text=True, timeout=30)
        return {"ok": r.returncode == 0, "out": r.stdout.strip(), "err": r.stderr.strip()}
    p = (base / t).resolve()
    if base not in p.parents or p.suffix != ".py" or not p.exists():
        return {"ok": False, "error": "Invalid script path"}
    r = subprocess.run(["python3", str(p)], cwd=str(base), capture_output=True, text=True, timeout=20)
    return {"ok": r.returncode == 0, "out": r.stdout.strip(), "err": r.stderr.strip()}

@app.route("/company")
@app.route("/company-os")
def company_page():
    if "user" not in session: return redirect("/")
    r = "admin" if (session.get("is_admin") or session.get("role") == "admin" or session.get("user") == ADMIN_EMAIL) else (load_users().get(session.get("user"), {}).get("role") or "user").lower()
    if r not in ("admin", "employee"): return redirect("/node")
    wfs = workflow_queue.list()
    return render_template("company.html", agents=agent_registry.list(), workflows=wfs, pending_count=sum(1 for w in wfs if w.get("status")=="pending_approval"), memory=orbis_memory.load(), role=r, users=load_users(), topbar=topbar_html("company", r=="admin", load_users().get(session.get("user"), {})))

@app.route("/api/v1/agents", methods=["GET", "POST"])
def api_v1_agents():
    if "user" not in session: return jsonify({"error": "Unauthorized"}), 401
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        ag = agent_registry.create(name=d.get("name",""), category=d.get("category","Operations"), description=d.get("description",""), skills=d.get("skills",[]))
        PrimaryMemory().record("AGENT_CREATED", f"Agent {ag.get('name')} ({ag.get('category')})", "ritam"); return jsonify(ag), 201
    return jsonify(agent_registry.list_agents())

@app.route("/api/v1/workflows", methods=["GET", "POST"])
def api_v1_workflows():
    if "user" not in session: return jsonify({"error": "Unauthorized"}), 401
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        wf = workflow_queue.submit(title=d.get("title","Untitled"), payload=d, requested_by=session.get("user","unknown"))
        return jsonify(wf), 201
    return jsonify(workflow_queue.list_workflows())

@app.route("/api/v1/workflows/<workflow_id>/decision", methods=["POST"])
def api_v1_workflow_decision(workflow_id):
    if get_current_role() != "admin": return jsonify({"error": "Admin role required"}), 403
    d = request.get_json(silent=True) or {}
    try:
        wf = workflow_queue.decide(workflow_id=workflow_id, approved=(d.get("decision")=="approved"), reviewer=session.get("user","admin"))
        if isinstance(wf, dict) and wf.get("status") == "approved":
            ex = run_approved_target(wf)
            if ex is not None:
                orbis_memory.append({"type":"CYCLE","step":f"workflow:{workflow_id}","status":"SUCCESS" if ex.get("ok") else "FAILED","output":ex.get("out") or ex.get("err") or ""})
                wf["execution"] = ex
        PrimaryMemory().record("WORKFLOW_DECISION", f"Workflow {workflow_id} -> {wf.get('status')}", "ritam"); return jsonify(wf)
    except (KeyError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400

@app.route("/api/v1/agents/<agent_id>", methods=["DELETE"])
def api_v1_delete_agent(agent_id):
    if "user" not in session: return jsonify({"error": "Unauthorized"}), 401
    rows = [a for a in agent_registry.list() if a.get("id") != agent_id]
    _auto_write(agent_registry.path, rows)
    return jsonify({"ok": True})

@app.route("/api/v1/memory", methods=["GET"])
def api_v1_memory():
    if "user" not in session: return jsonify({"error": "Unauthorized"}), 401
    q = (request.args.get("q") or "").strip()
    return jsonify(orbis_memory.search(q) if q else orbis_memory.load())


@app.route("/logout")
@app.route("/exit")
def logout_route():
    session.clear()
    return redirect("/")


@app.route("/api/v1/users/role", methods=["POST"])
def api_v1_set_user_role():
    if get_current_role() != "admin":
        return jsonify({"error": "Admin role required"}), 403
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    new_role = (d.get("role") or "").strip().lower()
    if new_role not in ("user", "employee", "admin"):
        return jsonify({"error": "Invalid role"}), 400
    users = load_users()
    if email not in users:
        return jsonify({"error": "User not found"}), 404
    users[email]["role"] = new_role
    users[email]["is_admin"] = (new_role == "admin")
    open(DATA_FILE, "w", encoding="utf-8").write(json.dumps(users, indent=2))
    return jsonify({"ok": True, "email": email, "role": new_role})


NODE_HTML = """<!DOCTYPE html><html><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Orbis Node</title>""" + SHARED_HEAD + """<style>""" + SHARED_CSS + """.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px}.nc{background:#060911;border:1px solid #1E293B;border-radius:11px;padding:11px}.row{display:flex;gap:8px;margin-bottom:10px}</style></head><body><div class="shell">{{ topbar|safe }}
<div class="wrap" style="max-width:1100px;margin:16px auto 0;padding:0 14px">
  <div style="background:linear-gradient(135deg,#0F172A,#1E1B4B);border:1px solid #312E81;border-radius:16px;padding:18px;margin-bottom:14px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px">
    <div>
      <div style="font-size:11px;color:#38BDF8;font-weight:700;letter-spacing:.08em">ORBIS RITAM COMMAND · {{ 'ADMIN' if is_admin else 'WORKSPACE' }}</div>
      <h2 style="font-size:20px;margin:4px 0">Welcome back, {{ name or 'Developer' }}</h2>
      <p style="color:#94A3B8;font-size:13px">Manage AI agents, human-in-the-loop approvals, Git repos, and local runtime cycles.</p>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:8px">
      <a href="/company" class="nb" style="background:#4F46E5;color:#FFF;border-color:#6366F1">🏢 Open Company OS</a>
      <a href="/orbis" class="nb">✦ Ask Orbis AI</a>
      <a href="/git" class="nb">📦 Orbis Git</a>
    </div>
  </div>
</div><main>
{% if msg %}<div style="color:#34D399;margin-bottom:12px;font-size:0.84rem;">✓ {{ msg }}</div>{% endif %}
{% if tab == 'settings' %}
<div class="panel"><h3>⚙ Workspace Settings</h3>{% if is_admin %}<form class="row" action="/admin/broadcast" method="POST"><input name="broadcast" value="{{ cfg.broadcast }}" placeholder="Broadcast..."><button class="btn btn-gold">Post</button></form><form action="/admin/toggle-lock" method="POST"><button class="btn">{{ '🔓 Unlock Signups' if cfg.signup_locked else '🔒 Lock Signups' }}</button></form>{% else %}<form class="row" action="/user/preferences" method="POST"><select name="theme"><option value="daylight">Midnight Obsidian</option><option value="daylight">Clean Daylight</option><option value="emerald">Emerald Carbon</option></select><button class="btn">Apply</button></form>{% endif %}</div>
{% elif is_admin %}
<div class="panel"><h3><span>🌐 Orbis Node Registry</span><span style="font-size:0.75rem;color:#94A3B8;">{{ all_users|length }} Nodes • {{ repo_count }} Repos</span></h3><div class="grid">{% for em, inf in all_users.items() %}<div class="nc"><strong>{{ inf.name }}</strong><div style="font-size:0.72rem;color:#94A3B8;">{{ em }}</div><div style="margin-top:8px;display:flex;gap:5px;"><form action="/admin/gen-token" method="POST"><input type="hidden" name="email" value="{{ em }}"><button class="btn" style="padding:4px 8px;font-size:0.7rem;">🔑 Token</button></form><form action="/admin/toggle-suspend" method="POST"><input type="hidden" name="email" value="{{ em }}"><button class="btn btn-danger" style="padding:4px 8px;font-size:0.7rem;">{{ 'Unban' if inf.suspended else 'Ban' }}</button></form></div>{% if inf.reset_token %}<div style="color:#F59E0B;font-size:0.72rem;margin-top:5px;">{{ inf.reset_token }}</div>{% endif %}</div>{% else %}<p style="color:#94A3B8;font-size:0.84rem;">No member nodes yet.</p>{% endfor %}</div></div>
{% else %}
<div class="panel"><h3>🌐 Orbis Node — {{ name }}</h3><form class="row" action="/add-task" method="POST"><input name="task" placeholder="New node cycle..." required><button class="btn">Add</button></form>{% for t in tasks %}<div style="display:flex;justify-content:space-between;padding:8px 0;border-top:1px solid #1E293B;font-size:0.85rem;"><span>{{ t }}</span><form action="/delete-task/{{ loop.index0 }}" method="POST"><button class="btn btn-danger" style="padding:4px 8px;font-size:0.7rem;">Done</button></form></div>{% endfor %}</div>
{% endif %}</main></div>{{ modal|safe }}</body></html>"""

GIT_HTML = """<!DOCTYPE html><html><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Orbis Git</title>""" + SHARED_HEAD + """<style>""" + SHARED_CSS + """.gl{display:grid;grid-template-columns:230px 1fr;gap:14px}@media(max-width:760px){.gl{grid-template-columns:1fr}}.ri{display:block;padding:8px 10px;border-radius:8px;border:1px solid #1E293B;color:#CBD5E1;text-decoration:none;font-size:0.82rem;margin-bottom:6px}.ri.active{border-color:#6366F1;background:rgba(99,102,241,0.16);color:#fff}</style></head><body><div class="shell">{{ topbar|safe }}<main>
{% if msg %}<div style="color:#34D399;margin-bottom:10px;font-size:0.84rem;">✓ {{ msg }}</div>{% endif %}<div class="gl">
<div class="panel"><h3>📦 Orbis Git</h3>{% for r in repos %}<a href="/git?repo={{ r }}" class="ri {{ 'active' if r==cur_repo else '' }}">📁 {{ r }}</a>{% endfor %}<form action="/git/create-repo" method="POST" style="margin-top:8px;display:flex;gap:5px;"><input name="repo_name" placeholder="new-repo" required><button class="btn">+</button></form></div>
<div class="panel"><h3><span>📁 {{ cur_repo }} / {{ cur_file }}</span><div style="display:flex;gap:6px;"><button type="button" class="btn" onclick="document.getElementById('srvModal').classList.add('open')">🔗 Copy Link</button><a href="/ritam/host/2515/{{ cur_repo }}/" target="_blank" class="btn btn-gold">▶ Test 2515</a></div></h3>
<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px;">{% for f in repo_data.files %}<a href="/git?repo={{ cur_repo }}&file={{ f }}" class="nb {{ 'active' if f==cur_file else '' }}">{{ f }}</a>{% endfor %}<form action="/git/add-file" method="POST" style="display:flex;gap:4px;"><input type="hidden" name="repo" value="{{ cur_repo }}"><input name="filename" placeholder="file.py" style="width:110px;padding:5px 8px;" required><button class="btn">+</button></form></div>
<form method="POST"><input type="hidden" name="repo" value="{{ cur_repo }}"><input type="hidden" name="filename" value="{{ cur_file }}"><textarea class="mono" name="content" rows="13">{{ file_content }}</textarea><div style="display:flex;gap:8px;margin-top:10px;"><input name="commit_msg" placeholder="Commit message..."><button formaction="/git/save-file" class="btn btn-gold">💾 Commit</button><button formaction="/git/debug-file" class="btn">✦ Orbis Debug</button></div></form>
{% if debug_out %}<pre style="margin-top:12px;background:#060911;border:1px solid #334155;padding:11px;border-radius:10px;font-size:0.78rem;color:#A5B4FC;white-space:pre-wrap;">{{ debug_out }}</pre>{% endif %}
</div></div></main></div>{{ modal|safe }}</body></html>"""

RITAM_HTML = """<!DOCTYPE html><html><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ritam Terminal</title>""" + SHARED_HEAD + """<style>""" + SHARED_CSS + """.term{background:#05080F;border:1px solid #1E293B;border-radius:12px;padding:14px;font-family:'JetBrains Mono',monospace;font-size:0.8rem;min-height:280px;max-height:400px;overflow-y:auto}</style></head><body><div class="shell">{{ topbar|safe }}<main><div class="panel"><h3><span>💻 Ritam System Shell</span><button type="button" class="btn btn-gold" onclick="document.getElementById('srvModal').classList.add('open')">🔗 Server 2515 Links</button></h3>
<div class="term" id="tb"><div style="color:#94A3B8;margin-bottom:8px;">Ritam Shell ({{ cwd }}) • Run real system commands or 'orbis &lt;question&gt;'</div>{% for x in logs %}<div style="margin-bottom:8px;"><div style="color:#34D399;">ritam@orbis:~$ {{ x.cmd }}</div><pre style="white-space:pre-wrap;color:#E2E8F0;">{{ x.out }}</pre></div>{% endfor %}</div>
<form action="/ritam/run" method="POST" style="display:flex;gap:8px;margin-top:10px;"><input name="cmd" placeholder="ls, pwd, python script.py, orbis flask route, clear..." required autofocus><button class="btn">Run</button></form>
</div></main></div>{{ modal|safe }}<script>const t=document.getElementById('tb');if(t)t.scrollTop=t.scrollHeight;</script><script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script><script>document.querySelectorAll(".md-ans").forEach(e=>{if(window.marked)e.innerHTML=marked.parse(e.textContent)});</script></body></html>"""


@app.route("/node")
def node_page():
    if "user" not in session: return redirect("/")
    cfg, u, repos, adm = load_config(), load_users(), load_repos(), bool(session.get("is_admin"))
    tab, msg = request.args.get("tab", "home"), session.pop("msg", None)
    mdl = modal_html(getattr(orbis_intel, 'get_server_ip', lambda: '127.0.0.1')(), next(iter(repos), "orbis-starter"))
    if adm:
        return render_template_string(NODE_HTML, is_admin=True, tab=tab, cfg=cfg, msg=msg, all_users=u, repo_count=len(repos), topbar=topbar_html("settings" if tab=="settings" else "node", True), modal=mdl)
    me = u.get(session["user"])
    if not me or me.get("suspended"): session.clear(); return redirect("/")
    return render_template_string(NODE_HTML, is_admin=False, tab=tab, cfg=cfg, msg=msg, name=me["name"], tasks=me.get("tasks", []), topbar=topbar_html("settings" if tab=="settings" else "node", False, me, session.get("role_mode","user")), modal=mdl)




@app.route("/ritam/host/<int:port>", defaults={"sub": ""})
@app.route("/ritam/host/<int:port>/<path:sub>")
def bridge_local_port(port, sub):
    return redirect(f"http://127.0.0.1:{port}/{sub}")

@app.route("/ritam/<host>/<int:port>", defaults={"sub": ""})
@app.route("/ritam/<host>/<int:port>/<path:sub>")
def bridge_lan_port(host, port, sub):
    return redirect(f"http://{host}:{port}/{sub}")

@app.route("/servers")
def servers_page():
    if "user" not in session: return redirect("/")
    if get_current_role() != "admin": return redirect("/node")
    return render_template(
        "servers.html",
        lan_ip=orbis_servers.get_lan_ip(),
        topbar=topbar_html("servers", True, load_users().get(session.get("user"), {}))
    )

@app.route("/api/v1/servers/sandbox", methods=["POST"])
def api_v1_servers_sandbox():
    if get_current_role() != "admin": return jsonify({"error": "Admin required"}), 403
    d = request.get_json(silent=True) or {}
    orbis_servers.set_sandbox_html(d.get("html") or "")
    return jsonify({"ok": True})


@app.route("/api/v1/agents/chat", methods=["POST"])
def api_v1_agent_chat():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    d = request.get_json(silent=True) or {}
    ag_name = (d.get("agent") or "Orbis Coordinator").strip()
    prompt = (d.get("prompt") or "").strip()
    if not prompt:
        return jsonify({"error": "Prompt required"}), 400
    ag = next((a for a in agent_registry.list() if a.get("name") == ag_name), {})
    persona = f"You are acting as agent '{ag_name}' (Category: {ag.get('category','General')}, Skills: {', '.join(ag.get('skills',[]))}). Role: {ag.get('description','Workspace assistant')}."
    mem_path = os.getenv("ORBIS_MEMORY_FILE", str(_PROJECT_DIR / ".orbis-memory.json"))
    handled, reply = check_master_command(prompt, session)
    if not handled:
        reply = ask_twin(f"{persona}\nTask: {prompt}", default_sibling="ritam", is_master=bool(get_current_role()=="admin" or session.get("is_master")), memory_file=mem_path)
    orbis_memory.append({"type": "AGENT_CHAT", "agent": ag_name, "prompt": prompt, "reply": reply[:240]})
    return jsonify({"ok": True, "agent": ag_name, "reply": reply})



# WRAP_ASK_TWIN_LOCAL
from orbis_admin_ext import _smart_local_ai as _orbis_local_fallback
if 'ask_twin' in globals() and callable(ask_twin):
    _orig_ask_twin = ask_twin
    def _raw_ask_twin(prompt, *args, **kwargs):
        res = _orig_ask_twin(prompt, *args, **kwargs)
        if isinstance(res, str) and ('Gemini API error' in res or 'API key not valid' in res or 'INVALID_ARGUMENT' in res):
            return _orbis_local_fallback(prompt)
        return res


from orbis_admin_ext import register_admin_ext
register_admin_ext(app)


if __name__ == "__main__":
    orbis_servers.start_dual_servers()
    app.run(host="0.0.0.0", port=8080, debug=False)

# _wrapped_ask_twin_done
def ask_twin(prompt, *args, **kwargs):
    from orbis_admin_ext import _smart_local_ai
    try:
        res = _raw_ask_twin(prompt, *args, **kwargs)
    except Exception:
        res = ""
    if not res or "Gemini API error" in str(res) or "API key not valid" in str(res) or "400" in str(res):
        return _smart_local_ai(prompt, sibling=kwargs.get("default_sibling", "orbis"))
    return res


# GUARANTEE_TWIN_STR
_prev_ask_twin = ask_twin
def ask_twin(prompt, *args, **kwargs):
    from orbis_admin_ext import _smart_local_ai
    try:
        out = _prev_ask_twin(prompt, *args, **kwargs)
    except Exception:
        out = ""
    if isinstance(out, dict):
        out = out.get("reply") or out.get("text") or out.get("answer") or ""
    if not out or not str(out).strip() or "Gemini API error" in str(out) or "API key not valid" in str(out):
        return _smart_local_ai(prompt, sibling=kwargs.get("default_sibling", "orbis"))
    return str(out)
