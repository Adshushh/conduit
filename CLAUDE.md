# Conduit — notes for Claude

Conduit is a Zoho Cliq extension (built for the Cliqtrix contest) that routes bug reports to the developer who wrote the broken code. Its bot is **Flux**. A hosted Python service (the **indexer**) does the heavy lifting: code search, git blame, AI triage, duplicate detection and reminder ticks.

## How the user wants to work
- **Ideate first, build only after they say go.** Don't start writing code while a design is still being discussed.
- Give **complete, ready-to-paste handler files**, not fragments. When only one line changes, give the exact line number and the before/after text.
- Go step by step, and say exactly which handler each file is pasted into.
- When asking for a test, include a ready-to-paste bug title, description, project and severity.
- Keep UI text professional and short.
- Never ask the user to paste or screenshot API keys, tokens or secrets. Those belong in Catalyst environment variables. If a secret shows up in a screenshot, recommend rotating it.
- Prefer separate functions over growing one big handler.

## Accounts and environments
- Zoho account: conduit.cliq@gmail.com. Cliq org **943640019**, US data centre: `https://cliq.zoho.com`.
- Indexer (Catalyst AppSail, development environment): `https://conduit-indexer-10137053285.development.catalystappsail.com`
- Every change goes out through **Publish** in the extension. The installed (published) copy is what the team uses, and its storage, app key, endpoints **and bot unique name** are separate from the sandbox.
- **Bot unique name in the published copy is `flux`.** In the sandbox it is `conduitflux`. All handlers use `flux` (`botName = "flux";` / `postToBot("flux", …)`), so Flux cards fail in the sandbox.
- Marketplace incoming-webhook endpoint (used in `conduitrepomenu` for reminders): app **8876** since the rebuild (8855 was the deleted extension; the indexer drops an org whose token Cliq refuses as invalid on 12 ticks in a row, so that entry goes away by itself).

## Architecture
1. **Cliq extension (Deluge)** — commands (4, the maximum), buttons, forms, one widget (the maximum), bot, incoming webhook.
2. **Indexer** (Flask on Catalyst AppSail): `app.py`, `router.py`, `tickets.py`, `index_repo.py`, `registry.py`, `quickml.py`.
3. **Pinecone** index `conduit` with integrated embedding (multilingual-e5-large).
   - Code namespaces: `<tenant>-<project>`.
   - Ticket memory for duplicate detection: `tickets-<tenant>-<project>`.
   - Reminder registry: `__registry`.
4. **Auto re-index on push** (`repos.py`): `/index` stores the repo, branch and token encrypted in Pinecone namespace `__repos` (key = sha256(tenant:namespace)[:24]) and creates a GitHub push webhook to `/github/<key>` (token needs **Webhooks: Read and write**; without it the reply's `auto_update` is off with a reason and nothing else changes). Pushes are signature-checked, other branches ignored, and collected until no push came for `REINDEX_DELAY` (120 s); then only added/modified/removed files are re-indexed (chunk ids start with sha1(path)[:12], so a file's chunks are found by prefix). Force pushes, 20+ commits or 300+ files rebuild in full. **Two slots per project:** `<ns>` and `<ns>--b`; `/route` searches the active one, a full build goes into the other and switches when done, so the index is never empty. Project names may not end in `--b`. Optional env: `CONDUIT_PUBLIC_URL`, `REINDEX_DELAY`. Waiting pushes live in memory, so a restart during the 2-minute wait drops that update until the next push.
   Full indexing streams the GitHub archive to a temporary file and reads it one file at a time, uploading every 500 chunks (`UPLOAD_EVERY`), so memory stays flat on big repos; `/status` shows "N chunks uploaded so far" while it runs.
5. **AI triage:** Catalyst QuickML (GLM-4.7-Flash) first, Groq `openai/gpt-oss-120b` as the fallback. Timeouts are 12 s and 10 s at most. `/route` has an overall budget (`ROUTE_BUDGET`, 20 s): search first, then the AI only gets the time left minus 6 s kept for blame (skipped below 4 s, fallback skipped too when QuickML used the time), then blame gets the rest (at least 3 s, at most 12). Skips show as routing notes; routing falls back to search order.
6. **Catalyst cron** `conduittick` (every 5 min in Job Scheduling, cron expression `0/5 * * * *` Asia/Kolkata, the only source of reminder ticks (the indexer has no timer of its own), job pool `conduitpool`; it once ran only on weekdays 9:00–20:30, which stopped reminders at night and on weekends; it also wakes the indexer, so reminders go out on the first tick after they are due) calls `GET /tick` with header `X-Conduit-Secret`. That pings each org's extension Incoming Webhook Handler, which sends the reminders.

