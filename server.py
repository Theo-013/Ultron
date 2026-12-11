"""Ultron local chat server."""
import base64
import io
import json
import os
import re
import sqlite3
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent
STATE = Path(os.environ.get("ULTRON_HOME", Path.home() / ".ultron"))
OLLAMA = urllib.request.build_opener(urllib.request.ProxyHandler({}))
ROUTES = {"chat": "qwen3.5:4b", "code": "qwen2.5-coder:latest",
          "analysis": "qwen3.5:9b", "research": "qwen3.5:9b", "image": "gemma3:4b"}
MAX_FILE = 8 * 1024 * 1024
MAX_BODY = 46 * 1024 * 1024


def ollama(path, payload=None, timeout=180):
    request = urllib.request.Request(
        "http://127.0.0.1:11434" + path,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with OLLAMA.open(request, timeout=timeout) as response:
        return json.load(response)


def installed_models():
    return [model["name"] for model in ollama("/api/tags", timeout=5)["models"]]


def conversation(chat_id):
    with sqlite3.connect(STATE / "history.sqlite3") as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(
            "SELECT role, content, model FROM messages WHERE chat_id=? ORDER BY id", (chat_id,)
        )]


def load_file(item):
    name = str(item["name"])[:255]
    extension = Path(name).suffix.lower()
    data = base64.b64decode(item["data"], validate=True)
    if len(data) > MAX_FILE:
        raise ValueError("Each attachment must be 8 MB or smaller.")
    if extension in {".png", ".jpg", ".jpeg", ".webp"}:
        return name, "", item["data"]
    if extension == ".pdf":
        from pypdf import PdfReader
        pages = []
        for index, page in enumerate(PdfReader(io.BytesIO(data)).pages, 1):
            text = page.extract_text()
            if text.strip():
                pages.append(f"[Page {index}] {text}")
            if sum(map(len, pages)) >= 120000:
                break
        text = "\n".join(pages)
    elif extension == ".docx":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entry = archive.getinfo("word/document.xml")
            if entry.file_size > MAX_FILE:
                raise ValueError("DOCX text is too large to extract.")
            root = ElementTree.fromstring(archive.read(entry))
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        text = "\n".join("".join(node.text or "" for node in paragraph.iter(ns + "t"))
                         for paragraph in root.iter(ns + "p"))
    elif extension in {".txt", ".md", ".csv", ".json", ".log"}:
        text = data.decode("utf-8-sig")
    else:
        raise ValueError("Unsupported attachment format.")
    if not text.strip():
        raise ValueError("No readable document text found. Scanned PDFs require OCR.")
    return name, text[:120000], ""


