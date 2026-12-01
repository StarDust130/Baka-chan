# 📋 Assignment requirements — Aangan Capital LAP

Source: assignment text supplied by the project owner in conversation, titled “Prompt Engineer - Voice Agent Design (Aangan Capital LAP)”. The original PDF is not included in this documentation pack. This document preserves its rules and separates implementation decisions. Recruiter later permitted a custom agent while emphasizing prompt skills.

## Business objective

Contact existing valued customers about a pre-approved Loan Against Property offer of up to ₹75,00,000. Verify identity, communicate naturally and professionally, gather preliminary eligibility data, and refer eligible customers to a senior human expert. This is not final approval or an interest-rate quote.

## Required flow

- Greet and verify the correct customer. If busy, ask for preferred callback time.
- Once verified, present the offer.
- Gather seven question groups sequentially, skipping already answered fields supplied out of order.
- At any point, a clearly confirmed ineligible answer triggers polite disqualification and call termination, except the explicit loan-amount remediation flow.
- Existing loan on the property or intent to reduce current EMI: inform customer a transfer specialist will contact them shortly and end the call.
- Above ₹75 lakh: explain cap, ask whether they want to proceed at ₹75 lakh. Do not assume acceptance.
- All seven groups must be answered and eligible before successful fresh-loan handoff. Inform customer a senior loan expert will call with exact interest rates.

| Question group | Collected value(s) | Rule |
| --- | --- | --- |
| Property type | residential/commercial/industrial/agricultural | First three eligible; agricultural ineligible |
| Ownership | sole/joint | Both eligible |
| Documents | original documents available | Must be available |
| Loan amount | INR | At most ₹75,00,000; offer cap if above |
| Occupation and income mode | salaried/self-employed; bank/cash | Both occupations eligible; income must be via bank, cash ineligible |
| Market value | estimated property value | Required; no threshold or LTV rule specified |
| Tenure | years | 3–15 inclusive |

Seven groups, eight individual facts. Identity verification is separate. Missing, uncertain or conflicting facts are not confirmed.

## Prompt variable contract

`company_name`, `customer_name`, `agent_name`, `agent_gender`, `current_date`, `current_day`, `current_time`, `additional_context_from_rag`, `language_to_speak`, `conversation_history`, `customer_utterance`.

Gender must be adhered to strictly; use appropriate Hindi grammatical forms. Language is English or Hindi as configured. The runtime may supply native session history and utterance events rather than interpolate redundant history into every prompt, but the complete prompt artifact must explain the mapping. Timezone is Asia/Kolkata for LAP unless specified otherwise.

## Conversation quality and testing

Handle free-form answers, imperfect speech transcripts, unexpected situations, interruptions and diversions. Return to unanswered questions; do not repeat confirmed answers. Keep language natural, concise and advisory. Never invent rates or facts not in the knowledge base. Test with multiple realistic calls, at least one Hindi. Judge accuracy, transcript robustness, natural delivery and rules followed. No prompt-length limit is specified.

## Submission

- Complete system prompt text with its version and variable mapping.
- Publicly viewable call recordings and logs (audio + transcript) using consented synthetic data; review redactions before sharing.
- Short note on scenarios planned, actual failures, prompt changes and retest results.
- Optional but high priority: shareable browser demo and code/evaluation evidence.

## Additional safety/product behavior (our decisions, not supplied eligibility criteria)

Respect refusal, wrong person, opt-out, silence and unsupported questions; do not disclose offers before verification; introduce agent as AI for the demo. Clarify ambiguous recognition or mixed income before a decision. If rules collide, record as unresolved policy and follow conservative routing without claiming qualification. Avoid collecting sensitive identifiers beyond demo need. A callback tool records a request; no promise of a real expert contacting a demo tester. Use an explicit simulation disclosure for external reviewers.

Open interpretations are tracked in DECISIONS.md. Do not invent minimum loan, salary, valuation, credit score, document checklist or loan-to-value thresholds.
