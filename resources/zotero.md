# Ingest a paper from the user's Zotero library

Many users already keep the papers they read in [Zotero](https://www.zotero.org). This resource lets the agent take the PDF from there, so the user doesn't have to upload it. Ingest then goes on as it would for an uploaded PDF.

- **Used from:** [`SKILL.md`](../SKILL.md), step 1 (Ingest the paper), when the user says the paper is in their Zotero library.
- **Runs with:** [`scripts/zotero_fetch.py`](../scripts/zotero_fetch.py). It uses only the Python standard library, and it only reads from Zotero.

## What it needs

- **The Zotero desktop app, version 7 or later, running on the same computer as the agent.** The script reads from Zotero's local API at `http://127.0.0.1:23119`. It needs no API key or zotero.org account. It also finds PDFs that never synced because the user's storage quota was full.
- **The local API turned on (one time).** In Zotero, open Settings → Advanced and turn on "Allow other applications on this computer to communicate with Zotero".

An agent in a cloud sandbox can't reach the user's `127.0.0.1`. In that case, ask the user for the PDF instead.

## Steps for the agent

1. **Search** with the words or the DOI that the user gave you.

   ```bash
   uv run scripts/zotero_fetch.py search "mcinnes umap 2018"
   uv run scripts/zotero_fetch.py search https://doi.org/10.48550/arXiv.1802.03426
   ```

   Each line shows the item key, the year, `pdf` when a PDF is attached, the first author, and the title. Words are matched against the title, creators, and year. A DOI keeps only exact matches.

2. **Confirm the paper.** If more than one paper matches, show the user the list and ask which one they mean.

3. **Fetch it into a work folder** outside the notebook folder, because the copied PDF should not ship with a shared notebook.

   ```bash
   uv run scripts/zotero_fetch.py fetch ABCD2345 --out work/umap
   ```

   | File | What it holds |
   |------|---------------|
   | `paper.pdf` | A copy of the paper's PDF. The original in Zotero's storage is not touched. |
   | `zotero_metadata.json` | Item key, title, authors, year, venue, volume, issue, pages, DOI, URL, and a `link` (`https://doi.org/<DOI>`, or else the URL). `paper_txt_complete` says whether `paper.txt` covers every page. |
   | `paper.txt` | Zotero's own text index of the PDF, when Zotero has one. |

4. **Continue with the PDF branch of step 1 in [`SKILL.md`](../SKILL.md).** The PDF is the source of truth for text, equations, and figures.

## How to use the outputs

- **Banner and citation.** Take the title, authors, year, and link from `zotero_metadata.json`, and check them against the paper's title page. When the two disagree, trust the paper.
- **Quote checks.** Pass `paper.txt` to `check_quotes.py` or `validate_notebook.py --paper` only when `paper_txt_complete` is `true`. Zotero stops indexing a long PDF after a set number of pages, and a partial text would make real quotes look missing. Use `paper.txt` to check quotes, not as your reading copy.

## Privacy: what never goes into the notebook

The user may share the notebook, and their Zotero library holds their private research notes. The script never asks Zotero for notes or annotations, and it drops any stand-alone note that a search happens to return. Highlights made in Zotero live in Zotero's database, not in the PDF, so the copied PDF doesn't carry them. The script also drops tags, collections, and local file paths.

When you write the notebook, keep out:

- Local file paths, which show the user's name and folders.
- Zotero item keys and `zotero://` links, which work only on the user's computer. Use the DOI link instead.
- Collection names, tags, and reading status.

You may give the item key in the handoff message, so that the user can find the paper again.

## Troubleshooting

| Message | Fix |
|---------|-----|
| `Could not reach Zotero` | Open the Zotero desktop app (version 7 or later) on this computer. |
| `Zotero's local API is turned off` | Settings → Advanced → turn on "Allow other applications on this computer to communicate with Zotero". |
| `has no PDF attached` | Attach the PDF in Zotero, or ask the user for it. |
| `not a paper` | The key belongs to a note or a file without a parent item. Pass the paper's key from `search`. For a stand-alone PDF, ask the user to right-click it in Zotero and choose "Create Parent Item". |
| `the file is not on this computer` | The PDF is on another computer or only online. Ask the user to open the item in Zotero, which downloads it, or to give you the PDF. |

## Credits

- **Zotero, [local API](https://www.zotero.org/support/dev/web_api/v3/local_api) (AGPL-3.0):** the read endpoints that `zotero_fetch.py` calls. Their behaviour was checked against Zotero's `server_localAPI.js`. No Zotero code is copied.
