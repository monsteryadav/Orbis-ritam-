# Orbis Ritam 2.1.0

Orbis Ritam is a Python/Node.js polyglot runtime with Git-linked JSON memory, Gemini-backed intelligence, a persistent agent registry, and human-reviewed workflow state.

## Architecture (what is actually implemented)

- **Python Flask application** (`Orbis.py`) for the existing workspace, accounts, repository tools, and API.
- **Gemini API integration** (`orbis_intelligence.py`, `Orbis.intelligence`) for model responses. Inference is remote through Google Gemini; it is not a local neural network.
- **Persistent memory** (`orbis_memory.py`) stored as an append-only JSON array in `.orbis-memory.json`, preserving the project's existing records. Writes use atomic replacement.
- **Agent registry** (`orbis_automation.py`) stores agent definitions, skills, and enabled state in `orbis_agents.json`.
- **Workflow approval queue** (`orbis_automation.py`) stores pending, approved, and rejected workflows in `orbis_workflows.json`. Approval is a state transition; it does not execute an external payment or business action.
- **Python and Node.js SDKs** (`orbis_sdk.py`, `sdk/index.js`) share the JSON memory format.

No vector database, local neural network, or third-party fallback model is silently assumed.

## Setup

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set `GEMINI_API_KEY`, `ORBIS_CREATOR`, `ORBIS_ADMIN_EMAIL`, `ORBIS_ADMIN_PASSWORD`, and a stable random `ORBIS_SESSION_SECRET` in your environment. Load `.env` with your preferred environment manager; the app intentionally does not parse `.env` automatically.

Run the web application:

```bash
python Orbis.py
```

The Flask app listens on port 8080. The existing preview service listens on port 2515. Do not expose either service publicly without HTTPS, a reverse proxy, strong secrets, and network restrictions. The Ritam command runner executes configured workspace commands as the app's OS user; only run trusted project code.

## Backend API

All API routes except health require an authenticated Orbis session.

- `GET /api/v1/health` — service and memory status (no secrets returned).
- `GET /api/v1/agents` — list agent definitions.
- `POST /api/v1/agents` — create `{ "name": "Invoice Auditor", "description": "...", "category": "finance", "skills": ["document parsing"] }`.
- `PATCH /api/v1/agents/<id>` — update fields such as `enabled`, `name`, or `skills`.
- `GET /api/v1/workflows?status=pending_approval` — list workflow requests.
- `POST /api/v1/workflows` — submit `{ "title": "Review invoice", "payload": {}, "requires_approval": true }`.
- `POST /api/v1/workflows/<id>/decision` — admin-only decision `{ "approved": true, "reason": "Reviewed" }`.
- `POST /api/v1/memory` — save an explicit project fact `{ "content": "..." }`.
- `GET /api/v1/memory` — admin-only list/search project memory (`?q=...`).

Workflow approvals only update and audit state. Connect a trusted payment/CRM/etc. adapter before treating an approved workflow as an executed business action.

## CLI

```bash
npm link
ritam init
orbis run
orbis note "Decision or fact to persist"
orbis ask summary
orbis ask "What SDKs are present?"
orbis commit "Describe the change"
```

## Tests

```bash
python -m unittest discover -s tests -v
npm test
```
