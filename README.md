<p align="center">
  <img src="docs/images/banner.png" alt="NHS Board Radar. Search the board papers of NHS trusts and integrated care boards in one place." width="100%">
</p>

# NHS Board Radar

NHS Board Radar downloads public board papers from NHS trusts and integrated care boards (ICBs) in England, searches every page for the topics you care about, and shows you which organisations are discussing them most.

NHS boards publish detailed papers covering their priorities, budgets, risks, and service changes. The problem is volume: a typical board pack runs to around 240 pages (the longest collected so far is 759), and every organisation hosts them differently. This tool gathers them automatically, lets you search across all of them in one place, and links straight to the exact page in the original document.

It comes pre-configured with 47 mental health trusts and 36 ICBs, and runs entirely on your own computer.

**[Download for Windows or Mac](#get-started)** · **[See what you get](#what-you-get)** · **[Read the guide](GUIDE.md)**

---

## What you get

**Organisation briefings**  
A one-page view of any trust or ICB showing why it stands out, which topics its board keeps returning to, and when they were discussed.

<p><img src="docs/images/briefing.png" alt="Briefing page for one trust: its rank, its latest board paper, the reasons to look at it now with quotes from its papers, and a chart comparing its topics with other mental health trusts" width="100%"></p>

**Priority rankings**  
Every organisation ranked by how frequently its board discusses your topics, whether that attention is rising or falling, and any notable changes flagged by the tool.

<p><img src="docs/images/week.png" alt="This week page: the organisation to look at first with its score and a quote, the fastest growing topic, new signals, a map of England, and ranked lists of organisations, topics and changes" width="100%"></p>

<p><img src="docs/images/worklist.png" alt="Worklist page: every organisation in order with its score, the reasons it is there and how far it has moved, beside a summary of the one chosen" width="100%"></p>

<p><img src="docs/images/topics.png" alt="Themes page: a card for each topic with its share of pages, whether it is rising, steady or falling, and its trend" width="100%"></p>

**Full-text search across every paper**  
Search for any phrase and read the exact context boards have written. One click opens the original PDF at that page.

<p><img src="docs/images/search.png" alt="Search results for the phrase digital inclusion: 120 pages across 44 organisations, with excerpts, links to each page, and a chart of who mentions it most" width="100%"></p>

**National map**  
A map of England's ICBs showing where a topic is getting the most attention regionally.

<p><img src="docs/images/map.png" alt="Map of England's integrated care boards shaded by the share of pages that mention data and technology, between a ranked list and a summary of the board chosen" width="100%"></p>

*(Note: The screenshots above use real board papers, but the organisation names are invented, some quotes have been swapped between papers, and the map figures have been shuffled between areas. Do not read them as findings about any real NHS organisation.)*

---

## Tailoring it to your work

The tool comes with a few general topics built in (finance, staffing, patient safety, and data and technology among them) so you can explore it straight away. To track your own area, you add a **theme**: a simple list of words and phrases.

<p><img src="docs/images/theme.png" alt="The form for adding a theme, filled in for type 2 diabetes and weight, with phrases such as diabetes prevention and weight management" width="100%"></p>

Save your theme, click **Read the papers again now**, and the charts update in a couple of minutes.

| If you work on | Example phrases to track |
| :--- | :--- |
| **Sleep** | insomnia, sleep clinic, sleep disorder, sleep hygiene |
| **Diabetes and weight** | type 2 diabetes, diabetes prevention, weight management, structured education |
| **Back and joint pain** | musculoskeletal, physiotherapy waiting list, chronic pain, pain management |
| **Respiratory** | COPD, asthma, pulmonary rehabilitation, inhaler technique |
| **Digital products** | digital inclusion, digital exclusion, app library, your product's name, competitors |

**Tip:** Track the underlying problem as well as your solution. Boards write about waiting lists and stretched teams far more often than they mention specific apps or suppliers.

---

## How it runs

* **Completely private:** Everything stays in a folder on your computer. There is no account to create, and your topics are never sent anywhere.
* **No AI:** It matches the exact words and phrases you choose, with rarer terms weighted more heavily. You can always see why a page was picked.
* **Respectful of NHS websites:** It only reads public pages, spaces out its requests so it does not overload trust websites, and stops if a site blocks automated access.

---

## Get started

You will need Windows 10 or 11, or a Mac, with about 8 GB of free space and an internet connection. You do not need an administrator password.

### Windows
**[Download for Windows](https://github.com/HazzJC/nhs-board-radar/releases/latest/download/NHS-Board-Radar-Windows-Setup.exe)**
1. Open the downloaded file and follow the installer steps.
2. Double-click the **NHS Board Radar** icon on your desktop.

*If you see "Windows protected your PC", click **More info**, then **Run anyway**.*

### Mac
**[Download for Mac](https://github.com/HazzJC/nhs-board-radar/releases/latest/download/NHS-Board-Radar-Mac.zip)**
1. Unzip the download and move the folder into **Documents**.
2. Open the folder and double-click **Start NHS Board Radar**.

*If you see "Cannot be opened", go to **System Settings > Privacy & Security** and click **Open Anyway**.*

### First-time setup
The first time you open it, a window of scrolling text will appear for a few minutes while it sets itself up, and then the app will open in your web browser. Go to **Manage > Run > Collect everything now** and allow about an hour for the initial download. After that, weekly updates take a few minutes.

* **Why the security warning?** Operating systems warn you about any free software that has not been signed with a paid developer certificate. If you are on a work laptop, your IT team may need to approve it.
* **Windows note:** Every release is automatically installed and tested on a clean Windows machine, though it has not yet been tested manually on a personal Windows PC. Please [report an issue](https://github.com/HazzJC/nhs-board-radar/issues) if anything looks wrong. Windows also cannot read scanned (image-only) PDFs, so a small number of papers will only be partly searchable.

For a screen-by-screen walkthrough, see the **[plain-English guide](GUIDE.md)**.

---

## Limitations

* **No sentiment analysis:** The tool counts how often words appear; it cannot tell whether a board is in favour of something or against it. Always read the linked page before acting on it.
* **Attention is not buying intent:** A high ranking means an organisation is worth reading first, not that it is ready to procure.
* **Public papers only:** Private board sessions and unpublished papers are not included.
* **Coverage gaps:** It will miss discussions that use different wording to your list, and a few NHS websites block automated collection. Accuracy has not been formally measured. See the [full list of known limits](docs/REFERENCE.md#limitations).
* **Default scope:** Starts with 47 mental health trusts and 36 ICBs in England. You can add acute, community, and ambulance trusts, though those have not been tested yet.

---

## Common questions

**Is it free to use for commercial work?**  
Yes. The software is open source under the Apache 2.0 licence, which allows commercial use. The board papers themselves remain the copyright of the NHS organisations that published them, so keep your collection for internal use, quote short extracts, and link back to the original.

**Is this an official NHS product?**  
No. It is an independent project and is not affiliated with or endorsed by the NHS.

**Can I share results with my team?**  
The tool runs on one computer without logins, but you can export spreadsheets, weekly summaries, or bundles of relevant pages to share.

**Something else?**  
[Open an issue or ask a question](https://github.com/HazzJC/nhs-board-radar/issues) (requires a free GitHub account).

---

## For technical readers

NHS Board Radar is a Python tool with a Streamlit dashboard, a SQLite database, and a CLI. See the [technical reference](docs/REFERENCE.md) for terminal installation, commands, configuration, pipeline stages, and troubleshooting.

## Background and acknowledgements

NHS Board Radar is a new codebase written from scratch in late 2026.

The concept builds on [`board_paper_scraper`](https://github.com/rishan-doccla/board_paper_scraper) by Rishan Rahman ([`rishan-doccla`](https://github.com/rishan-doccla)) and Simona Lihosithova ([`smlht`](https://github.com/smlht)), and `NHSTrustPaperScraper`, an earlier project built on top of it that is no longer public. No code from either project is included here. Their lists of trust and ICB URLs were used as an initial starting point for `config/sources.yaml`, and every entry has since been re-checked or replaced.

The Python package, CLI command, and environment variables keep their original working names (`paperscraper`, `papers`, and `PAPERSCRAPER_`).

## Licence and data

The code is licensed under Apache-2.0 (see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE)).

This licence covers the software only. Collected board papers remain the copyright of their publishing organisations. National datasets from NHS England and the ICB boundaries in `config/geo/` (Office for National Statistics) are published under the Open Government Licence v3.0. The `data/` folder is never committed.
