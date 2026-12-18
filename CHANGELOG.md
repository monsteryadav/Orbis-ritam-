# Changelog

## 2.1.0 — 2026-12-17

- Replaced the ambiguous prompt-only Gemini call with a strict system instruction on every request.
- Corrected the Gemini REST endpoint and moved API-key transport to the `x-goog-api-key` header.
- Removed the unauthenticated Pollinations fallback; missing API configuration now fails closed.
- Added a persistent JSON memory module with atomic writes, validation, and search; existing 24 memory records are retained.
- Wired Flask Orbis chat and Ritam `orbis` commands to the real project memory file.
- Added persistent agent definitions and a workflow approval state machine with reviewer audit metadata.
- Added authenticated `/api/v1` endpoints for agents, memory, workflows, and approval decisions.
- Hardened session configuration and removed the hardcoded default administrator password.
- Removed shell interpretation from the Flask Ritam command runner and use argument-array execution for configured CLI cycles and Git commit messages.
- Improved Python and Node.js SDK memory writes and added automated tests.

**Important scope note:** workflow approval currently records a decision; it does not execute a payment, CRM update, email, or other external business action. Those require explicit integration adapters.
