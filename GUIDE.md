# NHS Board Radar guide

NHS Board Radar collects the public board papers of NHS mental health trusts and integrated care boards,
looks through every page for the topics you choose to follow, and shows who is talking about what in
a dashboard in your web browser. It runs entirely on your own computer.

This guide is for someone using or looking after the tool. The [technical reference](docs/REFERENCE.md)
covers the commands and settings.

| If you want to | Go to |
|---|---|
| Install it | [1. Setting it up](#1-setting-it-up) |
| Use it week to week | [2. Using it](#2-using-it) |
| Understand what it does and what leaves your Mac | [3. How it works](#3-how-it-works-locally-and-offline) |
| Add, change or remove a theme | [4. Themes](#4-themes) |
| Change anything else | [5. Other things you can change](#5-other-things-you-can-change) |
| Know what it can get wrong | [6. Where it might miss things](#6-where-it-might-miss-things) |
| Fix a problem | [7. If something goes wrong](#7-if-something-goes-wrong) |
| Change the code | [8. For whoever maintains the code](#8-for-whoever-maintains-the-code) |

## 1. Setting it up

You need a Mac, or a PC with Windows 10 or 11, an internet connection, and about 8 GB of free disk space (1 GB for
the software, the rest for the papers it collects). You do not need an administrator password. This guide says "Mac"
in places, but everything applies to Windows too unless it says otherwise.

**On Windows**

1. Download [the Windows installer](https://github.com/HazzJC/nhs-board-radar/releases/latest/download/NHS-Board-Radar-Windows-Setup.exe) and open it.
   If you see "Windows protected your PC", choose **More info**, then **Run anyway**.
2. Double-click **NHS Board Radar** on your desktop.

**On a Mac**

1. Download [the Mac version](https://github.com/HazzJC/nhs-board-radar/releases/latest/download/NHS-Board-Radar-Mac.zip), unzip it, and put the folder
   somewhere permanent, such as Documents.
2. Open the folder and double-click **Start NHS Board Radar.command**. If your Mac refuses, go to System Settings, Privacy &
   Security, scroll down and press **Open Anyway**. On older versions of macOS, right-click the file and choose **Open**.

**Then, on either**

1. The first time, a window of scrolling text appears while the tool sets itself up. It takes a few minutes. Your web browser
   then opens the dashboard.
2. The dashboard is empty to begin with. Go to **Manage**, open the **Run** tab and press **Collect everything now**. Allow
   about an hour for the first collection. Press **Refresh** to watch progress.

**What the set-up installs.** Everything goes into the project folder or your own user account:

| What | Why | Where it comes from |
|---|---|---|
| `uv` | Installs and runs the right version of Python | astral.sh, its publisher |
| Python and about 80 libraries | The tool itself is written in Python | The public Python package index |
| A copy of the Chromium browser | A few NHS sites only show their papers to a real browser | Microsoft's Playwright project |

**Moving to another Mac.** Copy the whole folder except the hidden `.venv` folder, then run the set-up
file on the new Mac. Copying the `data` folder brings the collected papers and history with you (it
is several gigabytes). Leaving `data` behind gives a clean start: the new Mac collects the last three
months again, but the history of older papers and of how rankings moved is lost.

## 2. Using it

**Starting and stopping.** Double-click the **NHS Board Radar** icon (on a Mac, **Start NHS Board Radar.command**). Keep the text window
that appears open while you work; closing it stops the tool. Nothing is lost when it stops.

**Collecting new papers.** NHS Board Radar only collects when asked. Once a week, go to **Manage**,
**Run**, and press **Collect everything now**. It only downloads what is new, so a weekly run takes a
few minutes. On a Mac you can switch on **Every week, by itself** on the same tab instead, and choose the day and time.

**The pages.**

| Page | What it is for |
|---|---|
| This week | What is new, who to look at first with the words that put them there, and which topics are growing |
| Worklist | Everyone in order of priority, with the reasons. Narrow it, sort it, and choose a name to see more beside the list |
| Map | Priority, or any theme, across England's integrated care boards, now or as a change over three months. Choose an area or a name to see why |
| Organisations | A briefing on one organisation: why now, how it compares, each meeting, the evidence, national figures and its papers |
| Themes | Every theme at a glance with its trend, one theme in detail, or organisations side by side |
| Signals | Every flag the rules have raised, such as a product you follow being named in a paper |
| Search | Search every page of every paper, and see who mentions it most |
| More: Export | One row per organisation, as a spreadsheet for the CRM |
| More: Coverage and health | Which organisations are being collected properly |
| More: Manage | Fix failures, edit themes and organisations, start a collection, save space |

Click almost anything to go further: a card, a name, a bar, a map area, or the tick box beside a row in a table.
The filters button at the top right (organisation type, period, documents counted) appears on the pages they affect.
Search and Signals ignore the last one.

**Reading the charts.** Most use the same marks:

- a **blue bar** is the share of pages now, and the **upright line** is what it is compared with: three months ago, the meeting before, or the
  middle of all similar organisations
- a **teal arrow up** means higher and an **orange arrow down** means lower; no arrow means about the same
- on the maps, **darker** means more, or **teal** and **orange** for up and down when showing change; pale grey means too few pages to say
- labels are coloured by the kind of signal: **magenta** for names you follow, **teal** for openings, **blue** for changes and **orange** for pressures

Hover over anything for its figures.

**Reading the numbers.** Charts and maps show the *share of pages* that mention a theme at least once: 9% means nine
pages in every hundred. A long pack and a short one can be compared, so a rise means boards are writing about it more,
not that more papers were collected. Changes over three months only include organisations with at least 100 pages in both periods,
and are given in *points*: from 5% to 8% is up 3 points.

The priority ranking works differently. A *score* counts how often a theme's words appear, with rarer and more
telling words counting for more. It measures how much a board talks about something. It does not say
whether the board is for or against it, or whether it will buy anything. Always open the page behind
an excerpt before acting on it.

## 3. How it works, locally and offline

Each collection does five things, in order, for every organisation:

1. **Find.** Read the organisation's board papers web page and list the documents linked from it.
2. **Download.** Fetch documents not seen before. Board papers older than three months are skipped.
3. **Read.** Turn each PDF or Word file into formatted text, page by page, keeping headings, lists, tables and
   a link to each page. Scanned pages and large pictures are read with the Mac's built-in text recognition.
4. **Tag.** Look on every page for each theme's words and phrases, and record each match with the
   surrounding sentence and page number.
5. **Summarise.** Work out scores, signals and the priority ranking, and load the latest national
   figures published by NHS England.

**Everything is stored in the `data` folder** inside the project folder:

| Folder | Contents |
|---|---|
| `data/corpus` | The original documents and their text, one folder per organisation and meeting |
| `data/paperscraper.db` | The database behind the dashboard. It can be rebuilt from `data/corpus` if lost |
| `data/national` | National datasets downloaded from NHS England |
| `data/digests` | The weekly written summaries |
| `data/exports` | CRM spreadsheets |
| `data/backups` | The history that cannot be collected again, and copies of settings files taken before each change |
| `data/inbox` | Where you put papers saved by hand (see section 7) |

**What needs the internet and what does not.**

| Works with no internet | Needs the internet |
|---|---|
| Opening the dashboard and every page on it | Collecting new papers |
| Search, charts, the map, exports | Downloading national figures |
| Editing themes and reading the papers again | Looking up a new organisation or checking for mergers |
| Opening a collected document from its folder | "Open" links, which go to the paper on the NHS website |
| | The first set-up |

**What leaves your Mac.** Only ordinary web requests to NHS and national statistics websites, the
same as visiting them in a browser. No paper, search, theme or result is sent anywhere. No AI service
is used: the tagging is done by matching words on your own Mac. The dashboard is only reachable from
the Mac it runs on.

**Sensitivity.** Board papers are public, but they name staff and sometimes patients, and copyright
stays with each organisation. Keep the `data` folder on this Mac, use excerpts and links rather than
passing whole documents on, and do not republish them.

**Backups.** After every full collection the history and the `config` files are saved to a small file in
`data/backups`. That covers a damaged database, not a lost Mac, so include the project folder in your normal Mac
backup too.

**Saving space.** The PDFs take most of the room, and the tool works from the text it saves from them. **Manage**,
**Storage** lets you delete PDFs after a time, or as soon as each has been read and checked. Links still open the
paper on the NHS website at the right page. You lose the charts, diagrams and layout, and NHS sites do take old
papers down, after which the text is all you have. Deleting cannot be undone.

## 4. Themes

A theme is a named list of words and phrases, such as "Workforce". Themes drive every
score, chart and ranking, so they are the main way to point the tool at a different question.

### Which file holds the themes

`config/taxonomy.yaml` is the shared example that comes with the tool. If there is a file called
`private/taxonomy.yaml`, the tool uses that one instead, and the Themes tab edits it. The `private` folder
is never uploaded to GitHub, so it is the place for your own themes, flags, product names and anything
commercially sensitive. Wherever this guide says `config/taxonomy.yaml`, read "whichever of the two is
in use"; the Themes tab names it. The folder exists only on this computer. It is included in the history
backups, but those are on the same disk unless you have moved them.

To start your own, make a folder called `private` beside `config` and copy `config/taxonomy.yaml` into it.

**If you share your changes to the tool on GitHub**, run `uv run papers upload-check` first. It lists
anything of yours that would be published: a theme or flag name, one of your search terms in the shared
file, or a word you have listed in `private/never-publish.txt`. Run it once with `--install` and it checks by
itself before every commit and push.

**To see the shared version as others will**, run it with its own data folder so the two never mix:
`PAPERSCRAPER_PRIVATE=none PAPERSCRAPER_DATA=~/nhs-board-radar-test uv run papers run`.

### Adding or changing a theme

1. Go to **Manage** and open the **Themes** tab.
2. Choose a theme from the list, or choose **Add a new theme** at the top of the list.
3. Fill in or change the boxes:

| Box | What to put |
|---|---|
| Name | What the theme is called on the charts |
| Weight | How much one mention counts. Most themes use 1 to 3. Use a higher number for rare, telling language |
| Why it matters | A sentence for readers, shown on the Themes page |
| Words and phrases | One per line. Capitals do not matter. Plurals ending in "s" are found automatically, and a space also matches a hyphen, so `safe staffing` finds "safe-staffing" |
| Acronyms | One per line. Capitals do matter, so `WTE` does not match "wte" |
| Only count these when the page has another match | Tick words that have other meanings, such as `ERIC` or `IG`. They then only count on a page that also has a clearer match |
| Also note £ figures quoted nearby | Records sums of money mentioned next to a match |

4. Press **Check how often these appear**. It counts the pages already collected that contain each
   word. A word found on thousands of pages is too general and will drown the others. A word found on
   none may be worded differently in the papers; use Search to see how boards actually phrase it.
5. Press **Save theme**.
6. A yellow bar appears saying the themes have changed. Press **Read the papers again now**. This
   re-tags everything already collected and takes a minute or two; nothing is downloaded. When the Run
   tab shows it has finished, press **Refresh**. Until you do this, the charts show the old themes.

### Removing a theme

Open the theme, open **Remove this theme** at the bottom of the tab, tick the box and press the
button. Then read the papers again as in step 6.

Some themes cannot be removed straight away because a signal rule depends on them; the tab tells you
which. To stop such a theme counting, set its weight to 0 instead.

### Choosing good words

- Prefer phrases to single words: `vacancy rate` rather than `vacancy`.
- Include the variants boards really use: the full phrase, the acronym, and common alternatives.
- Avoid words that appear in every paper (`risk`, `quality`, `patients`).
- After a change, look at **In their own words** on the Themes page. If the top excerpts
  are off topic, find the word responsible and remove it or tick it as needing another match.

### Undoing a change

Every save first copies the old theme file to `data/backups/` with the date and time in its name. To
go back, copy the wanted backup over `config/taxonomy.yaml` and read the papers again.

### What the Themes tab does not edit

Signal rules (what counts as "Rising topic", "Reported deficit" and so on) and the priority weights
are lower down in the same file, `config/taxonomy.yaml`. They are edited by hand in a text editor;
the comments in the file explain each setting. This is a job for someone comfortable with such files.

## 5. Other things you can change

| To change | Where | Needs a technical person? |
|---|---|---|
| A theme's words | Manage, Themes | No |
| The web page an organisation's papers are read from | Manage, Edit organisation | No |
| Add another NHS organisation | Manage, Add organisation and mergers | No |
| Pick up mergers and closures | Manage, Add organisation and mergers | No |
| Retry or dismiss failed downloads | Manage, Failure log | No |
| Signal rules and priority weights | `config/taxonomy.yaml` | Yes |
| Which kinds of document are recognised | `config/document_types.yaml` | Yes |
| Which national datasets are loaded | `config/national.yaml` | Yes |
| How far back to collect, speed, text recognition | A file called `.env`; see "Settings" in the [technical reference](docs/REFERENCE.md#settings-env) | Yes |
| How anything is calculated or displayed | The code; see section 8 | Yes |

The files in `config` (or your own in `private`) are plain text and hold every decision about *what* to track. The code
decides *how*. Most changes people ask for are changes to those files.

## 6. Where it might miss things

Treat NHS Board Radar as a way to find passages worth reading. It is not a complete record, for these
reasons.

**Papers it does not have**

- **Sites that refuse automated visits.** Cheshire and Wirral Partnership always has, so its papers need saving
  by hand (section 7). Others refuse for a few days and then relent, as several did in December 2026. The tool
  asks each once per run and picks up where it left off.
- **Papers published somewhere unexpected.** Boards that meet jointly sometimes publish on another
  organisation's site or a partnership site. When checked in December 2026, 82 of 83 organisations
  had a board paper from the last three months.
- **Pages that move.** NHS websites are reorganised often. A page that stops working shows on
  Coverage and health; the tool tries to find the new one after repeated failures but does not always
  succeed.
- **Only the last three months of board papers** are collected on each run, and only the newest one to three
  of each other kind of document (annual report, strategy and so on).
- **Private board sessions** and papers marked "to follow" are never published, so never collected.
- **Very large files** (over 200 MB) are skipped.

**Text it cannot read**

- **Scanned pages and pictures of tables.** The Mac's text recognition reads most of them, with
  occasional misread words. About 600 pages remain unreadable; the Organisations page shows "Pages
  without text" for each document.
- **Charts and images.** Words in large pictures are read on a Mac, with mistakes in small print. What a chart shows
  is invisible to the tool, and so are charts drawn as shapes.

**Meaning it cannot judge**

- **It matches words; it does not understand them.** A board saying "we have no plans for a
  merger" scores the same as one announcing a programme. A topic described in words that are not
  on a theme's list is missed entirely.
- **Acronyms with several meanings** can be miscounted, even with the "needs another match" option.
- **Nobody has measured how accurate the tagging is.** No sample of pages has been checked by hand
  against the tags, so there is no figure for how much is missed or wrongly included.
- **Long papers score higher** simply because they have more pages. Charts and maps show a share of
  pages to allow for this; the priority score does not.

**Dates and document types**

- **Meeting dates are worked out** from link wording, web addresses and the first pages. In a check
  against the date printed in the document, about two thirds matched within a week and nine in ten
  within 45 days. Around 100 documents have no date and are left out of trends.
- **Document types are guessed from titles.** A strategy can be filed as a board paper or the
  reverse.

**Signals, ranking and national figures**

- **Signals are rules of thumb.** The thresholds in them are judgement calls, and a signal is a
  prompt to read, never a conclusion.
- **The priority rank is relative.** It compares organisations of the same type with each other, so
  someone is always first even in a quiet month.
- **Everything looks "new" at first.** New and rank-movement markers only mean something from the
  second week of use.
- **National figures lag** by one to three months, small numbers are hidden by the publisher, and
  counts are not adjusted for population, so large organisations sit higher.

**Scope**

- Only mental health trusts and integrated care boards in England are set up. Acute, community and
  ambulance trusts can be added but have not been tested.

## 7. If something goes wrong

| What you see | What to do |
|---|---|
| The dashboard does not open | Start it again and read the last lines in the text window. If it mentions an error, run the set-up file: on Windows, **Repair NHS Board Radar** in the Start menu; on a Mac, **Set up NHS Board Radar.command** |
| Set-up stops with "SET-UP DID NOT FINISH" | Check the internet connection and run it again; it carries on from where it stopped |
| The dashboard is empty | Manage, Run, **Collect everything now** |
| Charts did not change after editing a theme | Manage, Themes, **Read the papers again now**, then Refresh on the Run tab |
| An organisation shows no recent papers | Coverage and health shows why. If its page moved: Manage, Edit organisation, **Find automatically**, then **Test listings**, then **Save** |
| A site is "Blocked" | Download its papers yourself in a browser, put the files in `data/inbox/` inside a folder named with the organisation's code (shown on its page, for example `RXA`), then ask a technical colleague to run `uv run papers ingest` |
| A page shows a red error box | Press Refresh in the browser. If it returns, copy the text of the box to whoever maintains the code |
| The Mac is running out of space | Use **Manage**, **Storage**. Do not delete `data/paperscraper.db`, `data/corpus` or `data/backups` by hand, and exclude the project folder from any disk clean-up app |
| The dashboard is suddenly empty and the papers were collected before | The database file has been lost. Ask a technical colleague to run `uv run papers rebuild`, then `uv run papers national` and `uv run papers run`. It takes about 20 minutes and rebuilds everything from the saved papers |

## 8. For whoever maintains the code

Everything in sections 1 to 7 can be done without reading code. This section is for changing how the
tool behaves.

**Layout**

```
Set up NHS Board Radar.command   installs uv, Python, the libraries and Chromium
Start NHS Board Radar.command    runs the dashboard on localhost:8501, setting up first if needed (both have .bat versions)
packaging/                    the Windows installer, the Mac download and the check that opens them
config/                       what to track: organisations, listing pages, themes, document types, national datasets
src/paperscraper/charts.py    the dashboard's charts and their colours
src/paperscraper/drawing.py   the map and the small trend lines
src/paperscraper/tracking.py  share of pages by theme, over time and against other organisations
src/paperscraper/             the tool: one module per stage (discover, http, extract, analyse, signals, priority, digest ...)
dashboard/app.py              the dashboard, one function per page (its look, font and logo are in dashboard/static, its base colours in .streamlit/config.toml)
tests/                        pytest; no test touches the network
data/                         everything collected; not in git
```

**Working on it**

```bash
uv sync
```

```bash
uv run pytest
```

```bash
uv run ruff check .
```

```bash
uv run papers --help
```

- The dashboard and the `papers` command share the same code and database, so anything the dashboard
  does can also be run from the terminal.
- Each stage records what it has done in the database, so a run that stops can simply be started
  again.
- `src/paperscraper/themes.py` rewrites only the block of the theme being edited, which is why the
  comments and the signal rules in `config/taxonomy.yaml` survive edits made from the dashboard.
- After changing the theme file by hand, run `uv run papers analyse`.
- After changing how dates, document types or signals are worked out, run `uv run papers tidy` and
  `uv run papers signals`.
- The `data` folder holds names of NHS staff. Keep it out of git and off shared drives.
