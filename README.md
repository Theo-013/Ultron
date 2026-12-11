# Ultron

Ultron is a standalone local assistant built in Python and browser JavaScript. It uses Ollama for inference and SQLite for conversation history.

## Run on Windows

With Ollama and uv installed, run `uv venv` and `uv pip install -r requirements.txt` from this folder. Then double-click `Start-Ultron.cmd` to open the interface at http://127.0.0.1:8002.

Automatic routing uses the installed Qwen models for chat, coding, and analysis, and Gemma 3 for pictures. Use the model picker to override the choice. For documents, Ultron searches the extracted text for passages relevant to the question. History is stored in `%USERPROFILE%\.ultron\history.sqlite3`.

This version supports PNG, JPEG, WebP, text-based PDF, DOCX, and plain text. It covers local chat, model routing, attachments, and persistent history. It has no live web search, scanned-PDF OCR, connectors, scheduler, agent manager, or telemetry dashboard.
