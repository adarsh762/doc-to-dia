import os
import io
import re
from flask import Flask, request, jsonify, render_template
from dotenv import load_dotenv
from groq import Groq
from PyPDF2 import PdfReader
from PIL import Image
import pytesseract
from pdf2image import convert_from_bytes
import docx

load_dotenv()

app = Flask(__name__)
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# --- Windows only: uncomment if tesseract isn't found ---
import platform
if platform.system() == "Windows":
    pytesseract.pytesseract.tesseract_cmd = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")

MODEL = "llama-3.1-8b-instant"  # bigger free daily quota; swap to llama-3.3-70b-versatile for final polish runs

DIAGRAM_INSTRUCTIONS = {
    "flowchart": 'A flowchart describing the main process/workflow (use "flowchart LR"). Do NOT use subgraphs in the flowchart — keep it a simple linear/branching sequence of nodes.',
   "sequenceDiagram": 'A sequence diagram describing interactions between components/actors (use "sequenceDiagram"). Use ONLY "participant" declarations and arrows like "A->>B: message". NEVER use subgraph or end blocks in a sequence diagram — that syntax does not exist for sequence diagrams and will break it.',
    "architecture": 'An architecture diagram describing system components and how they connect (use "graph TD" with subgraphs).'
}

SYNTAX_RULES = """
STRICT MERMAID SYNTAX RULES (follow exactly):
- The diagram type declaration (e.g. "flowchart LR", "graph TD", "sequenceDiagram") MUST be on its own line, followed by a newline, before any nodes or connections.
- Node IDs must be simple alphanumeric words with no spaces (e.g. A, DataLayer, ModelAPI).
- A node's ID must NEVER be the same as its parent subgraph's ID. If a subgraph is called "ModelTraining", no node inside it can also be called "ModelTraining" — rename the node (e.g. "ModelTrainingStep").
- Node LABELS go inside square brackets and must NOT contain parentheses (), colons :, quotes, or the ampersand (&) character. Use the word "and" instead of "&". Plain words only.
- For architecture diagrams, use "graph TD" and wrap groups using:
  subgraph SubgraphID[Subgraph Label]
    NodeA[Label A]
  end
- Every subgraph must have a matching "end" on its own line.
- Do not use markdown fences (no triple backticks).
- Do not add comments (no %% lines).

EXAMPLE architecture diagram:
graph TD
  subgraph Frontend[Frontend Layer]
    UI[User Interface]
  end
  subgraph Backend[Backend Layer]
    API[API Server]
    DB[(Database)]
  end
  UI --> API
  API --> DB
"""

# ---------- Text extraction ----------

def extract_from_pdf(file_bytes):
    reader = PdfReader(io.BytesIO(file_bytes))
    text = ""
    for page in reader.pages:
        text += page.extract_text() or ""

    if len(text.strip()) < 100:
        try:
            images = convert_from_bytes(file_bytes)
            ocr_text = "".join(pytesseract.image_to_string(img) for img in images)
            if len(ocr_text.strip()) > len(text.strip()):
                text = ocr_text
        except Exception as e:
            print("OCR fallback for PDF failed:", e)

    return text

def extract_from_image(file_bytes):
    img = Image.open(io.BytesIO(file_bytes))
    return pytesseract.image_to_string(img)

def extract_from_docx(file_bytes):
    document = docx.Document(io.BytesIO(file_bytes))
    return "\n".join(p.text for p in document.paragraphs)

def extract_text(file):
    filename = file.filename.lower()
    file_bytes = file.read()

    if filename.endswith(".pdf"):
        return extract_from_pdf(file_bytes)
    elif filename.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp")):
        return extract_from_image(file_bytes)
    elif filename.endswith(".docx"):
        return extract_from_docx(file_bytes)
    else:
        return file_bytes.decode("utf-8", errors="ignore")

# ---------- Mermaid code cleanup ----------

def fix_missing_newline(code):
    code = code.strip()
    pattern = r'^(flowchart\s+(LR|TD|TB|RL|BT)|graph\s+(LR|TD|TB|RL|BT)|sequenceDiagram)\s+(?=\S)'
    return re.sub(pattern, r'\1\n', code, count=1)

def fix_subgraph_ids(code):
    def repl(match):
        id_part = match.group(1)
        label_part = match.group(2)
        clean_id = re.sub(r'\s+', '', id_part)
        return f'subgraph {clean_id}[{label_part}]'
    return re.sub(r'subgraph\s+([^\[\n]+)\[([^\]]+)\]', repl, code)

