import datetime, json, os, urllib.request
from flask import request, jsonify, session, redirect, render_template_string

ALLOWED_SOURCES = [
    '.orbis-primary-memory.json',
    '.orbis-memory.json',
    '.orbis-agents.json',
    '.orbis-workflows.json',
    '.orbis-activity-summary.json',
    '.orbis-documents.json',
    '.orbis-training-data.json',
    '.orbis-knowledge-tree.json'
]

def _cur_user():
    return str(session.get('user') or session.get('username') or session.get('email') or session.get('orbis_ai_user') or 'guest')

def _is_admin():
    u = _cur_user().lower()
    return session.get('role') == 'admin' or session.get('is_admin') or 'admin' in u

def _load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        return json.load(open(path, 'r', encoding='utf-8'))
    except Exception:
        return default

def _save_json(path, data):
    json.dump(data, open(path, 'w', encoding='utf-8'), indent=2)

def _fmt_ist(ts_str):
    if not ts_str:
        return ''
    try:
        dt = datetime.datetime.fromisoformat(ts_str.replace('Z', '+00:00'))
        ist = dt + datetime.timedelta(hours=5, minutes=30)
        return ist.strftime('%d %b %Y, %I:%M:%S %p IST')
    except Exception:
        return ts_str

def _smart_local_ai(prompt):
    p = (prompt or '').strip()
    pl = p.lower()
    if not p:
        return "Hello! Orbis Local AI is online. Ask for code, templates, or debugging help."
    if any(w in pl for w in ['hi', 'hello', 'hey', 'how are you']):
        return "Hello! Orbis Local Engine is active (offline mode — facts will auto-verify once Google API is online). How can I help?"
    if 'flask' in pl or 'route' in pl:
        return "```python\n@app.route('/api/status')\ndef api_status():\n    return {'ok': True, 'engine': 'Orbis Local'}\n```"
    if 'prime minister of india' in pl:
        return "Narendra Modi is the Prime Minister of India."
    return f"Orbis Local Engine: **{p}**\n\n(Saved locally; queued for automatic verification once Google API is online.)"

