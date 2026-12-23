<h1 align="center">NHS Board Radar</h1>

<p align="center">
  <b>See what NHS boards are focusing on, without reading 300-page board packs by hand.</b><br>
  Collects public board papers, tags every page against the themes you choose, and ranks who to read first.
</p>

<p align="center">
  <img alt="Licence: Apache-2.0" src="https://img.shields.io/badge/licence-Apache--2.0-blue">
  <img alt="Python 3.12 or newer" src="https://img.shields.io/badge/python-3.12%2B-blue">
  <img alt="Runs on macOS; Windows supported but untested" src="https://img.shields.io/badge/runs%20on-macOS%20%C2%B7%20Windows-lightgrey">
  <img alt="No external AI service" src="https://img.shields.io/badge/external%20AI-none-success">
  <img alt="85 tests" src="https://img.shields.io/badge/tests-85%20passing-success">
</p>

<p align="center">
  <img src="docs/how-it-works.svg" alt="Animation of the five stages: find the board papers page, download new papers, read them page by page, tag pages against themes, and summarise into a ranked list" width="100%">
</p>

NHS trusts and integrated care boards publish their board papers, but each on its own website, in its
own layout, as PDF packs that run to hundreds of pages. NHS Board Radar collects them on a schedule,
reads every page, and shows in a dashboard what each organisation is discussing and how that is
changing. It is for analysts, researchers, and policy and market teams who follow NHS organisations.

- **Runs on your own machine.** Papers, database and dashboard stay local. No account, no server.
- **No AI service.** Tagging is word and rule matching, so every result traces back to a page you can open.
- **You choose what to track.** Themes, organisations, document types and national datasets are config
  files, and themes can be edited from the dashboard.
- **Considerate towards NHS websites.** One request per site at a time, at a pace each site tolerates.
  It never works around a site that refuses automated access.

The shipped configuration follows 47 mental health trusts and 36 integrated care boards in England,
with example themes for finance, workforce, quality and safety, performance, urgent care, data and
technology, estates, health inequalities, patient voice, governance and research. Swap in your own.

## What you get

<p align="center">
  <img src="docs/sample-output.svg" alt="Illustration of the dashboard: a ranked list of organisations with scores and reasons, beside a briefing for one organisation with signals, a timeline and a tagged excerpt linking to the page of the board paper" width="100%">
</p>

| Output | What it is |
|---|---|
| **This week** | New documents, new signals, and a ranked list of who to look at first with the reasons |
| **Organisation briefing** | Rank, latest board paper, a timeline of themes and signals, published national figures against similar organisations, and the excerpts behind it all |
| **Themes** | One theme across every organisation, all themes as a grid, or a map of England's integrated care boards |
| **Search** | Every page of every collected paper, with a link that opens the source at that page |
| **Weekly digest** | The same summary as a Markdown file in `data/digests/` |
| **CRM export** | One row per organisation as a CSV |
| **Corpus** | Every document as original file plus page-marked text and metadata, in a documented folder layout |

## Contents