def strip_parens_in_labels(code):
    def repl(match):
        label = match.group(1)
        clean = label.replace('(', '').replace(')', '')
        return f'[{clean}]'
    return re.sub(r'\[([^\[\]]+)\]', repl, code)

def fix_ampersands_in_labels(code):
    def repl(match):
        label = match.group(1)
        clean = label.replace('&', 'and')
        return f'[{clean}]'
    return re.sub(r'\[([^\[\]]+)\]', repl, code)

def fix_unbalanced_subgraphs(code):
    subgraph_count = len(re.findall(r'^\s*subgraph\b', code, re.MULTILINE))
    end_count = len(re.findall(r'^\s*end\s*$', code, re.MULTILINE))

    if subgraph_count == end_count:
        return code  # balanced, leave as-is

    # Unbalanced — strip subgraph wrapping entirely as a safe fallback
    lines = code.split("\n")
    cleaned_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("subgraph "):
            continue
        if stripped == "end":
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines)

def strip_subgraphs_from_sequence(code):
    if not code.strip().startswith("sequenceDiagram"):
        return code
    lines = code.split("\n")
    cleaned = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("subgraph ") or stripped == "end":
            continue
        cleaned.append(line)
    return "\n".join(cleaned)

def fix_id_collisions(code):
    subgraph_ids = set(re.findall(r'subgraph\s+(\w+)\[', code))

    for sid in subgraph_ids:
        node_decl_pattern = rf'\b{re.escape(sid)}\['
        matches = list(re.finditer(node_decl_pattern, code))
        if len(matches) <= 1:
            continue

        new_id = sid + "Node"
        lines = code.split("\n")
        for i, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith("subgraph "):
                continue
            line = re.sub(rf'\b{re.escape(sid)}\[', f'{new_id}[', line)
            line = re.sub(rf'\b{re.escape(sid)}\b(?!\[)', new_id, line)
            lines[i] = line
        code = "\n".join(lines)

    return code

def strip_code_fences(code):
    code = code.strip()
    if code.startswith("```"):
        code = code.strip("`")
        if code.lower().startswith("mermaid"):
            code = code[7:]
    return code.strip()

def sanitize_mermaid(code):
    original = code
    try:
        code = fix_missing_newline(code)
        code = fix_subgraph_ids(code)
        code = strip_parens_in_labels(code)
        code = fix_ampersands_in_labels(code)
        code = fix_id_collisions(code)
        code = fix_unbalanced_subgraphs(code)
        code = strip_subgraphs_from_sequence(code)
        return code
    except Exception as e:
        print(f"sanitize_mermaid failed, returning original: {e}")
        return original
    
# ---------- AI calls ----------

def call_groq(prompt, max_tokens=3000):
    try:
        completion = client.chat.completions.create(
            model=MODEL,
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}]
        )
        return completion.choices[0].message.content, None
    except Exception as e:
        msg = str(e).lower()
        if "rate limit" in msg or "429" in msg:
            return None, "rate_limit"
        return None, "unknown"

def parse_delimited_response(raw_text):
    def extract(start_marker, end_marker):
        pattern = re.escape(start_marker) + r"(.*?)" + re.escape(end_marker)
        m = re.search(pattern, raw_text, re.DOTALL)
        return m.group(1).strip() if m else None

    flowchart = extract("===FLOWCHART===", "===SEQUENCE===")
    sequence = extract("===SEQUENCE===", "===ARCHITECTURE===")
    architecture = extract("===ARCHITECTURE===", "===END===")

    if architecture is None:
        m = re.search(re.escape("===ARCHITECTURE===") + r"(.*)", raw_text, re.DOTALL)
        architecture = m.group(1).strip() if m else None

    return flowchart, sequence, architecture

