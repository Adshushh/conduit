# Conduit

Conduit is a Zoho Cliq extension that sends each bug report to the developer who wrote the broken code. Its bot is **Flux**.

When someone reports a bug, Conduit searches the project's code for the files behind it, runs `git blame` on them, and sends the ticket to the developer whose lines are most involved. If nobody matches, the ticket goes to the project's team lead.

This guide has three parts:

1. [Org admin: setting Conduit up](#1-org-admin-setting-conduit-up)
2. [Team lead: running your project's tickets](#2-team-lead-running-your-projects-tickets)
3. [Employees: reporting and fixing bugs](#3-employees-reporting-and-fixing-bugs)

For people building the extension itself, see [For developers of Conduit](#for-developers-of-conduit) at the end.

---

## 1. Org admin: setting Conduit up

### Before you start
- You need permission to install extensions in your Cliq organization.
- For each project, you need a **GitHub access token** for the repository: a fine-grained token with **Contents: Read-only** and **Webhooks: Read and write** (the second one lets Conduit re-index automatically after every push).
- Decide who the **team lead** is for each project. Every project must have one, and they must be a member of your Cliq organization.

### Step 1: Install Conduit
1. Install **Conduit** from the Zoho Marketplace into your Cliq organization.
2. When Cliq asks you to authorize the extension's connections, approve all of them:
   - `conduitcliq`: checks that the people you add are members of your organization.
   - `conduitdata`: lets reminders and the daily digest read tickets.
   - `conduitmsg`: lets Flux update its cards.
3. Open a chat with the **Flux** bot once, so you receive its messages.

### Step 2: Run `/repo`
Type `/repo` in any chat.

- **The first person to run `/repo` becomes a Conduit administrator.** Make sure that's you.
- On this first run, Conduit registers your organization with the hosted Conduit service. Your org gets its own secret, so your code and tickets are kept separate from every other org.
- The card shows an overview. Check that **Indexer** says **Connected**. If it says *Not connected* or *Not reachable*, see [Troubleshooting](#troubleshooting).

Only administrators can use `/repo` and `/sweep`.

### Step 3: Add administrators (optional)
In `/repo`, click **Settings**:
- **Add administrators:** pick colleagues from your organization.
- **Remove an administrator:** choose one to remove.
- **Reminder interval (hours):** how long a ticket can sit untouched before Conduit sends a reminder. The default is 4 hours.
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

Conduit checks the token, the repository and the branch with GitHub, saves the project, and starts **indexing** the code. It also sets up **auto re-index**: after every push to the branch, only the changed files are indexed again. For this the token needs **Webhooks: Read and write** as well; without it the card says *Auto re-index: Off*, and you can use **Edit repo** to rebuild by hand. Indexing can take a few minutes on a large repository. Run `/repo` again to see the progress in the **Index** column: *Indexing…* turns into *Indexed (N chunks)*, with *· Auto, updated 5 min ago* once pushes start updating it.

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

With reminders on, Conduit checks open tickets every 30 minutes. How long a bug can wait depends on its severity: **Blocker** 1 hour, **High** 2 hours, **Medium** the interval in Settings, **Low** twice that.
- If a developer hasn't acted on a ticket within the reminder interval, Flux reminds them. If they stay silent after the reminder, the ticket moves to the next most likely developer.
- If a ticket has no owner, the team lead gets **one** reminder message per check listing every unowned bug that's due, up to 3 reminders per bug. After that, it only appears in the daily digest.

You can turn reminders off again from the same button.

### Day-to-day admin tasks
| Task | How |
|---|---|
| Change a project's branch or token | `/repo` → **Edit repo**. Leave the branch or token blank to keep the current one. The index is rebuilt in the background, and bugs keep routing with the old one until it's ready. |
| Change a project's team lead | `/repo` → **Team leads** |
| Remove a project | `/repo` → **Remove repo**. This also deletes its code index and duplicate-detection memory. |
| See or change developer links | `/link` |
| Delete data in bulk | `/sweep`: tick what to delete (tickets, repositories, developer links, other administrators), click **Continue**, then confirm with **Sweep now**. Repositories can only be swept together with their tickets. **This cannot be undone.** |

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
- **"Needs an owner" cards in Flux.** These are bugs where no linked developer matched, or where every developer declined. Each card has these buttons:
  - **Accept:** take it yourself.
  - **Forward:** pick a member of your organization to own it, and add a note if you like.
  - **Need info:** ask the reporter a question. Flux passes the answer back.
  - **Won't fix:** close it with a reason, which the reporter sees.
- **Reminders** (if your admin turned them on): Flux reminds you about unowned tickets every interval until someone owns them.
- **Blocker alerts:** when a Blocker goes straight to a developer, you get a 🚨 message too, so you know it's being handled.
- **A daily digest:** every weekday morning at 9:30 (Asia/Kolkata time), Flux sends you a summary of your projects' open tickets. If nothing is open, you get no message.

### "Who should own this?" cards
When Conduit isn't confident enough about who should fix a bug, it asks you instead of guessing. The card shows:
- **Routing confidence**, for example `▰▰▱▱▱ 41% (minimum 60%)`.
- **Where:** how sure the AI is that the bug is in the files it found, and why.
- **Who:** the developers who wrote that code, with their share of it.

Buttons: **Assign to** (one per likely owner), **Forward**, **Need info**, **Won't fix**. The developer you pick gets the bug as usual. Developers never see the confidence.

#### How confidence works
Conduit answers two questions:
1. **Where is the bug?** The AI reads the report and the code it found and says how sure it is: high (90%), medium (65%) or low (35%). If the AI is unavailable, Conduit uses 65%.
2. **Who wrote that code?** Each developer's share of the matched lines, from `git blame`. If the repository has a `CODEOWNERS` file, the declared owners of the matched files get extra weight. With fewer than 5 matched lines in total, shares are capped at 50%.

A developer's confidence is the **lower** of the two. Below the minimum set in `/repo → Settings`, the bug comes to you. If a developer later clicks **Not mine**, the bug moves to the next person on the list without asking you again.

### The My tickets widget
Open **My tickets** from the Cliq sidebar. As a team lead you see four tabs:
- **Overview:** your projects' tickets at a glance, including finished ones.
- **Needs an owner:** tickets waiting for you to assign them.
- **Assigned to me** and **Reported by me:** the same tabs everyone has.

Click **Open in Flux** on any ticket to get its card with the buttons that fit your role.

### Tips
- Ask your developers to `/link` their GitHub accounts. The more people are linked, the fewer tickets land on you.
- When a ticket keeps bouncing between people, **Forward** it to the right person yourself.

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
- **Use the widget:** click **Report a bug** in the **My tickets** widget.

**What happens next:**
- You get a **Bug reported** card in your Flux chat with the ticket ID. All updates arrive in Flux, never in the channel where you reported it.
- **If your report is thin,** Flux asks a few questions. Click **Answer** to reply, or **Route it anyway** to send it without answering.
- **If someone already reported the same bug,** you get an **Already reported?** card. Click **Join that ticket** to follow the existing one, or **It's a different bug** to file yours separately.
- **To add screenshots,** click **Add screenshots** on your card, or just send the images to Flux. They are attached to your open report and forwarded to whoever is handling it.
- **When a developer marks it fixed,** Flux asks you to check. Click **Close ticket** if it works, or **Still broken** if it doesn't. Only the reporter can do this.

### Receiving bugs as a developer
**Link your GitHub account first:** type `/link your-github-username`. An admin approves it, and Flux lets you know. Type `/link` to see your links, and `/link remove username` to remove one.

When a bug in your code comes in, Flux sends you a **New bug for you** card. It shows the report and who worked on the code. Its buttons are:

| Button | What it does |
|---|---|
| **Accept** | Takes the ticket. It becomes *In progress* and the reporter is told. |
| **Not mine** | Passes the ticket to the next most likely developer, or to the team lead if nobody is left. |
| **Forward** | Hands the ticket to a specific colleague, with an optional comment. |
| **Need info** | Asks the reporter a question through Flux. |
| **Won't fix** | Closes the ticket with a reason, which the reporter sees. |

After you accept a ticket, you get two buttons:
- **Mark fixed:** use this when the fix is in. The reporter is asked to confirm.
- **Need info:** ask the reporter something.

If the reporter clicks **Still broken**, the ticket comes back to you.

**Reminders:** if you don't act on a ticket within the reminder interval, Flux reminds you once. If you stay silent after that, the ticket moves to the next developer.

**My tickets widget:** the **Assigned to me** tab lists your open tickets, and **Reported by me** lists the bugs you filed.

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

## For developers of Conduit

The Deluge source lives in `handlers/`, numbered to match the component table in `CLAUDE.md`. The filename says which component each file is pasted into:

| Folder | Files |
|---|---|
| `functions/` | 01–09, 20, 21 |
| `commands/` | 10 `/repo`, 11 `/bug`, 12 `/link`, 19 `/sweep` |
| `message-actions/` | 13 Report as bug |
| `widgets/` | 14, 15 My tickets |
| `schedulers/` | 16 `conduitdigest` |
| `bot/` | 17 Flux |
| `incoming-webhook/` | 18 |

**Pasting into Cliq.** `python3 tools/paste.py` copies each handler that changed since your last publish to the clipboard, with the three keys filled in, and tells you which component it goes into: open it in Cliq, Ctrl+A, Ctrl+V, Save, press Enter. Use `--all` for every handler, `--list` to see what changed, or give numbers (`python3 tools/paste.py 05 06`). The keys are asked for once and kept in `.conduit-secrets`, which is git-ignored. Needs `xclip` (`sudo apt install xclip`), or `wl-clipboard` on Wayland.

**Placeholders.** Fill these in inside Cliq after pasting. Never commit the real values.
- `01` line 260: `PASTE_APP_KEY` (Marketplace incoming-webhook app key)
- `10` line 86: `PASTE_REGISTER_KEY`
- `17` line 4: `PASTE_APP_KEY` (extension app key)

The extension also needs the `conduittickets` and `conduitroutes` databases, and the `conduitcliq`, `conduitdata` and `conduitmsg` connections. `CLAUDE.md` lists their fields and scopes. The published bot's unique name is `flux`. In the sandbox it's `conduitflux`, so Flux cards fail in the sandbox.

### Indexer and automatic deploys
The Python indexer lives in `indexer/`. Its Python libraries are not committed; they are installed at deploy time from `indexer/requirements.txt`.

Every push to `main` that changes `indexer/` runs [`.github/workflows/deploy-indexer.yml`](.github/workflows/deploy-indexer.yml). The workflow:
1. installs the libraries for Python 3.13 (the AppSail stack) next to the code. If you change the AppSail Python version in Catalyst, change `PYTHON_VERSION` in the workflow to match,
2. runs the unit tests in `indexer/tests/` (routing, duplicate detection, org secrets and separation, reminders, chunking; all offline, with fakes for Pinecone, GitHub and the AI), then `indexer/ci/smoke_test.py`, which checks the app imports and that `/`, `/privacy`, `/terms` and `/flux.png` answer. If anything fails, nothing is deployed,
3. deploys to Catalyst AppSail (development environment) with `catalyst deploy appsail`,
4. checks that the live service reports `"ok": true`.

You can also start it by hand: **Actions → Deploy indexer → Run workflow**.

To run the tests on your own computer, from `indexer/` with the libraries installed (`pip install -r requirements.txt`): `python -m unittest discover -s tests`, or one file with `python tests/test_router.py`.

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