def _verify_if_online(text):
    key = (os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY') or '').strip()
    if not key:
        return None
    try:
        url = f"https://googleapis.com{key}"
        body = json.dumps({"contents": [{"parts": [{"text": f"Fact-check this. Start strictly with CORRECT: or INCORRECT:\n{text[:500]}"}]}]}).encode()
        req = urllib.request.Request(url, data=body, headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=5) as r:
            ans = json.loads(r.read().decode())['candidates'][0]['content']['parts'][0]['text'].strip()
            return ('❌ MARKED_INCORRECT' if ans.upper().startswith('INCORRECT') else '✅ VERIFIED_CORRECT'), ans
    except Exception:
        return None


import threading as _th, time as _tm

_INF_TRAIN_RUNNING = False

def _run_one_infinite_step():
    key = (os.environ.get('GEMINI_API_KEY') or os.environ.get('ORBIS_API_KEY') or os.environ.get('GOOGLE_API_KEY') or '').strip()
    if not key and os.path.exists('.env'):
        for ln in open('.env', encoding='utf-8'):
            if ln.strip().startswith(('GEMINI_API_KEY=', 'ORBIS_API_KEY=')):
                key = ln.split('=', 1)[1].strip().strip('"').strip("'")
                os.environ['GEMINI_API_KEY'] = key
                break
    if not key:
        return False
    data = _load_json('.orbis-training-data.json',
    '.orbis-knowledge-tree.json', [])
    pending = next((x for x in data if isinstance(x, dict) and x.get('status') == '⏳ PENDING_API_VERIFY'), None)
    if not pending:
        last_q = data[-1].get('question', 'Python & AI systems') if data and isinstance(data[-1], dict) else 'Python & AI systems'
        pending = {
            'timestamp': datetime.datetime.utcnow().isoformat() + 'Z',
            'chain_id': f"chain_{len(data)+1}",
            'status': '⏳ PENDING_API_VERIFY',
            'question': f"Explore a new advanced concept building on: {last_q[:120]}"
        }
        data.append(pending)
    q = pending['question']
    existing_qs = [x.get('question', '')[:60] for x in data[-15:] if isinstance(x, dict)]
    prompt = (
        f"You are training an AI knowledge base.\n"
        f"1. Answer this question clearly in 2-3 sentences:\n{q}\n"
        f"2. On a new line starting strictly with 'NEXT_QUESTION:', invent ONE completely new, non-repetitive follow-up question "
        f"(avoid these recent topics: {existing_qs}).\n"
        f"3. On a new line starting strictly with 'KEY_SUMMARY:', write a 1-sentence core takeaway."
    )
    host = "generativelanguage" + ".googleapis.com"
    url = f"https://{host}/v1beta/models/gemini-3.5-flash-lite:generateContent"
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            txt = json.loads(r.read().decode('utf-8'))['candidates'][0]['content']['parts'][0]['text'].strip()
            ans_part, next_q, key_sum = txt, "", ""
            if "NEXT_QUESTION:" in txt:
                ans_part, rest = txt.split("NEXT_QUESTION:", 1)
                if "KEY_SUMMARY:" in rest:
                    next_q, key_sum = rest.split("KEY_SUMMARY:", 1)
                else:
                    next_q = rest
            pending['answer'] = ans_part.strip()
            pending['status'] = '✅ VERIFIED_TRAINED'
            pending['trained_at'] = datetime.datetime.utcnow().isoformat() + 'Z'
            ts_now = datetime.datetime.utcnow().isoformat() + 'Z'
            if next_q.strip():
                data.append({
                    'timestamp': ts_now,
                    'chain_id': f"chain_{len(data)+1}",
                    'status': '⏳ PENDING_API_VERIFY',
                    'question': next_q.strip(),
                    'answer': 'Queued in infinite chain loop...'
                })
            _save_json('.orbis-training-data.json',
    '.orbis-knowledge-tree.json', data[-500:])
            # Save distilled takeaway directly into .orbis-activity-summary.json
            sums = _load_json('.orbis-activity-summary.json', [])
            if not isinstance(sums, list):
                sums = []
            sums.append({
                'timestamp': ts_now,
                'source': '.orbis-training-data.json',
                'user': 'Ritam-AutoTrainer',
                'action': 'CHAIN_LEARNED',
                'summary': (key_sum.strip() or f"{q[:80]} -> {ans_part.strip()[:160]}")
            })
            _save_json('.orbis-activity-summary.json', sums[-500:])
            return True
    except Exception:
        return False

def _infinite_train_worker():
    global _INF_TRAIN_RUNNING
    while _INF_TRAIN_RUNNING:
        ok = _run_one_infinite_step()
        if not ok:
            _INF_TRAIN_RUNNING = False
            break
        _tm.sleep(6)

def start_infinite_training():
    global _INF_TRAIN_RUNNING
    if not _INF_TRAIN_RUNNING:
        _INF_TRAIN_RUNNING = True
        _th.Thread(target=_infinite_train_worker, daemon=True).start()
    return _INF_TRAIN_RUNNING

def stop_infinite_training():
    global _INF_TRAIN_RUNNING
    _INF_TRAIN_RUNNING = False


_TREE_RUNNING = False

def _load_tree():
    t = _load_json('.orbis-knowledge-tree.json', None)
    if not isinstance(t, dict) or 'nodes' not in t:
        t = {'seed_id': 'node_0', 'nodes': {}}
    return t

def _save_tree(t):
    _save_json('.orbis-knowledge-tree.json', t)

def _plant_tree_seed(seed_topic):
    ts = datetime.datetime.utcnow().isoformat() + 'Z'
    t = {
        'seed_id': 'node_0',
        'nodes': {
            'node_0': {
                'id': 'node_0',
                'parent_id': None,
                'depth': 0,
                'kind': '🌱 SEED',
                'topic': seed_topic.strip() or 'Core Knowledge & Engineering',
                'summary': 'Root seed node — waiting for expansion.',
                'status': '⏳ PENDING',
                'children': [],
                'web_links': [],
                'created_at': ts
            }
        }
    }
    _save_tree(t)
    return t

def _grow_one_tree_node():
    key = (os.environ.get('GEMINI_API_KEY') or os.environ.get('ORBIS_API_KEY') or os.environ.get('GOOGLE_API_KEY') or '').strip()
    if not key and os.path.exists('.env'):
        for ln in open('.env', encoding='utf-8'):
            if ln.strip().startswith(('GEMINI_API_KEY=', 'ORBIS_API_KEY=')):
                key = ln.split('=', 1)[1].strip().strip('"').strip("'")
                os.environ['GEMINI_API_KEY'] = key
                break
    if not key:
        return False
    t = _load_tree()
    nodes = t['nodes']
    if not nodes:
        t = _plant_tree_seed('Software Engineering, AI & World Knowledge')
        nodes = t['nodes']
    # Breadth-first pick: shallowest PENDING node so the tree grows evenly from Seed -> Branches -> Leaves
    pending_list = [n for n in nodes.values() if n.get('status') == '⏳ PENDING']
    if not pending_list:
        return False
    pending_list.sort(key=lambda x: (x.get('depth', 0), x.get('id', '')))
    cur = pending_list[0]
    existing_topics = [n.get('topic', '') for n in list(nodes.values())[-25:]]
    prompt = (
        f"You are growing an organized hierarchical Knowledge Web-Tree.\n"
        f"Current Node Topic: {cur['topic']} (Depth {cur['depth']})\n"
        f"1. Write a clear, factual 2-sentence explanation starting with 'SUMMARY:'.\n"
        f"2. Provide 2 distinct sub-topics (child branches/leaves) starting with 'BRANCH_1:' and 'BRANCH_2:' "
        f"(must NOT duplicate these topics: {existing_topics}).\n"
        f"3. Provide 1 cross-domain related concept starting with 'WEB_LINK:'."
    )
    host = "generativelanguage" + ".googleapis.com"
    url = f"https://{host}/v1beta/models/gemini-3.5-flash-lite:generateContent"
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            txt = json.loads(r.read().decode('utf-8'))['candidates'][0]['content']['parts'][0]['text'].strip()
            summary, b1, b2, wlink = txt, "", "", ""
            for line in txt.splitlines():
                ls = line.strip()
                if ls.startswith('SUMMARY:'): summary = ls[8:].strip()
                elif ls.startswith('BRANCH_1:'): b1 = ls[9:].strip()
                elif ls.startswith('BRANCH_2:'): b2 = ls[9:].strip()
                elif ls.startswith('WEB_LINK:'): wlink = ls[9:].strip()
            ts = datetime.datetime.utcnow().isoformat() + 'Z'
            cur['summary'] = summary
            cur['status'] = '✅ GROWN'
            cur['grown_at'] = ts
            if cur['depth'] > 0:
                cur['kind'] = '🌿 BRANCH' if cur['depth'] < 3 else '🍃 LEAF'
            new_depth = cur['depth'] + 1
            for btopic in (b1, b2):
                if btopic and len(nodes) < 3000:
                    nid = f"node_{len(nodes)}"
                    nodes[nid] = {
                        'id': nid,
                        'parent_id': cur['id'],
                        'depth': new_depth,
                        'kind': '🌿 BRANCH' if new_depth < 3 else '🍃 LEAF',
                        'topic': btopic,
                        'summary': 'Queued leaf — waiting to sprout...',
                        'status': '⏳ PENDING',
                        'children': [],
                        'web_links': [wlink] if wlink else [],
                        'created_at': ts
                    }
                    cur['children'].append(nid)
            if wlink:
                cur['web_links'] = list(set(cur.get('web_links', []) + [wlink]))
            _save_tree(t)
            # Also log concise takeaway to .orbis-activity-summary.json
            sums = _load_json('.orbis-activity-summary.json', [])
            if isinstance(sums, list):
                sums.append({'timestamp': ts, 'source': '.orbis-knowledge-tree.json', 'user': 'Knowledge-Tree', 'action': cur['kind'], 'summary': f"{cur['topic']}: {summary[:200]}"})
                _save_json('.orbis-activity-summary.json', sums[-500:])
            return True
    except Exception:
        return False

def _tree_worker():
    global _TREE_RUNNING
    while _TREE_RUNNING:
        if not _grow_one_tree_node():
            _TREE_RUNNING = False
            break
        _tm.sleep(15)

def start_tree_growth():
    global _TREE_RUNNING
    if not _TREE_RUNNING:
        _TREE_RUNNING = True
        _th.Thread(target=_tree_worker, daemon=True).start()

def stop_tree_growth():
    global _TREE_RUNNING
    _TREE_RUNNING = False

def _rebuild_activity_summary():
    existing = _load_json('.orbis-activity-summary.json', [])
    if not isinstance(existing, list):
        existing = []
    seen = {x.get('timestamp') for x in existing if isinstance(x, dict) and x.get('timestamp')}
    for src_name in ('.orbis-memory.json', '.orbis-primary-memory.json'):
        src_list = _load_json(src_name, [])
        if not isinstance(src_list, list):
            continue
        for m in src_list[-120:]:
            if not isinstance(m, dict):
                continue
            ts = m.get('timestamp') or m.get('ts') or ''
            det = str(m.get('detail') or m.get('prompt') or m.get('content') or m.get('title') or '')
            if 'Gemini API error' in det or 'API key not valid' in det or (ts and ts in seen):
                continue
            who = m.get('reviewer') or m.get('sibling') or m.get('user') or 'system'
            act = m.get('type') or m.get('kind') or 'INFO'
            existing.append({'timestamp': ts or datetime.datetime.utcnow().isoformat() + 'Z', 'source': src_name, 'user': who, 'action': act, 'verification': '⏳ PENDING_API_VERIFY', 'summary': det[:280]})
            if ts:
                seen.add(ts)
    for item in reversed(existing[-5:]):
        if isinstance(item, dict) and item.get('verification') == '⏳ PENDING_API_VERIFY':
            res = _verify_if_online(item.get('summary', ''))
            if res:
                item['verification'], item['note'] = res
    _save_json('.orbis-activity-summary.json', existing[-500:])

def _sync_knowledge_tree():
    nodes = {}
    seen = set()
    idx = 1
    for ms in ALLOWED_SOURCES:
        if ms in ('.orbis-activity-summary.json', '.orbis-knowledge-tree.json'):
            continue
        for it in _load_json(ms, []):
            if isinstance(it, dict):
                sig = it.get('id') or it.get('chain_id') or it.get('detail') or it.get('question') or it.get('summary') or json.dumps(it, sort_keys=True)
                s_key = str(sig).strip()
                if s_key in seen:
                    continue
                seen.add(s_key)
                topic = it.get('question') or it.get('status') or it.get('kind') or it.get('type') or ms
                ts = it.get('timestamp') or it.get('ts') or ''
                nodes[f"mem_{idx}"] = {"type": "memory", "source": ms, "topic": str(topic)[:120], "timestamp": str(ts), "data": it}
                idx += 1
    s_idx = 1
    for it in _load_json('.orbis-activity-summary.json', []):
        if isinstance(it, dict):
            topic = it.get('summary') or it.get('action') or 'Activity Summary'
            ts = it.get('timestamp') or it.get('ts') or ''
            nodes[f"sum_{s_idx}"] = {"type": "summary", "source": ".orbis-activity-summary.json", "topic": str(topic)[:120], "timestamp": str(ts), "data": it}
            s_idx += 1
    _save_json('.orbis-knowledge-tree.json', {"seed_id": "mem_1", "total_memory": len(seen), "total_summary": s_idx - 1, "nodes": nodes})

def _read_source_records(src):
    if src == '.orbis-knowledge-tree.json':
        _sync_knowledge_tree()
    _rebuild_activity_summary()
    if src not in ALLOWED_SOURCES or not os.path.exists(src):
        return []
    raw = _load_json(src, [])
    fts = datetime.datetime.utcfromtimestamp(os.path.getmtime(src)).isoformat() + 'Z'
    out = []
    if isinstance(raw, dict):
        nodes = raw.get('nodes') if isinstance(raw.get('nodes'), dict) else raw
        for idx_k, (k, item) in enumerate(nodes.items()):
            title = (item.get('topic') or item.get('title') or str(k)) if isinstance(item, dict) else str(k)
            ts = (item.get('timestamp') or item.get('ts') or fts) if isinstance(item, dict) else fts
            out.append({'idx': idx_k, 'num': idx_k + 1, 'title': str(title), 'ts': str(ts), '_fmt': _fmt_ist(str(ts)), 'body': json.dumps(item, indent=2)})
        out.reverse()
        return out
    if isinstance(raw, list):
        for i, item in enumerate(raw):
            title = (item.get('verification') or item.get('action') or item.get('type') or item.get('kind') or item.get('name') or f'Record #{i+1}') if isinstance(item, dict) else f'Record #{i+1}'
            ts = (item.get('timestamp') or item.get('ts') or fts) if isinstance(item, dict) else fts
            out.append({'idx': i, 'num': i + 1, 'title': str(title), 'ts': str(ts), 'ts_fmt': _fmt_ist(str(ts)), 'body': json.dumps(item, indent=2)})
        out.reverse()
    return out

def register_admin_ext(app):
    _rebuild_activity_summary()

    @app.route('/git', methods=['GET', 'POST'])
    def git_alias_route():
        import subprocess
        if _cur_user() == 'guest':
            return redirect('/')
        msg = ''
        if request.method == 'POST':
            act = request.form.get('act', '')
            cmsg = (request.form.get('msg') or 'Update from Orbis Git').strip()
            cmd_map = {
                'status': 'git status',
                'pull': 'git pull',
                'push': f'git add . && git commit -m "{cmsg}" && git push'
            }
            if act in cmd_map:
                try:
                    msg = subprocess.check_output(cmd_map[act], shell=True, stderr=subprocess.STDOUT, timeout=12, text=True)
                except subprocess.CalledProcessError as e:
                    msg = e.output or str(e)
        try:
            branches = subprocess.check_output('git branch -a', shell=True, stderr=subprocess.STDOUT, text=True)
            status = subprocess.check_output('git status -s', shell=True, stderr=subprocess.STDOUT, text=True) or 'Working tree clean'
            commits = subprocess.check_output('git log -n 8 --oneline', shell=True, stderr=subprocess.STDOUT, text=True)
        except Exception as e:
            branches, status, commits = str(e), '', ''
        gtpl = '''<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
        <title>Orbis Git</title>
        <style>*{box-sizing:border-box}body{margin:0;background:#090d16;color:#e2e8f0;font-family:sans-serif;padding:16px}
        .top{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #1e293b;padding-bottom:12px;margin-bottom:14px}
        .card{background:#111827;border:1px solid #263147;border-radius:10px;padding:14px;margin-bottom:12px}
        pre{background:#070a12;padding:10px;border-radius:8px;font-size:12px;white-space:pre-wrap;color:#cbd5e1}
        input{width:100%;padding:8px;border-radius:6px;border:1px solid #334155;background:#090d16;color:#fff;margin-bottom:8px}
        .btn{padding:7px 12px;border:none;border-radius:6px;font-weight:600;font-size:12px;cursor:pointer;color:#fff;text-decoration:none;display:inline-block}
        </style></head><body>
        <div class="top"><h2 style="margin:0;font-size:18px">📦 Orbis Git Workspace</h2><a class="btn" style="background:#334155" href="/company">&larr; Back</a></div>
        {% if msg %}<div class="card"><strong style="color:#4ade80">Output</strong><pre>{{ msg }}</pre></div>{% endif %}
        <div class="card"><h3 style="margin-top:0;font-size:14px">Quick Git Actions</h3>
          <form method="POST"><input type="text" name="msg" placeholder="Commit message (e.g. Update Orbis.py)">
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button class="btn" style="background:#2563eb" name="act" value="push">Add, Commit & Push</button>
              <button class="btn" style="background:#0d9488" name="act" value="pull">Git Pull</button>
              <button class="btn" style="background:#475569" name="act" value="status">Git Status</button>
            </div>
          </form>
        </div>
        <div class="card"><h3 style="margin-top:0;font-size:14px">Changed Files</h3><pre>{{ status }}</pre></div>
        <div class="card"><h3 style="margin-top:0;font-size:14px">Branches</h3><pre>{{ branches }}</pre></div>
        <div class="card"><h3 style="margin-top:0;font-size:14px">Recent Commits</h3><pre>{{ commits }}</pre></div>
        </body></html>'''
        return render_template_string(gtpl, msg=msg, status=status, branches=branches, commits=commits)

    @app.route('/admin/export', methods=['GET'])
    def admin_export_backup():
        if not _is_admin():
            return redirect('/company')
        from flask import Response
        bundle = {src: _load_json(src, []) for src in ALLOWED_SOURCES}
        return Response(
            json.dumps(bundle, indent=2),
            mimetype='application/json',
            headers={'Content-Disposition': 'attachment; filename=orbis-backup.json'}
        )

    @app.route('/admin/import', methods=['POST'])
    def admin_import_backup():
        if not _is_admin():
            return jsonify({'ok': False, 'error': 'Admin only'}), 403
        f = request.files.get('file')
        if not f:
            return jsonify({'ok': False, 'error': 'No file'}), 400
        try:
            bundle = json.loads(f.read().decode('utf-8'))
            for src in ALLOWED_SOURCES:
                if src in bundle and isinstance(bundle[src], list):
                    _save_json(src, bundle[src])
            return jsonify({'ok': True})
        except Exception as e:
            return jsonify({'ok': False, 'error': str(e)}), 400



    @app.route('/api/admin/set-api-key', methods=['POST'])
    def api_set_gemini_key():
        if not _is_admin():
            return jsonify({'ok': False, 'error': 'Admin only'}), 403
        d = request.get_json(silent=True) or {}
        key = str(d.get('api_key', '')).strip()
        if not key:
            return jsonify({'ok': False, 'error': 'Empty key'}), 400
        os.environ['GEMINI_API_KEY'] = key
        lines = [ln for ln in (open('.env', encoding='utf-8').readlines() if os.path.exists('.env') else []) if not ln.startswith('GEMINI_API_KEY=')]
        lines.append(f"GEMINI_API_KEY={key}\n")
        open('.env', 'w', encoding='utf-8').writelines(lines)
        _auto_train_pending_via_api()
        return jsonify({'ok': True})


    @app.route('/api/admin/infinite-train', methods=['POST'])
    def api_toggle_infinite_train():
        if not _is_admin():
            return jsonify({'ok': False}), 403
        d = request.get_json(silent=True) or {}
        if d.get('action') == 'stop':
            stop_infinite_training()
            return jsonify({'ok': True, 'running': False})
        start_infinite_training()
        return jsonify({'ok': True, 'running': True})

    @app.route('/api/admin/run-training', methods=['POST'])
    def api_run_online_training():
        if not _is_admin():
            return jsonify({'ok': False}), 403
        _seed_training_data()
        status_msg = "OK"
        for _ in range(4):
            status_msg = _auto_train_pending_via_api()
            if status_msg != "OK":
                break
        data = _load_json('.orbis-training-data.json',
    '.orbis-knowledge-tree.json', [])
        done = sum(1 for x in data if isinstance(x, dict) and 'VERIFIED' in str(x.get('status', '')))
        return jsonify({'ok': True, 'trained': done, 'total': len(data), 'status': status_msg})

    @app.route('/api/sources/counts', methods=['GET'])
    def api_source_counts():
        try:
            _rebuild_activity_summary()
        except Exception:
            pass
        res = {}
        for s in ALLOWED_SOURCES:
            if s == '.orbis-knowledge-tree.json':
                tn = _load_tree().get('nodes', {})
                res[s] = len(tn) if isinstance(tn, dict) else 0
            else:
                raw = _load_json(s, [])
                res[s] = len(raw) if isinstance(raw, (list, dict)) else 0
        # Calculate unique memory cards (excluding summary) + summary cards
        uniq = set()
        for s in ALLOWED_SOURCES:
            if s in ('.orbis-activity-summary.json', '.orbis-knowledge-tree.json'):
                continue
            if s == '.orbis-knowledge-tree.json':
                tn = _load_tree().get('nodes', {})
                if isinstance(tn, dict):
                    for nid, nd in tn.items():
                        uniq.add(f"tree:{nid}:{nd.get('topic','')}")
                continue
            for item in _load_json(s, []):
                if isinstance(item, dict):
                    sig = item.get('id') or item.get('chain_id') or item.get('detail') or item.get('question') or item.get('summary') or json.dumps(item, sort_keys=True)
                    uniq.add(str(sig).strip())
                else:
                    uniq.add(str(item).strip())
        res['_total_knowledge'] = f"{len(uniq)} + {res.get('.orbis-activity-summary.json', 0)}"
        return jsonify(res)

    @app.route('/api/approvals/hidden', methods=['GET'])
    def api_get_hidden_approvals():
        return jsonify({'hidden': _load_json('hidden_approvals.json', {}).get(_cur_user(), [])})

    @app.route('/api/approvals/hide', methods=['POST'])
    def api_hide_approval_for_user():
        u = _cur_user()
        if u == 'guest':
            return jsonify({'ok': False}), 401
        key = str((request.get_json(silent=True) or {}).get('key', '')).strip()
        store = _load_json('hidden_approvals.json', {})
        lst = store.get(u, [])
        if key and key not in lst:
            lst.append(key)
        store[u] = lst
        _save_json('hidden_approvals.json', store)
        return jsonify({'ok': True})

    @app.route('/api/admin/edit-source-record', methods=['POST'])
    def api_admin_edit_source_record():
        if not _is_admin():
            return jsonify({'ok': False}), 403
        d = request.get_json(silent=True) or {}
        src, idx, body = str(d.get('source', '')), d.get('idx'), str(d.get('body', ''))
        raw = _load_json(src, [])
        if src in ALLOWED_SOURCES and isinstance(raw, list) and isinstance(idx, int) and 0 <= idx < len(raw):
            try:
                raw[idx] = json.loads(body)
            except Exception:
                raw[idx] = {'detail': body, 'edited_by': _cur_user(), 'timestamp': datetime.datetime.utcnow().isoformat() + 'Z'}
            _save_json(src, raw)
            return jsonify({'ok': True})
        return jsonify({'ok': False}), 400

    @app.route('/api/admin/delete-source-record', methods=['POST'])
    def api_admin_delete_source_record():
        if not _is_admin():
            return jsonify({'ok': False}), 403
        d = request.get_json(silent=True) or {}
        src, idx = str(d.get('source', '')), d.get('idx')
        if src not in ALLOWED_SOURCES:
            return jsonify({'ok': False}), 400
        if d.get('clear_all'):
            _save_json(src, [])
            return jsonify({'ok': True})
        raw = _load_json(src, [])
        if isinstance(raw, list) and isinstance(idx, int) and 0 <= idx < len(raw):
            raw.pop(idx)
            _save_json(src, raw)
            return jsonify({'ok': True})


    @app.route('/knowledge-tree')
    def banyan_knowledge_tree_page():
        if not _is_admin():
            return redirect('/company')
        _sync_knowledge_tree()
        raw = _load_json('.orbis-knowledge-tree.json', {})
        nodes = raw.get('nodes', {}) if isinstance(raw, dict) else {}
        items = []
        for k, v in list(nodes.items())[:450]:
            if isinstance(v, dict):
                items.append({
                    'id': k,
                    'type': v.get('type', 'memory'),
                    'source': v.get('source', '.orbis-memory.json'),
                    'topic': str(v.get('topic', k))[:110],
                    'ts': _fmt_ist(str(v.get('timestamp', '')))
                })
        return render_template_string('''<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>Orbis Banyan Knowledge Tree</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#060b10;color:#e6f4ea;font-family:system-ui,-apple-system,sans-serif;overflow:hidden;height:100vh;display:flex;flex-direction:column}
.top{display:flex;align-items:center;justify-content:space-between;padding:10px 14px;background:rgba(10,18,26,.92);border-bottom:1px solid #1b3228;z-index:10;gap:8px;flex-wrap:wrap}
.title{font-weight:700;font-size:15px;color:#6ee7b7;display:flex;align-items:center;gap:6px}
.controls{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
button,a.btn{background:#12241d;color:#a7f3d0;border:1px solid #264d3d;border-radius:8px;padding:6px 10px;font-size:12px;text-decoration:none;cursor:pointer}
button:active{transform:scale(.96)}
input{background:#0b151c;border:1px solid #234236;color:#e6f4ea;border-radius:8px;padding:6px 10px;font-size:12px;width:150px}
canvas{flex:1;width:100%;height:100%;display:block;touch-action:none}
.hud{position:fixed;bottom:14px;left:14px;right:14px;background:rgba(9,17,24,.94);border:1px solid #264d3d;border-radius:12px;padding:12px;z-index:10;display:none;max-height:36vh;overflow:auto}
.hud h4{color:#34d399;font-size:13px;margin-bottom:4px}
.hud p{font-size:12px;color:#cbd5e1;line-height:1.4;white-space:pre-wrap}
.stat{font-size:11px;color:#94a3b8}
</style></head><body>
<div class="top">
  <div class="title">🌳 Banyan Knowledge Tree <span class="stat" id="st"></span></div>
  <div class="controls">
    <input id="q" placeholder="Filter leaves..." oninput="draw()">
    <button onclick="replay()">🌱 Grow Seed</button>
    <button onclick="resetView()">🎯 Center</button>
    <a class="btn" href="/company">← OS</a>
  </div>
</div>
<canvas id="cv"></canvas>
<div class="hud" id="hud">
  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px">
    <h4 id="ht">Seed Node</h4>
    <button onclick="document.getElementById('hud').style.display='none'">✕</button>
  </div>
  <p id="hb"></p>
</div>
<script>
const ITEMS = {{ items|tojson }};
const cv = document.getElementById('cv'), ctx = cv.getContext('2d');
let W, H, cam = {x:0, y:0, z:1}, growth = 0, animId = null, leafPts = [];

function resize(){ W = cv.width = cv.clientWidth * devicePixelRatio; H = cv.height = cv.clientHeight * devicePixelRatio; }
window.addEventListener('resize', resize); resize();

const groups = {};
ITEMS.forEach(it => { (groups[it.source] = groups[it.source] || []).push(it); });
const srcKeys = Object.keys(groups);

function replay(){
  growth = 0;
  if(animId) cancelAnimationFrame(animId);
  function step(){
    growth = Math.min(1, growth + 0.012);
    draw();
    if(growth < 1) animId = requestAnimationFrame(step);
  }
  animId = requestAnimationFrame(step);
}
function resetView(){ cam = {x:0, y:0, z:1}; draw(); }

function drawBranch(x1,y1,x2,y2,w,col,prog){
  if(prog <= 0) return {x:x1,y:y1};
  const t = Math.min(1, prog);
  const mx = (x1+x2)/2 + (y1-y2)*0.08;
  const my = (y1+y2)/2 - Math.abs(x2-x1)*0.08;
  const ex = x1 + (x2-x1)*t, ey = y1 + (y2-y1)*t;
  ctx.beginPath(); ctx.moveTo(x1,y1);
  ctx.quadraticCurveTo(mx, my, ex, ey);
  ctx.strokeStyle = col; ctx.lineWidth = w; ctx.lineCap = 'round'; ctx.stroke();
  return {x:ex, y:ey};
}

function draw(){
  ctx.setTransform(1,0,0,1,0,0);
  ctx.clearRect(0,0,W,H);
  ctx.translate(W/2 + cam.x, H*0.82 + cam.y);
  ctx.scale(cam.z * devicePixelRatio, cam.z * devicePixelRatio);
  leafPts = [];
  const q = (document.getElementById('q').value || '').toLowerCase().trim();

  // Soil & Seed glowing core
  ctx.fillStyle = 'rgba(16, 185, 129, 0.14)';
  ctx.beginPath(); ctx.ellipse(0, 8, 260, 18, 0, 0, Math.PI*2); ctx.fill();
  ctx.fillStyle = '#fbbf24';
  ctx.beginPath(); ctx.arc(0, 0, 6, 0, Math.PI*2); ctx.fill();

  // Main Banyan Trunk
  const trunkH = 110;
  const top = drawBranch(0, 0, 0, -trunkH, 14, '#5c4033', growth * 3.5);

  // Primary Spreading Limbs & Aerial Prop Roots (creating a forest from one tree)
  const n = Math.max(1, srcKeys.length);
  srcKeys.forEach((src, i) => {
    const spread = ((i / Math.max(1, n - 1)) - 0.5) * 2.3;
    const limbLen = 130 + (i % 2) * 35;
    const lx = top.x + Math.sin(spread) * limbLen;
    const ly = top.y - Math.cos(spread * 0.65) * limbLen * 0.72;
    const limbEnd = drawBranch(top.x, top.y, lx, ly, 7.5, '#6d4c3d', (growth - 0.2) * 2.5);

    // Aerial Banyan Prop Root dropping down to root into the ground as a secondary trunk
    if(growth > 0.45){
      const rx = lx * 0.85;
      const rootProg = (growth - 0.45) * 1.85;
      drawBranch(rx, ly + (top.y - ly)*0.15, rx, 6, 3.2, 'rgba(120, 85, 65, 0.78)', rootProg);
    }

    // Sub-branches & Leaves for each memory/summary node
    const arr = groups[src];
    arr.forEach((it, j) => {
      const ang = spread - 0.65 + ((j % 17) / 16) * 1.3;
      const tier = Math.floor(j / 17);
      const r = 38 + tier * 16 + (j % 5) * 7;
      const bx = limbEnd.x + Math.sin(ang) * r;
      const by = limbEnd.y - Math.cos(ang) * r * 0.78;
      const bEnd = drawBranch(limbEnd.x, limbEnd.y, bx, by, 1.6, 'rgba(92, 128, 96, 0.45)', (growth - 0.45) * 2.2);

      if(growth > 0.65){
        const match = !q || it.topic.toLowerCase().includes(q) || it.source.toLowerCase().includes(q);
        const isSum = it.type === 'summary';
        ctx.beginPath();
        ctx.arc(bEnd.x, bEnd.y, match ? (q ? 5.2 : 3.4) : 1.8, 0, Math.PI*2);
        ctx.fillStyle = !match ? 'rgba(100,116,139,0.22)' : (isSum ? '#38bdf8' : '#34d399');
        ctx.fill();
        if(match) leafPts.push({x: bEnd.x, y: bEnd.y, it});
      }
    });
  });
  document.getElementById('st').textContent = `(${ITEMS.length} nodes · ${srcKeys.length} limbs)`;
}

let drag = null;
cv.addEventListener('pointerdown', e => { drag = {x: e.clientX - cam.x, y: e.clientY - cam.y, sx: e.clientX, sy: e.clientY}; });
cv.addEventListener('pointermove', e => { if(drag){ cam.x = e.clientX - drag.x; cam.y = e.clientY - drag.y; draw(); } });
cv.addEventListener('pointerup', e => {
  if(drag && Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) < 6){
    const rect = cv.getBoundingClientRect();
    const wx = ((e.clientX - rect.left)*devicePixelRatio - W/2 - cam.x) / (cam.z * devicePixelRatio);
    const wy = ((e.clientY - rect.top)*devicePixelRatio - H*0.82 - cam.y) / (cam.z * devicePixelRatio);
    let hit = null, best = 14;
    leafPts.forEach(p => { const d = Math.hypot(p.x - wx, p.y - wy); if(d < best){ best = d; hit = p.it; } });
    if(hit){
      document.getElementById('ht').textContent = `${hit.type.toUpperCase()} · ${hit.source} (${hit.ts})`;
      document.getElementById('hb').textContent = hit.topic;
      document.getElementById('hud').style.display = 'block';
    }
  }
  drag = null;
});
cv.addEventListener('wheel', e => { e.preventDefault(); cam.z = Math.max(0.4, Math.min(3.5, cam.z * (e.deltaY < 0 ? 1.12 : 0.9))); draw(); }, {passive:false});
replay();
</script></body></html>''', items=items)

    @app.route('/knowledge-source/<path:src>')
    @app.route('/knowledge-brain')
    def view_context_source_page(src='.orbis-memory.json'):
        if request.path in ('/knowledge-tree', '/knowledge-brain'):
            src = '.orbis-knowledge-tree.json'
        if src == '.orbis-knowledge-tree.json':
            src = '.orbis-knowledge-tree.json'
        if not _is_admin():
            return redirect('/')
        if request.path in ('/knowledge-tree', '/knowledge-brain'):
            src = '.orbis-knowledge-tree.json'
        if src not in ALLOWED_SOURCES:
            src = '.orbis-memory.json'
        records = _read_source_records(src)
        tpl = """<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
        <title>{{ src }}</title>
        <style>
          *{box-sizing:border-box;max-width:100%} body{margin:0;background:#090d16;color:#e2e8f0;font-family:sans-serif;min-height:100vh;padding:14px}
          .top{display:flex;flex-wrap:wrap;gap:10px;justify-content:space-between;align-items:center;border-bottom:1px solid #1e293b;padding-bottom:12px;margin-bottom:12px}
          .search-box{background:#111827;border:1px solid #263147;border-radius:10px;padding:12px;margin-bottom:14px;display:flex;flex-direction:column;gap:10px}
          .search-row{display:flex;gap:8px;align-items:center;width:100%}
          .dt-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;width:100%}
          @media(max-width:480px){.dt-grid{grid-template-columns:1fr}}
          input,textarea{background:#090d16;border:1px solid #334155;color:#e2e8f0;padding:8px 10px;border-radius:8px;font-size:12px;width:100%}
          label{font-size:11px;color:#94a3b8;display:block;margin-bottom:4px}
          .card{background:#111827;border:1px solid #263147;border-radius:10px;padding:12px;margin-bottom:12px}
          .row{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
          .left-meta{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
          .num{font-size:11px;font-weight:700;color:#38bdf8;background:#0f172a;border:1px solid #1e3a5f;padding:2px 8px;border-radius:6px}
          .ts-pill{font-size:11px;color:#94a3b8;display:block;margin-top:5px}
          pre{white-space:pre-wrap;word-break:break-word;background:#070a12;padding:10px;border-radius:8px;color:#cbd5e1;font-size:12px;margin:8px 0 0}
          .actions{display:flex;gap:6px;flex-shrink:0}
          .btn{padding:6px 11px;border:none;border-radius:6px;cursor:pointer;font-weight:600;font-size:12px;text-decoration:none;display:inline-block}
          .back{background:#334155;color:#fff}.del{background:#dc2626;color:#fff}.edit{background:#2563eb;color:#fff}.save{background:#16a34a;color:#fff}.rst{background:#1e293b;color:#93c5fd;width:auto;flex-shrink:0}
          .badge{font-size:11px;color:#a78bfa;background:#1e1b4b;padding:2px 8px;border-radius:99px}
        </style></head><body>
        <div class="top">
          <div><h2 style="margin:0;font-size:16px">{{ src }} (<span id="visCount">{{ records|length }}</span>/{{ records|length }})</h2><small style="color:#94a3b8">Newest First (#{{ records|length }} &rarr; #1)</small></div>
          <div style="display:flex;gap:6px;flex-wrap:wrap"><label class="btn edit" style="margin:0;cursor:pointer">Import<input type="file" accept=".json" style="display:none" onchange="importJson(this)"></label>{% if records %}<button class="btn del" onclick="clearAll()">Clear All</button>{% endif %} <a class="btn back" href="/company">&larr; Back</a></div>
        </div>
        <div class="search-box">
          <div class="search-row"><input type="text" id="qText" placeholder="Search content, user, action, or date/time..." oninput="filterCards()"><button class="btn rst" onclick="resetSearch()">Reset</button></div>
          <div class="dt-grid">
            <div><label>From Date & Time</label><input type="datetime-local" id="qFrom" onchange="filterCards()"></div>
            <div><label>To Date & Time</label><input type="datetime-local" id="qTo" onchange="filterCards()"></div>
          </div>
        </div>
        {% for r in records %}
        <div class="card mem-card" data-ts="{{ r.ts }}" data-search="{{ (r.title ~ ' ' ~ r.ts ~ ' ' ~ r.ts_fmt ~ ' ' ~ r.body)|lower|e }}">
          <div class="row">
            <div><div class="left-meta"><span class="num">#{{ r.num }}</span><span class="badge">{{ r.title }}</span></div>{% if r.ts_fmt %}<span class="ts-pill">🕒 {{ r.ts_fmt }}</span>{% endif %}</div>
            <div class="actions">{% if r.idx is not none %}<button class="btn edit" onclick="toggleEdit({{ loop.index }})">Edit</button>{% endif %}<button class="btn del" onclick='delRec({{ r.idx|tojson }})'>Delete</button></div>
          </div>
          <pre id="pre-{{ loop.index }}" style="cursor:pointer" onclick="openFull({{ loop.index }})">{{ r.body }}</pre>
          <div id="ed-{{ loop.index }}" style="display:none;margin-top:8px"><textarea id="ta-{{ loop.index }}" rows="6">{{ r.body }}</textarea>
            <div style="margin-top:6px;display:flex;gap:6px"><button class="btn save" onclick='saveRec({{ loop.index }}, {{ r.idx|tojson }})'>Save</button><button class="btn back" onclick="toggleEdit({{ loop.index }})">Cancel</button></div>
          </div>
        </div>
        {% endfor %}
        <script>
        
        <div id="fsModal" style="display:none;position:fixed;inset:0;background:#050811;z-index:9999;padding:16px;flex-direction:column">
          <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #1e293b;padding-bottom:10px;margin-bottom:12px">
            <strong id="fsTitle" style="color:#38bdf8;font-size:15px">Memory Record</strong>
            <div style="display:flex;gap:8px">
              <button class="btn edit" onclick="copyFull()">Copy</button>
              <button class="btn del" onclick="closeFull()">Close ✕</button>
            </div>
          </div>
          <pre id="fsBody" style="flex:1;overflow:auto;margin:0;font-size:13px;line-height:1.5;background:#0b101d;padding:14px;border-radius:10px"></pre>
        </div>
        <script>
        function openFull(n){
          const card = document.getElementById("card-"+n);
          const pre = document.getElementById("pre-"+n);
          document.getElementById("fsTitle").textContent = card ? card.querySelector(".left-meta").innerText : "Record #" + n;
          document.getElementById("fsBody").textContent = pre ? pre.textContent : "";
          document.getElementById("fsModal").style.display = "flex";
        }
        function closeFull(){ document.getElementById("fsModal").style.display = "none"; }
        function copyFull(){ navigator.clipboard.writeText(document.getElementById("fsBody").textContent); alert("Copied!"); }
        async function importJson(inp){
          if(!inp.files || !inp.files[0]) return;
          const fd = new FormData(); fd.append("file", inp.files[0]);
          const r = await fetch("/admin/import", {method:"POST", body:fd});
          if(r.ok){ alert("Backup imported!"); location.reload(); } else { alert("Import failed."); }
        }
        
        function toggleEdit(n){const e=document.getElementById("ed-"+n),p=document.getElementById("pre-"+n),s=e.style.display==="none";e.style.display=s?"block":"none";p.style.display=s?"none":"block";}
        async function saveRec(n,idx){const b=document.getElementById("ta-"+n).value;const r=await fetch("/api/admin/edit-source-record",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({source:{{ src|tojson }},idx:idx,body:b})});if(r.ok)location.reload();}
        function filterCards(){const q=(document.getElementById("qText").value||"").toLowerCase().trim(),f=document.getElementById("qFrom").value,t=document.getElementById("qTo").value,fMs=f?new Date(f).getTime():null,tMs=t?new Date(t).getTime():null;let s=0;document.querySelectorAll(".mem-card").forEach(c=>{const h=c.dataset.search||"",ts=c.dataset.ts?new Date(c.dataset.ts).getTime():null;let ok=(!q||h.includes(q))&&(!fMs||(ts&&ts>=fMs))&&(!tMs||(ts&&ts<=tMs));c.style.display=ok?"":"none";if(ok)s++;});document.getElementById("visCount").textContent=s;}
        function resetSearch(){document.getElementById("qText").value="";document.getElementById("qFrom").value="";document.getElementById("qTo").value="";filterCards();}
        async function delRec(idx){if(!confirm("Delete permanently?"))return;const r=await fetch("/api/admin/delete-source-record",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({source:{{ src|tojson }},idx:idx})});if(r.ok)location.reload();}
        async function clearAll(){if(!confirm("Delete ALL in {{ src }}?"))return;const r=await fetch("/api/admin/delete-source-record",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({source:{{ src|tojson }},clear_all:true})});if(r.ok)location.reload();}
        </script></body></html>"""
        return render_template_string(tpl, src=src, records=records)

    @app.after_request
    def inject_ui_controls(response):
        if 'text/html' not in response.headers.get('Content-Type', ''):
            return response
        html = response.get_data(as_text=True)
        if '</body>' not in html:
            return response
        js = """<script>
        document.addEventListener("click", e => {
          const backEl = e.target.closest("button, a");
          if (backEl && /^(←|<-|<)?\\s*Back$/i.test((backEl.innerText || "").trim())) {
            e.preventDefault(); e.stopPropagation(); location.href = "/company"; return;
          }
          if (location.pathname.startsWith("/knowledge-source")) return;
          const srcList = [".orbis-primary-memory.json", ".orbis-memory.json", ".orbis-agents.json", ".orbis-workflows.json", ".orbis-documents.json", ".orbis-training-data.json", ".orbis-knowledge-tree.json", ".orbis-activity-summary.json"];
          let el = e.target;
          while (el && el !== document.body) {
            const matched = srcList.filter(s => (el.innerText || "").includes(s));
            if (matched.length === 1) { e.preventDefault(); e.stopPropagation(); location.href = "/knowledge-source/" + encodeURIComponent(matched[0]); return; }
            el = el.parentElement;
          }
        }, true);
        document.addEventListener("DOMContentLoaded", async () => {

            fetch("/api/sources/counts").then(r => r.json()).then(c => {
              document.querySelectorAll(".src-row").forEach(row => {
                const s = row.getAttribute("data-src") || (row.innerText.match(/\.orbis-[a-z-]+\.json/) || [])[0];
                if (s && c[s] !== undefined && row.lastElementChild) {
                  row.lastElementChild.textContent = String(c[s]);
                }
              });
              
        const card = Array.from(document.querySelectorAll(".card")).find(c => (c.innerText || "").includes("Connected Context Sources"));
        if (card) {
          const rows = Array.from(card.querySelectorAll("div")).filter(d => (d.innerText || "").includes(".orbis-workflows.json"));
          const sample = rows[rows.length - 1];
          [".orbis-documents.json", ".orbis-training-data.json", ".orbis-knowledge-tree.json"].forEach(extraSrc => {
            if (!card.innerText.includes(extraSrc) && sample) {
              const r = sample.cloneNode(true);
              r.innerHTML = r.innerHTML.replace(".orbis-workflows.json", extraSrc);
              const lc = r.lastElementChild;
              if (lc) lc.textContent = String(c[extraSrc] ?? 0);
              card.appendChild(r);
            }
          });
        }

        if (c._total_knowledge !== undefined) {
                document.querySelectorAll("button, a, div, span").forEach(el => {
                  if (el.children.length === 0) {
                    const tx = (el.textContent || "").trim();
                    if (/^Knowledge Tree\s*\([^)]+\)$/.test(tx)) el.textContent = `Knowledge Tree (${c._total_knowledge})`;
                    if (/^Memory:\s*\d+$/.test(tx)) el.textContent = `Memory: ${c._total_knowledge}`;
                  }
                });
              }
            }).catch(() => {});

          const IS_ADMIN = __IS_ADMIN__, LOGGED_IN = __LOGGED_IN__;
          if (!LOGGED_IN) return;
          let counts = {}, hidden = [];
          try { counts = await (await fetch("/api/sources/counts")).json(); } catch(e) {}
          try { hidden = (await (await fetch("/api/approvals/hidden")).json()).hidden || []; } catch(e) {}
          const apprCards = [];
          document.querySelectorAll("div, li").forEach(c => { const t = (c.innerText || "").trim(); if (t.includes("ID:") && t.includes("Status:") && !apprCards.some(p => p.contains(c) || c.contains(p))) apprCards.push(c); });
          apprCards.forEach(c => {
            const t = (c.innerText || "").trim(), m = t.match(/ID:\\s*([a-f0-9]+)/i), k = m ? m[1] : t.slice(0, 60);
            if (hidden.includes(k)) { c.style.display = "none"; return; }
            c.querySelectorAll(".u-rm").forEach(old => old.remove());
            const b = document.createElement("button"); b.className = "u-rm"; b.textContent = "Remove";
            b.style.cssText = "margin-top:8px;padding:4px 10px;background:#475569;color:#fff;border:none;border-radius:6px;font-size:12px;float:right;";
            b.onclick = async e => { e.preventDefault(); e.stopPropagation(); await fetch("/api/approvals/hide", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({key:k})}); c.style.display = "none"; };
            c.appendChild(b);
          });
          document.querySelectorAll(".card").forEach(c => {
            if ((c.innerText || "").trim().startsWith("Context Graph Explorer")) c.style.display = "none";
          });
          if (!IS_ADMIN) {
            document.querySelectorAll(".tab").forEach(tb => { if ((tb.innerText || "").includes("Knowledge Brain")) tb.style.display = "none"; });
            const kbPane = document.getElementById("tab-brain"); if (kbPane) kbPane.style.display = "none";
          }
          if (IS_ADMIN) {
            const heading = Array.from(document.querySelectorAll("h1,h2,h3,h4,div,p,span")).find(
              el => (el.innerText || "").trim() === "Connected Context Sources"
            );
            const card = heading ? heading.parentElement : null;
            if (card) {
              card.style.webkitTapHighlightColor = "transparent";
              Array.from(card.children).forEach(row => {
                const rt = (row.innerText || "").trim();
                
              if (counts._total_knowledge !== undefined) {
                document.querySelectorAll("button, a, div, span").forEach(el => {
                  if (el.children.length === 0) {
                    const tx = (el.textContent || "").trim();
                    if (/^Knowledge Tree\s*\([^)]+\)$/.test(tx)) el.textContent = `Knowledge Tree (${counts._total_knowledge})`;
                    if (/^Memory:\s*\d+$/.test(tx)) el.textContent = `Memory: ${counts._total_knowledge}`;
                  }
                });
              }
              if (rt.includes(".orbis-primary-memory.json")) {
                  row.innerHTML = row.innerHTML.replace(/>\s*LIVE\s*</g, `>${counts[".orbis-primary-memory.json"] ?? 0}<`);
                }
                if (rt.includes(".json")) {
                  row.style.cssText += ";display:flex;justify-content:space-between;align-items:center;width:100%;padding:12px 6px;border-radius:8px;cursor:pointer;";
                }
              });
              if (!card.querySelector("[data-summary-row]")) {
                const sample = Array.from(card.children).find(r => (r.innerText || "").includes(".orbis-workflows.json"));
                const sumRow = sample ? sample.cloneNode(true) : document.createElement("div");
                sumRow.setAttribute("data-summary-row", "1");
                sumRow.style.cssText = "display:flex;justify-content:space-between;align-items:center;width:100%;padding:12px 6px;border-radius:8px;cursor:pointer;";
                if (sample) {
                  sumRow.innerHTML = sumRow.innerHTML.replace(".orbis-workflows.json", ".orbis-activity-summary.json");
                  const lastChild = sumRow.lastElementChild;
                  if (lastChild) lastChild.textContent = String(counts[".orbis-activity-summary.json"] ?? 0);
                } else {
                  sumRow.innerHTML = `<span style="color:#e2e8f0">● &nbsp;.orbis-activity-summary.json</span><span style="color:#38bdf8;font-weight:600">${counts[".orbis-activity-summary.json"] ?? 0}</span>`;
                }
                card.appendChild(sumRow);
              }
            }
          }
        });</script>"""
        js = js.replace("__IS_ADMIN__", str(_is_admin()).lower()).replace("__LOGGED_IN__", str(_cur_user() != 'guest').lower())
        response.set_data(html.replace('</body>', js + '</body>'))
        return response


    register_termux_and_git(app)

def register_termux_and_git(app):
    @app.route('/ritam', methods=['GET'])
    def termux_fullscreen_ritam():
        if _cur_user() == 'guest':
            return redirect('/')
        cwd = session.get('ritam_cwd') or os.getcwd()
        if not os.path.isdir(cwd):
            cwd = os.getcwd()
        short_cwd = cwd.replace('/data/data/com.termux/files/home', '~')
        logs = session.setdefault('ritam_logs', [])
        tpl = """<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
        <title>Ritam Terminal</title>
        <style>
          *{box-sizing:border-box} html,body{margin:0;padding:0;height:100%;background:#000;color:#e5e7eb;font-family:'JetBrains Mono',monospace,sans-serif;overflow:hidden}
          .wrap{display:flex;flex-direction:column;height:100dvh;width:100%}
          .bar{display:flex;justify-content:space-between;align-items:center;padding:6px 10px;background:#090d16;border-bottom:1px solid #1e293b;font-size:12px}
          .bar a,.bar button{color:#93c5fd;background:#1e293b;border:none;border-radius:5px;padding:4px 9px;text-decoration:none;font-size:11px;cursor:pointer}
          .term{flex:1;overflow-y:auto;padding:10px;font-size:13px;line-height:1.45;white-space:pre-wrap;word-break:break-word}
          .prompt{color:#4ade80;font-weight:700} .cmd{color:#fff} .out{color:#cbd5e1;margin-bottom:8px}
          .in-row{display:flex;align-items:center;gap:6px;padding:6px 10px;background:#050505;border-top:1px solid #1f2937}
          .in-row input{flex:1;background:transparent;border:none;outline:none;color:#fff;font-family:inherit;font-size:13px}
          .run-btn{background:#2563eb;color:#fff;border:none;border-radius:5px;padding:5px 10px;font-size:12px;font-weight:600}
          .keys{background:#0b0f19;border-top:1px solid #1e293b;padding:4px;display:grid;grid-template-columns:repeat(7,1fr);gap:4px;user-select:none}
          .k{background:#161e2e;color:#e2e8f0;border:1px solid #263147;border-radius:4px;padding:8px 0;text-align:center;font-size:11px;font-weight:600;cursor:pointer}
          .k:active,.k.active{background:#2563eb;color:#fff}
        </style></head><body>
        <div class="wrap">
          <div class="bar">
            <span style="color:#4ade80;font-weight:700">● Ritam Termux ({{ short_cwd }})</span>
            <div style="display:flex;gap:6px">
              <button onclick="sendCmd('clear')">Clear</button>
              <a href="/company">&larr; OS</a>
            </div>
          </div>
          <div class="term" id="termBox" onclick="document.getElementById('cmdIn').focus()">
            <div style="color:#64748b;margin-bottom:8px">Welcome to Ritam Termux Shell! Type commands, 'cd', or 'orbis &lt;question&gt;'.</div>
            {% for item in logs %}
            <div><span class="prompt">{{ item.cwd }} $ </span><span class="cmd">{{ item.cmd }}</span></div>
            <div class="out">{{ item.out }}</div>
            {% endfor %}
          </div>
          <form class="in-row" id="cmdForm" onsubmit="return submitTerm(event)">
            <span class="prompt">{{ short_cwd }} $</span>
            <input type="text" id="cmdIn" autocomplete="off" autocapitalize="none" spellcheck="false" autofocus placeholder="ls, python3 Orbis.py, git status...">
            <button type="submit" class="run-btn">↵</button>
          </form>
          <div class="keys">
            <div class="k" onclick="insKey('ESC')">ESC</div>
            <div class="k" onclick="insText('/')">/</div>
            <div class="k" onclick="insText('-')">-</div>
            <div class="k" onclick="moveCur('home')">HOME</div>
            <div class="k" onclick="histNav(-1)">↑</div>
            <div class="k" onclick="moveCur('end')">END</div>
            <div class="k" onclick="scrollTerm(-200)">PGUP</div>
            <div class="k" onclick="insText('    ')">TAB</div>
            <div class="k" id="ctrlKey" onclick="toggleCtrl()">CTRL</div>
            <div class="k" onclick="insText('|')">|</div>
            <div class="k" onclick="moveCur('left')">←</div>
            <div class="k" onclick="histNav(1)">↓</div>
            <div class="k" onclick="moveCur('right')">→</div>
            <div class="k" onclick="scrollTerm(200)">PGDN</div>
          </div>
        </div>
        <script>
        const tb = document.getElementById("termBox"), inp = document.getElementById("cmdIn");
        tb.scrollTop = tb.scrollHeight;
        let ctrlOn = false, hist = {{ logs|map(attribute='cmd')|list|tojson }}, hIdx = hist.length;
        function toggleCtrl(){ ctrlOn = !ctrlOn; document.getElementById("ctrlKey").classList.toggle("active", ctrlOn); inp.focus(); }
        function insText(t){ const s = inp.selectionStart || inp.value.length; inp.value = inp.value.slice(0,s) + t + inp.value.slice(s); inp.focus(); }
        function insKey(k){ if(k==="ESC"){ inp.value=""; ctrlOn=false; document.getElementById("ctrlKey").classList.remove("active"); } inp.focus(); }
        function moveCur(dir){ const p = inp.selectionStart || 0; const np = dir==="home"?0:dir==="end"?inp.value.length:dir==="left"?Math.max(0,p-1):Math.min(inp.value.length,p+1); inp.setSelectionRange(np,np); inp.focus(); }
        function scrollTerm(dy){ tb.scrollTop += dy; }
        function histNav(d){ if(!hist.length) return; hIdx = Math.max(0, Math.min(hist.length, hIdx + d)); inp.value = hist[hIdx] || ""; inp.focus(); }
        inp.addEventListener("keydown", e => {
          if(ctrlOn && e.key.toLowerCase()==="c"){ e.preventDefault(); toggleCtrl(); inp.value=""; sendCmd("^C"); }
          if(ctrlOn && e.key.toLowerCase()==="l"){ e.preventDefault(); toggleCtrl(); sendCmd("clear"); }
        });
        async function sendCmd(c){
          const r = await fetch("/ritam/run", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({cmd:c})});
          if(r.ok) location.reload();
        }
        function submitTerm(e){ e.preventDefault(); const c = inp.value.trim(); if(c) sendCmd(c); return false; }
        </script></body></html>"""
        return render_template_string(tpl, short_cwd=short_cwd, logs=logs)

    @app.route('/ritam/run', methods=['POST'])
    def termux_ritam_exec():
        import subprocess
        if _cur_user() == 'guest':
            return jsonify({'ok': False}), 401
        data = request.get_json(silent=True) or request.form.to_dict() or {}
        cmd = (data.get('cmd') or '').strip()
        cwd = session.get('ritam_cwd') or os.getcwd()
        if not os.path.isdir(cwd):
            cwd = os.getcwd()
        short_cwd = cwd.replace('/data/data/com.termux/files/home', '~')
        logs = session.setdefault('ritam_logs', [])
        if cmd in ('clear', 'cls'):
            session['ritam_logs'] = []
            return jsonify({'ok': True}) if request.is_json else redirect('/ritam')
        if cmd == '^C':
            logs.append({'cwd': short_cwd, 'cmd': '^C', 'out': ''})
            session['ritam_logs'] = logs[-40:]
            return jsonify({'ok': True})
        if cmd == 'cd' or cmd.startswith('cd '):
            target = os.path.expanduser(cmd[3:].strip() or '~')
            new_dir = os.path.abspath(os.path.join(cwd, target))
            if os.path.isdir(new_dir):
                session['ritam_cwd'] = new_dir
                out = ''
            else:
                out = f"bash: cd: {target}: No such file or directory"
            logs.append({'cwd': short_cwd, 'cmd': cmd, 'out': out})
            session['ritam_logs'] = logs[-40:]
            return jsonify({'ok': True}) if request.is_json else redirect('/ritam')
        if cmd.startswith('orbis '):
            out = _smart_local_ai(cmd[6:])
        else:
            try:
                out = subprocess.check_output(cmd, shell=True, cwd=cwd, stderr=subprocess.STDOUT, timeout=10, text=True)
            except subprocess.CalledProcessError as e:
                out = e.output or str(e)
            except Exception as e:
                out = str(e)
        logs.append({'cwd': short_cwd, 'cmd': cmd, 'out': out.rstrip()})
        session['ritam_logs'] = logs[-40:]
        return jsonify({'ok': True}) if request.is_json else redirect('/ritam')
