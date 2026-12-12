# Bill's Desserts — Kitchen Reference

Mobile-first, static operational specification binder for pastry and line chefs, built directly on top of `deliverables/bills_desserts_database.json` (read-only, zero backend, offline-capable PWA).

## Features

- **Dessert Library (`#/`)** — Searchable hairline list of all 55 dessert records (46 active spec sheets shown by default; 9 archived PDF/name-only records toggleable), filterable by Menu, confirmed *Free from* allergens, and confirmed *Dietary* suitability, with search fallback to the 29-item non-dessert appendix.
- **Dessert Pages (`#/dessert/:id`)** — AAA-contrast Allergen Checker band, interactive ticket option switcher for multi-flavour dishes, side-by-side variant diff against parent specs, two-column verbatim ingredients table with `See batch` drawer triggers and unresolved-reference warnings, serif-numbered method steps with Lucide cue icons and inline tap-to-start timers, presentation `<dl>`, session Final Check, audit warnings, quarantined AI training notes, and zoomable spec-sheet photographs.
- **Batch & How-To Sheets (`#/batches`, `#/batch/:id`, and Slide-Over Drawer)** — All 37 component cards (including interactive `1X / 2X / 4X / 6X` scaling tables and nested sub-batch drawer navigation without leaving the dessert page).
- **Head-Chef Questions (`#/questions`)** — All 15 open confirmations (`HC-01`–`HC-15`) and 9 unresolved batch references linked to affected records.
- **Training & Glossary (`#/training`)** — Interactive 20-question / 40-mark New Starter Assessment (lazy-loading the answer key only when checking answers) and the 14-term spec-sheet glossary.
- **Kitchen Pass Ergonomics** — Calibrated `Dim pass` low-light theme, Screen Wake Lock (`Keep awake`), `/` keyboard search jump, and offline Service Worker (`sw.js`).

## Run Locally

```bash
python3 -m http.server 8765
```

Open `http://localhost:8765/`.

## Deploy to Firebase Hosting (`billsdesserts.web.app`)

```bash
npx -y firebase-tools@latest login --reauth
# First-time only if project/site does not exist yet:
# npx -y firebase-tools@latest projects:create billsdesserts --display-name "Bills Desserts" --non-interactive
npx -y firebase-tools@latest deploy --only hosting --project billsdesserts --non-interactive
```
