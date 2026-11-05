# Conduit test bed

Two test repos hold Conduit's own code with a staged history (15 Oct – 4 Nov 2026), so that each routing rule can be seen in Cliq. The code in them is identical to this repo; only the authors and dates are planned.

| Project name in Conduit | Repo | Code | Team lead |
|---|---|---|---|
| `handlers` | `Adshushh/conduit-testrepo1` | Deluge handlers | Adesh |
| `indexer` | `Adshushh/conduit-testrepo2` | Python indexer | Harshath |

Both repos also have a `develop` branch where one file was built in parallel by someone else, then `main` was merged in. Every commit is a real change: later authors add whole statements or blocks, bots only trim whitespace or bump versions.

## People in the history

| Name in git | GitHub | How Conduit should treat them |
|---|---|---|
| Adesh | `Adshushh` | Link with `/link Adshushh` |
| adshushh | same account, lower case | Same person as Adesh (casing test) |
| Adesh P `adesh@conduit-test.dev` | none | Only matched after `/link adesh@conduit-test.dev <Adesh's Cliq email>` |
| Harshath | `harshathkh` | Link with `/link harshathkh` |
| HarshathKH | same account, other casing | Same person as Harshath |
| Harshath K `harshath@conduit-test.dev` | none | Only matched after `/link harshath@conduit-test.dev <Harshath's Cliq email>` |
| Conduit | `conduitcliq` | Link with `/link conduitcliq` from the Conduit Cliq account |
| Intern `intern@example.com` | none | Never link: tests unlinked authors |
| dependabot[bot], github-actions[bot] | bots | Always ignored |

## Setup (once)
1. `/repo` → **Add repo** twice:
   - `handlers`, repository `Adshushh/conduit-testrepo1`, branch blank, team lead Adesh.
   - `indexer`, repository `Adshushh/conduit-testrepo2`, branch blank, team lead Harshath.

   The token needs access to both repos (Contents: Read, Webhooks: Read and write). Wait until `/repo` shows both as *Indexed*.
2. Links: Adesh `/link Adshushh`, Harshath `/link harshathkh`, the Conduit account `/link conduitcliq`. An admin approves. Do **not** link the two `@conduit-test.dev` emails yet, and never link Intern.
3. `/repo` → **Teams** → add Adesh, Harshath and the Conduit account as members of both projects.
4. `/repo` → **Settings**: minimum routing confidence **60**.

## How to read the results
Conduit first picks the files (search, then AI), then blames the matched lines. The expected owner below assumes the expected file is in **Likely files** on the card. If the AI picked a different file, routing follows that file instead, which is not a Conduit bug; note it and move on.

"Lead decides" means the lead gets **Who should own this?** (confidence below 60).

## Project `handlers` (lead: Adesh)

