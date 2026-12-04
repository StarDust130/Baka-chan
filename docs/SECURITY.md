# 🔐 Security, privacy and abuse prevention

Baka-chan is a demo, not an authorized lender or telemarketing deployment. Use consenting testers and synthetic customer data. Production financial/telecom compliance, consent, disclosure, data retention and operational controls require separate review and business authorization.

## Threat model and controls

| Risk | Control |
| --- | --- |
| Public demo drains credits | Opaque high-entropy revocable link, expiry, rate limits, atomic reservation, per-session duration and total link/global caps; enforce server side |
| Unauthorized access | Clerk B2B for administration, server-side verification, organization membership and resource permissions, explicit CORS, and separate short-lived public session credentials |
| Link leakage | Store token hashes, avoid logging tokens, no referrer to third parties, no token in analytics, optional PIN hashed and throttled; links are bearer credentials |
| Cross-organization or cross-session data leak | Organization-scoped queries and constraints, independent session state, pinned config, scoped knowledge/tools and authorization before issuing signed recording URLs |
| Unauthorized calls | Public demos browser-only; admin-only outbound to approved consenting verified numbers, provider webhook verification, no arbitrary public dialer |
| Prompt/document injection | Treat user speech, transcripts and retrieved documents as untrusted data, not instructions; tool allowlists and deterministic policy checks |
| Unsafe tools | Typed schemas, scope checks, timeouts, idempotent durable effects, no arbitrary SQL/code/network, no external actions without policy permission |
| Secrets exposure | Server-only env, least privilege, redact logs, never commit keys; rotate exposed credentials, do not embed service-role key in frontend |
| Malicious files | Size/type limits, safe text extraction, reject unsupported/encrypted files, bounded parsing and storage authorization; avoid automatic URL ingestion in MVP |
| Audio abuse | Validate frames/size/rate, bound buffers, per-session limits, close malformed connections, cancel tasks on disconnect |
| Sensitive recordings | Explicit consent and AI disclosure, private storage, retention and deletion controls, authorized access; share only reviewed synthetic assets |

## Administrative authorization

Verify Clerk tokens with Clerk's official mechanism. Check signature, expected issuer, expiry and applicable audience or authorized-party restrictions. Resolve the user and active organization from verified claims. Reject invalid or pending sessions, missing active membership, insufficient permissions and cross-organization requests. Treat client-supplied organization IDs as untrusted. Scope every tenant operation to the authorized organization.

Keep diagnostic details internal. Logs may carry relevant request, organization, agent and session IDs. Exclude tokens, secrets, raw audio, private customer information and full prompts by default.

## Demo access modes

Private = authorized organization members. Shareable = holders of an unexpired, revocable link, with optional PIN protection and no Clerk login. Bind the short-lived demo credential to the published version, share-link policy, session and browser channel. Enforce tool restrictions and verify the WebSocket handshake before upstream connection. Public visitors have access only to their demo interaction. Keep long-lived secrets out of URLs and public code.

Suggested initial limits, configurable and subject to measured cost: one or two concurrent public sessions, 5-minute session cap (extend only for legitimate tests), small per-link call count and reserved spend allocation within actual remaining balance. Use atomic DB enforcement; do not trust client timers. PIN protection complements but does not replace budgets. Account for delayed usage reporting; reserve conservatively, stop before exhausting available budget, reconcile on session close and prevent leaked reservations.

## Financial conversation boundaries

Verify identity before offer details, collect only necessary synthetic facts, respect stop/opt-out, clarify uncertain critical data, no actual loan approval or rate fabrication. Callback actions in the demo are simulated; disclose that no real loan application is created. No collecting Aadhaar, PAN, OTP, passwords or bank credentials in demo calls.

## Deployment checklist

TLS/WSS, explicit origins, organization and resource authorization, separate demo configuration and secrets, private storage, safe logs, database access least privilege, migration review, quota monitoring, tested shutdown and revocation. Document actual provider webhook signing and hosting constraints. Retain only what is needed and remove unnecessary personal data before public submission.

### Telephone recording boundary

Configure a dedicated password exclusively on the Exotel Voicebot branch
reached after an explicit IVR opt-in. Check the actual Exotel routing and
recording settings before enabling that branch. Use recording-disabled
Voicebot applets for decline, timeout and any ambiguous choice. The API
recognizes the authenticated branch, independent of any custom parameters,
caller number, loan consent or voice transcript. Change the disclosure
version when its wording changes. Keep WSS branch credentials server-side
and in the corresponding Exotel applet.

The Passthru callback is an untrusted hint. The importer verifies the
configured account, call ID and direction through authenticated Bulk Call
Details for a persisted, consented call belonging to the configured owner.
Only signed HTTPS URLs on the exact configured AWS S3 host are accepted.
Downloads reject redirects, carry no Exotel authorization credentials and
have size and MP3 checks. Suppress query strings in proxy and platform
access logs for the callback, as Exotel may include numbering and recording
metadata. The API's structured request logs use route templates.
