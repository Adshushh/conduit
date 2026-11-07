# Conduit

Conduit is a Zoho Cliq extension that sends each bug report to the developer who wrote the broken code. Its bot is **Flux**.

When someone reports a bug, Conduit searches the project's code for the files behind it, asks an AI which of those files most likely hold the cause, runs `git blame` on them, and sends the ticket to the developer whose lines are most involved. If nobody matches, or Conduit isn't sure enough, the ticket goes to the project's team lead.

This README is the whole manual. Part I tells people how to use Conduit. Part II explains how it works inside, down to the variables. Part III has questions and answers for a review or demo.

The diagrams are written in [Mermaid](https://mermaid.js.org/), which GitHub draws automatically.

## Contents

**Part I: Using Conduit**
1. [Org admin: setting Conduit up](#1-org-admin-setting-conduit-up)
2. [Team lead: running your project's tickets](#2-team-lead-running-your-projects-tickets)
3. [Employees: reporting and fixing bugs](#3-employees-reporting-and-fixing-bugs)

**Part II: How Conduit works**

4. [The big picture](#4-the-big-picture)
5. [The life of one bug, end to end](#5-the-life-of-one-bug-end-to-end)
6. [Concepts you need to know](#6-concepts-you-need-to-know)
7. [The Cliq extension: every component](#7-the-cliq-extension-every-component)
8. [Where data lives](#8-where-data-lives)
9. [The indexer: the Python service](#9-the-indexer-the-python-service)
10. [Indexing and chunking](#10-indexing-and-chunking)
11. [Routing: from a bug report to a person](#11-routing-from-a-bug-report-to-a-person)
12. [Confidence and the team-lead check](#12-confidence-and-the-team-lead-check)
13. [Duplicate detection](#13-duplicate-detection)
14. [Automation: reminders and auto re-index](#14-automation-reminders-and-auto-re-index)
15. [Multiple orgs and security](#15-multiple-orgs-and-security)
16. [Zoho Catalyst: what runs where](#16-zoho-catalyst-what-runs-where)
17. [Cards, ticket IDs and other details](#17-cards-ticket-ids-and-other-details)
18. [Deluge: the language and its quirks](#18-deluge-the-language-and-its-quirks)
19. [Limits and known gaps](#19-limits-and-known-gaps)
20. [Glossary](#20-glossary)

**Part III: Review and demo**

21. [Demo script](#21-demo-script)
22. [Review questions and answers](#22-review-questions-and-answers)

**[For developers of Conduit](#for-developers-of-conduit):** folders, pasting into Cliq, placeholders, CI/CD and tests.

---

# Part I: Using Conduit

## 1. Org admin: setting Conduit up

### Before you start
- You need permission to install extensions in your Cliq organization.
- For each project, you need a **GitHub access token** for the repository: a fine-grained token with **Contents: Read-only** and **Webhooks: Read and write**. The second one lets Conduit re-index automatically after every push.
- Decide who the **team lead** is for each project. Every project must have one, and they must be a member of your Cliq organization.

### Step 1: Install Conduit
1. Install **Conduit** from the Zoho Marketplace into your Cliq organization.
2. When Cliq asks you to authorize the extension's connections, approve all of them:
   - `conduitcliq`: checks that the people you add are members of your organization.
   - `conduitdata`: lets reminders read tickets and send Flux messages (the reminder handler runs without a user).
   - `conduitmsg`: lets Flux update its cards.
3. Open a chat with the **Flux** bot once, so you receive its messages.

### Step 2: Run `/repo`
Type `/repo` in any chat.

- **The first person to run `/repo` becomes a Conduit administrator.** Make sure that's you.
- On this first run, Conduit registers your organization with the hosted Conduit service. Your org gets its own secret, so your code and tickets are kept separate from every other org.
- The card shows an overview. Check that **Indexer** says **Connected**. If it says *Not connected* or *Not reachable*, see [Troubleshooting](#troubleshooting).

Only administrators can use `/repo` and `/sweep`.

**Admins only set Conduit up.** They manage repositories, settings, teams and developer links. They don't handle tickets: no assigning, no Desk Overview, no Stats. An admin who is also a team lead, developer or reporter uses Conduit in that role like anyone else.

### Step 3: Add administrators (optional)
In `/repo`, click **Settings**:
- **Add administrators:** pick colleagues from your organization.
- **Remove an administrator:** choose one to remove.
- **Reminder interval (minutes):** how long a ticket can sit untouched before Conduit sends a reminder, at least 5 minutes. The default is 240 (4 hours). The same interval applies to every severity. A bug keeps the interval it was filed with.
- **Minimum routing confidence (%):** bugs Conduit isn't sure about go to the team lead to choose the owner, instead of straight to a developer. The default is 60%. Raise it to have leads check more bugs; lower it to route more bugs directly. See [How confidence works](#how-confidence-works).
- **Indexer URL / Indexer secret:** leave these blank unless you host your own indexer.

### Step 4: Add a repository
In `/repo`, click **Add repo** and fill in:

| Field | What to enter |
|---|---|
| Project name | A short name people will pick when reporting bugs, such as `payments-api` |
| Repository | `owner/repository`, such as `acme/payments-api` |
| Branch | Leave blank to use the default branch, or type a branch name |
| Access token | The GitHub token from "Before you start" |
| Team lead | Pick a member of your organization |

Conduit checks the token, the repository and the branch with GitHub, saves the project, and starts **indexing** the code. It also sets up **auto re-index**: after every push to the branch, only the changed files are indexed again. For this the token needs **Webhooks: Read and write** as well. Without it, the card says *Auto re-index: Off*, and you can use **Edit repo** to rebuild by hand. Indexing can take a few minutes on a large repository. Run `/repo` again to see the progress in the **Index** column: *Indexing…* turns into *Indexed (N chunks)*, with *· Auto, updated 5 min ago* once pushes start updating it.

Repeat this for every project.

### Step 5: Link developers to their GitHub accounts
Conduit can only route a bug to someone if it knows which Cliq user wrote each GitHub commit. There are three ways to link people:

- **Developers link themselves:** a developer types `/link their-github-username`. You get an **Approve / Decline** card in Flux.
- **You link someone directly:** `/link github-username name@company.com`.
- **From the Developers card:** type `/link` with nothing after it to see every link, with **Link developer** and **Unlink developer** buttons.

A commit email works in place of a username, for example `/link dev@company.com name@company.com`. This is useful when commits were made with an email that isn't tied to a GitHub account.

Bugs in code written by someone who isn't linked go to the team lead as **Needs an owner**.

### Step 6: Turn on reminders (recommended)
In `/repo`, click **Reminders**, then **Turn on**. Cliq asks you for a webhook token. Create one in Cliq under **Bots & Tools → Webhook Tokens** and paste it in.

With reminders on, Conduit checks open tickets every 5 minutes. Every bug waits the interval set in Settings, whatever its severity.
- If a developer hasn't acted on a ticket within the reminder interval, Flux reminds them. If they stay silent after the reminder, the ticket moves to the next most likely developer.
- If a reporter hasn't answered a developer's question, Flux reminds them once.
- If a ticket has no owner, the team lead gets **one** reminder message per check listing every unowned bug that's due, up to 3 reminders per bug. After that, it stays in **Desk → Needs an owner**.

You can turn reminders off again from the same button.

### Day-to-day admin tasks
| Task | How |
|---|---|
| Change a project's branch or token | `/repo` → **Edit repo**. Leave the branch or token blank to keep the current one. The index is rebuilt in the background, and bugs keep routing with the old one until it's ready. |
| Change a project's team lead | `/repo` → **Teams** → **Team leads** |
| Add or remove project members | `/repo` → **Teams** → **Add members** / **Remove members**. Members decide whose numbers the team lead sees in **Conduit stats**. Routing doesn't use them. |
| Approve a link suggestion | When a lead gives a bug to someone who isn't linked, and the code has unlinked authors, you get a **Link suggestion** card in Flux. **Link** links them; **Not them** dismisses it. |
| Restore someone marked as having left | `/link` → **Restore developer** |
| Remove a project | `/repo` → **Remove repo**. This also deletes its code index and duplicate-detection memory. |
| See or change developer links | `/link` |
| Delete data in bulk | `/sweep`: tick what to delete (tickets, repositories, developer links, other administrators), click **Continue**, then confirm with **Sweep now**. Repositories can only be swept together with their tickets. **This cannot be undone.** |

### When someone leaves the organization
Once a day, the first time a team lead opens a **Conduit stats** period, Conduit checks that every linked developer is still an active member of your Cliq organization. Someone missing on two different days is unlinked and removed from project members, and admins get a Flux message. Their code then counts as unlinked, so their bugs go to the next likely developer or to the team lead. If it was a mistake, use `/link` → **Restore developer**. Conduit also skips someone who has left at the moment it assigns a bug.

### Troubleshooting
| What you see | What to do |
|---|---|
| Indexer: *Not connected* | Registration with the hosted service failed. Run `/repo` again. If it keeps failing, contact the Conduit team. |
| Indexer: *Not reachable* | The hosted service is down or starting up. Wait a minute and run `/repo` again. |
| "The indexer rejected the secret" | Your org's secret is wrong. Contact the Conduit team, or fix it in **Settings** if you host your own indexer. |
| "GitHub rejected that token" | The token has expired or can't read the repository. Create a new one with Contents: Read-only. |
| "Couldn't check organization membership" | Re-authorize the `conduitcliq` connection in the extension's settings. |
| Index column says *Failed* | Click **Edit repo** and save to rebuild. If it fails again, check the token and the branch. |
| *Auto re-index: Off* | Give the GitHub token **Webhooks: Read and write**, then **Edit repo** and save. |

---

## 2. Team lead: running your project's tickets

An admin makes you the team lead when they add your project. You are the safety net for your project: any bug that Conduit can't match to a developer comes to you.

### What you receive
- **"Needs an owner" cards in Flux.** These are bugs where no linked developer matched, or where every developer declined.
- **"Who should own this?" cards.** These are bugs where Conduit found likely developers but isn't confident enough (see below).
- Both cards have two buttons:
  - **Assign…:** opens a list: **Myself**, then the developers Conduit found with their confidence (best first, ties marked), then everyone else in the organization. Pick one and add a note if you like. The reporter of the bug is never in the list.
  - **Won't fix:** close it with a reason, which the reporter sees.
- **Reminders** (if your admin turned them on): one message per check listing the unowned bugs that are due, up to 3 reminders per bug.
- **Blocker alerts:** when a Blocker goes straight to a developer, you get a 🚨 message too, so you know it's being handled.
- **Won't fix notes:** when a developer closes one of your project's bugs as won't fix, you get a one-line note with their reason.
- **Screenshots:** while a bug waits for you, screenshots the reporter adds reach you as a **View** link, not as images.

### "Who should own this?" cards
When Conduit isn't confident enough about who should fix a bug, it asks you instead of guessing. The card shows:
- **Routing confidence**, for example `▰▰▰▰▱▱▱▱▱▱ 41% (minimum 60%)`.
- **Where:** how sure the AI is that the bug is in the files it found, and why.
- **Who:** the developers who wrote that code, with their share of it.

Use **Assign…** to pick the owner (or **Won't fix**). The developer you pick gets the bug as usual. Developers never see the confidence.

#### How confidence works
Conduit answers two questions:
1. **Where is the bug?** The AI reads the report and the code it found and says how sure it is: high (90%), medium (65%) or low (35%). If the AI is unavailable, Conduit uses 65%.
2. **Who wrote that code?** Each developer's share of the matched lines, from `git blame`. If the repository has a `CODEOWNERS` file, the declared owners of the matched files get extra weight. With fewer than 5 matched lines in total, shares are capped at 50%.

A developer's confidence is the **lower** of the two. Below the minimum set in `/repo → Settings`, the bug comes to you. If a developer later clicks **Not mine**, the bug moves to the next person on the list without asking you again. Section 12 has worked examples.

### The Desk widget
Open **Desk** from the Cliq sidebar. As a team lead you see four tabs:
- **Overview:** your projects' tickets at a glance, including finished ones.
- **Needs an owner:** tickets waiting for you to assign them.
- **Assigned to me** and **Reported by me:** the same tabs everyone has.

Click **Open in Flux** on any ticket to get its card with the buttons that fit your role.

### Conduit stats
Click **Stats** at the top of **Desk**. Flux sends you a **Conduit stats** card with four buttons: **7 days**, **30 days**, **90 days** and **All time**. Each shows only the projects you lead:

| Section | What it shows |
|---|---|
| **Routing** | Routed right first time (the first person Conduit picked took the bug, with no Not mine, Forward or reminder move), compared with the period before; how often you agreed with Conduit's top suggestion; a table of outcomes |
| **Speed** | Median time from filing to accept, fix and close, by severity; Blockers accepted within 1 hour |
| **Projects** | Filed, open now, duplicates caught, average hand-offs, right first time |
| **People** | For each project member: tickets assigned now, accepted, fixed and passed on |

Routing and Speed only count bugs filed after Stats was added; the card says since when. Ask an admin to add your team in `/repo → Teams` if the card says "No members yet".

### Tips
- Ask your developers to `/link` their GitHub accounts. The more people are linked, the fewer tickets land on you.
- When a ticket keeps bouncing between people, use **Assign…** on its card to pick the right person yourself.

---

## 3. Employees: reporting and fixing bugs

Everyone in the organization can report bugs. Developers who are linked to GitHub also receive them.

### Reporting a bug
There are three ways to report one:

- **Type `/bug`** and fill in the form:
  - **Project:** pick one from the list.
  - **Title:** a short summary.
  - **Description:** the steps to reproduce, what you expected, and what actually happened.
  - **Severity:** Blocker, High, Medium or Low.
- **Turn a chat message into a report:** hover over any message, open its menu, and choose **Report as bug**. The form is filled in from the message. The person who wrote the message becomes the reporter, and Flux replies under that message so the team knows it's being tracked.
- **Use the widget:** click **Report a bug** in the **Desk** widget.

**What happens next:**
- You get a **Bug reported** card in your Flux chat with the ticket ID. All updates arrive in Flux, never in the channel where you reported it.
- **If your report is thin,** Flux asks a few questions about what you saw. Click **Answer** to reply, or **Route it anyway** to send it without answering.
- **If someone already reported the same bug,** you get an **Already reported?** card. Click **Join that ticket** to follow the existing one, or **It's a different bug** to file yours separately.
- **To add screenshots,** click **Add screenshots** on your card, or just send the images to Flux. They are attached to your open report and sent to the developer handling it. Every ticket card shows **Screenshots · View**, which opens all of them, so they stay with the bug when it moves to someone else.
- **If the developer asks you something,** you get a card with **Answer** and **Add screenshots**. Screenshots you send then count as your answer.
- **When a developer marks it fixed,** Flux asks you to check. Click **Close ticket** if it works, or **Still broken** if it doesn't. Only the reporter can do this.

### Receiving bugs as a developer
**Link your GitHub account first:** type `/link your-github-username`. An admin approves it, and Flux lets you know. Type `/link` to see your links, and `/link remove username` to remove one.

When a bug in your code comes in, Flux sends you a **New bug for you** card. It shows the report and who worked on the code. Its buttons are:

| Button | What it does |
|---|---|
| **Accept** | Takes the ticket. It becomes *In progress* and the reporter is told. |
| **Not mine** | Passes the ticket to the next most likely developer, or to the team lead if nobody is left. |
| **Forward** | Hands the ticket to a specific colleague, with an optional comment. You can't forward it to yourself or to its reporter. |
| **Won't fix** | Closes the ticket with a reason. The reporter and the team lead see it. |

After you accept a ticket, you get two buttons:
- **Mark fixed:** use this when the fix is in. The reporter is asked to confirm.
- **Need info:** ask the reporter something. Their answer, or the screenshots they send, comes back to you as **Reporter answered**.

If the reporter clicks **Still broken**, the ticket comes back to you.

**Reminders:** if you don't act on a ticket within the reminder interval, Flux reminds you once. If you stay silent after that, the ticket moves to the next developer.

**Desk widget:** the **Assigned to me** tab lists your open tickets, and **Reported by me** lists the bugs you filed.

### Ticket statuses
| Status | Meaning |
|---|---|
| Open | Filed and sent to someone, not accepted yet |
| In progress | A developer accepted it |
| Needs info | Waiting for the reporter to answer a question |
| Fixed | Marked fixed, waiting for the reporter to confirm |
| Closed | The reporter confirmed the fix |
| Won't fix | Closed without a fix, with a reason |
| Draft | Not routed yet: waiting for the reporter's answers or a duplicate check |
| Merged | A duplicate that joined another ticket |

### Command reference
| Command | Who | What it does |
|---|---|---|
| `/bug` | Everyone | Report a bug |
| `/link` | Everyone | See your GitHub links. Admins see everyone's. |
| `/link username` | Everyone | Link a GitHub account to yourself. Non-admins need approval. |
| `/link username email` | Admins | Link a GitHub account to someone else |
| `/link remove username` | Everyone | Remove a link. Non-admins can only remove their own. |
| `/repo` | Admins | Projects, settings, team leads, reminders |
| `/sweep` | Admins | Bulk-delete tickets, repositories, links or admins |

---

# Part II: How Conduit works

## 4. The big picture

Conduit has two halves that talk over HTTPS:

1. **The Cliq extension**, written in **Deluge** (Zoho's scripting language). It owns everything people see: commands, forms, buttons, the Flux bot, the widgets. It also stores the tickets, in Cliq databases.
2. **The indexer**, a small **Python (Flask)** web service hosted on **Zoho Catalyst AppSail**. It does the heavy work Deluge can't: reading whole repositories, vector search, `git blame`, calling the AI, and finding duplicates.

The indexer keeps no tickets. It only knows code, a short memory of past ticket texts (for duplicates), and the list of orgs that want reminders.

```mermaid
flowchart LR
    subgraph Cliq["Zoho Cliq (one org)"]
        U["People<br/>/bug, /repo, /link, /sweep,<br/>buttons, widget"]
        EXT["Conduit extension<br/>(Deluge handlers 01-21)"]
        DB[("Cliq databases<br/>conduittickets<br/>conduitroutes")]
        PROPS[("Extension properties<br/>services, people, admins,<br/>indexer, routing, ...")]
        FLUX["Flux bot"]
        U --> EXT
        EXT <--> DB
        EXT <--> PROPS
        EXT --> FLUX --> U
    end

    subgraph Catalyst["Zoho Catalyst"]
        IDX["Indexer<br/>Flask on AppSail"]
        CRON["Cron conduittick<br/>every 5 min"]
        QML["QuickML<br/>GLM-4.7-Flash"]
    end

    PC[("Pinecone index 'conduit'<br/>code chunks, ticket memory,<br/>org registry, repo records")]
    GH["GitHub<br/>archive, blame (GraphQL),<br/>CODEOWNERS, webhooks"]
    GROQ["Groq<br/>gpt-oss-120b (fallback AI)"]

    EXT -- "HTTPS + X-Conduit-Secret" --> IDX
    IDX --> PC
    IDX --> GH
    IDX --> QML
    IDX -. "if QuickML fails" .-> GROQ
    GH -- "push webhook" --> IDX
    CRON -- "GET /tick" --> IDX
    IDX -- "incoming webhook: tick" --> EXT
```

**Why split it this way?** Deluge runs inside Cliq with short time limits and no libraries. Downloading a repository, cutting it into pieces and searching it by meaning needs real code and a vector database. Keeping tickets in Cliq means each org's tickets stay in that org's Cliq account, and the indexer stays stateless about people.

### The pieces at a glance

| Piece | Technology | What it does |
|---|---|---|
| Extension handlers | Deluge, in Cliq | 21 handlers: commands, forms, buttons, bot, widget, webhook |
| Ticket storage | Cliq databases | `conduittickets`, `conduitroutes` |
| Settings storage | Cliq extension properties | Projects, people links, admins, indexer secret, routing settings |
| Indexer | Python 3.13, Flask, on Catalyst AppSail | Indexing, search, blame, AI triage, duplicates, reminders tick, GitHub webhooks |
| Vector database | Pinecone (serverless), index `conduit` | Stores code chunks and ticket texts as vectors |
| Embedding model | `multilingual-e5-large`, run by Pinecone | Turns text into vectors (Pinecone "integrated embedding") |
| AI triage | Catalyst QuickML (GLM-4.7-Flash), then Groq `openai/gpt-oss-120b` | Ranks the found code, writes a note, asks questions, rates confidence |
| Blame | GitHub GraphQL API | Who last changed each line |
| Timer | Catalyst cron `conduittick` | Calls `/tick` every 5 minutes, which also keeps the indexer awake |
| Deploys | GitHub Actions | Tests and deploys the indexer on every push to `main` |

---

## 5. The life of one bug, end to end

This is what happens when Priya types `/bug` in project `canteen`.

```mermaid
sequenceDiagram
    autonumber
    actor R as Reporter
    participant B as /bug (11)
    participant S as conduitbugsubmit (05)
    participant I as Indexer
    participant P as Pinecone
    participant G as GitHub
    participant A as AI (QuickML / Groq)
    actor D as Developer
    actor L as Team lead

    R->>B: /bug
    B-->>R: Form: project, title, description, severity
    R->>S: Submit
    S->>I: POST /route (repo, namespace, token, branch, text, people)
    I->>P: Search code chunks (top 8)
    P-->>I: Matching chunks
    I->>A: Rank these snippets, note, questions, confidence
    A-->>I: JSON
    I->>G: Blame top 3 files (+ CODEOWNERS)
    G-->>I: Line ranges per author
    I-->>S: Candidates with scores and confidence, files, note, questions
    S->>S: New ID CANTEEN-7, save ticket + route record
    S->>I: POST /tickets/similar
    I-->>S: Matches (if any)
    alt Looks like a duplicate
        S-->>R: "Already reported?" card (ticket stays Draft)
    else Report is thin
        S-->>R: Questions: Answer / Route it anyway (Draft)
    else Confident enough
        S->>I: POST /tickets/add (remember for future duplicates)
        S->>D: "New bug for you" card in Flux
        S-->>R: "Bug reported" card
    else Below minimum confidence, or nobody linked
        S->>L: "Who should own this?" or "Needs an owner"
        S-->>R: "Bug reported" card
    end
    D->>D: Accept → In progress → Mark fixed
    D-->>R: "Please check" card: Close ticket / Still broken
```

In words:
1. **Report.** `/bug` (handler 11) opens a form. "Report as bug" (13) and the widget (09) open the same kind of form.
2. **Route.** On submit, `conduitbugsubmit` (05) calls the indexer's `/route` once. The indexer searches the code, asks the AI, runs blame and returns a ranked list of candidates.
3. **Save.** 05 gives the ticket an ID like `CANTEEN-7` and writes two records: the ticket itself (`conduittickets`) and its routing state (`conduitroutes`).
4. **Duplicate check.** 05 asks `/tickets/similar`. A close match turns the report into a Draft and asks the reporter "Already reported?" (handler 08 handles the answer).
5. **Questions.** If the AI said the report lacks details, the reporter gets up to 3 questions (handled by 06 and 07).
6. **Decide.** Otherwise 05 picks the first candidate. If their confidence is below the minimum, the team lead decides. If nobody is linked, it's "Needs an owner".
7. **Work.** The developer uses the card buttons (06, with forms in 07). The reporter confirms the fix.
8. **Chasing.** If nobody acts, the reminder tick (18) nudges people and moves the ticket on.

### Ticket statuses as a state machine

```mermaid
stateDiagram-v2
    [*] --> Draft: thin report or possible duplicate
    [*] --> Open: routed straight away
    Draft --> Open: answered / Route it anyway / different bug
    Draft --> Merged: Join that ticket
    Open --> InProgress: Accept
    Open --> Open: Not mine / Forward / Assign / reminder moves it on
    InProgress --> NeedsInfo: Need info
    NeedsInfo --> InProgress: reporter answers or sends screenshots
    InProgress --> Fixed: Mark fixed
    Fixed --> Closed: reporter clicks Close ticket
    Fixed --> InProgress: reporter clicks Still broken
    Open --> WontFix: Won't fix
    InProgress --> WontFix: Won't fix
    Closed --> [*]
    WontFix --> [*]
    Merged --> [*]

    InProgress: In progress
    NeedsInfo: Needs info
    WontFix: Won't fix
```

When a ticket goes to **Needs info**, the status it had is saved in `conduitroutes.pending` as `assignee:<status>`, so the reporter's answer puts it back where it was.

---

## 6. Concepts you need to know

### Embeddings and vector search (semantic search)
An **embedding** is a list of numbers (a vector) that captures what a piece of text *means*. Texts with similar meaning get vectors that point in similar directions. Conduit uses the model **multilingual-e5-large**, which outputs 1024 numbers per text.

A **vector database** (Pinecone) stores many vectors and, given a query vector, quickly returns the most similar ones. This is **semantic search**: the bug "the heart button does nothing" can find `favorite-button.component.ts` even though no word matches exactly.

Conduit uses Pinecone's **integrated embedding**: the indexer sends plain text and Pinecone turns it into vectors itself, both when storing (`upsert`) and when searching. The indexer never handles raw vectors.

### Chunking
Embedding models read a limited amount of text, and one vector for a whole 2000-line file would blur everything together. So each file is cut into **chunks** of 40 lines, with 8 lines shared between neighbouring chunks (the **overlap**), so a function that crosses a boundary still appears whole in at least one chunk. Each chunk starts with `File: path/to/file` so the path itself is searchable. Details in [section 10](#10-indexing-and-chunking).

### Namespaces
Pinecone splits one index into **namespaces**, like folders. Conduit uses them to keep projects and orgs apart: `o1a2b3c4d5-canteen` holds the code of project `canteen` for org `o1a2b3c4d5`.

### Retrieval, then an AI (a RAG-style pipeline)
Conduit doesn't send the whole repository to the AI. It first **retrieves** the 8 most relevant chunks with vector search, then gives only those to the AI and asks it to rank them. This is the idea behind RAG (retrieval-augmented generation): search narrows things down, the AI reasons over a small, relevant piece.

### git blame
`git blame` tells you, for every line of a file, which commit (and so which author) last changed it. Conduit asks GitHub's GraphQL API for the blame of the top 3 files and counts each author's lines.

### CODEOWNERS
A GitHub file (`.github/CODEOWNERS`, `CODEOWNERS` or `docs/CODEOWNERS`) that declares who owns which paths, such as `src/payments/ @alice`. Conduit gives declared owners a bonus, even if they have no blamed lines.

### Webhooks
A webhook is a URL that one service calls when something happens. Conduit uses three:
- **GitHub → indexer** (`/github/<key>`): "someone pushed", so the changed files are re-indexed.
- **Indexer → Cliq extension** (incoming webhook handler 18): "it's time to check reminders".
- Cliq's own **webhook token**, which an admin gives when turning reminders on, lets the indexer call the extension.

### HMAC signatures
HMAC is a way to prove a message came from someone who knows a secret, without sending the secret. Conduit uses HMAC-SHA256 to:
- make each org's secret (`cdt_<tenant>_<hmac>`) checkable without storing a list,
- check that a GitHub push really came from GitHub (`X-Hub-Signature-256`),
- encrypt and tag the stored registry and repo records.

### Cron
A cron job runs on a schedule. Catalyst's cron `conduittick` calls the indexer every 5 minutes. That keeps the indexer awake and wakes every org's reminder handler.

### Debouncing
When several pushes arrive close together, Conduit waits until no push came for 2 minutes and then re-indexes once. That's **debouncing**: it avoids rebuilding five times for five quick pushes.

### Double-click guards (idempotency)
Buttons on cards can be clicked twice, and "only visible to you" cards can't be edited to remove them. So every button handler first checks the ticket's current state and replies "You already accepted…" instead of acting twice.

---

## 7. The Cliq extension: every component

A Cliq extension is a bundle of components, each with a **handler**: a Deluge script that runs when the component is used. Conduit's handlers live in `handlers/`, numbered 01–21.

| Type | What it is |
|---|---|
| **Command** | Something typed with `/`, like `/bug` |
| **Function** (button or form) | Runs when a card button is clicked or a form is submitted. Buttons say which function to call with `"action":{"type":"invoke.function","data":{"name":"conduitticketaction"}}` and carry a `key` such as `accept-12345` |
| **Message action** | An item in the menu of any chat message |
| **Widget** | A panel in the Cliq sidebar, with a tabs handler and a view handler |
| **Bot** | Flux. Its message handler runs when someone sends Flux a message |
| **Incoming webhook handler** | Runs when an outside service (the indexer) calls the extension |

### How the handlers connect

```mermaid
flowchart TB
    subgraph Commands
        C10["10 /repo"]
        C11["11 /bug"]
        C12["12 /link"]
        C19["19 /sweep"]
    end
    MA13["13 Report as bug<br/>(message action)"]
    W14["14 Widget tabs"]
    W15["15 Widget view"]
    F24["24 conduitstats<br/>(+ left-the-org check)"]
    BOT17["17 Flux bot<br/>(screenshots)"]
    WH18["18 Incoming webhook<br/>(reminders)"]

    F01["01 conduitrepomenu<br/>/repo buttons"]
    F02["02 conduitrepoadd"]
    F03["03 conduitreporeindex<br/>(Edit repo)"]
    F04["04 conduitreporemove"]
    F05["05 conduitbugsubmit<br/>files and routes"]
    F06["06 conduitticketaction<br/>ticket buttons"]
    F07["07 conduitformsubmit<br/>settings, links, notes"]
    F08["08 conduitduplicate"]
    F09["09 conduitwidgetaction"]
    F20["20 conduitsweepform"]
    F21["21 conduitsweepaction"]

    C10 --> F01
    F01 --> F02 & F03 & F04 & F07
    C11 --> F05
    MA13 --> F05
    W14 --> W15 --> F09
    F09 -. "Stats card" .-> F24
    F09 --> F05
    F05 --> F06 & F08
    F06 --> F07
    C12 --> F07
    C12 -. "approval card" .-> F01
    C19 --> F20 --> F21
    WH18 --> F06
    BOT17 -. "forwards images" .-> F06
```

### Handler by handler

#### 01 `conduitrepomenu` (button function)
Every button on the `/repo` card. It reads the button `key` and branches:

| Key | What it does |
|---|---|
| `create` | Opens the **Add repository** form (handled by 02) |
| `edit` | Opens **Edit repository** (03): project dropdown, optional branch and token |
| `delete` | Opens **Remove repository** (04) |
| `teams` | The **Teams** card: each project's lead and members, with Team leads, Add members and Remove members buttons. Admins only |
| `teamleads` | Opens the **Team leads** form (07, form `teamleads`) |
| `membersadd`, `membersremove` | Open **Add members** (project + people picker) and **Remove members** (checkboxes `mem_01`… mapped to project and email through a hidden `memberkeys` field), handled in 07 |
| `settings` | Opens **Settings** (07, form `settings`): admins, reminder interval, minimum confidence, indexer URL/secret |
| `reminders`, `remindon`, `remindoff` | Shows reminder state; turning on asks Cliq for a webhook token (`user_webhook_token`) and calls the indexer's `/reminders/connect` with the org's incoming-webhook URL and that token |
| `people`, `peoplelink`, `peopleunlink`, `peoplerestore` | The Developers card (Linked, plus Left the org) and its Link, Unlink and Restore forms (07) |
| `linkok~github~email~reqId`, `linkno~…` | An admin approving or declining a `/link` request. Decisions are stored in property `linkdecisions` so a second click says it was already decided; entries older than 30 days are pruned |

Quirk: this file only uses `postUrl(url, body, headers, false)`, because `invokeurl` stopped saving in this file in the strict editor. Line 260 holds the Marketplace incoming-webhook URL placeholder.

#### 02 `conduitrepoadd` (form function)
Handles **Add repository**. Checks, in order:
- project name format, and that it doesn't end in `--b` (reserved for the second index slot),
- the project name and the repository aren't already used,
- the token works and can read the repository (GitHub API),
- the branch exists (if typed), or reads the default branch,
- the team lead is an active member of the org (Cliq Users API).

Then it saves the project into property `services`, calls `/index`, and shows a card with the "Auto re-index" row (on, or off with the reason).

#### 03 `conduitreporeindex` (form function)
Handles **Edit repo**. Blank branch keeps the current one; blank token keeps the current one. Calls `/index` again, which builds the new index in the other slot while the old one keeps serving bugs. Shows "Repository updated".

#### 04 `conduitreporemove` (form function)
Calls `/forget` (deletes both code slots, the ticket memory, the GitHub webhook and the repo record) and removes the project from `services`. Tickets stay in the database.

#### 05 `conduitbugsubmit` (form function): the core
Files and routes a bug. Main steps and variables:
- **Inputs:** `svcName` (project), `bugTitle`, `bugDesc`, `severity`. From "Report as bug" also hidden fields `srcuser`, `srcname`, `srcchat`, `srcmsg`: the message's author becomes the `reporter`.
- **`originChat = "dm"`:** updates always go to the reporter's Flux chat.
- **Reminder interval:** `routing.remindhours` (Settings asks in minutes; default 4 hours), the same for every severity, copied into meta field 6 so a later Settings change doesn't affect the bug.
- **`/route` call:** sends `repo`, `namespace`, `token`, `ref` (branch), the flattened `title` and `description`, `severity`, `people` and `ask_questions`.
- **Details:** builds the `details` text (description, AI note, likely files, routing notes) and fits it into 990 characters (see [section 17](#details-budget-990-characters)).
- **Candidates:** a compact list for `conduitroutes.candidates`: each `{cliq, name, key, pct, share}`, and the first also `where`.
- **Ticket ID:** `idPrefix = svcName.toUpperCase()`, next number from property `counters`, skipping any number already used.
- **Saves** the ticket (`conduittickets`) and the routing record (`conduitroutes`).
- **Duplicates:** `/tickets/similar`. On a match: status Draft, `pending = "dup"`, "Already reported?" card.
- **Remembers** the ticket with `/tickets/add`.
- **Questions:** if the AI returned questions (`qText`), status Draft, `pending = "triage"`, card with **Answer** / **Route it anyway**.
- **Decide:** `lowConfidence` when the first candidate's `pct` is below `minConfidence`. Then the lead gets "Who should own this?", else the developer gets "New bug for you". Nobody linked: "Needs an owner".
- **Left the org:** before sending the card, checks the chosen developer is still an active member (Users API). If Cliq clearly says no, moves to the next candidate (up to 3 tries).
- **Stats:** writes the first stats record (meta field 8): who it went to first and how (direct, lead, or owner).
- **Blocker alert** to the lead when a Blocker goes straight to a developer.
- **Report as bug:** posts "📌 Tracked as CANTEEN-7" as a reply under the original message.

#### 06 `conduitticketaction` (button function)
Every ticket card button. Keys look like `<op>-<recordId>`:

| Op | Who | What it does |
|---|---|---|
| `accept` | Assignee | Status In progress, tells the reporter |
| `notmine` | Assignee | Adds them to `declined`, moves to the next candidate (no confidence check), else to the lead |
| `pick` | Team lead | **Assign…** on a lead card: opens a form with one dropdown: Myself, the candidates with their confidence (best first, "tied", "said Not mine"), then every active org member A to Z (Users API, 100 options at most). The reporter and anyone who joined as a duplicate are left out. Handled in 07 |
| `forward`, `wontfix` | Assignee (or the lead on an unowned bug) | Opens a form, handled in 07 (`ticketnote`) |
| `needinfo` | Assignee, only once accepted | Opens the question form; refused before Accept |
| `fixed` | Assignee | Status Fixed, asks the reporter to confirm |
| `close`, `broken` | Reporter only | Closed, or back to In progress |
| `answer`, `skip` | Reporter | Answer the AI's questions (form in 07), or route now |
| `attach` | Reporter | Opens the screenshot window (property `attach`, 30 minutes) |
| `assignto-<record>-<n>` | Team lead | Old "Assign to" buttons from before the Assign form; still work |

Lead cards ("Who should own this?" and "Needs an owner") have only **Assign…** and **Won't fix**. Developer cards before Accept have Accept, Not mine, Won't fix and Forward; Need info appears after Accept. Every op checks the current status first (the double-click guards) and refuses on Merged tickets. Assign, Accept, Not mine, Mark fixed and Close also update the ticket's stats record (meta field 8).

#### 07 `conduitformsubmit` (form function)
One handler for several forms, told apart by the form's name:
- `settings`: admins, the reminder interval (asked in minutes, at least 5, saved as `routing.remindhours`), `routing.minconfidence` (saved as text), indexer URL and secret.
- `linkdev`, `unlinkdev`: change `people`.
- `teamleads`: change each project's `teamlead`.
- `membersadd`, `membersremove`: change a project's `members` (org-member check on add).
- `restoredev`: bring back someone who was marked as having left, if they're active again: their GitHub links and project memberships.
- `ticketnote`: the forms behind Assign (`pick`), Forward, Won't fix, Need info and Answer.
  - **Assign and Forward** share one path: org-member check, then the new owner gets the card. Assign records the lead's choice (`pk`: top, other or self) instead of a Forward. Nobody can get a bug they reported, and Forward to yourself is refused.
  - **Link suggestion:** if the new owner isn't linked and the code has unlinked authors, the admins get a card to link them (it reuses 01's `linkok~` keys with a fifth part `s`; declining tells nobody).
  - **Won't fix** by anyone but the lead also sends the lead a one-line note with the reason.
  - **Need info** sends the reporter a card with **Answer** and **Add screenshots**. An answer re-runs `/route` with the extra details and decides again.

All emails go through the org-membership check.

#### 08 `conduitduplicate` (button function)
The "Already reported?" card:
- `dupjoin`: the new ticket becomes Merged (`pending = "merged:<rec>"`), the reporter is added to the original's followers (meta field 7), and the original's handler gets a "Reported again" note.
- `dupnew`: "It's a different bug": routes normally, with the same decide step as 05.

#### 09 `conduitwidgetaction` (widget button function)
Widget buttons: **Report a bug** opens the bug form; **Open in Flux** (`open-<id>`) sends that ticket's card to the clicker, with the buttons and slides for their role (developer, lead, or reporter).

#### 10 `/repo` (command)
Admins only. The first person to run it becomes admin and registers the org with `/register` (line 86 holds the register key placeholder). Then it checks the indexer's health and shows the Overview and Repositories tables (with "Indexed (N chunks) · Auto, updated X ago"), plus the buttons for 01: Add repo, Edit repo, Remove repo, Teams, Settings and Reminders.

#### 11 `/bug` (command)
Shows the bug form. With one project the project field can be left blank.

#### 12 `/link` (command)
- `/link` alone: your links (admins see all).
- `/link name`: links you. Non-admins create a request (`reqId`) and every admin gets Approve/Decline buttons (`linkok~…`, handled in 01).
- `/link name email`: admins link someone else, after the org-membership check.
- `/link remove name`.

#### 13 Report as bug (message action)
Prefills the bug form from a chat message: the title is the first sentence (≤ 80 characters), the description is the message (≤ 900) plus "Reported from a message by X in Y". Hidden fields carry the author and message so 05 can reply under it.

#### 14, 15 Desk widget
14 decides the tabs: **Overview** and **Needs an owner** for team leads; **Assigned to me** and **Reported by me** for everyone. Admins get nothing extra. 15 is built like Zoho's own dashboard example, from standard widget elements:
- **Overview** (a lead's own projects): a wide banner, small number cards (open bugs, Blockers open, need an owner, median time to accept, fixed in 30 days, routed right first time), a stacked bar of open bugs per project and severity, a weekly filed-vs-fixed trend (only once there are at least 4 points), a doughnut of open bugs by status, a team workload table, and the oldest open bugs as cards with **Open in Flux**.
- **Lists**: number cards for the tab, then one card per ticket (bug title, severity icon, ID, status and age, **Open in Flux**), at most 25. Empty tabs show a picture, a title and **Report a bug**.

Lessons from building it: Cliq's info view fails inside this widget, labels over 20 characters break a doughnut, and card text shows no line breaks. All four severities are always sent to the stacked bar so each keeps its colour. The banner, empty-state picture and severity icons are PNGs served by the indexer at `/assets/<name>` (`indexer/assets/`). A ticket's filing time comes from its stats record (`c`), else the record's `created_time` in any format, else an old `BUG-yyMMddHHmmss` ID. If anything fails, Desk shows the reason instead of a blank page.

#### 24 `conduitstats` (button function)
The **Stats** button in Desk (15) calls 09, which checks the clicker is a team lead and posts a **Conduit stats** card to their Flux chat with buttons `stats-p7`, `stats-p30`, `stats-p90` and `stats-pall`. Each click runs 24, which redraws the same card (`message_edit`) for that period. (An extension can have only one widget and four commands, so Stats lives on a card.) 24:
1. Works out the viewer: a team lead sees only the projects where they are `teamlead`, including routing accuracy. Anyone else gets one line.
2. Runs the **left-the-org check**: up to 8 linked emails per click, each once a day, through the Users API. A miss is remembered in `leftcheck.strikes`; a second miss on a later day moves the person to `peopleleft`, removes them from members and tells the admins. A failed API call warns the admins once and changes nothing.
3. Reads every ticket (all statuses, page by page) and its stats record from meta field 8.
4. Counts per period: outcomes, right first time (and the period before), lead agreement, median times by severity, per-project numbers and per-member numbers, and returns them as label and table slides.

#### 17 Flux (bot message handler)
Handles images sent to Flux. An image goes to the reporter's open report (the one chosen with **Add screenshots**, kept 30 minutes in property `attach`), else their only open report, else Flux shows pick buttons. Then:
1. **Stores** the images on the indexer (`/shots/add`, kept in Catalyst Stratus) and writes one line into the ticket's details: `*Screenshots:* N screenshots · [View](link)`. Every card built from the details shows that link, so the images stay with the bug when it moves.
2. **Sends** the images to the assigned developer. A bug with no owner gets only a one-line note with the link to the team lead, no images. Moving a bug never re-sends images.
3. **Answers a question:** if the ticket is in Needs info, the images count as the reporter's reply. The status goes back, the pending question is cleared, and the developer gets **Reporter answered** with the link and their buttons.

If storing fails, it falls back to listing the file names. Any error is shown to the reporter instead of silence. Line 4 holds the app key placeholder.

#### 18 Extension incoming webhook (reminders)
Called by the indexer with `{"action":"tick"}`. Reads Open and Needs info tickets (page by page) and for each due ticket:
- **Needs info:** reminds the reporter once, with **Answer** and **Add screenshots**.
- **Unowned:** collected per team lead, sent as one message per check, "reminder N of 3"; after 3 it stays in Desk → Needs an owner.
- **Assigned, first time:** a reminder card to the developer (`reminders = 1`).
- **Assigned, already reminded:** moves to the next candidate (adds the developer to `declined`), else to the lead.

Every Cliq call passes the `conduitdata` connection, because the handler runs without a user. At the end, it posts its counts (checked, due, sent, problems) to the report link the tick sent.

"Due" means `now - changedat ≥ remindHours` (meta field 6).

#### 19 `/sweep`, 20 `conduitsweepform`, 21 `conduitsweepaction`
19 counts what exists (tickets, repositories, links, other admins) and shows a checkbox form with only non-empty items. 20 validates the choice (repositories only together with tickets, when tickets exist) and shows a summary with **Sweep now** behind a confirm dialog. 21 deletes. Each card carries a one-time id, recorded in property `lastsweep`, so it runs once. Tickets are deleted 100 at a time for up to 20 rounds, and the indexer's code index and ticket memory are cleared too. Sweeping developer links also clears `peopleleft` and `leftcheck`. The ID counters are never reset.

---

## 8. Where data lives

### Cliq databases

```mermaid
erDiagram
    conduittickets ||--|| conduitroutes : "ticketrec = record id"
    conduittickets {
        text ticketid "CANTEEN-7"
        text title "short title"
        text status "Open, In progress, ..."
        text assignee "email or unassigned"
        text meta "comma-separated fields"
        text details "990 characters: description + sections"
    }
    conduitroutes {
        text ticketrec "id of the ticket record"
        text candidates "JSON list of likely owners"
        text declined "comma list of emails"
        text pending "triage, dup, assignee:status, merged:rec"
        number reminders "reminders sent so far"
        number changedat "last change, epoch ms"
        text questions "AI questions, joined by |"
    }
```

**`conduittickets.meta`** is one comma-separated text field:

| Position | Field | Example |
|---|---|---|
| 1 | Severity | `High` |
| 2 | Project | `canteen` |
| 3 | Origin chat | `dm` |
| 4 | Reporter email | `priya@acme.com` |
| 5 | Escalate to (lead or admins), `;`-separated | `lead@acme.com` |
| 6 | Reminder hours | `2` |
| 7 | Followers (joined duplicates), `;`-separated; `-` when empty and a stats record follows | `ravi@acme.com` |
| 8 | Stats record for Conduit stats, `S:` then `key=value` pairs joined by `;` | `S:f=adesh@acme.com;v=direct;a=1761650000000;by=adesh@acme.com` |

**`conduittickets.details`** is the description followed by sections that each start with `\n\n*Header:*`: `*AI note:*`, `*Likely files:*`, `*Routing notes:*`, `*Reporter added:*`, `*Also reported by:*`, `*Screenshots:*`. Cards are built by parsing these sections.

**The stats record (meta field 8)** keeps no commas, so it fits in `meta`. Its keys:

| Key | Meaning |
|---|---|
| `f` | Who the bug went to first: an email, or `lead` |
| `v` | How: `direct`, `lead` (low confidence) or `owner` (nobody linked) |
| `pk` | On lead-routed bugs, what the lead did: `top` (assigned the top suggestion), `other`, `self` |
| `nm`, `fw`, `rm` | How many times it moved by Not mine, Forward and reminder |
| `d` | Who passed it on (emails joined by `\|`) |
| `a`, `by` | When it was first accepted, and by whom |
| `x`, `fx` | When it was marked fixed, and by whom |
| `e`, `end` | When it ended, and how: `closed` or `wontfix` |

Each write is a separate, failure-safe update of `meta` that keeps fields 1–7 as they are, so a failed write never blocks a status change. The duplicate handler (08) keeps field 8 when it adds a follower.

**`conduitroutes.candidates`** is a JSON list, best first:
```json
[{"cliq":"adesh@acme.com","name":"Adesh","key":"Adshushh","pct":78,"share":78,"where":{"percent":90,"reason":"..."}},
 {"cliq":"ravi@acme.com","name":"Ravi","key":"ravi-k","pct":22,"share":22}]
```

**`conduitroutes.pending`** says what the ticket is waiting for: `triage` (answers), `dup` (duplicate decision), `assignee:<status>` (Needs info, remembering the old status), `merged:<rec>`.

### Extension properties
Properties are small key-value settings stored with the extension (one copy per org).

| Property | Holds |
|---|---|
| `services` | project → `{owner, repo, token, namespace, teamlead, branch, members}` (`members` is a comma list of emails) |
| `people` | GitHub name or commit email → Cliq email |
| `peopleleft` | GitHub name → `{email, projects, when}` for people who left the org |
| `leftcheck` | `{day, done, strikes, warned}`: progress of the daily left-the-org check |
| `admins` | Comma list of admin emails |
| `indexer` | `{url, secret}`: where the indexer is and the org's secret |
| `routing` | `{remindhours, minconfidence}` |
| `autoremind` | `on` or `off` |
| `counters` | project → last ticket number (as text) |
| `attach` | Who is adding screenshots to which ticket, for 30 minutes |
| `linkdecisions` | Approved or declined `/link` requests |
| `lastsweep` | One-time ids of sweep cards already used |

### Connections
Connections are OAuth grants the extension uses to call Zoho APIs.

| Connection | Scopes | Used for |
|---|---|---|
| `conduitcliq` | ZohoCliq.Webhooks.CREATE, ZohoCliq.Users.READ | Org-member checks (Users API) |
| `conduitdata` | StorageData.ALL, Webhooks.CREATE | Reading and updating tickets from the webhook handler (18), which runs without a user |
| `conduitmsg` | Messages.UPDATE, Messages.READ | Editing Flux cards |

### Pinecone namespaces

| Namespace | Holds |
|---|---|
| `<tenant>-<project>` and `<tenant>-<project>--b` | Code chunks (two slots; one is active) |
| `tickets-<tenant>-<project>` | Past ticket texts, for duplicates |
| `__registry` | Orgs with reminders on: their webhook URL and token, encrypted |
| `__repos` | Each project's repo, branch, token, webhook id and active slot, encrypted |

The original org has no tenant prefix (`canteen` instead of `o1a2b3c4d5-canteen`).

---

## 9. The indexer: the Python service

### Modules

| File | What it does |
|---|---|
| `app.py` | The Flask app: endpoints, secrets and tenants, background index jobs, push handling, reminder ticks, logging |
| `index_repo.py` | Downloads a repository, chunks files, uploads to Pinecone, deletes chunks, counts a namespace, creates the index if missing |
| `router.py` | `/route`'s logic: search, AI triage, CODEOWNERS, blame, scoring, confidence, time budget |
| `tickets.py` | Duplicate detection: add, remove, forget, similar |
| `registry.py` | Encrypted list of orgs with reminders on |
| `repos.py` | Encrypted repo records, index slots, GitHub webhooks, push signature check |
| `quickml.py` | Calls Catalyst QuickML with a Zoho OAuth token (refresh-token flow), strips "thinking" text |
| `tests/` | 169 offline unit tests |
| `ci/smoke_test.py` | Import check and a few live-free page checks, run before deploy |

### Endpoints

| Endpoint | What it does |
|---|---|
| `POST /index` | Index a repo, with optional `ref` (branch). Runs in a background thread |
| `POST /forget` | Delete a project's code index, ticket memory, webhook and record |
| `POST /route` | Find the code behind a bug, blame it, score the authors |
| `POST /tickets/add`, `/tickets/remove`, `/tickets/similar` | Duplicate detection |
| `POST /tickets/clear` | Forget all ticket memory of a project (`/sweep`) |
| `GET /status?namespace=` | Index state, chunk count, `auto_update` |
| `POST /github/<key>` | GitHub push webhook |
| `POST /register` | Gives a new org its secret |
| `POST /reminders/connect`, `/reminders/disconnect` | Turn an org's reminders on or off |
| `GET/POST /tick` | Run the reminders now (called by the cron). Each org gets a one-time report link |
| `POST /tick/report/<token>` | The reminder handler posts what it did (checked, due, sent, problems) |
| `POST /shots/add` | Store a ticket's screenshots in Catalyst Stratus; returns a signed page link |
| `GET /shots/<token>`, `/shots/<token>/<n>` | The page with all screenshots of one ticket, and each image |
| `GET /` | Health: the AI chain, screenshots on/off, and `last_tick` (per org: Cliq host, app id, status code, Cliq's reply and the handler's report; no keys) |
| `/privacy`, `/terms`, `/flux.png` | Legal pages and Flux's avatar |
| `/assets/<name>` | Desk banner, empty-state picture and severity icons (public, only the listed files) |

Every call except `/`, the legal pages, `/register`, `/tick`, `/tick/report/<token>`, `/shots/<token>` and `/github/<key>` needs the org's secret in `X-Conduit-Secret`. The last three are protected by signatures instead.

### Environment variables (set in the Catalyst console)

| Variable | Meaning |
|---|---|
| `CONDUIT_SECRET` | Master secret. The original org uses it directly; every org secret is derived from it |
| `CONDUIT_REGISTER_KEY` | Needed to call `/register` |
| `PINECONE_API_KEY`, `PINECONE_INDEX` | Pinecone access; index name `conduit` |
| `QUICKML_URL`, `QUICKML_ENDPOINT_KEY`, `QUICKML_ORG` | The QuickML model endpoint |
| `ZOHO_CLIENT_ID`, `ZOHO_CLIENT_SECRET`, `ZOHO_REFRESH_TOKEN` | Zoho OAuth (Self Client) to get QuickML access tokens |
| `LLM_API_KEY` | Groq key for the fallback AI |
| `BUCKET_URL` | Catalyst Stratus bucket for screenshots (the Self Client then also needs `Stratus.fileop.CREATE`, `Stratus.fileop.READ` and `ZohoCatalyst.buckets.objects.DELETE`). Catalyst refuses names starting with `STRATUS_` |
| `BUCKET_TTL_DAYS` | Days screenshots are kept (default 90) |
| `CONDUIT_PROJECT_ID` | Catalyst project ID, so removing a project or `/sweep` deletes its screenshots right away |
| `ROUTE_BUDGET` | Seconds `/route` may take (default 20) |
| `CONDUIT_PUBLIC_URL` | The indexer's public URL, for the GitHub webhook (optional) |
| `REINDEX_DELAY` | Seconds to wait after the last push (default 120) |
| `DUP_THRESHOLD` | Duplicate similarity threshold (default 0.87) |

### Logging
Each `/route` writes one line: `CONDUIT {"event":"route", ...}` with the hits, files picked, blame authors per file, matches, timings and warnings. The GitHub token is never logged. Warnings also show on the ticket card as "Routing notes".

---

## 10. Indexing and chunking

### Full index

```mermaid
flowchart TD
    A["POST /index<br/>repo, namespace, token, ref"] --> B["Check secret, names, token"]
    B --> C["Background thread: worker()"]
    C --> D["Stream the GitHub archive (.tar.gz)<br/>to a temporary file"]
    D --> E["Read it one file at a time"]
    E --> F{"Code file?<br/>known extension,<br/>not in a skipped folder,<br/>not a lockfile,<br/>≤ 200 KB"}
    F -- no --> E
    F -- yes --> G["chunk_file(): 40-line chunks,<br/>8 lines overlap, ≤ 1500 chars,<br/>'File: path' prefix"]
    G --> H["Collect chunks"]
    H --> I{"500 collected?"}
    I -- yes --> J["Upload in batches of 50<br/>(Pinecone embeds them)"]
    J --> E
    I -- no --> E
    E -- "archive done" --> K["Upload the rest"]
    K --> L["Switch the active slot,<br/>clear the old slot"]
    L --> M["Flux: 'Indexing finished'"]
```

### The constants (`index_repo.py`)

| Constant | Value | Why |
|---|---|---|
| `CHUNK_LINES` | 40 | About one function per chunk |
| `CHUNK_OVERLAP` | 8 | Code that crosses a boundary appears whole somewhere |
| `CHUNK_MAX_CHARS` | 1500 | Roughly what the embedding model reads per chunk |
| `MAX_FILE_BYTES` | 200 000 | Skip generated or minified giants |
| `BATCH_SIZE` | 50 | Records per Pinecone upsert call |
| `UPLOAD_EVERY` | 500 | Upload while reading, so memory stays flat |
| `SKIP_DIRS` | `node_modules`, `.git`, `dist`, `build`, … | Not your code |
| `SKIP_FILES` | `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `poetry.lock` | Lockfiles |

### A chunk, concretely
A chunk record has:
- **id:** `sha1(path)[:12]` plus `-n`, for example `3f9a1c0b2d4e-2`. All chunks of one file share the same prefix, so a changed file's old chunks can be found and deleted by prefix.
- **text:** `File: src/cart/checkout.ts` then lines 33–72 of the file.
- **metadata:** the path and line range (`33-72`).

A 100-line file gives 3 chunks: lines 1–40, 33–72 and 65–100. Each step is 40 − 8 = 32 lines.

### Streaming
Big repositories don't fit in memory, so the archive is streamed to a temporary file and read with `tarfile` in stream mode (`r|gz`), one file at a time, uploading every 500 chunks. While it runs, `/status` shows "N chunks uploaded so far".

### Two slots: the index is never empty
Each project has two namespaces: `<ns>` and `<ns>--b`. `/route` always searches the **active** one (stored in the repo record). A full rebuild writes into the **other** one and switches only when it's complete, then clears the old one. So a rebuild never leaves bugs routing against a half-built index. That's why project names may not end in `--b`.

---

## 11. Routing: from a bug report to a person

```mermaid
flowchart TD
    A["POST /route<br/>title, description, severity, people"] --> B["1 Search: Pinecone top 8 chunks<br/>in the active slot"]
    B --> C{"Time left ≥ 6 s + 4 s?"}
    C -- yes --> D["2 AI triage<br/>QuickML, then Groq if needed"]
    C -- no --> E["Note: AI skipped,<br/>use search order"]
    D --> F["Ranked files, note,<br/>questions, where-confidence"]
    E --> F
    F --> G["3 CODEOWNERS<br/>(cached 10 min)"]
    G --> H["4 Blame top 3 files<br/>(GitHub GraphQL)"]
    H --> I["5 Score authors:<br/>lines × age × weight 3/2/1<br/>+ 10 × weight per declared owner"]
    I --> J["6 Map to Cliq users<br/>via people"]
    J --> K["7 Confidence per candidate<br/>min(where, who)"]
    K --> L["Top 5 candidates,<br/>files, note, questions, warnings"]
```

### 1. Search
The title and description are sent to Pinecone as one query against the project's active namespace. The 8 closest chunks come back with their paths and line ranges.

### 2. AI triage
The AI gets the report and the 8 snippets (900 characters each, numbered `[0]`–`[7]`) and must answer JSON only:
```json
{"ranked": [0, 2], "note": "...", "questions": [], "confidence": "medium", "confidence_reason": "..."}
```
- `ranked`: up to 3 snippet numbers, best first.
- `note`: at most two sentences naming the likely cause, using file names.
- `questions`: up to 3 short questions if the report lacks steps, expected vs actual, or the screen.
- `confidence`: high, medium or low that the cause is in those snippets, plus a short reason.

**QuickML first** (GLM-4.7-Flash on Catalyst, 12 s max), **Groq second** (`openai/gpt-oss-120b`, 10 s max). The answer is cleaned: code fences removed, the JSON object pulled out, "thinking" text stripped, snippet numbers in the note replaced with file names. If both fail, routing still works on search order, with a routing note.

**Is it AI or rules?** Both. The AI decides *where* the bug is (which files) and how sure it is. Everything after that, *who* wrote those files and the scores, is plain arithmetic on blame data. That keeps the person-choosing part explainable.

### 3. CODEOWNERS
The indexer fetches the first CODEOWNERS file it finds, parses rules like `/src/payments/ @alice`, and matches the picked files (last matching rule wins, like GitHub). Team owners (`@org/team`) are skipped. Cached 10 minutes per repo.

### 4. Blame
GitHub GraphQL `blame(path:)` on the top 3 files, on the project's branch. Each range has a start line, end line, the commit's author (GitHub login, name, email) and the date it was written (`authoredDate`).

### 5. Scoring
Each file has a weight by rank: **3, 2, 1**. For every author:

```
score = Σ (lines they wrote in the file × age factor × file weight)
      + Σ (10 × file weight) for each picked file they're a declared CODEOWNER of
```

Example (all lines recent): `checkout.ts` (weight 3): Adesh 30 lines, Ravi 10. `cart.ts` (weight 2): Ravi 20.
Adesh = 30 × 3 = 90. Ravi = 10 × 3 + 20 × 2 = 70. Adesh is first.

**Age factor: recent code counts more.** The person who changed a line last week is a better owner than someone who wrote it two years ago. Each line counts by the age of its commit: in full when new, **half every 90 days** (`RECENCY_HALF_LIFE_DAYS`), never below **0.2** (`RECENCY_FLOOR`).

| Age of the commit | Line counts as |
|---|---|
| This week | ≈ 1.0 |
| 3 months | 0.5 |
| 6 months | 0.25 |
| 7 months or more | 0.2 |

Example: in `checkout.ts`, Adesh wrote 30 lines two years ago and Ravi rewrote 15 lines last month. Adesh = 30 × 0.2 = 6, Ravi = 15 × 0.8 = 12, so Ravi comes first, though Adesh still has more lines.

The thin-evidence check (fewer than 5 lines caps the share at 50%) still counts real lines, so old code isn't mistaken for little code. Commits without a date count in full.

### 6. Mapping authors to people
An author is matched to a Cliq user through the `people` property, by GitHub login, by the login hidden in a `12345+login@users.noreply.github.com` email, or by commit email. Case is ignored. Unmatched authors stay on the list with their GitHub name, but can't be assigned. Up to 5 candidates (`MAX_CANDIDATES`) are returned.

### Time budget (`ROUTE_BUDGET`, 20 s)
`/bug` must answer in time, so `/route` has a deadline:

```mermaid
gantt
    title /route with a 20 s budget (example)
    dateFormat s
    axisFormat %S s
    section Search
    Pinecone search          :a1, 0, 2s
    section AI
    QuickML (≤ 12 s, keeps 6 s for blame) :a2, after a1, 9s
    section Blame
    CODEOWNERS + blame (3 to 12 s) :a3, after a2, 6s
```

- Search runs first.
- The AI gets the time left **minus 6 s** kept for blame (`BLAME_RESERVE`). Below 4 s (`MIN_AI_SECONDS`) it's skipped. The Groq fallback is skipped too if QuickML used up the time.
- Blame gets the rest: at least 3 s, at most 12.
- Every skip is reported as a routing note, and routing falls back to search order.

---

## 12. Confidence and the team-lead check

```mermaid
flowchart TD
    A["AI confidence (where)<br/>high 90 · medium 65 · low 35<br/>no AI: 65"] --> C
    B["Share of scored code (who)<br/>candidate score ÷ all scores<br/>capped at 50 if < 5 lines blamed"] --> C
    C["Candidate confidence =<br/>min(where, who)"] --> D{"First candidate's pct<br/>≥ minimum (default 60)?"}
    D -- yes --> E["Send to the developer"]
    D -- no --> F["Team lead gets<br/>'Who should own this?'<br/>meter + Where + Who + Assign…"]
    G["Nobody linked"] --> H["'Needs an owner' to the lead<br/>(or admins)"]
```

**Why the lower of the two?** Both have to be true: the bug must be in those files, and this person must have written them. If the AI is unsure about the files, it doesn't matter how much one person wrote of them.

**Examples** (minimum 60%):

| AI says | Blame | Where | Who | Confidence | Result |
|---|---|---|---|---|---|
| high | Adesh wrote 78% | 90 | 78 | **78** | Adesh gets it |
| low | Adesh wrote 100% | 35 | 100 | **35** | Lead decides |
| high | Adesh 55%, Ravi 45% | 90 | 55 | **55** | Lead decides (close call) |
| AI down | Adesh 80% | 65 | 80 | **65** | Adesh gets it |
| high | Adesh 3 of 3 lines | 90 | 50 (thin cap) | **50** | Lead decides |

- The indexer only *reports* confidence. The extension *decides*, using `routing.minconfidence`.
- The check happens only at first assignment (05, Route it anyway in 06, answered questions in 07, different bug in 08). **Not mine** and reminders move to the next candidate without checking again.
- Developers never see the meter. Leads see a 10-step meter like `▰▰▰▰▰▱▱▱▱▱ 55%`.
- Old tickets without `pct` count as 100%.

---

## 13. Duplicate detection

Every routed ticket is stored as text (title + description) in the namespace `tickets-<tenant>-<project>`, with its record id and ticket ID. A new report searches it:

1. Pinecone returns the 5 closest past tickets with a similarity score.
2. Matches at or above **0.87** (`DUP_THRESHOLD`) are kept, at most 3. With multilingual-e5-large, unrelated texts still score fairly high, so the threshold is high.
3. 05 keeps only matches whose tickets are still open.
4. If one is left: "Already reported?" with **Join that ticket** / **It's a different bug** (08).

When a ticket is closed or marked Won't fix, it is removed from this memory (`/tickets/remove`). `/sweep` clears it (`/tickets/clear`). The response also returns `best`, the closest score even below the threshold, to help tune it.

---

## 14. Automation: reminders and auto re-index

### Reminders

```mermaid
sequenceDiagram
    participant CR as Catalyst cron conduittick
    participant I as Indexer
    participant PC as Pinecone __registry
    participant H as Org's webhook handler (18)
    participant DB as Cliq databases
    actor D as Developer
    actor L as Team lead

    Note over I: Turning reminders on: 01 sends the org's<br/>incoming-webhook URL + token to /reminders/connect,<br/>stored encrypted in __registry
    CR->>I: GET /tick (X-Conduit-Secret), every 5 min
    I->>PC: Load orgs with reminders on
    loop each org
        I->>H: POST action=tick, with zapikey=token
        H->>DB: Read Open + Needs info tickets (paged)
        alt assigned, not reminded yet
            H->>D: Reminder card
        else assigned, already reminded
            H->>D: Moves to next candidate (new card)
        else unowned
            H->>L: One grouped message, reminder N of 3
        else waiting for the reporter
            H->>D: Reporter gets one reminder with Answer / Add screenshots
        end
        H->>I: POST /tick/report/<token>: checked, due, sent, problems
    end
```

- The **Catalyst cron** is the only timer (every 5 minutes, which also keeps the service awake). The indexer has no timer of its own.
- The webhook handler runs without a user, so every Cliq call in it (reading tickets, sending Flux messages) goes through the `conduitdata` connection. Without it, Cliq refuses silently.
- Cliq doesn't pass the handler's answer back, so the handler posts its own report to a one-time link the tick sends. The health page shows it, which is how a broken reminder chain is diagnosed without logs.
- An org whose token Cliq refuses as invalid on 12 ticks in a row (for example a deleted extension) is dropped from the list.
- Only orgs that turned reminders on are in the registry.
- A ticket is due when `now − changedat` ≥ its reminder hours. Every action (accept, forward, …) resets `changedat` and `reminders`.

### Auto re-index on push

```mermaid
sequenceDiagram
    actor Dev as Developer
    participant GH as GitHub
    participant I as Indexer
    participant PC as Pinecone

    Note over I,GH: On /index: store repo record in __repos,<br/>create a push webhook to /github/{key} with its own secret
    Dev->>GH: git push
    GH->>I: POST /github/{key} (X-Hub-Signature-256)
    I->>I: Check signature, branch, collect changed files
    Note over I: Wait until no push for 120 s (debounce)
    alt force push, 20+ commits or 300+ files
        I->>PC: Full rebuild into the other slot, then switch
    else normal push
        I->>PC: Delete chunks of removed/changed files (by id prefix)
        I->>GH: Fetch each added/modified file
        I->>PC: Upload their new chunks
    end
```

- **Key:** `sha256(tenant:namespace)[:24]`, so the URL doesn't reveal the project.
- **Security:** each webhook has its own random secret; pushes with a wrong signature are rejected. Other branches are ignored.
- **Needs** the token permission **Webhooks: Read and write**. Without it, `/index` still works and `auto_update` is reported off with the reason.
- **Limitation:** waiting pushes are kept in memory, so a restart during the 2-minute wait drops that update until the next push.

---

## 15. Multiple orgs and security

### Registration

```mermaid
sequenceDiagram
    actor A as First admin
    participant R as /repo (10)
    participant I as Indexer
    A->>R: /repo (first time)
    R->>I: POST /register (X-Conduit-Register: register key)
    I->>I: New tenant "o" + 9 random chars<br/>secret = cdt_{tenant}_{first 32 hex of HMAC(CONDUIT_SECRET, tenant)}
    I-->>R: secret
    R->>R: Save {url, secret} in property indexer
```

- Every later call sends `X-Conduit-Secret`. The indexer recomputes the HMAC to check it, so it needs no list of orgs, and one org can't forge another's secret without `CONDUIT_SECRET`.
- The tenant is then put in front of every namespace, so one org can never read another's code or tickets.
- Namespaces starting with `__` are refused, protecting `__registry` and `__repos`.

### What is protected and how

| Thing | Protection |
|---|---|
| Org secrets | HMAC-derived, compared in constant time |
| GitHub tokens | In the org's `services` property; on the indexer only inside encrypted `__repos` records; never logged |
| Webhook tokens for reminders | Encrypted in `__registry` |
| Encryption | HMAC-SHA256 keystream (counter mode) with a random nonce, plus a separate HMAC tag that's checked before decrypting |
| Push webhooks | Per-repo secret, `X-Hub-Signature-256` check |
| Who can do what | `/repo`, `/sweep` admin-only, and admins get no ticket powers; Assign by the team lead only; nobody gets a bug they reported; Close/Still broken reporter only; each button checks the clicker |
| Screenshots | In a private Stratus bucket, filed by a hash of the project; shown only through links signed with the indexer's secret; expire after 90 days |
| Emails entered | Must be active members of the org (Cliq Users API, exact match) |
| Keys in git | Never: placeholders `PASTE_APP_KEY`, `PASTE_REGISTER_KEY`; `tools/paste.py` fills them only into the clipboard |

---

## 16. Zoho Catalyst: what runs where

| Catalyst service | Used for |
|---|---|
| **AppSail** | Hosts the indexer: a managed platform for web apps. Stack Python 3.13, started with `python3 app.py`, development environment at `https://conduit-indexer-10137053285.development.catalystappsail.com` |
| **Cron** | `conduittick`, every 5 minutes, `GET /tick` with `X-Conduit-Secret`. Also keeps the development-environment indexer from sleeping |
| **QuickML** | Hosted LLM (GLM-4.7-Flash) for triage, called with a Zoho OAuth token from a Self Client refresh token |
| **Environment variables** | All secrets (see [section 9](#environment-variables-set-in-the-catalyst-console)) |
| **CLI** (`zcatalyst-cli`) | `catalyst deploy appsail` from GitHub Actions, with a token from `catalyst token:generate` and numeric project and org IDs |

---

## 17. Cards, ticket IDs and other details

### Card layout
Every handler that shows a ticket (05, 06, 07, 08, 09, 18) builds it with the same block (variables start with `tc`):
- **Text:** only the title and description, plus a one-line status like "Accepted by you".
- **Slides:** **Details** (Project with owner/repo, Severity, Reported by, Assigned to, Routing notes), **AI note**, **Likely files** (GitHub links), **Updates** (Reporter added, Also reported by, Screenshots), **Likely owners** table (Developer, GitHub, Cliq user; leads also see Share).
- Low-confidence lead cards add **Routing confidence** (meter, Where, Who) before the owners table.
- Reporters see only Project, Severity and Status.

### Ticket IDs
Project name in capitals plus a running number: `CANTEEN-1`, `CANTEEN-2`. The counter is in property `counters` and is never reset, not even by `/sweep`. Before using a number, 05 checks no ticket already has it (two reports at once) and moves on if one does. Old tickets keep `BUG-yyMMddHHmmss`.

### Details budget (990 characters)
The `details` field holds 990 characters. Wherever it's written (05, 07, 08, 17), the same fit block runs:
1. **Likely files** are always kept.
2. **AI note** up to 300.
3. **Updates** get at least 300; the oldest are dropped first.
4. The **description** gets the rest (at least 150), shortened with "…".

### Reading many tickets
Cliq's `getRecords` returns at most 100 records. Handlers 15, 17, 18, 19 and 23 read each status page by page (`limit` 100, `from_index` from the second page), keep each record once by id, and stop when a page is short or adds nothing new, up to 1000 per status. `/sweep` deletes the first 100 again and again until a status is empty, up to 2000.

### Bot name
The published bot's unique name is `flux`; the sandbox's is `conduitflux`. Handlers use `flux`, so Flux cards only work in the published copy.

---

## 18. Deluge: the language and its quirks

Deluge is Zoho's scripting language. A few things that look odd in the code:
- **Maps and lists:** `Map()`, `List()`, `.put()`, `.get()`, `.toMap()`, `.toList(",")`.
- **HTTP:** `invokeurl [ url: … type: POST parameters: … headers: … detailed: true ]` returns `responseCode` and `responseText`.
- **Cliq tasks:** `zoho.cliq.createRecord`, `updateRecord`, `getRecords`, `postToBot`, `postToChat`, `zoho.cliq.getExtensionProperties`.
- **`info x;`** writes to the log.

The editor in this account is strict, so the code avoids:
- apostrophes inside `//` comments,
- `invokeurl` in `conduitrepomenu` (uses `postUrl` instead),
- `ifnull` with mixed types, map literals mixing text, booleans and numbers, map literals with variable keys,
- `for each` over chained calls,
- reusing a loop variable elsewhere.

An error inside an `if … else if …` chain is reported at the chain's first line, which is why many handlers use separate `if` blocks that each end in `return`. `postToBot` returns null or a map without `code` on success.

---

## 19. Limits and known gaps

- The Users API lookup is hard-coded to `cliq.zoho.com`. Orgs on other data centres would need their own host.
- Waiting pushes live in memory, so a restart during the 2-minute wait drops that update until the next push.
- Ticket reads stop at 1000 per status; `/sweep` at 2000.
- Extension properties have size limits, so very large `people` maps or many projects could hit them (not addressed).
- The AI can be wrong; that's why there's a confidence check, routing notes, Not mine and the lead.
- Blame shows who *last changed* a line, not who designed it. CODEOWNERS helps with that, and the age factor makes long-untouched code count less.
- Flux cards fail in the sandbox because of the bot name.
- Handlers that run without a user (schedulers, the webhook handler) can't read extension settings, so the left-the-org check runs when a team lead opens Conduit stats (Desk → Stats). If nobody opens it, nobody is checked (05 still skips leavers when assigning).
- Stats start with bugs filed after the widget was added; older tickets have no stats record.
- Reminders depend entirely on the Catalyst cron. If it's disabled or limited to working hours, no reminders go out.
- Automatic routing can still send a bug to its own reporter when they wrote the code (manual Assign and Forward already refuse this).

---

## 20. Glossary

| Term | Meaning |
|---|---|
| Admin | A Conduit administrator: can use `/repo` and `/sweep` |
| Candidate | A possible owner returned by `/route`, with score, share and confidence |
| Chunk | 40 lines of one file, stored as one vector |
| Debounce | Waiting for things to go quiet before acting once |
| Embedding | A vector that represents the meaning of text |
| Flux | Conduit's bot |
| Indexer | The Python service on Catalyst AppSail |
| Namespace | A folder inside the Pinecone index |
| Slot | One of a project's two namespaces (`<ns>`, `<ns>--b`) |
| Tenant | An org on the shared indexer, like `o1a2b3c4d5` |
| Where / Who | The two parts of confidence: the files, and the person |
| Routing note | A warning from `/route`, shown on the ticket card |
| Draft | A ticket not routed yet |
| Merged | A duplicate that joined another ticket |

---

# Part III: Review and demo

## 21. Demo script

A 5-minute run-through for the published copy, with two people (a reporter and a developer who is linked):

1. **`/repo`**: show the Overview (Indexer Connected), the Repositories table with "Indexed (N chunks) · Auto".
2. **`/link`**: show the developer's GitHub link.
3. **`/bug`**, project `canteen`, severity High:
   - Title: `Favourite button does nothing on the menu page`
   - Description: `On the menu page, clicking the heart icon next to a dish does nothing. Expected it to turn red and the dish to appear under Favourites. Happens every time on Chrome.`
4. **Developer's Flux:** "New bug for you" with the AI note, likely files linked to GitHub, likely owners. Click **Accept**, then **Mark fixed**.
5. **Reporter's Flux:** "Please check", click **Close ticket**.
6. **Duplicate:** file the same bug again and show "Already reported?" → **Join that ticket**.
7. **Thin report:** `/bug` with title `App broken` and description `doesnt work`, show the questions.
8. **Lead view:** open **Desk → Overview**, then a "Who should own this?" card if one exists.
9. **Auto re-index:** push a commit, wait 2 minutes, run `/repo`: "updated 1 min ago".

## 22. Review questions and answers

### The idea

**Q: What problem does Conduit solve?**
Bug reports in chat get lost or land with whoever happens to be around. Conduit files each one as a ticket and sends it to the person who wrote the code involved, then chases it until it's fixed.

**Q: Why route by `git blame` and not by a fixed module-owner list?**
Ownership lists go stale. Blame is always current, needs no setup, and reflects who actually touched the code. CODEOWNERS is still used as a bonus when a team keeps one.

**Q: Who is the user?**
Three roles: reporters (anyone), developers (linked to GitHub), and team leads (one per project), plus admins who set it up.

### Architecture

**Q: Why is there a separate Python service?**
Deluge has no libraries, short time limits, and can't stream a repository or run vector search. The indexer does that work; the extension keeps the UI and the tickets.

**Q: Where are tickets stored? Why not in the indexer?**
In Cliq databases (`conduittickets`, `conduitroutes`) inside each org's Cliq. The indexer stays stateless about people, and an org's tickets never leave its Cliq account.

**Q: How does the extension talk to the indexer?**
HTTPS calls with the org's secret in `X-Conduit-Secret`. The indexer calls back into the extension through Cliq's incoming webhook handler (18) for reminders.

**Q: Why Pinecone?**
It's a hosted vector database with integrated embedding, so the indexer sends text and gets results without running its own model or vector math.

### Indexing and search

**Q: What is chunking, and why 40 lines with 8 overlap?**
Cutting files into small pieces so each vector means one thing. 40 lines is about a function; the 8-line overlap means code across a boundary appears whole in one chunk. Chunks are capped at 1500 characters for the embedding model.

**Q: What's an embedding?**
A list of 1024 numbers from multilingual-e5-large that represents the meaning of text. Similar meanings give nearby vectors, so search finds code by meaning, not exact words.

**Q: How do you handle a huge repository?**
The archive is streamed to a temporary file and read one file at a time, uploading every 500 chunks, so memory stays flat. Lockfiles, `node_modules`, build folders and files over 200 KB are skipped.

**Q: What happens when someone pushes code?**
GitHub calls `/github/<key>`. The indexer checks the signature and branch, waits 2 minutes for more pushes, then deletes and re-uploads only the changed files' chunks (found by the `sha1(path)` id prefix). Big or force pushes trigger a full rebuild.

**Q: During a rebuild, does routing break?**
No. Each project has two slots. The rebuild fills the inactive one and switches only when done.

### Routing and AI

**Q: Where exactly is AI used?**
Three things: semantic search (embeddings), ranking the found snippets and writing a note, and asking the reporter questions plus a confidence level. Choosing the person is arithmetic on blame.

**Q: Which AI models?**
Catalyst QuickML (GLM-4.7-Flash) first, Groq `openai/gpt-oss-120b` as fallback. If both fail, routing uses search order.

**Q: How is the owner scored?**
Lines each author last changed in the top 3 files, times an age factor (half every 90 days, at least 0.2), times file weight 3/2/1, plus 10 × weight per declared CODEOWNER. Top 5 candidates are kept.

**Q: Why does old code count less?**
People move on and code changes hands. Whoever touched a line recently knows it best today. Old lines still count a little (0.2), so the original author isn't ignored.

**Q: What is the two-part confidence?**
Where (AI: high 90, medium 65, low 35, no AI 65) and who (the candidate's share of the scored code, capped at 50 when under 5 lines). Confidence is the lower. Below the admin's minimum (default 60), the team lead decides.

**Q: Why the minimum and not the average?**
Both conditions must hold. A confident AI on code nobody clearly owns, or a clear owner of the wrong files, are both weak routes.

**Q: What if the AI hallucinates a file?**
It can only rank snippet numbers that search returned, so it can't invent paths. Notes are cleaned to use real file names.

**Q: How long does routing take?**
At most 20 seconds by design (`ROUTE_BUDGET`). Search first, the AI gets what's left minus 6 s for blame, blame gets 3 to 12 s. Anything skipped is reported as a routing note.

**Q: What if the developer isn't linked?**
They show on the owners table by GitHub name, but the ticket goes to the lead as "Needs an owner".

### Workflow

**Q: What does Not mine do?**
Adds the developer to `declined` and sends the ticket to the next candidate, with no confidence check, or to the lead when nobody is left.

**Q: How do you stop duplicates?**
Past tickets are stored as vectors per project. A new report with similarity ≥ 0.87 to an open ticket asks the reporter to join it or file separately.

**Q: How do reminders work?**
Catalyst cron calls `/tick` every 5 minutes (which also keeps the indexer awake); the indexer calls each org's incoming webhook handler; that handler reads open tickets and reminds or moves them. Every bug waits the interval set in Settings, whatever its severity.

**Q: Why are unowned reminders grouped and capped at 3?**
A lead with seven unowned bugs got seven messages. Now they get one list per check, and each bug at most 3 times. After that it stays in Desk → Needs an owner.

**Q: What stops someone clicking a button twice?**
Every button checks the ticket's current state first and replies "You already…". Sweep cards use a one-time id.

**Q: Why do updates go to Flux and not the channel?**
To avoid noise in team channels and keep a private trail per person. Report as bug still posts one "Tracked as" reply under the original message.

### Statistics

**Q: How do you measure whether routing works?**
Every ticket records who Conduit sent it to first. "Routed right first time" is the share of directly routed bugs that this first person accepted with no Not mine, Forward or reminder move. The widget compares it with the previous period, so you can see whether routing improves.

**Q: Who sees the statistics?**
Team leads, for their own projects, including routing accuracy. Admins only set Conduit up, so they see no ticket statistics.

**Q: How do you know who is on a team?**
Admins add members per project in `/repo → Teams`. Members only decide whose numbers a lead sees; routing still follows the code.

**Q: How does Conduit notice someone left the company?**
Once a day it asks Cliq's Users API whether each linked developer is still an active member. Only a clean answer counts, and only two misses on different days unlink someone. Admins are told and can restore them.

### Multi-org and security

**Q: How do multiple orgs share one indexer safely?**
Each org gets a tenant id and a secret `cdt_<tenant>_<HMAC>`. Every namespace is prefixed with the tenant, and `__` namespaces are refused.

**Q: Where are GitHub tokens kept?**
In the org's extension property `services`, and on the indexer only encrypted inside `__repos`. They're never logged.

**Q: How do you know a push really came from GitHub?**
Each webhook has its own secret, and the `X-Hub-Signature-256` HMAC is checked.

**Q: Can anyone become admin?**
Only the first person to run `/repo`. After that, admins add other admins in Settings, and only org members can be added.

### Engineering

**Q: How is the indexer deployed?**
Pushing to `main` runs a GitHub Actions workflow: build the libraries for Python 3.13, run 200 unit tests and a smoke test, deploy with the Catalyst CLI, and check the live health endpoint. A failure stops the deploy.

**Q: How did you test it without hitting real services?**
The tests fake Pinecone, GitHub, Cliq and the AI, and block the network. Mutation testing (deliberately breaking code) was used to check the tests catch real bugs.

**Q: How are the Deluge handlers deployed?**
They're pasted into the Cliq extension editor and published. `tools/paste.py` copies changed handlers to the clipboard one at a time and fills in the keys that stay out of git.

**Q: What would you improve next?**
Per-data-centre Users API host, persisting waiting pushes, moving large settings out of extension properties, and more languages for code search tuning.

---

## For developers of Conduit

The Deluge source lives in `handlers/`, numbered to match the component table in `CLAUDE.md`. The filename says which component each file is pasted into:

| Folder | Files |
|---|---|
| `functions/` | 01–09, 20, 21, 24 |
| `commands/` | 10 `/repo`, 11 `/bug`, 12 `/link`, 19 `/sweep` |
| `message-actions/` | 13 Report as bug |
| `widgets/` | 14, 15 Desk |
| `bot/` | 17 Flux |
| `incoming-webhook/` | 18 |

**Pasting into Cliq.** `python3 tools/paste.py` copies each handler that changed since your last publish to the clipboard, with the three keys filled in, and tells you which component it goes into: open it in Cliq, Ctrl+A, Ctrl+V, Save, press Enter. Use `--all` for every handler, `--list` to see what changed, or give numbers (`python3 tools/paste.py 05 06`). The keys are asked for once and kept in `.conduit-secrets`, which is git-ignored. It remembers what you published in `.conduit-published` (file hashes) and clears the clipboard at the end. Needs `xclip` (`sudo apt install xclip`), or `wl-clipboard` on Wayland.

**Placeholders.** Fill these in inside Cliq after pasting (or let `paste.py` do it). Never commit the real values.
- `01` line 260: `PASTE_APP_KEY` (Marketplace incoming-webhook app key)
- `10` line 86: `PASTE_REGISTER_KEY`
- `17` line 4: `PASTE_APP_KEY` (extension app key)

The extension also needs the `conduittickets` and `conduitroutes` databases, and the `conduitcliq`, `conduitdata` and `conduitmsg` connections ([section 8](#8-where-data-lives)). Components must be created inside the extension, or calls fail with "getProperties not allowed without connection".

### Indexer and automatic deploys
The Python indexer lives in `indexer/`. Its Python libraries are not committed; they are installed at deploy time from `indexer/requirements.txt`.

```mermaid
flowchart LR
    P["Push to main<br/>(indexer/ changed)"] --> B["Build: pip install for<br/>Python 3.13, manylinux"]
    B --> T["Unit tests<br/>(169, offline)"]
    T --> S["Smoke test"]
    S --> C["Check settings<br/>(numeric project/org IDs)"]
    C --> D["catalyst deploy appsail"]
    D --> L["Live check:<br/>GET / says ok"]
    T -. "fail" .-> X["Stop: nothing deployed"]
    S -. "fail" .-> X
```

Every push to `main` that changes `indexer/` runs [`.github/workflows/deploy-indexer.yml`](.github/workflows/deploy-indexer.yml). The workflow:
1. installs the libraries for Python 3.13 (the AppSail stack) next to the code. If you change the AppSail Python version in Catalyst, change `PYTHON_VERSION` in the workflow to match,
2. runs the unit tests in `indexer/tests/` (routing, time budget, duplicate detection, org secrets and separation, reminders, chunking, streaming, auto re-index; all offline, with fakes for Pinecone, GitHub and the AI), then `indexer/ci/smoke_test.py`, which checks the app imports and that `/`, `/privacy`, `/terms` and `/flux.png` answer. If anything fails, nothing is deployed,
3. deploys to Catalyst AppSail (development environment) with `catalyst deploy appsail`,
4. checks that the live service reports `"ok": true`.

You can also start it by hand: **Actions → Deploy indexer → Run workflow**.

To run the tests on your own computer, from `indexer/` with the libraries installed (`pip install -r requirements.txt`): `python -m unittest discover -s tests`, or one file with `python tests/test_router.py`. Add a test with every indexer change.

**One-time setup** in GitHub → Settings → Secrets and variables → Actions:

| Name | Kind | Value |
|---|---|---|
| `CATALYST_TOKEN` | Secret | Run `catalyst login`, then `catalyst token:generate` on your computer |
| `CATALYST_PROJECT` | Variable (or secret) | The numeric project ID from `catalyst project:list`. Copy it from the terminal; it is 18 digits and easy to mistype |
| `CATALYST_ORG` | Variable (or secret) | The numeric org ID |
| `CATALYST_APPSAIL_NAME` | Variable | The AppSail service's exact name, if it isn't `conduit-indexer` |
| `CATALYST_DC` | Variable | Only if not `us` (`eu`, `in`, `au`) |
| `INDEXER_URL` | Variable | Only if the indexer URL changes |

The indexer's own environment variables (`CONDUIT_SECRET`, `PINECONE_API_KEY` and the rest) stay in the Catalyst console. The workflow doesn't touch them.