def _try_generate_diagrams(doc_text):
    prompt = f"""You are a software architecture assistant. Read the documentation below and generate three Mermaid.js diagrams.

{SYNTAX_RULES}

Keep each diagram concise (under 12 nodes/steps).

Respond in EXACTLY this format, with these exact delimiter lines on their own, nothing else before, between, or after:

===FLOWCHART===
(flowchart mermaid code)
===SEQUENCE===
(sequence diagram mermaid code)
===ARCHITECTURE===
(architecture mermaid code)
===END===

Documentation:
{doc_text}
"""

    raw_text, error = call_groq(prompt)

    if error == "rate_limit":
        return None, {"error": "rate_limit", "message": "Groq's free tier rate limit was hit. Wait a bit and try again."}, 429
    if error == "unknown" or raw_text is None:
        return None, {"error": "api_error", "message": "Something went wrong calling the AI. Try again."}, 500

    flowchart, sequence, architecture = parse_delimited_response(raw_text)

    if not flowchart or not sequence or not architecture:
        return None, {"error": "parse_error", "message": "AI response wasn't in the expected format.", "raw": raw_text}, 500

    return {
        "flowchart": strip_code_fences(flowchart),
        "sequenceDiagram": strip_code_fences(sequence),
        "architecture": strip_code_fences(architecture),
    }, None, None

def build_diagrams(doc_text):
    doc_text = doc_text[:6000]

    diagrams, err, status = _try_generate_diagrams(doc_text)
    if err and err.get("error") == "parse_error":
        diagrams, err, status = _try_generate_diagrams(doc_text)  # one retry

    if err:
        return None, err, status

    for key in ["flowchart", "sequenceDiagram", "architecture"]:
        print(f"--- BEFORE sanitize [{key}] ---")
        print(repr(diagrams[key])[:300])
        diagrams[key] = sanitize_mermaid(diagrams[key])
        print(f"--- AFTER sanitize [{key}] ---")
        print(repr(diagrams[key])[:300])

    diagrams["docText"] = doc_text
    return diagrams, None, None

# ---------- Routes ----------

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/generate", methods=["POST"])
def generate():
    if "file" not in request.files:
        return jsonify({"error": "no_file"}), 400

    file = request.files["file"]

    try:
        doc_text = extract_text(file)
    except Exception as e:
        print("Extraction error:", e)
        return jsonify({"error": "extract_error", "message": "Couldn't read that file. Try a different format."}), 400

    if not doc_text.strip():
        return jsonify({"error": "empty_doc", "message": "No readable text found (image/scan might be too blurry)."}), 400

    if len(doc_text.strip()) < 50:
        return jsonify({"error": "low_content", "message": "Not enough documentation text found in that file."}), 400

    diagrams, err, status = build_diagrams(doc_text)
    if err:
        return jsonify(err), status

    response = jsonify(diagrams)
    response.headers["Cache-Control"] = "no-store"
    return response

@app.route("/generate-text", methods=["POST"])
def generate_text():
    data = request.get_json()
    doc_text = (data or {}).get("text", "")

    if not doc_text.strip():
        return jsonify({"error": "empty_doc", "message": "Paste some text first!"}), 400
    if len(doc_text.strip()) < 50:
        return jsonify({"error": "low_content", "message": "That's too short to generate meaningful diagrams from."}), 400

    diagrams, err, status = build_diagrams(doc_text)
    if err:
        return jsonify(err), status

    response = jsonify(diagrams)
    response.headers["Cache-Control"] = "no-store"
    return response

@app.route("/regenerate", methods=["POST"])
def regenerate():
    data = request.get_json()
    diagram_type = data.get("diagramType")
    doc_text = data.get("docText", "")[:6000]

    if diagram_type not in DIAGRAM_INSTRUCTIONS:
        return jsonify({"error": "bad_type"}), 400
    if not doc_text.strip():
        return jsonify({"error": "empty_doc"}), 400

    prompt = f"""You are a software architecture assistant. Read the documentation below and generate ONE Mermaid.js diagram.

{SYNTAX_RULES}

Generate: {DIAGRAM_INSTRUCTIONS[diagram_type]}

Respond ONLY with the raw Mermaid code. No explanation, no markdown fences, no extra text.

Documentation:
{doc_text}
"""

    raw_text, error = call_groq(prompt, max_tokens=1200)

    if error == "rate_limit":
        return jsonify({"error": "rate_limit", "message": "Rate limit hit. Wait a bit and try again."}), 429
    if error == "unknown" or raw_text is None:
        return jsonify({"error": "api_error", "message": "Something went wrong. Try again."}), 500

    code = sanitize_mermaid(strip_code_fences(raw_text))

    response = jsonify({"diagramType": diagram_type, "code": code})
    response.headers["Cache-Control"] = "no-store"
    return response

if __name__ == "__main__":
    app.run(debug=True, port=5000)