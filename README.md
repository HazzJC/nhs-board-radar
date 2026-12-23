<p align="center">
  <img src="docs/images/banner.png" alt="NHS Board Radar. Find out which NHS boards are already talking about the problem you solve. Free, no coding, runs on your computer." width="100%">
</p>

<p align="center">
  <b><a href="#what-it-looks-like">See it</a></b> &nbsp;·&nbsp;
  <b><a href="#who-its-for">Who it's for</a></b> &nbsp;·&nbsp;
  <b><a href="#make-it-about-your-product">Make it yours</a></b> &nbsp;·&nbsp;
  <b><a href="#get-started">Get started</a></b> &nbsp;·&nbsp;
  <b><a href="#questions-people-ask">Questions</a></b>
</p>

You've built something that helps patients. Which NHS organisations should you talk to first, and what is on their
minds right now?

**Much of the answer is already public.** NHS trusts and integrated care boards publish the papers their boards
discuss: what is going wrong, what they are spending, what they plan to change. The catch is the reading. A typical
board pack is 240 pages, the longest we have collected is 759, and every organisation puts them somewhere different.

**NHS Board Radar does that reading for you.** It collects the papers, finds every page that mentions your topics,
and shows you who is talking about them most, with a link to the exact page.

## What it looks like

### A one-page briefing on any organisation

Before a meeting, see why an organisation stands out, what its board keeps coming back to, and when.

<img src="docs/images/briefing.png" alt="Briefing page for one NHS trust: its rank, its latest board paper, four reasons to look at it now, and a timeline of the topics its board has discussed" width="100%">

### A list of who to look at first

Every organisation, ranked by how much its board discusses the things you follow, how that is changing, and anything
the tool has flagged.

<img src="docs/images/week.png" alt="Ranked table of NHS organisations with a score, recent activity and the date of the latest board paper" width="100%">

### Search every page at once

Type a phrase and read what boards have actually written. One click opens the original paper at that page.

<img src="docs/images/search.png" alt="Search results for the phrase digital inclusion: 121 pages across 28 organisations, each with an excerpt and a link to the page" width="100%">

### A map of England

See where a topic is getting attention across the country's integrated care boards.

<p align="center"><img src="docs/images/map.png" alt="Map of England's integrated care boards, shaded by how much each one discusses a topic" width="60%"></p>

<sub>These are real screens showing real board papers, but the organisation names are invented and the map's figures have been
shuffled between areas. Please don't read them as findings about any NHS organisation.</sub>

## Who it's for

You don't need a technical background. If you can fill in a web form, you can use it.

| If you work in | You could use it to |
|---|---|
| **Digital therapeutics or digital health** | Find organisations already discussing the problem your product helps with, and prepare for meetings in their own words |
| **Market access, policy or partnerships** | See which priorities are rising or fading, and gather page-referenced evidence for a business case |
| **Research or evaluation** | Compare how organisations describe the same issue, and trace every finding back to its source |
| **The NHS** | See how other boards are handling something you are facing too |

## Make it about your product

The tool arrives with general topics, such as finance, staffing, patient safety, and data and technology, so there
is something to explore on day one. Then you add your own. A topic, which the tool calls a **theme**, is simply a list of
words and phrases:

<img src="docs/images/theme.png" alt="The form for adding a theme, filled in for type 2 diabetes and weight, with phrases such as diabetes prevention and weight management" width="100%">

Save it, press **Read the papers again now**, and the charts catch up in a minute or two. Some starting points:

| If your product helps with | Phrases to follow |
|---|---|
| **Sleep** | insomnia, sleep clinic, sleep disorder, sleep hygiene |
| **Diabetes and weight** | type 2 diabetes, diabetes prevention, weight management, structured education |
| **Back and joint pain** | musculoskeletal, physiotherapy waiting list, chronic pain, pain management |
| **Breathing problems** | COPD, asthma, pulmonary rehabilitation, inhaler technique |
| **Any digital product** | digital inclusion, digital exclusion, app library, your product's name, similar products |

> **Tip.** Follow the *problem* as well as the *product*. Boards write about long waits and stretched teams far more
> often than they write about apps.

## How it works

<p align="center">
  <img src="docs/how-it-works.svg" alt="The five stages: find the board papers page, download new papers, read them page by page, tag pages against themes, and summarise into a ranked list" width="100%">
</p>

- **It stays on your computer.** There is no account to create, and your topics are not sent anywhere.
- **It doesn't use AI.** It looks for the words you choose, so you can always see why a page was picked.
- **It is polite to NHS websites.** It reads public pages only, slowly, and stops if a site says no.

## Get started

<table>
<tr>
<td width="50%" valign="top">

### Windows

