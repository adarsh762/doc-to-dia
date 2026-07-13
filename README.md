# Documentation → Diagrams

Turn any piece of documentation — a PDF, a Word doc, a screenshot, or just pasted text — into three auto-generated diagrams:

- **Flowchart** — the main process/workflow
- **Sequence Diagram** — how components/actors interact
- **Architecture Diagram** — how the system's pieces connect

Built with **Flask + Groq (LLM API) + Mermaid.js**, with OCR support so it can read text out of screenshots and scanned PDFs too.

![Landing page](screenshots/landing-page.png)

---

## Features

- **Upload a file** — PDF, DOCX, TXT/MD, or an image (PNG/JPG/etc.)
- **Paste text directly** — no file needed, just paste your notes/docs
- **OCR built in** — reads text from screenshots and scanned (image-only) PDFs using Tesseract
- **Three diagrams generated together** — flowchart, sequence diagram, and architecture diagram, all from the same input
- **Regenerate individually** — not happy with one diagram? Regenerate just that one without redoing the others
- **Export** — download any diagram as SVG or PNG
- **Friendly error handling** — clear messages for empty files, low-content input, or AI/rate-limit hiccups
- **Playful UI** — pastel colors, cute avatars per diagram, loading states

---

## Examples

### Pasted text → Flowchart
Paste a block of documentation text (e.g. an ML project lifecycle description) and get a clean flowchart of the process:

![Pasted text generating a flowchart](screenshots/text1.png)

### Pasted text → Sequence Diagram + Architecture Diagram
The same input also produces a sequence diagram of how components interact, and an architecture diagram grouping the system into layers:

![Pasted text generating a sequence diagram and architecture diagram](screenshots/text2.png)

### Uploaded document → Flowchart
Uploading a PDF/DOCX works the same way — text is extracted automatically and turned into a flowchart:

![Uploaded document generating a flowchart](screenshots/document1.png)

### Uploaded document → Sequence Diagram + Architecture Diagram
And the matching sequence + architecture diagrams from that same uploaded document:

![Uploaded document generating a sequence diagram and architecture diagram](screenshots/document2.png)

---

## Tech Stack

| Layer | Tool |
|---|---|
| Backend | Flask (Python) |
| AI | Groq API (`llama-3.1-8b-instant`) |
| Diagram rendering | Mermaid.js (client-side, in-browser) |
| PDF parsing | PyPDF2 |
| DOCX parsing | python-docx |
| OCR (images & scanned PDFs) | Tesseract via `pytesseract` + `pdf2image` |

---

## Setup

### 1. Clone/download this project and open a terminal in the folder

### 2. Create and activate a virtual environment

```bash
python -m venv venv
```

- Windows: `venv\Scripts\activate`
- Mac/Linux: `source venv/bin/activate`

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Install Tesseract OCR (one-time, system-level install, not a Python package)

- **Windows:** `winget install --id UB-Mannheim.TesseractOCR` (or download from the [UB-Mannheim releases page](https://github.com/UB-Mannheim/tesseract/releases))
- **Mac:** `brew install tesseract poppler`
- **Linux:** `sudo apt-get install tesseract-ocr poppler-utils`

If Windows can't auto-detect it, set the path directly near the top of `app.py`:

```python
pytesseract.pytesseract.tesseract_cmd = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")
```

### 5. Add your Groq API key

Create a `.env` file in the project root:

```
GROQ_API_KEY=your_key_here
```

Get a free key at [console.groq.com/keys](https://console.groq.com/keys).

### 6. Run it

```bash
python app.py
```

Open **http://localhost:5000** in your browser.

---

## Great for studying

This tool doubles as a study aid, pasting lecture notes, textbook sections, or your own written summaries and instantly seeing them as a flowchart or sequence diagram makes it much easier to spot the actual structure of a process, instead of re-reading paragraphs. Turning a page of text into a visual is often the fastest way to tell if you actually understood it.

---

## Known behavior

- **Occasionally a diagram may need one regenerate.** The AI generates diagram code (Mermaid syntax) that's usually valid, but every so often it produces something the renderer can't parse on the first attempt (e.g. an unusual character or formatting slip). The app automatically retries once in the background; if it still fails after that, hit the **Regenerate** button on that specific diagram, you won't lose the other two.
- **Very short or low-content input** (e.g. a screenshot with almost no readable text) will return a friendly "not enough content" message instead of a fake generic diagram.
- **Free-tier API limits:** since this uses Groq's free tier, heavy back-to-back testing can occasionally hit a daily token quota. If generation suddenly stops working, wait a bit and try again — it's a quota reset, not a bug.

---

## Project Structure

```
doc-to-diagram/
├── app.py                 # Flask backend: file/text extraction, AI calls, Mermaid sanitization
├── requirements.txt
├── .env                    # your Groq API key (not committed)
└── templates/
    └── index.html          # frontend: upload/paste UI, diagram rendering, export
```