| # | Case | File | Project / Severity | Title | Description | Expected |
|---|---|---|---|---|---|---|
| H1 | Clear owner | 06 ticket buttons | handlers / High | Accept button does nothing on a new bug card | Clicking Accept on a "New bug for you" card in Flux does nothing. The ticket stays Open and the reporter is not told it was accepted. | **Adesh**, sent directly |
| H2 | 50/50 close call | 01 /repo buttons | handlers / Medium | Teams button on /repo shows the wrong card | In /repo, clicking Teams says "No repositories connected" even though a project exists, and Add members never opens. | **Lead decides** between Adesh and Conduit (about 50% each) |
| H3 | Three-way split | 07 forms | handlers / Medium | Saving Settings ignores the new reminder interval | In /repo → Settings I change the reminder interval to 2 hours and save. The form closes but reminders still use 4 hours. | **Lead decides**. Three candidates (Adesh, Harshath, Conduit about a third each). Use it for the Not mine chain below. |
| H4 | Recency | 05 bug submit | handlers / High | Bugs skip the minimum confidence check | Bugs go straight to a developer even when the routing confidence is below the minimum set in Settings. | **Adesh** first (recent rework), Harshath second (older code) |
| H5 | Older code still counts | 08 duplicate card | handlers / Medium | Join that ticket does not add me as a follower | On the Already reported? card I click Join that ticket. I never get updates about the original ticket. | **Conduit** (about 70%), Harshath second |
| H6 | Thin evidence | shared/flux-constants | handlers / Low | Flux icon setting is ignored | The fluxIcon value in the shared Flux constants is not used; messages posted in channels show the default bot picture. | Only if the tiny file is the **only** one picked: **lead decides** (under 5 lines blamed, share capped at 50%). Usually other files are picked too and it routes normally, so this case may not show. |
| H7 | CODEOWNERS bonus | 24 stats | handlers / Medium | Stats card shows nothing for 30 days | Clicking 30 days on the Conduit stats card leaves the card empty. 7 days works. | **Harshath** (wrote it); **Adesh** also listed as likely owner with no lines (CODEOWNERS) |
| H8 | Unlinked author | 13 Report as bug | handlers / Low | Report as bug cuts the title too short | Using Report as bug on a long message, the title is cut after a few words instead of the first sentence. | **Needs an owner** → lead (Intern is not linked) |
| H9 | Commit email | 17 Flux bot | handlers / Medium | Screenshots sent to Flux are not attached | I send a screenshot to Flux while my report is open. Flux does not attach it or forward it. | Before linking: **Needs an owner**. Then `/link harshath@conduit-test.dev <Harshath's Cliq email>` and file it again: **Harshath** |
| H10 | Bot commits ignored | 14 Desk tabs | handlers / Low | Desk does not show Needs an owner for team leads | As a team lead I only see Assigned to me and Reported by me in Desk. | **Harshath** only (github-actions edits ignored) |
| H11 | Same person, two spellings | 02 add repo | handlers / Medium | Add repo accepts a branch that does not exist | Adding a repository with a misspelled branch name succeeds and indexing fails later. | **Adesh** as one candidate (not "Adesh" and "adshushh") |
| H12 | Renamed file | 09 widget buttons | handlers / Medium | Open in Flux from Desk sends nothing | In Desk I click Open in Flux on a ticket. The banner says sent, but no card arrives. | **Harshath** (wrote it before the rename) |
| H13 | CODEOWNERS on a folder | 19 /sweep | handlers / Low | /sweep Continue does nothing | In /sweep I tick Tickets and click Continue. Nothing happens. | **Adesh** (wrote it); **Conduit** also listed (CODEOWNERS for commands) |
| H14 | Recent edits in old file | 18 reminders | handlers / Medium | Unowned bug reminders are not grouped | The team lead gets one reminder message per unowned bug instead of one grouped message. | **Adesh** first, Conduit second |
| H15 | Skipped files | (any) | — | — | Check H1's card: **Likely files** must never show `node_modules/…` or `generated/handlers-bundle.dg`. | Skipped folders and the 330 KB generated bundle are not indexed |
| H16 | Other branch | 06 on `develop` | handlers / High | Accept button does nothing on a new bug card | Same as H1, after `/repo` → **Edit repo** → `handlers` → branch `develop`. | **Harshath** (built it on develop). Switch the branch back to blank afterwards. |

## Project `indexer` (lead: Harshath)

