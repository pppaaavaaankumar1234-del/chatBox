import sqlite3
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, render_template, request

APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "chat.db"

app = Flask(__name__)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
        );
        """
    )
    conn.commit()
    conn.close()


def now():
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def row_to_dict(row):
    return dict(row) if row else None


def make_reply(user_text):
    """Simple local reply so the app runs with no API key."""
    text = (user_text or "").strip()
    if not text:
        return "Send a message and I’ll reply here."
    return (
        "Got it. You said:\n\n"
        f"“{text}”\n\n"
        "This is a local demo reply stored in SQLite. "
        "Plug in an LLM in make_reply() if you want real ChatGPT answers."
    )


@app.route("/")
def index():
    return render_template("index.html")


@app.get("/api/conversations")
def list_conversations():
    conn = get_db()
    rows = conn.execute(
        "SELECT id, title, created_at FROM conversations ORDER BY id DESC"
    ).fetchall()
    conn.close()
    return jsonify([row_to_dict(r) for r in rows])


@app.post("/api/conversations")
def create_conversation():
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO conversations (title, created_at) VALUES (?, ?)",
        ("New chat", now()),
    )
    conn.commit()
    conv_id = cur.lastrowid
    row = conn.execute(
        "SELECT id, title, created_at FROM conversations WHERE id = ?",
        (conv_id,),
    ).fetchone()
    conn.close()
    return jsonify(row_to_dict(row)), 201


@app.get("/api/conversations/<int:conv_id>/messages")
def list_messages(conv_id):
    conn = get_db()
    conv = conn.execute(
        "SELECT id FROM conversations WHERE id = ?", (conv_id,)
    ).fetchone()
    if not conv:
        conn.close()
        return jsonify({"error": "Not found"}), 404
    rows = conn.execute(
        """
        SELECT id, conversation_id, role, content, created_at
        FROM messages
        WHERE conversation_id = ?
        ORDER BY id ASC
        """,
        (conv_id,),
    ).fetchall()
    conn.close()
    return jsonify([row_to_dict(r) for r in rows])


@app.post("/api/conversations/<int:conv_id>/messages")
def send_message(conv_id):
    data = request.get_json(silent=True) or {}
    content = (data.get("content") or "").strip()
    if not content:
        return jsonify({"error": "Message is empty"}), 400

    conn = get_db()
    conv = conn.execute(
        "SELECT id, title FROM conversations WHERE id = ?", (conv_id,)
    ).fetchone()
    if not conv:
        conn.close()
        return jsonify({"error": "Not found"}), 404

    created = now()
    conn.execute(
        """
        INSERT INTO messages (conversation_id, role, content, created_at)
        VALUES (?, 'user', ?, ?)
        """,
        (conv_id, content, created),
    )

    if conv["title"] == "New chat":
        title = content[:40] + ("…" if len(content) > 40 else "")
        conn.execute(
            "UPDATE conversations SET title = ? WHERE id = ?",
            (title, conv_id),
        )

    reply = make_reply(content)
    conn.execute(
        """
        INSERT INTO messages (conversation_id, role, content, created_at)
        VALUES (?, 'assistant', ?, ?)
        """,
        (conv_id, reply, now()),
    )
    conn.commit()

    conv_row = conn.execute(
        "SELECT id, title, created_at FROM conversations WHERE id = ?",
        (conv_id,),
    ).fetchone()
    messages = conn.execute(
        """
        SELECT id, conversation_id, role, content, created_at
        FROM messages
        WHERE conversation_id = ?
        ORDER BY id ASC
        """,
        (conv_id,),
    ).fetchall()
    conn.close()
    return jsonify(
        {
            "conversation": row_to_dict(conv_row),
            "messages": [row_to_dict(m) for m in messages],
        }
    )


@app.delete("/api/conversations/<int:conv_id>")
def delete_conversation(conv_id):
    conn = get_db()
    conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.delete("/api/conversations")
def clear_all():
    conn = get_db()
    conn.execute("DELETE FROM messages")
    conn.execute("DELETE FROM conversations")
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)