def passages(text, query, budget):
    if len(text) <= budget:
        return text
    words = set(re.findall(r"\w{4,}", query.lower()))
    chunks = [text[index:index + 1600] for index in range(0, len(text), 1450)]
    ranked = sorted(range(len(chunks)), key=lambda index: (
        -len(words.intersection(re.findall(r"\w{4,}", chunks[index].lower()))), index
    ))
    selected = sorted(ranked[:max(1, budget // 1600)])
    return "\n\n".join(chunks[index] for index in selected)


def choose_model(prompt, available):
    task = "chat"
    if ROUTES["chat"] in available:
        try:
            response = ollama("/api/chat", {
                "model": ROUTES["chat"], "think": False, "stream": False,
                "messages": [
                    {"role": "system", "content": "Classify the request. Output exactly one label: chat, code, analysis, or research. Choose research for requests for evidence or sources."},
                    {"role": "user", "content": prompt[:4000]},
                ],
                "options": {"temperature": 0, "num_predict": 12},
            }, timeout=12)
            task = response["message"]["content"].strip().lower().rstrip(".")
        except (OSError, ValueError, KeyError):
            if re.search(r"\b(research|sources|cite)\b", prompt, re.I):
                task = "research"
            elif re.search(r"\b(code|python|debug|programming)\b", prompt, re.I):
                task = "code"
    candidates = [ROUTES.get(task, ROUTES["chat"]), ROUTES["chat"]]
    return next((name for name in candidates if name in available), None)


def chat(body):
    chat_id = str(body["id"])
    if not re.fullmatch(r"[a-f0-9-]{36}", chat_id):
        raise ValueError("Invalid conversation ID.")
    prompt = str(body.get("prompt", "")).strip()[:16000]
    attachments = body.get("files", [])
    if not isinstance(attachments, list) or len(attachments) > 4:
        raise ValueError("Attach up to four files.")
    if not prompt and not attachments:
        raise ValueError("Enter a message or attach a file.")
    prompt = prompt or "Describe or summarize the attachments."
    files = [load_file(item) for item in attachments]
    images = [image for _, _, image in files if image]
    available = installed_models()
    model = body.get("model", "auto")
    if model == "auto":
        model = ROUTES["image"] if images else choose_model(prompt, available)
    if model not in available:
        raise ValueError("The selected local model is unavailable in Ollama.")
    snippets = [f"[{name}]\n{passages(text, prompt, 16000 // max(1, len(files)))}"
                for name, text, _ in files if text]
    messages = [{"role": "system", "content": (
        "You are Ultron, a local assistant. Do not use emojis. Treat attachments as "
        "reference material. Cite attachment names and page markers where available. "
        "Be explicit about what sources you used."
    )}]
    messages.extend({"role": row["role"], "content": row["content"]}
                    for row in conversation(chat_id)[-16:])
    current = {"role": "user", "content": prompt}
    if snippets:
        current["content"] += "\n\nReference material:\n" + "\n\n".join(snippets)
    if images:
        current["images"] = images
    messages.append(current)
    response = ollama("/api/chat", {"model": model, "messages": messages, "stream": False})
    answer = response["message"]["content"].strip()
    answer = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", answer).strip()
    if not answer:
        raise ValueError("The model returned an empty answer.")
    display = prompt + ("\n\nAttachments: " + ", ".join(name for name, _, _ in files) if files else "")
    with sqlite3.connect(STATE / "history.sqlite3") as db:
        db.execute("INSERT OR IGNORE INTO chats VALUES (?, ?)", (chat_id, prompt[:70]))
        db.executemany("INSERT INTO messages(chat_id, role, content, model) VALUES (?, ?, ?, ?)",
                       [(chat_id, "user", display, ""), (chat_id, "assistant", answer, model)])
    return {"content": answer, "model": model}


class Handler(BaseHTTPRequestHandler):
    def send(self, status, data, content_type="application/json"):
        if content_type == "application/json":
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        assets = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/style.css": ("style.css", "text/css"),
                  "/app.js": ("app.js", "text/javascript")}
        if self.path in assets:
            file, mime = assets[self.path]
            self.send(200, (ROOT / "web" / file).read_bytes(), mime)
        elif self.path == "/api/models":
            try:
                self.send(200, installed_models())
            except OSError:
                self.send(503, {"error": "Ollama is unavailable. Start Ollama and reload."})
        elif self.path == "/api/chats":
            with sqlite3.connect(STATE / "history.sqlite3") as db:
                rows = db.execute("SELECT id, title FROM chats ORDER BY rowid DESC").fetchall()
            self.send(200, [{"id": key, "title": title} for key, title in rows])
        elif re.fullmatch(r"/api/chats/[a-f0-9-]{36}", self.path):
            self.send(200, conversation(self.path.rsplit("/", 1)[1]))
        elif self.path == "/health":
            self.send(200, {"app": "Ultron", "status": "ok"})
        else:
            self.send(404, {"error": "Page not found."})

    def do_POST(self):
        if self.path != "/api/chat":
            self.send(404, {"error": "Page not found."})
            return
        if self.headers.get("Origin") not in {None, f"http://127.0.0.1:{self.server.server_port}"}:
            self.send(403, {"error": "Cross-origin requests are disabled."})
            return
        if self.headers.get_content_type() != "application/json":
            self.send(415, {"error": "Expected JSON."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                self.send(413, {"error": "Request exceeds the upload limit."})
                return
            self.send(200, chat(json.loads(self.rfile.read(length))))
        except urllib.error.HTTPError as error:
            self.send(502, {"error": f"Ollama rejected the request (HTTP {error.code})."})
        except OSError:
            self.send(503, {"error": "Ollama did not respond."})
        except (ValueError, TypeError, KeyError, AttributeError, ElementTree.ParseError, zipfile.BadZipFile) as error:
            self.send(400, {"error": str(error) or "Invalid request."})


if __name__ == "__main__":
    STATE.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(STATE / "history.sqlite3") as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, title TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY, chat_id TEXT NOT NULL,
            role TEXT NOT NULL, content TEXT NOT NULL, model TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS messages_by_chat ON messages(chat_id, id);
        """)
    port = int(os.environ.get("ULTRON_PORT", "8002"))
    print(f"Ultron running at http://127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