- [Install](#install): [Mac](#mac) · [Windows](#windows) · [from a terminal](#from-a-terminal)
- [Using it](#using-it)
- [Changing what it tracks](#changing-what-it-tracks)
- [FAQ](#faq)
- [Common issues and troubleshooting](#common-issues-and-troubleshooting)
- [Limitations](#limitations)
- [Reference](#reference): commands, settings, how each stage works
- [Background and acknowledgements](#background-and-acknowledgements) · [Licence and data](#licence-and-data)

A fuller, non-technical walk-through is in [GUIDE.md](GUIDE.md).

## Install

You need about 8 GB of free disk space (1 GB for the software, the rest for collected papers) and an
internet connection. No administrator password is needed.

### Mac

1. [Download this repository](https://github.com/HazzJC/nhs-board-radar/archive/refs/heads/main.zip) and unzip it, or clone it.
   Put the folder somewhere permanent.
2. Double-click **Set up NHS Board Radar.command**. It installs [uv](https://docs.astral.sh/uv/), Python, the
   libraries and a copy of Chromium. Wait for `ALL DONE`.
3. Double-click **Start NHS Board Radar.command**. The dashboard opens in your browser.
4. In the dashboard go to **Manage**, **Run**, and press **Collect everything now**. Allow about an
   hour for the first collection.

If macOS says the file "cannot be opened", right-click it and choose **Open**, or allow it under
System Settings, Privacy & Security, **Open Anyway**.

### Windows

> **Not yet tested on a Windows PC.** The tool is developed and tested on macOS. Everything it depends
> on is available for Windows and the code avoids Mac-only calls, but nobody has run these steps on
> Windows yet. Please [open an issue](https://github.com/HazzJC/nhs-board-radar/issues) if a step fails.

Works on Windows 10 or 11.

1. [Download this repository](https://github.com/HazzJC/nhs-board-radar/archive/refs/heads/main.zip), right-click the zip,
   choose **Extract All**, and put the folder somewhere permanent such as Documents.
2. Double-click **Set up NHS Board Radar.bat**. Wait for `ALL DONE`.
3. Double-click **Start NHS Board Radar.bat**. The dashboard opens in your browser.
4. In the dashboard go to **Manage**, **Run**, and press **Collect everything now**.

If Windows shows "Windows protected your PC", choose **More info**, then **Run anyway**.

What is different on Windows:

| | Mac | Windows |
|---|---|---|
| Scanned pages | Read with the Mac's built-in text recognition | Not read. Scanned pages stay blank, so some papers are only partly searchable |
| Weekly schedule | A switch on the dashboard (see [Weekly schedule](#weekly-schedule-mac)) | Use the **Collect everything now** button, or Task Scheduler as below |
| Start files | `.command` | `.bat` |

To do the same from PowerShell:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"   # installs uv; then open a new window
git clone https://github.com/HazzJC/nhs-board-radar.git; cd nhs-board-radar
$env:PYTHONUTF8 = "1"                  # needed in every new window; the .bat files set it for you
uv sync
uv run playwright install chromium
uv run papers registry sync
uv run streamlit run dashboard/app.py
```

`PYTHONUTF8` matters: without it Windows reads the config files in its regional encoding and may stop
with a `UnicodeDecodeError`. To set it once for your account, run `setx PYTHONUTF8 1` and open a new window.

For a weekly collection, a starting point for Task Scheduler (change the folder path):

```powershell
schtasks /Create /SC WEEKLY /D MON /ST 07:00 /TN "NHS Board Radar" /TR "cmd /c cd /d C:\Users\you\Documents\nhs-board-radar && set PYTHONUTF8=1 && uv run papers weekly"
```

### From a terminal

On macOS or Linux, with [uv](https://docs.astral.sh/uv/) installed. Linux is untested and, like Windows,
has no text recognition for scanned pages.

```bash
git clone https://github.com/HazzJC/nhs-board-radar.git && cd nhs-board-radar
uv sync                               # install Python and dependencies
uv run playwright install chromium    # once per machine: the browser used for JavaScript-built pages
uv run papers registry sync           # load config/ into the database
uv run papers run                     # discover, download, extract and analyse
uv run papers national                # latest national datasets
uv run streamlit run dashboard/app.py # open the dashboard
```

## Using it

1. **Collect** once a week: **Manage**, **Run**, **Collect everything now** (or `uv run papers run`). Only new
   papers are downloaded, so a weekly run takes a few minutes.
2. **Start on This week.** It lists what is new and ranks organisations. Tick a row to open that
   organisation's briefing.
3. **Read the page behind an excerpt** before acting on it. Every excerpt links to the page of the source paper.
4. **Adjust the themes** under **Manage**, **Themes** when the excerpts are off topic or miss the wording boards use.

The sidebar filters are organisation type, period and documents counted. Search and Signals ignore the last one, and
Export ignores all three.

## Changing what it tracks

| To track | Edit |
|---|---|
| A different product, condition or policy area | The dashboard's Manage page, **Themes** tab, for themes and their terms; `config/taxonomy.yaml` for the `signals:` rules, then `papers analyse`. Or keep several taxonomy files and point `PAPERSCRAPER_TAXONOMY` at one |
| Other kinds of organisation (acute, community, ambulance trusts) | `papers registry add <ODS code> --type acute_trust`, or the Manage page |
| Another kind of document | Add a type to `config/document_types.yaml` with the wording that identifies it |
| Another national dataset or measure | Add it to `config/national.yaml`; files in NHS England's tidy layout load with no code |

## FAQ

**Does it use AI, or send my data anywhere?**
No. Tagging is word and rule matching on your machine. The only network traffic is ordinary web requests
to NHS and national statistics websites to fetch public documents. Nothing is uploaded.

**Is it all right to collect these papers?**
The tool only reads pages that are public, paces itself, and stops at any site that refuses automated
access. Board papers remain the copyright of the organisations that publish them and name their staff, so
treat the collection as internal reference: quote short excerpts, link to the source, and do not republish
documents. This is a description of how the tool behaves, not legal advice.

**How long does it take, and how much space does it use?**
Allow about an hour for the first collection of the 83 shipped organisations; weekly runs take a few
minutes. About 1,250 documents (100,000 pages) use roughly 4.5 GB of PDFs, plus 0.4 GB of text and 0.4 GB for the
database. The PDFs can be deleted once read: see [Formatted text and original PDFs](#formatted-text-and-original-pdfs).

**Can I track a different topic, product or condition?**
Yes. A theme is a list of words and phrases. Add or change themes on the dashboard under **Manage**,
**Themes**, then press **Read the papers again now**. See [Changing what it tracks](#changing-what-it-tracks).

**How do I keep my own themes private?**
Make a folder called `private` and copy `config/taxonomy.yaml` into it. The tool uses that copy instead, the
dashboard edits it, and git ignores the folder. `private/document_types.yaml` and `private/national.yaml` work the
same way. If you also publish your changes to the code, run `papers upload-check --install` once: git will then
refuse any commit or push that contains the names of your themes or flags, one of your search terms in
`config/taxonomy.yaml`, or a word listed in `private/never-publish.txt`.

**Can I follow acute, community or ambulance trusts?**
Yes: add any organisation by its ODS code on the **Manage** page or with `papers registry add`. Only mental
health trusts and integrated care boards have been tested.

**Does it work offline?**
Once papers are collected, the dashboard, search, exports and theme editing all work with no connection.
Collecting papers, national figures and directory look-ups need the internet.

**Can several people use it?**
It is built for one machine, and the dashboard only answers on that machine. Share results with the CRM
export, the weekly digest, or a bundle of pages made with `papers pack`.

**What does a score mean?**
How often a theme's words appear, with rarer and more telling words counting for more. It measures how
much a board talks about something. It does not say whether the board is for or against it.

**How accurate is the tagging?**
Nobody has measured it. No hand-checked sample exists, so there is no figure for what is missed or
wrongly included. See [Limitations](#limitations).

**Why does an organisation show no recent papers?**
Its listing page moved, it publishes somewhere unexpected, it blocks automated access, or it has not
published recently. **Coverage and health** says which.

**Can I give the papers to a language model?**
The corpus is laid out for that: each document has page-marked text and metadata, and `papers pack`
builds a folder of the relevant pages. Whether to send them anywhere is your decision; the tool never does.

**Why are the command and package called `papers` and `paperscraper`?**
They are the project's working names, kept so that settings and scripts do not change.

## Common issues and troubleshooting

| What you see | What to do |
|---|---|
| macOS: "cannot be opened because it is from an unidentified developer" | Right-click the file, **Open**, **Open**. Or System Settings, Privacy & Security, **Open Anyway** |
| Windows: "Windows protected your PC" | **More info**, then **Run anyway** |
| "has not been set up on this Mac/PC yet" | Run the set-up file first. Also needed again after moving the folder |
| Set-up stops with "SET-UP DID NOT FINISH" | Check the internet connection and run it again; finished steps are quick the second time |
| `uv: command not found` straight after installing it | Open a new terminal window so the updated `PATH` is picked up |
| Windows: `UnicodeDecodeError` or garbled characters | Set `PYTHONUTF8=1` (see [Windows](#windows)), or start with the `.bat` files |
| The dashboard does not open, or "Port 8501 is already in use" | Another copy is running. Open http://localhost:8501, or close the other window and start again |
| The dashboard is empty | **Manage**, **Run**, **Collect everything now** |
| Charts did not change after editing a theme | **Manage**, **Themes**, **Read the papers again now**, then **Refresh** on the Run tab when it finishes (a minute or two) |
| An organisation has no recent papers | **Coverage and health** shows why. If its page moved: **Manage**, **Edit organisation**, **Find automatically**, **Test listings**, **Save** |
| A site is "Blocked" | Download its papers in a browser, save them in `data/inbox/<ODS code>/`, and run `uv run papers ingest`. The tool will not work around the block |
| Many "Pages without text" | The papers are scans. On a Mac run `uv run papers ocr`; on Windows and Linux scanned pages cannot be read |
| Certificate or SSL errors on an office network | The tool uses the system's trusted certificates. Ask IT to install the network's inspection certificate; do not turn verification off |
| `playwright install` fails | The tool still works. A few sites that build their pages with JavaScript are skipped until it succeeds |
| The dashboard is suddenly empty, or `data/paperscraper.db` was deleted | Run `uv run papers rebuild`, then `uv run papers national` and `uv run papers run`. It uses the papers in `data/corpus/` and the newest history backup |
| "database is locked" | Two collections are running at once. Wait for one to finish |
| A red error box on a dashboard page | Refresh the browser. If it returns, [open an issue](https://github.com/HazzJC/nhs-board-radar/issues) with the text of the box |
| Running out of disk space | **Manage**, **Storage** shows what is using it, clears leftovers and can delete PDFs whose text is saved. Do not empty `data/backups`: it holds the history |

`uv run papers status --problems` lists every organisation that needs attention, and
`uv run papers registry check` lists mistakes in the config files.

## Limitations

Treat the output as a way to find passages worth reading, not as a complete record.

**Papers it does not have**

- Sites that refuse automated access are left alone; their papers have to be saved by hand.
- Sites change their bot protection without notice. In December 2026 several trusts and NHS Digital refused the tool for a time and most relented within nine days; it tries each once per run and resumes by itself. National figures fall back on the last copy downloaded.
- Boards that meet jointly sometimes publish on another organisation's site, where the tool is not looking.
  In a check in December 2026, 82 of the 83 shipped organisations had a board agenda or pack from the last three months. `papers status` names any that do not.
- NHS websites are reorganised often. A moved page is looked for automatically after two failed runs, not always successfully.
- Only the last three months of board papers are collected on each run, and the newest one to three of each other kind of document.
- Private board sessions and papers marked "to follow" are never published, so never collected.
- Files over 200 MB are skipped.

**Text it cannot read**

- Scanned pages are read on a Mac only, with occasional misread words. On Windows and Linux they stay blank.
- Pictures are read on a Mac, with mistakes in small print. Charts drawn as shapes, and what a chart shows, are invisible to it.
- Tables without ruled lines are saved as ordinary text.

**Meaning it cannot judge**

- It matches words; it does not understand them. "We have no plans for a merger" scores the same as a programme announcement.
- A topic described in words that are not on a theme's list is missed.
- Acronyms with several meanings can be miscounted.
- Tagging accuracy has not been measured against a hand-checked sample.
- Longer papers score higher because they have more pages.

**Dates and document types**

- Meeting dates are worked out from link wording, addresses and first pages. In a check against the printed
  date, about two thirds matched within a week and nine in ten within 45 days. Undated documents are left out of trends.
- Document types are guessed from titles and are sometimes wrong.

**Signals, ranking and national figures**

- Signals are rules of thumb with thresholds chosen by judgement. A signal is a prompt to read, not a conclusion.
- The priority rank compares organisations of the same type with each other, so someone is always first.
- "New" and rank-movement markers only mean something from the second week of use.
- Momentum needs two meetings in each of the last two six-month spells. Until then it is left blank and the score rests on the other two parts; `papers backfill` fills the gap.
- National figures lag by one to three months, hide small numbers, and are not adjusted for population.

**Platform and scope**

- Developed and tested on macOS. Windows and Linux are untested.
- Built for one user on one machine. There is no sign-in, sharing or multi-user mode.
- Only organisations in England are set up, and only mental health trusts and integrated care boards have been tested.

## Reference

### How it works in detail

1. **Registry.** `config/organisations.csv` lists the organisations (from the NHS Organisation Data
   Service, including which ICBs were abolished and what replaced them). `config/sources.yaml`
   lists each one's board-paper listing pages and is meant to be edited by hand.
2. **Discover.** Each listing page is read for links to PDF and Word files. Linked year pages,
   page-per-meeting pages and paged listings are followed. Meeting dates come from the link text
   and its surroundings first, the file name second, the document's first pages last.
3. **Fetch.** New board papers for meetings in the last three months (`PAPERSCRAPER_MONTHS`) are
   downloaded, newest first. Annual documents have no time limit: the newest edition of each type
   is kept however old it is (`keep` in `config/document_types.yaml`). Organisations are worked on
   in parallel, but each site gets one request at a time at its own pace. Identical files are
   recognised by hash.
4. **Extract.** Text is taken page by page and saved as Markdown; PDF bookmarks become agenda-item headings. Scanned
   pages and large pictures are read with the Mac's built-in text recognition (`PAPERSCRAPER_OCR`: `fast`, `accurate` or `off`).
5. **Analyse.** Every page is matched against `config/taxonomy.yaml`; each hit is stored with its
   page number and an excerpt. Rule-based signals are rebuilt from those hits.

Every stage records its state in `data/paperscraper.db`, so an interrupted run carries on where it
stopped and re-running never downloads the same paper twice.

### Commands

| Command | What it does |
|---|---|
| `papers run` | Whole pipeline for every active organisation, 24 at a time. `-o RXV -o RT2` limits it to some; `--type icb` to one kind; `--docs board` or `--docs publications` to one kind of document; `--workers 8` changes how many organisations are worked on at once; `--limit 5` caps downloads per organisation; `--no-fetch` only reads listings |
| `papers weekly` | Everything the weekly schedule does, in order: directory check, full run, national figures, digest and history backup |
| `papers schedule on` | Runs `papers weekly` by itself on a Mac (`--day monday --hour 7`). `schedule status` and `schedule off` too |
| `papers backfill` | Downloads older board papers that earlier runs passed over, for trends and momentum (`--months 12`). They are not counted as new. `--dry-run` shows how many and how large |
| `papers convert` | Turns papers collected before formatted text was added into Markdown, from the PDFs already here |
| `papers clean` | Lists leftovers that can be deleted; `--originals-older-than 12` adds PDFs whose text is saved (`0` for all of them). Deletes only with `--yes` |
| `papers backup` / `papers restore` | Saves or puts back the history that cannot be collected again |
| `papers national` | Downloads the latest release of each dataset in `config/national.yaml` and loads organisation-level figures. `-d oaps` for one |
| `papers digest` | Writes the "what changed" summary for the last 7 days (`--days`) to `data/digests/` and records today's priority ranking |
| `papers tidy` | Re-applies the current document-type and date rules to everything already collected. Run after editing `config/document_types.yaml` |
| `papers rebuild` | Rebuilds the database from the documents filed in `data/corpus/`. Puts back the newest history backup as well. Use when the database is lost or damaged; follow it with `papers national` and `papers run` |
| `papers ocr` | Re-reads collected documents that have pages with no text, using the Mac's text recognition |
| `papers signals` | Rebuilds every organisation's signals after a rule change |
| `papers status` | Coverage table. `--problems` shows only organisations needing attention |
| `papers ingest` | Files PDFs you saved by hand into `data/inbox/<ODS code>/` |
| `papers upload-check` | Checks that nothing from `private/` would be published to git. `--install` runs it before every commit and push |
| `papers analyse` | Re-tags everything already collected. Run after editing `config/taxonomy.yaml` |
| `papers pack --org RXV --theme workforce --since 2026-01-01` | Builds a folder of the matching pages, with a README and prompt, to give to a language model of your choice |
| `papers export` | Writes the per-organisation CSV for CRM import to `data/exports/` |
| `papers themes` | Lists theme keys |
| `papers registry add <ODS code> --type acute_trust` | Adds any organisation: looks up its name and website in the NHS directory and finds its board-papers page |
| `papers registry refresh` | Checks every organisation against the NHS directory: marks closures, records successors, adds merged organisations and passes listings on to them. `--dry-run` to preview |
| `papers registry verify` | Reads every listing page and checks it still returns current documents: publications pages saved as board listings are retyped, dead and duplicate listings removed where a working one remains. `--dry-run` to preview |
| `papers registry check` | Lists mistakes and gaps in the config files |
| `papers registry find` | Looks for the board-papers page of every organisation whose listing is missing or broken, starting from its home page, and saves what it finds as unverified. `--publications` looks for annual reports, quality accounts and strategies instead |
| `papers registry build <seed folder>` | Rebuilds the organisation list from scratch from the NHS directory and a seed list |
| `papers registry sync` | Loads `config/` into the database |

### Where things are

```
config/organisations.csv   organisations in scope
config/sources.yaml        listing pages per organisation (edit here or on the dashboard's Manage page)
config/taxonomy.yaml       themes, terms, weights and signal rules (what is tracked)
config/document_types.yaml kinds of document collected and how many of each
config/national.yaml       national datasets and the measures loaded from them
private/                   optional: your own copies of the last three, used instead and never uploaded
data/national/<dataset>/   downloaded national files, each with a metadata sidecar
data/corpus/               the papers; start with data/corpus/README.md
data/inbox/<ODS code>/     drop hand-downloaded PDFs here
data/packs/                bundles built by `papers pack`
data/exports/              CRM CSVs
data/backups/              history backups, and copies of settings files taken before each change
data/paperscraper.db       SQLite database
```

`data/` is not in git: the papers are other organisations' copyright and name their staff.

### Settings (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `PAPERSCRAPER_MONTHS` | `3` | Only meetings in the last this-many months are downloaded; older ones are listed but skipped |
| `PAPERSCRAPER_SINCE` | unset | A fixed cut-off date (YYYY-MM-DD) that replaces the rolling window |
| `PAPERSCRAPER_MAX_UNDATED_PER_ORG` | `2` | Papers with no date on the listing downloaded per organisation per run |
| `PAPERSCRAPER_DELAY` | `3` | Starting seconds between requests to one site |
| `PAPERSCRAPER_MIN_DELAY` | `1` | Fastest pace a site is ever taken to |
| `PAPERSCRAPER_RESPECT_CRAWL_DELAY` | `0` | `1` makes a site's own stated crawl delay the fastest pace for that site |
| `PAPERSCRAPER_BACKOFF_MAX` | `120` | Slowest a site is taken to after pushing back |
| `PAPERSCRAPER_MAX_FETCH_PER_ORG` | `40` | Downloads per organisation per run |
| `PAPERSCRAPER_MAX_LISTING_PAGES` | `30` | Listing pages read per source per run |
| `PAPERSCRAPER_SOURCE_BUDGET` | `240` | Seconds allowed for reading one listing and its sub-pages |
| `PAPERSCRAPER_USER_AGENT` | a Safari string | User agent sent with requests |
| `PAPERSCRAPER_WORKERS` | `24` | Organisations read and downloaded at once (threads) |
| `PAPERSCRAPER_ANALYSE_WORKERS` | CPU cores minus 2 | Processes reading and tagging documents |
| `PAPERSCRAPER_HEAL_AFTER` | `2` | Failed runs in a row before a run looks for a listing's new address |
| `PAPERSCRAPER_PAGE_DEADLINE` / `PAPERSCRAPER_FILE_DEADLINE` | `120` / `900` | Seconds allowed for a whole page or file, so a slow site cannot stall a run |
| `PAPERSCRAPER_OCR` | `fast` | Text recognition for scanned pages: `fast` (about 0.1s a page), `accurate` (about 2s) or `off` |
| `PAPERSCRAPER_KEEP_ORIGINALS_MONTHS` | unset | Months to keep PDFs after the meeting; `0` deletes each once read and checked; unset keeps them, or follows the dashboard's choice |
| `PAPERSCRAPER_BACKUP_DIR` | `data/backups` | Where history backups go |
| `PAPERSCRAPER_GIVE_UP_AFTER` | `3` | Refusals in a row, with nothing let through, before a site is left until the next run |
| `PAPERSCRAPER_PRIVATE` | `private` | Folder holding your own settings files; `none` uses the shared ones in `config/` |
| `PAPERSCRAPER_TAXONOMY` | unset | One taxonomy file to use, whatever is in `private/` |

### Behaviour towards NHS websites

- One request at a time per site. Parallel workers go to different sites; two organisations that
  share a site still take turns.
- The pace adapts per site. Each site starts 3 seconds apart, speeds up towards 1 second while it
  keeps answering, and slows sharply when it pushes back (HTTP 429 or 503, dropped connections),
  honouring `Retry-After`. The pace that was rejected is not tried again, and what each site
  tolerated is remembered for the next run.
- A site's own robots.txt `Crawl-delay` is recorded and shown on the Coverage page but not obeyed:
  the pace is set by how the site actually responds. Set `PAPERSCRAPER_RESPECT_CRAWL_DELAY=1` to make
  it the fastest pace for that site again (capped at 30 seconds).
- Every run ends with a pacing line (requests, share pushed back, sites at their fastest pace), and
  the dashboard's Coverage page lists each site's pace and rejections. A pushed-back share near zero
  with most sites at their fastest pace means `PAPERSCRAPER_MIN_DELAY` could go lower; a rising share
  means it is at the limit.
- A listing page that loads but shows no documents is read once in a headless browser, in case its
  links are built by JavaScript. If that works the listing is marked `render: true`.
- Requests use an ordinary browser user agent with no tool name or contact address. Set
  `PAPERSCRAPER_USER_AGENT` in `.env` to change that.
- Papers are downloaded even where a site's robots.txt disallows the download path.
- Bot challenges and access-denied responses are never worked around. The source is marked
  blocked, shown on the dashboard's coverage page, and left for the manual inbox.

### Keeping it working

Most upkeep is on the dashboard's **Manage** page:

Run `uv run papers registry verify` after listings are found automatically, or whenever coverage looks
thin: it reads every listing and fixes or flags the ones that are not doing their job, and records
the date under `checked:` in `config/sources.yaml`.

- **Failure log**: listing pages that stopped working and documents that would not download, with
  buttons to retry or clear them.
- **Edit organisation**: name, website, status and listing pages. *Test listings* reads the pages
  and shows what would be collected before you save; *Find automatically* looks for the board-papers
  page from the home page; *Collect now* runs that organisation.
- **Add organisation and mergers**: add any organisation by ODS code, and check the whole list
  against the NHS directory.
- **Run**: start a full run, switch the weekly schedule on, collect older papers and watch the log.
- **Storage**: see what uses space, clear leftovers, choose how long PDFs are kept, back up the history.

What happens without anyone doing anything:

- **A listing page moves.** After two failed runs in a row, the run looks for the new page from the
  organisation's home page, saves it as unverified and reads it straight away.
- **A page starts needing JavaScript.** It is retried in a browser and remembered.
- **A site blocks automated reading.** It is marked blocked and left alone; save its PDFs into
  `data/inbox/<ODS code>/` and run `papers ingest`.

What the weekly schedule also does:

- **Mergers and closures.** `uv run papers registry refresh` (part of the weekly schedule) marks the old organisation closed,
  adds its successor and passes the listings on, unverified, for someone to check. Collected
  documents stay with the organisation that published them.

By hand, in `config/sources.yaml`: if papers sit on sub-pages the tool is not following, add
`follow: <regex>`; if unrelated documents are picked up, add `include:` or `exclude:`. The file's
header lists every option. Set `verified: true` once checked, then `uv run papers registry sync`.

### Meeting dates

A paper's date comes from, in order: a full date in the link's own wording; a month or day named in
the link ("July board pack"); the text around the link; the file name; and the paper's first pages.
Two checks stop the common mistakes. A date more than two weeks ahead is treated as a schedule of
future meetings and ignored. And when a pack or agenda prints a date more than 45 days from one read
off the surrounding page, the printed date wins, because listing pages often show the next meeting
beside older papers. `meeting_date_from` in each paper's `metadata.json` says which was used.

### The weekly summary and the priority list

The dashboard opens on **This week**: new documents, new signals and a ranked list of who to look at
first, with the reasons. `papers digest` writes the same thing to `data/digests/digest-<date>.md`.

The sidebar groups pages by task: **Act** (This week, Signals, Export), **Explore** (Organisations, Themes,
Search) and **Upkeep** (Coverage and health, Manage). The organisation type, period and documents-counted
filters sit under the page list. Ticking a table row, or clicking a heat-map cell, a bar
or an area of the map, opens that organisation's briefing at the theme you clicked. The map of integrated
care boards (Themes, Map view) uses Office for National Statistics boundaries for April 2026, kept in
`config/geo/icb-2026.geojson`; replace that file when boards merge again.

The priority score blends three positions among organisations of the same type, each 0 to 100: what
the board has been discussing (attention), how that is changing per meeting (momentum), and the signals raised
(triggers). Window, weights and per-theme multipliers are the `priority:` section of
`config/taxonomy.yaml`. It is a sorting aid: it says where to read first, not who will buy.

Signal rules can use published figures as well as the papers (`rule: metric` in the taxonomy file):
for example, a reported deficit while finance is on the board's agenda.

### National datasets

`papers national` finds the newest published release of each dataset, downloads the chosen file to
`data/national/` and, where `load:` is set, reads monthly organisation-level figures into the
database. They appear on each organisation's profile under *Published figures* and in the CRM
export. As shipped: out of area placements by ICB, MHSDS measures by provider and ICB (inpatient
spells, admissions with no prior contact, early intervention caseload and waits, community SMI
contacts), plus mirrored files for SMI physical health checks, QOF, the Oversight Framework and the
CQC community mental health survey.

Loaded as shipped: out of area placements; MHSDS measures; the Oversight Framework segment, score and
selected metrics for trusts (readmissions, length of stay, crisis response, finance); SMI physical
health checks and the QOF mental health register for ICBs. The CQC survey file holds national tables
only, so it is mirrored but has nothing per organisation to load. Figures for an organisation that
has closed are credited to its successor. `papers national --reload` re-reads files already
downloaded after a change to `config/national.yaml`.

### Weekly schedule (Mac)

```bash
uv run papers schedule on --day monday --hour 7
```

`papers schedule status` says whether it is on and `papers schedule off` removes it; the dashboard has the same
switch under **Manage**, **Run**. At that time, or when the Mac next wakes, it runs `papers weekly`: checks the
NHS directory for mergers and closures, collects new documents, refreshes the national datasets, writes the
weekly summary and backs up the history. Output goes to `data/logs/weekly.log`. The dashboard says so when the
last full collection is more than eight days old.

### Formatted text and original PDFs

Each paper is saved as `document.md`: headings, lists and tables as Markdown, with a link at every page that opens
the published PDF there. On a Mac, scanned pages and large pictures (charts and tables pasted in as images) are
read with text recognition. A page whose formatting would lose more than 3% of its words is saved as plain text
instead. Tagging and search use the unformatted text, kept beside it in `pages.json.gz`.

That makes the PDFs optional. **Manage**, **Storage** or `PAPERSCRAPER_KEEP_ORIGINALS_MONTHS` sets how long they
stay: always (the default), a number of months after the meeting, or `0` for text only, where each PDF is deleted
once it has been read and checked. A PDF is only deleted when its saved text matches the database page for page,
no more than a tenth of its pages are blank, and no picture was left unread. Papers saved by hand and Word files
are always kept, and the time limits also keep papers behind a signal. Windows and Linux cannot read pictures, so
there any PDF with a large picture stays.

Deleting a PDF loses its charts, diagrams and layout, and it cannot be undone. NHS sites remove old papers, after
which the page links stop working and the text is all there is.

Papers collected before this was added are converted from their PDFs by `papers convert`, with nothing downloaded.

### History and backups

The papers can be read again, but some things exist only in the database: past rankings, when each signal was
first seen, which papers were passed over, and older national figures. Every full run writes them, with the
`config/` files, to a small zip in `data/backups/` (or `PAPERSCRAPER_BACKUP_DIR`). The eight newest are kept, plus the last
of each month. If a backup would hold fewer days of rankings than the one before, nothing is thinned and a warning
is shown.

`papers rebuild` puts the newest one back by itself; `papers restore` does so on its own and only adds what is
missing. The backups are on the same disk as everything else, so include them in your normal backup or point
`PAPERSCRAPER_BACKUP_DIR` at a synced folder.

### Scores and signals

A theme score is the sum over pages of `min(mentions on the page, 5) × term weight`. It shows where
to look and how attention shifts; it is not a judgement of quality or intent. Signals are rules over
those mentions (a name you follow, staffing gaps on a page about safety, a reorganisation with its cost, a sum
of money beside a savings term, sharp rises, new topics). The rules are the `signals:` section of `config/taxonomy.yaml`. Trend rules count dated
meeting papers only, so an annual report never looks like a surge.

### Tests

```bash
uv run pytest
```

The tests run the whole pipeline against a fake website and a fake NHS directory and need no network.

## Background and acknowledgements

NHS Board Radar is a new codebase, written from scratch in late 2026.

The idea of collecting board papers this way came from
[board_paper_scraper](https://github.com/rishan-doccla/board_paper_scraper) by Rishan Rahman
([rishan-doccla](https://github.com/rishan-doccla)) and Simona Lihosithova ([smlht](https://github.com/smlht)),
and from [NHSTrustPaperScraper](https://github.com/HazzJC/NHSTrustPaperScraper), which was built on top of it.
No code from either project is included here. Their lists of trust and ICB website addresses were used once
as a starting point for `config/sources.yaml`; every listing has since been re-checked or replaced.

The Python package and the command keep their working names, `paperscraper` and `papers`, as do the
`PAPERSCRAPER_` settings.

## Licence and data

The code is licensed under Apache-2.0 (see [LICENSE](LICENSE) and [NOTICE](NOTICE)).

The licence covers the software only. Board papers and other documents remain the copyright of the
organisations that publish them: keep collected documents for internal use, quote short excerpts and
link to the source. National datasets from NHS England and the ICB boundaries in `config/geo/` (Office
for National Statistics) are published under the Open Government Licence v3.0. The `data/` folder is
never committed.
