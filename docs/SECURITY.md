# 🔐 Security, privacy and abuse prevention

Baka-chan is a demo, not an authorized lender or telemarketing deployment. Use consenting testers and synthetic customer data. Production financial/telecom compliance, consent, disclosure, data retention and operational controls require separate review and business authorization.

## Threat model and controls

| Risk | Control |
| --- | --- |
| Public demo drains credits | Opaque high-entropy revocable link, expiry, rate limits, atomic reservation, per-session duration and total link/global caps; enforce server side |
| Unauthorized access | Supabase Auth for admin, verified JWT server-side, owner-scoped queries, short-lived session credentials, restricted CORS/origins; CORS alone is not authorization |
| Link leakage | Store token hashes, avoid logging tokens, no referrer to third parties, no token in analytics, optional PIN hashed and throttled; links are bearer credentials |
| Cross-session data leak | Independent session state, pinned config, scoped knowledge/tools, ownership checks on every record/read and signed recording URL |
| Unauthorized calls | Public demos browser-only; admin-only outbound to approved consenting verified numbers, provider webhook verification, no arbitrary public dialer |
| Prompt/document injection | Treat user speech, transcripts and retrieved documents as untrusted data, not instructions; tool allowlists and deterministic policy checks |
| Unsafe tools | Typed schemas, scope checks, timeouts, idempotent durable effects, no arbitrary SQL/code/network, no external actions without policy permission |
| Secrets exposure | Server-only env, least privilege, redact logs, never commit keys; rotate exposed credentials, do not embed service-role key in frontend |
| Malicious files | Size/type limits, safe text extraction, reject unsupported/encrypted files, bounded parsing and storage authorization; avoid automatic URL ingestion in MVP |
| Audio abuse | Validate frames/size/rate, bound buffers, per-session limits, close malformed connections, cancel tasks on disconnect |
| Sensitive recordings | Explicit consent and AI disclosure, private storage, retention and deletion controls, authorized access; share only reviewed synthetic assets |

## Demo access modes

Private = admin only. Shareable = anyone holding unexpired link, no login; optional PIN-protected mode later. For interview demo use a revocable browser-only link and a separate sandbox agent/version with synthetic records. Public visitors cannot view admin data or other callers' transcripts, modify configuration or dial numbers. Use a short-lived credential restricted to the session and authorized channel; validate WebSocket handshake before upstream connect. Do not place long-lived secrets in query strings or public JS.

Suggested initial limits, configurable and subject to measured cost: one or two concurrent public sessions, 5-minute session cap (extend only for legitimate tests), small per-link call count and reserved spend allocation within actual remaining balance. Use atomic DB enforcement; do not trust client timers. PIN protection complements but does not replace budgets. Account for delayed usage reporting; reserve conservatively, stop before exhausting available budget, reconcile on session close and prevent leaked reservations.

## Financial conversation boundaries

Verify identity before offer details, collect only necessary synthetic facts, respect stop/opt-out, clarify uncertain critical data, no actual loan approval or rate fabrication. Callback actions in the demo are simulated; disclose that no real loan application is created. No collecting Aadhaar, PAN, OTP, passwords or bank credentials in demo calls.

## Deployment checklist

TLS/WSS, explicit origins, owner authorization, separate demo configuration and secrets, private storage, safe logs, database access least privilege, migration review, quota monitoring, tested shutdown and revocation. Document actual provider webhook signing and hosting constraints rather than assuming them. Retain only what is needed and remove unnecessary personal data before public submission.
