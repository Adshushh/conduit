# Conduit

Zoho Cliq extension (Cliqtrix) that routes bug reports to the developer who wrote the broken code. Bot: **Flux**.

- `handlers/` — the 21 Deluge handlers, numbered to match the component table in `CLAUDE.md`. Paste each file into the component named in its filename.
  - `functions/` (01–09, 20, 21), `commands/` (10, 11, 12, 19), `message-actions/` (13), `widgets/` (14, 15), `schedulers/` (16), `bot/` (17), `incoming-webhook/` (18)
- `CLAUDE.md` — architecture, product rules and Deluge editor quirks.

Placeholders to fill in Cliq after pasting (never commit the real values):
- `01` line 223: `PASTE_APP_KEY` (Marketplace incoming-webhook app key)
- `10` line 88: `PASTE_REGISTER_KEY`
- `17` line 8: `PASTE_APP_KEY` (extension app key)

The Python indexer (Catalyst AppSail) is not in this repo yet.
