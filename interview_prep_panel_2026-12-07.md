# Qwello Backend Developer — Panel Brief for Final Onsite, Mon 2026-12-07

Final onsite: **Mon 2026-12-07, 13:00–16:30 CET**, Qwello office Gisela-Stein-Straße 21, 81671 München (Medienbrücke, entrance 21, 6th floor). Bring own laptop confirmed to Marianna 2026-12-03.

Format: 13:00–16:00 project task (An Phan, Kirill Churikov) → 16:00–16:30 solution presentation (An Phan, Kirill Churikov, Mahmoud Elfil).

Task framing (from Marianna): inspired by a real Qwello problem, practical project task (not algorithms/DS), 3h work + 30min presentation. **AI coding tools such as Claude Code explicitly allowed.** No code will be used in the product.

Research compiled 2026-12-05 via web fan-out; identity confidence noted per person.

---

## Interviewers

### An Phan — backend team (identity: high confidence)
- LinkedIn **/in/phanan** (Munich, Qwello), GitLab **an-qwello** (joined Nov 2025), GitHub **phanan**, phanan.net. At Qwello since Nov 2025.
- **One of the first members of the Vue.js core team (Mar 2016–)**; author of **Koel** (Laravel+Vue music server, ~16k stars). 4 published Vietnamese books.
- Career: Gameloft → Technical Director Edge Asia → co-founder/CTO Daybreak Digital (acquired by Grey Global) → Technical Director Construct Digital (clients: SAP, BMW, TÜV SÜD) → Team Lead at InterNations Munich (2017–2020) → CTO "eve" → Qwello. Architecture degree (HCMC), self-taught craftsman.
- Historical stack PHP/Laravel/Symfony + JS/Vue; day-to-day now Python + Rust. German B1–B2, English C1.
- **Likely angles:** clean interfaces & craftsmanship over raw speed; reliability/observability by design (tests, retries/timeouts, logging/metrics); backend-to-backend integration (idempotency, OCPI/OCPP-style async); how it deploys (AWS/Terraform, serverless vs services); judgment questions on trade-offs and assumptions — values honest gap acknowledgment and pragmatism over CS-formality.

### Kirill Churikov — backend team, ran the earlier tech round (identity: high confidence)
- LinkedIn kirill-churikov-986672a4 (Qwello, Munich); TheOrg lists **Senior Software Engineer**. At Qwello since **Jan 2020**; before: **ThinxNet GmbH** (Senior Node.js on the "ryd" connected-car IoT platform, 2014–2020); PushOk Software (Russia) 2007–2014. **~19 years experience.** B.Sc. Control & Automation (Ryazan State Radio Engineering University).
- Stack (self-described, XING snapshot ~2020): Node.js/Express, MongoDB/MySQL, Go, TDD/Mocha/Selenium, AWS; brands himself on "high-load RESTful services, backend to frontend". German only A1–A2 → interviews in English.
- (github.com/k-churikov is likely a namesake — do not cite.)
- **Likely angles:** async/concurrency correctness (event-loop vs async-Python, race reasoning); REST API design (contracts, pagination, versioning, idempotency); "how would you test this?"; data modeling & failure handling for backend-to-backend integrations (retries, heartbeats, monitoring); judgment/productionization questions over algorithmics — matches the ~45min short-challenge format he already ran.

### Mahmoud Elfil — backend team, joins the presentation (identity: high confidence)
- LinkedIn **de.linkedin.com/in/elephanto** ("Mahmoud Elfil – Software engineer in Munich", Qwello); portfolio **elfeel.me**; name sometimes spelled "Mahmoud Elfeel".
- **Jr. backend engineer, brand-new at Qwello** (own LinkedIn post: finished at "Resistine", started full-time at Qwello as Backend Software Engineer). B.Sc. Networking Engineering expected 2026.
- Stack: Python/FastAPI, TypeScript/React/Next.js, Node, Kotlin, Docker. Side project **OCPP-Demo** (OCPP 1.6 charger communication flows — Qwello's protocol); bachelor thesis MANTA (metadata-only mobile-network threat detection → security lean).
- **Likely angles in the 30-min presentation:** OCPP 1.6 detail (WebSocket vs REST flows, charger-offline/reconnect, transaction resumption — his favorite personal project); partner-integration design (auth, idempotency, retry/backoff, versioning); "how would you test/harden this?" (testability, resilience, observability — verbatim Qwello-posting language); security (secret handling, input validation, OCPP security profiles); Rust vs Python / async under load.

---

## Qwello context (sourced)

- Munich HQ; charge-point operator: designs/builds its own chargers, installs for municipalities (fully privately financed, zero cost to cities), runs the backend + driver app + charging card/contactless payment.
- **19,500+ charge points, 800+ municipalities, 8 countries** (DE, NL, DK, FR, ES, PL, SE, UK). EUR 55M growth equity Oct 2026 (ABN AMRO SIF + Tiger Infrastructure). Acquisitions: Park & Charge (2024, now Qwello NL), Groen-Eco (2026, 1,400 points).
- Backend claims 99.9% station availability; OCPI compatible. Postings: **Python (strong/expert) + Rust** backend + serverless, **AWS via Terraform**, distributed systems, backend-to-backend partner integrations, emphasis on **automatic testability, resilience, introspection & observability, security**. No framework named publicly.
- Embedded side runs on **EVerest** (Linux Foundation / Pionix open-source stack: OCPP, ISO 15118); Qwello contributes Rust to it, CTO Holger Rapp on the EVerest TSC. GitHub org github.com/Qwello (C++/Rust/Python).

## Plausible project-task themes (grounded speculation)

1. OCPI backend-to-backend partner integration (simulate roaming partner: locations / CDRs / session pricing)
2. Charge-point telemetry/OCPP ingestion at scale — live availability state, flaky devices, resilience
3. Billing/payment: per-session cost from meter data, tariffs
4. Fleet diagnostics: detect broken chargers across 19.5k points over an event stream
5. REST API with auth + automated tests (their "automatic testability" emphasis)

## Prep takeaways

- **Build with tests from minute one; include logging/metrics hooks; discuss failure modes proactively** — resilience/observability language repeats in their postings and in all three interviewers' likely angles (unanimous overlap: testability, retries/idempotency, observability).
- **Idempotency and retry/backoff** should be visible in any integration-shaped solution.
- Solve in **Python**; mention Rust willingness. Show clean interfaces, honest trade-offs.
- Use Claude Code openly during the task (explicitly allowed) and present it as part of your normal workflow.
- Questions to ask the team: how EVerest-based chargers interact with the backend (OCPP intermediary? OCPI roaming across 8 countries?); Python/Rust split in practice; integrating acquired operators' systems (Park & Charge, Groen-Eco); what observability concretely looks like for station availability.

## Sources & caveats

- Identities via LinkedIn/XING/GitLab/GitHub public snippets; Mahmoud's title varies between Jr. Software Engineer and Backend Software Engineer; An Phan's exact Qwello title is not public.
- Qwello stack from Qwello's own postings (Lever/Arbeitnow mirrors) and qwello.eu; Kirill's skill list is a ~2020 snapshot.
- Task themes and interviewer angles are inference, not confirmed content. EVerest TSC meetings on YouTube are the best public technical context.