### Multi-org
- On first `/repo`, an org calls `POST /register` with header `X-Conduit-Register` (= `CONDUIT_REGISTER_KEY`). It gets back a per-org secret `cdt_<tenant>_<hmac>`, which is saved in the extension property `indexer`.
- All indexer calls send that secret as `X-Conduit-Secret`. The indexer scopes every namespace by tenant.

### Indexer endpoints
| Endpoint | What it does |
|---|---|
| `POST /index` | Index a repo, with optional `ref` (branch) |
| `POST /forget` | Delete a project's code index and ticket memory |
| `POST /route` | Find the code behind a bug, then blame and score the authors |
| `POST /tickets/add`, `/tickets/remove`, `/tickets/similar` | Duplicate detection |
| `POST /tickets/clear` | Forget all ticket memory of a project; used by `/sweep` (v14) |
| `GET /status?namespace=` | Index state and chunk count, plus `auto_update` (on/off, last update) |
| `POST /github/<key>` | GitHub push webhook (created by the indexer on `/index`); re-indexes only the changed files |
| `POST /register` | Per-org secret |
| `POST /reminders/connect`, `/reminders/disconnect` | Per-org reminder tokens |
| `GET/POST /tick` | Reminder ticks. Each tick sends the org a one-time `report_url`; 18 posts its counts (checked, noroute, due, sent, problems) to `POST /tick/report/<token>` (signed per org, valid 10 minutes), shown under `last_tick.reports` |
| `GET /` | Health; shows the AI chain, screenshots on/off and `last_tick` (time, orgs, and per org: Cliq host, app id, status code and the start of Cliq's reply; no keys) |
| `/privacy`, `/terms` | Legal pages |
| `POST /shots/add` | Store a ticket's screenshots in Catalyst Stratus (multipart: namespace, record_id, files); returns the signed page link |
| `GET /shots/<token>`, `/shots/<token>/<n>` | One page with all screenshots of a ticket, and each image; the token is signed with `CONDUIT_SECRET` |
| `GET /assets/<name>` | Desk banner, empty-state picture and severity icons from `indexer/assets/` (whitelisted names only) |

`/route` logs one line per call: `CONDUIT {"event":"route", …}`. It contains hits, the files picked, blame authors per file, matches, timings and warnings. The token is never logged. Warnings also appear on the ticket card as "Routing notes".

### Indexer environment variables
`CONDUIT_SECRET`, `CONDUIT_REGISTER_KEY`, `PINECONE_API_KEY`, `PINECONE_INDEX=conduit`, `LLM_API_KEY` (Groq), `QUICKML_URL`, `QUICKML_ENDPOINT_KEY`, `QUICKML_ORG`, `ZOHO_CLIENT_ID`, `ZOHO_CLIENT_SECRET`, `ZOHO_REFRESH_TOKEN`, optional `ROUTE_BUDGET`, `BUCKET_URL` (or `STRATUS_URL`; screenshot bucket URL; the Self Client then also needs Stratus.fileop.CREATE, Stratus.fileop.READ and ZohoCatalyst.buckets.objects.DELETE), `BUCKET_TTL_DAYS` (default 90), `CONDUIT_PROJECT_ID` (or `BUCKET_PROJECT_ID`, `CATALYST_PROJECT_ID`; lets /forget and /tickets/clear delete screenshots right away).

Indexer source is in `indexer/` (from `conduit-indexer-v14.zip`, without the bundled libraries). Pushing to `main` deploys it to AppSail through `.github/workflows/deploy-indexer.yml` (libraries built for Python 3.13, the AppSail stack, set by `PYTHON_VERSION` in the workflow; smoke test, `catalyst deploy appsail`, live health check). Tests are in `indexer/tests/` (stdlib `unittest`, no network: Pinecone, GitHub, Cliq and the AI are faked). Run `python -m unittest discover -s tests` from `indexer/`, or one file as `python tests/test_router.py`. CI runs them before every deploy; a failure blocks it. Add a test with every indexer change.

## Extension components (standard names)

| File | Component | Type |
|---|---|---|
| 01 | `conduitrepomenu` | Button function: every button on the `/repo` card (Add repo, Edit repo, Remove, Teams with Team leads and Add/Remove members, Settings, Reminders, Developers with Restore, link approvals) |
| 02 | `conduitrepoadd` | Form function: Add repository |
| 03 | `conduitreporeindex` | Form function: Re-index (project dropdown and optional branch) |
| 04 | `conduitreporemove` | Form function: Remove repository |
| 05 | `conduitbugsubmit` | Form function: files and routes a bug |
| 06 | `conduitticketaction` | Button function: ticket card buttons |
| 07 | `conduitformsubmit` | Form function, one handler for several forms told apart by form name: `settings`, `linkdev`, `unlinkdev`, `teamleads`, `membersadd`, `membersremove`, `restoredev`, `ticketnote` |
| 08 | `conduitduplicate` | Button function: the "Already reported?" card |
| 09 | `conduitwidgetaction` | Widget button function |
| 10 | `/repo` | Command execution handler (admins only) |
| 11 | `/bug` | Command |
| 12 | `/link` | Command |
| 13 | Report as bug | Message action |
| 14, 15 | Desk widget | Tabs and view. Built like the Zoho dashboard example: Overview (leads and admins) has a carousel-image banner, small KPI cards, a stacked bar per project and severity (all four severities always sent so colours stay fixed, Cliq default palette), a weekly filed vs fixed trend (only with 4+ points), a status doughnut, a workload table and oldest-bug cards. List tabs have KPI cards and one card per ticket (severity icon, Open in Flux, max 25); empty tabs are sections (picture, title, Report a bug). Do not use the info view (fails in this widget) or labels over 20 characters in percentage charts (the widget fails to load). Card descriptions show no line breaks |
| 16 | — | Removed (was the `conduitdigest` daily digest). Delete the scheduler in Cliq |
| 17 | Flux | Bot message handler |
| 18 | Extension incoming webhook | Reminder logic, called by `/tick` |
| 19 | `/sweep` | Command: checkbox form of what to delete |
| 20 | `conduitsweepform` | Form function: validates the choice and returns a "Sweep now" card |
| 21 | `conduitsweepaction` | Button function: deletes. Each card runs once, using a one-time id in the key, recorded in property `lastsweep` |
| 22, 23 | — | Removed (an extension can have only one widget) |
| 24 | `conduitstats` | Button function: the period buttons on the Conduit stats card (7 days, 30 days, 90 days, All time). Admins and team leads only |

- **Databases:** `conduittickets` (ticketid, title, status, assignee, meta, details) and `conduitroutes` (ticketrec, candidates, declined, pending, questions, reminders, changedat).
- **Ticket statuses:** Open, In progress, Needs info, Fixed, Closed, Won't fix, Draft, Merged.
- **Connections:** `conduitcliq` (ZohoCliq.Webhooks.CREATE, **ZohoCliq.Users.READ**), `conduitdata` (StorageData.ALL, Webhooks.CREATE), `conduitmsg` (Messages.UPDATE, Messages.READ).
- **Extension properties:** `services` (project → {owner, repo, token, namespace, teamlead, branch, members}), `people` (GitHub name or commit email → Cliq email), `peopleleft` (GitHub name → {email, projects, when}), `leftcheck` ({day, done, strikes, warned}), `admins` (comma list), `indexer` ({url, secret}), `routing`, `autoremind`, `lastsweep`, `counters`, `attach`, `linkdecisions`.

### Placeholders to fill when pasting
- `01` line 260: `endpoint = "https://cliq.zoho.com/api/v2/applications/8855/incoming?appkey=PASTE_APP_KEY";` — the Marketplace incoming-webhook app key. Redacted in git; fill it in when pasting.
- `10` line 86: `registerKey = "PASTE_REGISTER_KEY";` — the real `CONDUIT_REGISTER_KEY`. New orgs can't register without it.
- `17` line 4: `appKey = "PASTE_APP_KEY";` — the extension app key (Marketplace key for the published copy).

## Product rules (decided with the user)
- **Admins only set things up:** repos (Add, Edit, Remove, Re-index), Settings, Teams and team leads, linking developers and approving `/link`, Reminders on/off, `/sweep`. They get nothing ticket-related: no Assign or other ticket buttons, no Desk Overview or Needs an owner, no Stats, no Open in Flux of other people's tickets. An admin who is also a lead, developer or reporter acts in that role only. (Code still falls back to the admins when a project has no team lead, which Add repo and Team leads do not allow.)
- **Only members of the org.** Every email entered (team lead, admins, linked developers, `/link name email`, Forward) is checked with Cliq's Users API: `GET https://cliq.zoho.com/api/v2/users?status=active&search=<email>` through connection `conduitcliq`, requiring an exact `email_id` match. People pickers (`native_select`, `data_source: contacts`) are used where possible.
- **GitHub names keep their case** (`Adshushh` stays `Adshushh`). Commit emails are lowercased. Lookups ignore case, and re-linking replaces the old entry.
- **Team lead is mandatory.** It's picked in Add repo and edited through `/repo → Team leads`. Re-index has no team-lead field.
- **Branch is typed.** In Add repo, blank means the default branch. In Re-index, blank keeps the current branch. Typed branches are checked against GitHub.
- **Routing:** search → AI ranks the files → blame on the top 3 files → score = lines × age factor × file weight (3/2/1) (age factor: a line counts half every 90 days since its commit `authoredDate`, never below 0.2; the thin-evidence check counts real lines), plus a CODEOWNERS bonus of 10 × file weight for each declared owner of a picked file (`.github/CODEOWNERS`, `CODEOWNERS` or `docs/CODEOWNERS`, cached 10 minutes; team owners skipped; owners need no blamed lines) → map authors through `people`. Nobody linked or matched means "Needs an owner", sent to the team lead (or the admins if there's no lead).
- **Routing confidence (two parts):** where = the AI's confidence that the cause is in the ranked files (high 90, medium 65, low 35; 65 without AI); who = the candidate's share of all scored code (capped at 50 when fewer than 5 lines were blamed). Candidate confidence = the lower of the two. The indexer only reports it; the extension decides.
  - Admins set **Minimum routing confidence (%)** in Settings (property `routing.minconfidence`, stored as text, default 60).
  - At first assignment (05 normal report, 06 Route it anyway, 07 answered questions, 08 different bug), if the chosen developer is below the minimum, the team lead gets "Who should own this?" with the meter, Where and Who lines.
  - **Lead cards** ("Who should own this?" and "Needs an owner", in 05/06/07/08/18 and 09 Open in Flux) have only **Assign…** (key `pick-<record>`) and **Won't fix**. Assign… (06) opens the `ticketnote` form with a `select` named `email`: Myself, then Conduit's candidates best first with their confidence ("· tied", "· said Not mine"), then every active org member A to Z ("· no code match", Users API `limit=100`, 100 options at most). 07 handles `pick` through the Forward path (only the lead or admins, only while Open and unassigned) and records `pk` top / other / self instead of `fw`. Old `assignto-` buttons still work.
  - **Nobody gets a bug they reported:** the Assign list leaves out the reporter and everyone who joined as a duplicate (and Myself when the lead reported it); 07 refuses Forward or Assign to them, and Forward to yourself ("You already have this bug").
  - **Won't fix by anyone but the lead** sends the team lead (or the admins) a one-line Flux note with the reason (07).
  - **Need info only after Accept:** developer cards before Accept have Accept, Not mine, Won't fix, Forward. Need info is on In progress cards only; 06 and 07 refuse it otherwise.
  - **Screenshots answer a question:** the reporter's question card (07, and the reminder in 18) has Answer and **Add screenshots**. Images sent to Flux while the ticket is in Needs info count as the reply (17): the status goes back to what it was (from `conduitroutes.pending`), pending and reminders are cleared, and the developer gets "Reporter answered" with the View link, their question and their buttons.
  - Developers never see the meter. **Not mine** and reminders move to the next candidate with no confidence check.
  - `conduitroutes.candidates` entries carry `pct` and `share`; the first entry also carries `where`. Old tickets without them count as 100%.
- **Ticket card layout (all handlers that show a ticket: 05, 06, 07, 08, 09, 18):** the text holds only the title and description (plus a one-line status, e.g. "Accepted by you"); everything else is slides, built by the same block (variables prefixed `tc`): **Details** (Project with owner/repo, Severity, Reported by, Assigned to, Routing notes), **AI note**, **Likely files** (GitHub links; plain in 18, where settings can't be read), **Updates** (Reporter added, Also reported by, Screenshots), **Likely owners** table (Developer, GitHub, Cliq user; team leads also get Share). Low-confidence lead cards add **Routing confidence** (10-step meter, Where, Who verdict) before the owners table. The layout is parsed from the `details` field, whose sections start with `\n\n*Header:*`. Reporter cards show only Project, Severity and Status.
- **Ticket ids** are the project name in capitals and a running number per project: `CANTEEN-1`, `CANTEEN-2`. The counter lives in extension property `counters` (project → last number, as text) and is never reset, not even by `/sweep`. Before using a number, 05 checks no ticket already has it and moves on if one does. Old tickets keep `BUG-yyMMddHHmmss`; the widget takes their age from the id and uses the record `created_time` for new ones.
- **Ticket details (990 characters)** are rebuilt by the same fit block wherever they are written (05, 07, 08, 17): Likely files always kept, AI note up to 300, updates (Reporter added, Also reported by, Screenshots) at least 300 with the oldest dropped first, the description gets the rest (at least 150) and is shortened with "…".
- **Reminder interval:** every bug waits the Settings interval before a reminder, whatever its severity (Settings asks for minutes, at least 5, field `remindminutes`; stored as hours in `routing.remindhours`; 05 copies it into meta field 6 when the bug is filed, so a later Settings change does not affect filed bugs). The Blocker alert to the lead is separate and unchanged.
- **Unowned-bug reminders (18):** due unowned bugs are collected per team lead and sent as **one** message per check (ID, title, severity, "reminder N of 3"); each unowned bug is reminded at most **3** times, then it only shows in Desk → Needs an owner. Reminders to an assigned developer stay one card per bug.
- **Reading tickets in bulk** (15, 17, 18, 19, 24): `getRecords` returns at most 100, so each status is read page by page (`limit` 100, `from_index` from the second page), keeping records once by id and stopping when a page is short or adds nothing new; up to 1000 per status. `/sweep` (21) deletes the first 100 repeatedly until a status is empty, up to 2000. The reminder handler (18) builds a ticket card only for tickets it actually sends a card for.
- **Screenshots follow the bug (`shots.py`):** Flux (17) stores images with `/shots/add` first, then sends them to the assigned developer. A bug with no owner (with the team lead for routing) gets only a one-line note with the View link, no images. Moving a bug never re-sends images; the link is the way. The ticket's Updates then hold one line, `*Screenshots:* N screenshots · [View](link)`, so every card everywhere links to them. Without `BUCKET_URL` (or if the upload fails) 17 falls back to listing file names. Objects expire after `BUCKET_TTL_DAYS` (Catalyst refuses names starting with STRATUS_); removing a project or sweeping tickets deletes them sooner.
- **Blocker alert:** when a Blocker goes straight to a developer, the team lead (or admins) also gets a one-line 🚨 alert in Flux.
- **Ticket updates go to the reporter's Flux chat** (`originChat = "dm"`), never back into the channel the bug was filed from.
- **Non-admin `/link name`** sends Approve/Decline cards to every admin in Flux.
- **Link suggestions:** when a lead assigns (or someone forwards) a bug to a person who is not linked, and the bug's candidates include unlinked code authors, 07 sends the admins up to 2 "Link suggestion" cards (Link / Not them). They reuse the `linkok~` / `linkno~` keys of 01 with a fifth part `s`; declining a suggestion tells nobody.
- **`/sweep`** offers only non-empty items. Repositories can be swept only together with Tickets when tickets exist. Confirmation is the Cliq confirm dialog on "Sweep now".
- **Teams and members:** `/repo → Teams` shows each project's lead and members, with Team leads, Add members (people picker, org-member check) and Remove members (checkboxes `mem_01`…, mapped through a hidden `memberkeys` field). `services[p].members` is a comma list of emails. Members only decide what team leads see in Conduit stats; routing ignores them.
- **Stats record** (meta field 8, `S:` then `key=value` pairs joined by `;`, no commas; meta field 7 followers is `-` when empty so field 8 keeps its place, and every followers reader treats `-` as empty; 08 keeps field 8 when it rebuilds meta): `f` first recipient (email or `lead`), `v` direct / lead (low confidence) / owner (nobody linked), `pk` the lead's choice (top, other, self), `nm` / `fw` / `rm` Not mine, Forward and reminder moves, `d` who passed it on (joined by `|`), `a` + `by` accepted, `x` + `fx` fixed, `e` + `end` closed or wontfix. Written as a separate, failure-safe `meta` update in 05/06/07/08 (first routing), 06 (assign to, accept, Not mine, fixed, close), 07 (forward, won't fix) and 18 (reminder move), so a failed write never blocks a status change. Tickets from before have none.
- **Conduit stats (24):** team leads only, for the projects they lead (routing accuracy included). Desk (15) shows leads a **Stats** header button; 09 checks the role and posts a card to Flux with buttons `stats-p7/p30/p90/pall` that call 24, which redraws the card with `message_edit`. Each period shows Routing (admins only: right first time = direct, accepted by the first person with no moves, out of direct tickets that are not still waiting, compared with the previous period; lead agreed = `pk` top), Speed (median accept/fix/close from filing, by severity; Blockers accepted within 1 hour), Projects (filed, open now, duplicates, hand-offs; accuracy for admins) and People per project members (assigned now, accepted, fixed, passed on), plus "Not in a project" for admins. Team leads see only the projects they lead and only those projects' tickets.
- **People who left:** schedulers cannot read settings, so the check runs in `conduitstats` (24): up to 8 linked emails per click, each once a day (`leftcheck.done`), through the Users API. Only a 200 answer counts; a failure warns the admins once. Two misses on different days move the person's GitHub names from `people` to `peopleleft` and remove them from project members, and admins get a Flux note. `/link` and the Developers card show "Left the org" with Restore (07 `restoredev`, re-checks they are active). 05 also skips a chosen developer who is no longer active (up to 3 tries) before sending the card. `/sweep` of links clears `peopleleft` and `leftcheck`.
- "Only visible to you" cards can't be edited or have their buttons removed. Make their buttons idempotent or state-aware.

## Deluge editor quirks in this account (strict editor)
- **Never put an apostrophe inside a `//` comment.** Apostrophes inside double-quoted strings are fine.
- In `conduitrepomenu`, `invokeurl` and `getUrl` stopped saving past a certain point, so that file uses **`postUrl(url, body, headers, false)`** only. Other handlers use `invokeurl` normally.
- An error anywhere inside an `if … else if …` chain is reported at the chain's first block. Split into separate `if` blocks (each ending in `return`) to find it.
- **Avoid:**
  - `for each` over chained calls like `x.toLowerCase().toList(",")`. Assign the list to a variable first.
  - Map literals that mix text, booleans and numbers. Build them with `.put()`.
  - `ifnull` with mixed types.
  - Map literals with variable keys. Use `.put()`.
  - Reusing a loop variable as an ordinary variable.
- Always `.toString()` map values before concatenating them.
- `postToBot` returns null or a map without `code` on success. Check `resp.get("code") != null` for failure.
- In the incoming webhook (18) there is no user session: every `zoho.cliq.*` call, `postToBot` included, needs the `"conduitdata"` connection as its last argument, or Cliq rejects it (silently inside try/catch).
- Components must be created **inside the extension**, or calls fail with "getProperties not allowed without connection".

## Still open
1. Put the real register key back in `/repo` before sharing the extension.
2. Rotate the leaked Zoho Self Client secret, `CONDUIT_REGISTER_KEY` and QuickML endpoint key.
3. Update the build guide PDF: bot name `flux`, typed branch, mandatory team lead, Team leads form, org-only checks, `/sweep`.
4. The Users API lookup is hard-coded to `cliq.zoho.com`. Orgs on other data centres would need their own host.
5. Two-person tests in the installed copy, then docs and a demo script.