**[⬇ Download for Windows](https://github.com/HazzJC/nhs-board-radar/releases/latest/download/NHS-Board-Radar-Windows-Setup.exe)**

1. Open the file you downloaded and follow the steps.
2. Double-click the **NHS Board Radar** icon on your desktop.

*"Windows protected your PC"?* Choose **More info**, then **Run anyway**.

</td>
<td width="50%" valign="top">

### Mac

**[⬇ Download for Mac](https://github.com/HazzJC/nhs-board-radar/releases/latest/download/NHS-Board-Radar-Mac.zip)**

1. Unzip it and move the folder to Documents.
2. Open the folder and double-click **Start NHS Board Radar**.

*"Cannot be opened"?* Go to System Settings, Privacy & Security, and press **Open Anyway**.

</td>
</tr>
</table>

**The first time you open it**, a window of scrolling text appears while it sets itself up. That takes a few minutes, then your
web browser opens. Choose **Manage**, then **Run**, then **Collect everything now**, and allow about an hour. After that, a
weekly update takes a few minutes.

**You'll need** Windows 10 or 11, or a Mac, with about 8 GB of free space and an internet connection. You don't need an
administrator password.

**Why the security warning?** Your computer questions any program that isn't signed with a paid developer certificate, and this
free one isn't. On a work computer, your IT team may need to approve it.

**Using Windows?** Every version is installed and opened automatically on a clean Windows machine before release, but nobody
has tried it by hand on their own PC yet. [Tell us](https://github.com/HazzJC/nhs-board-radar/issues) if anything looks wrong.
Windows can't read scanned pages, so a few papers will only be partly searchable.

Next, the [**plain-English guide**](GUIDE.md) walks through each screen.

## What it can't tell you

- **Whether a board is for or against something.** It counts words; it doesn't understand them. Read the page before you act on it.
- **Who is about to buy.** A high rank means "worth reading first", not "ready to purchase".
- **What was said in private.** Only published papers are included.
- **What isn't there.** It misses topics described in words you didn't list, and a few sites block automated reading.
  Nobody has measured its accuracy. There is a full list of [known limits](docs/REFERENCE.md#limitations).

It starts with 47 mental health trusts and 36 integrated care boards in England. You can add acute, community and
ambulance trusts too, but nobody has tested those yet.

## Questions people ask

<details>
<summary><b>Is it really free, and can I use it for my company?</b></summary>
<br>

Yes to both. The software is open source under the Apache 2.0 licence, which allows commercial use. The board papers
belong to the organisations that wrote them, so quote short extracts, link to the original and don't republish whole papers.
</details>

<details>
<summary><b>Is this an official NHS product?</b></summary>
<br>

No. It is an independent project and is not affiliated with or endorsed by the NHS.
</details>

<details>
<summary><b>Is it all right to collect board papers?</b></summary>
<br>

The papers are published for anyone to read. The tool only opens public pages, goes slowly, and does not work around a site that
refuses it. The papers do name NHS staff, so keep your collection for internal use. This describes how the tool behaves; it is
not legal advice.
</details>

<details>
<summary><b>What does a score mean?</b></summary>
<br>

How often your words come up, with rarer and more telling words counting for more. It measures how much a board talks about
something, not what it thinks of it.
</details>

<details>
<summary><b>Can my team share it?</b></summary>
<br>

It runs on one computer and has no log-ins. You can share a spreadsheet, a weekly summary or a bundle of pages from it.
</details>

<details>
<summary><b>Will anyone see which topics I follow?</b></summary>
<br>

Not through the tool: your topics stay in its folder on your computer. If you share or publish that folder, read
[how to keep your topics private](GUIDE.md#which-file-holds-the-themes) first.
</details>

<details>
<summary><b>What do all these terms mean?</b></summary>
<br>

| Term | Meaning |
|---|---|
| **NHS trust** | An organisation that provides care, such as a hospital group or a mental health service |
| **Integrated care board (ICB)** | The body that plans and pays for NHS care in one part of England |
| **Board paper** | A report written for a public board meeting. A meeting's papers together are a "board pack" |
| **Digital therapeutic (DTx)** | Software used to treat or manage a health condition |
| **Theme** | A topic you follow: a named list of words and phrases |
| **Signal** | A flag the tool raises when it spots something worth reading |
</details>

**Something else?** [Ask a question or report a problem](https://github.com/HazzJC/nhs-board-radar/issues). You'll need a free GitHub account.

## For technical readers

It is a Python tool with a Streamlit dashboard, a SQLite database and a command line. The [technical reference](docs/REFERENCE.md)
covers installing from a terminal, commands, settings, how each stage works and troubleshooting.

## Background and acknowledgements

NHS Board Radar is a new codebase, written from scratch in late 2026.

The idea of collecting board papers this way came from
[board_paper_scraper](https://github.com/rishan-doccla/board_paper_scraper) by Rishan Rahman
([rishan-doccla](https://github.com/rishan-doccla)) and Simona Lihosithova ([smlht](https://github.com/smlht)),
and from NHSTrustPaperScraper, an earlier project built on top of it that is no longer public.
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
