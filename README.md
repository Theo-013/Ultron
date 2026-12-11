# Ultron

Ultron is a standalone local assistant built in Python and browser JavaScript. It uses Ollama for inference and SQLite for conversation history.

## Run on Windows

With Ollama and uv installed, run `uv venv` and `uv pip install -r requirements.txt` from this folder. Then double-click `Start-Ultron.cmd` to open the interface at http://127.0.0.1:8002.

Automatic routing uses the installed Qwen models for chat, coding, and analysis, and Gemma 3 for pictures. Use the model picker to override the choice. For documents, Ultron searches the extracted text for passages relevant to the question. Document research compares attached files, validates source IDs, and runs up to two follow-up searches for missing evidence. The report lists the passages and PDF pages examined and flags questions that remain unresolved. It checks citation references against the retrieved passages, includes excerpt previews, and runs a local-model support review for unsupported claims and unanswered questions. History is stored in `%USERPROFILE%\.ultron\history.sqlite3`.

## Research tools

- **Document library** saves extracted text in the local SQLite database. Open the panel above the composer to select saved files or search the entire library. Whole-library search returns up to four matching documents per request.
- **Web research** looks up public English Wikipedia search excerpts. It sends only the separate query you type, and Ultron synthesizes findings locally. Close the panel to disable the search.
- **Run in background** queues a separate conversation. Progress and cancellation are in the System panel. A cancelled result is discarded, although an in-flight model call may finish on Ollama. Recent jobs persist in SQLite. A restart marks unfinished work interrupted, so you can retry it. Open a completed job from the System panel to read its result.
- **Scanned PDFs** use local ONNX OCR for pages without a text layer, with a limit of 16 scanned pages per upload. Existing text layers are used when available.

Ultron supports PNG, JPEG, WebP, PDF, DOCX, and plain text. Connectors, scheduled agents, and a telemetry dashboard are outside this version.
