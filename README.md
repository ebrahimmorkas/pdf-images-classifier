# PDF Row Classifier

Upload a weekly report PDF and every row (N photos + text) is classified as
**Medical (Tibb / طب)**, **Sports (Riyadat / رياضة)** or **Cleaning (Nazafat / نظافة)**.
Results appear in the browser one row at a time.

Everything runs locally on this PC with free, open-source models — no API keys, no cost.

## Start

- **Desktop window (recommended):** double-click **`PDF Classifier.lnk`**
  (runs `pythonw -m app.gui`; closing the window stops everything).
- **Browser:** double-click `start.bat` → opens http://localhost:8000.

## Packaging notes

`tools\make_package.ps1` ships the code compiled (`.pyc`, docstrings stripped) and the
page embedded in `app\_ui.pyc`, so there is no readable source in the zip. The `.pyc`
files only run on Python 3.12, which is exactly what `install.ps1` installs.
After changing code, check classification is unchanged with
`tools\snapshot_results.py` (before/after) + `tools\compare_snapshots.py`.

## Installing on another computer

1. On this PC run `powershell -ExecutionPolicy Bypass -File tools\make_package.ps1`
   → creates `dist\PDF-Classifier-Setup.zip` (small; contains only the app files).
2. Copy the zip to the other computer, extract it, double-click **`install.bat`**
   (needs internet once, ~2 GB, 10–30 min). Details: `HOW TO INSTALL.txt`.
3. Start with the **PDF Classifier** icon on the Desktop.

The installer puts Python in `%LOCALAPPDATA%\Programs\Python\Python312` and the
app's libraries in `%LOCALAPPDATA%\PDFClassifier\venv` (no admin rights needed).
To uninstall: delete those two folders, the app folder and the Desktop shortcut.

## How a row is classified

Per photo, strongest evidence first:

1. **Category tag under the photo** (`الطب`, `الرياضة`, `النظافة`) — newer reports print these.
2. **The recognised activity** — its official category in `activities.json` (only when the match is certain).
3. **Text written inside the photo** (banners/posters, read by OCR).
4. **Keywords in the row text** (English + Arabic script, see `keywords.json`).
   If the image model disagrees with the text, the text wins and the result is
   marked *"image was probably misclassified"*.
5. **Image model** (OpenAI CLIP, zero-shot). It also has a "not conclusive" class for
   group photos / meetings, so it does not guess blindly.

If the photos of one row end up in different categories, the row is shown as **Mixed**.

Digital PDFs: text is read directly from the PDF (~1 s per row).
Scanned PDFs (each page is one picture): text is read with OCR (~5–15 s per row).

## Activities and counts

Every row of the PDF is one activity. Its description is compared with the templates in
`activities.json`, ignoring the parts that change (Jamaat name, number of participants).
Uncertain matches are marked *"please check"* and can be changed in the **Activity** list;
an activity that is not in the list is counted as "Other / not identified".

The Excel keeps everything on one sheet, in blocks side by side:

| columns | content |
|---|---|
| A–E | Jamiat, Jamaat, "done" per category (as before) |
| F–J | per Jamaat: total, Tibb / Riyadah / Nazafat counts, each activity with its count |
| L–P | per Jamiat: total and Tibb / Riyadah / Nazafat counts |
| R–W | per Jamiat and activity: times performed, number of Jamaats, and which Jamaats |

## Settings

`config.json`

| key | meaning |
|---|---|
| `images_per_row` | expected photos per row (default 2; can also be changed on the web page) |
| `render_dpi` / `ocr_dpi` | resolution for photo detection / OCR |
| `ocr_text_inside_photos` | read banners inside photos (slower) |
| `default_category` | used when there is no clear evidence (e.g. committee meetings / structure exhibitions) — default `medical`; set to `null` to show "Uncertain" instead |
| `image_min_confidence` | below this the image model is treated as "not conclusive" |

`jamaats.json` — official Jamaat list (English name, Jamiat, Arabic name). The Arabic title of
each row is matched to it, and the Excel gets the **English** Jamaat and Jamiat names only.
Matches that are not certain are marked *"please check"* on the page with possible names to click.
To update the list: `.venv\Scripts\python.exe tools\import_jamaats.py "Existing Biweekly Report Excel.xlsx"` (sheet `Jamaats`), then restart.

`activities.json` — official activities (programs) with their description template and category.
Made from the `Programs` sheet of the biweekly report workbook; when a program is added or reworded run
`.venv\Scripts\python.exe tools\import_activities.py "Existing Biweekly Report Excel.xlsx"`, then restart.

`keywords.json` — add/remove keywords per category (weight 3 strong … 1 weak). Restart after editing.

## Memory use / computer resources

- The website itself is small (~80 MB) and never loads the AI models.
- Each PDF is processed in its own temporary worker process (~1.5–2 GB while working).
  Inside it, the PDF is read page by page and each row's data is freed before the next row.
- When the PDF is finished — or you close the tab / upload another PDF — the worker
  process exits and **all** its memory and CPU go back to Windows (back to ~80 MB).
- The temporary copy of the uploaded PDF is deleted when the job ends.

## Internet

Nothing is uploaded anywhere — everything runs on this PC. The only internet use is
the AI-model library checking Hugging Face for a newer model version when a job starts.
If there is no internet (or it fails/hangs), a 3-second check notices and the job
continues with the models already saved on this PC. Excel generation never needs internet.

## Developer tools

```
.venv\Scripts\python.exe tools\run_cli.py  "file.pdf"          # classify in the terminal
.venv\Scripts\python.exe tools\debug_rows.py "file.pdf" outdir 1 2   # draw detected rows/photos
.venv\Scripts\python.exe tools\debug_ocr.py "file.pdf" page row     # show OCR text of a row
.venv\Scripts\python.exe tools\batch_report.py samples report.txt  # run a whole folder
```