| # | Case | File | Project / Severity | Title | Description | Expected |
|---|---|---|---|---|---|---|
| I1 | Clear owner | quickml.py | indexer / Medium | AI note shows the model's thinking text | The AI note on tickets sometimes starts with the model's reasoning instead of the short note. | **Conduit**, directly |
| I2 | CODEOWNERS on a file | repos.py | indexer / Medium | Pushes to other branches trigger a re-index | Pushing to a feature branch re-indexes the project even though it tracks main. | **Adesh** (wrote it); **Conduit** also listed (CODEOWNERS) |
| I3 | Three-way split | app.py | indexer / Medium | Status says not indexed while indexing runs | /repo shows "Not indexed" for a project whose indexing started a minute ago. | **Lead decides** (three candidates) |
| I4 | Recency | router.py | indexer / High | Routing takes longer than 20 seconds | Filing a bug sometimes times out; routing goes past the 20 second budget. | **Harshath** first (recent rework), Adesh second |
| I5 | 50/50 close call | tickets.py | indexer / Medium | Duplicate check matches unrelated bugs | A new bug about login got the Already reported? card for an unrelated payments bug. | **Lead decides** between Harshath and Conduit |
| I6 | Mostly one owner | index_repo.py | indexer / Low | Indexing skips .vue files | Bugs in our Vue components are never routed; the files seem to be missing from the index. | **Conduit**, Adesh second |
| I7 | Same person, two spellings | registry.py | indexer / Medium | Reminder registry cannot be decrypted after restart | After the indexer restarts, reminders stop and the logs say the registry could not be read. | **Harshath** as one candidate, Adesh second |
| I8 | Thin evidence | version.py | indexer / Low | Health page shows the wrong indexer version | The indexer health page reports version 14 although we deployed a newer build. | Same caveat as H6: **lead decides** only if `version.py` is the only file picked. |
| I9 | Unlinked author, team owner ignored | ci/smoke_test.py | indexer / Low | Smoke test passes even when the privacy page is down | The deploy smoke test passed while /privacy returned an error. | **Needs an owner** → lead. `@Adshushh/devops` must **not** appear (team owners are ignored). |
| I10 | Commit email + CODEOWNERS only | tests/test_router.py | indexer / Low | Router tests do not cover thin evidence | The router tests never check the 50% cap for fewer than 5 blamed lines. | Before linking: **Harshath** via CODEOWNERS (no blamed lines). Then `/link adesh@conduit-test.dev <Adesh's Cliq email>` and file again: **Adesh** first |
| I11 | Bot commits ignored | tests/support.py | indexer / Low | Test helpers leave the network open | A test reached the real GitHub API because the network block in the test helpers did not apply. | **Harshath** only |
| I12 | Other branch | tickets.py on `develop` | indexer / Medium | Duplicate check matches unrelated bugs | Same as I5, after Edit repo → branch `develop`. | **Conduit** (built it on develop) |
| I13 | Skipped files | (any) | — | — | Check I4's card: Likely files must never show `venv/…` or `fixtures/blame_snapshot.py`. | Not indexed |

## Flow tests
| # | What | How | Expected |
|---|---|---|---|
| F1 | Not mine chain | On H3, the lead clicks **Assign** for one candidate. That person clicks **Not mine**, then the next one too. | Moves to the next candidate each time, then back to the lead as Needs an owner |
| F2 | Duplicate | File H1 again, word for word. | **Already reported?** card. Join that ticket → Merged, reporter added as follower |
| F3 | Similar but different | Title `Accept button is slow on ticket cards`, description `Accept works but takes about ten seconds before the card updates.` | **No** duplicate card (different bug) |
| F4 | Thin report | Title `Desk broken`, description `doesnt work`, project handlers, Low. | Questions to the reporter; **Route it anyway** routes it |
| F5 | Blocker | File H1 with severity **Blocker**. | Goes to Adesh, and the lead gets a 🚨 alert. Reminder after 1 hour if not accepted |
| F6 | Forward, Need info, Won't fix | On any ticket, try each button. | Forward needs an org member; Need info goes to the reporter; Won't fix needs a reason. A second click says it was already done |
| F7 | Stats per lead | Harshath (lead of indexer only, not admin) opens Desk → Stats → 7 days. | Only the `indexer` project, no Routing section |
| F8 | Auto re-index | Ask Claude to push a change to testrepo1 where the Conduit account reworks `06`. Wait 2–3 minutes, file H1 again. | Now goes to **Conduit** |
| F9 | Reminders | `/repo` → Reminders → Turn on. Leave a High bug unaccepted for 2 hours. | Reminder card, then moves to the next candidate |
