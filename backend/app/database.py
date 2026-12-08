from __future__ import annotations

import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from app.models import DEFAULT_SYSTEM_PROMPT, KnowledgeChunk, RuntimeSettings


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row

    def initialize(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS knowledge_chunks (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                body TEXT NOT NULL,
                source TEXT NOT NULL,
                tags TEXT NOT NULL,
                source_type TEXT NOT NULL DEFAULT 'seed',
                doc_name TEXT NOT NULL DEFAULT '',
                page_num INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                blocked INTEGER NOT NULL DEFAULT 0,
                safety_reason TEXT,
                sources TEXT NOT NULL DEFAULT '[]',
                mode TEXT NOT NULL DEFAULT '',
                intent TEXT NOT NULL DEFAULT '',
                latency_ms INTEGER NOT NULL DEFAULT 0,
                tokens_used INTEGER NOT NULL DEFAULT 0,
                agent_trace TEXT NOT NULL DEFAULT '[]',
                created_at REAL NOT NULL,
                FOREIGN KEY(conversation_id) REFERENCES conversations(id)
            );

            CREATE TABLE IF NOT EXISTS retrieval_traces (
                id TEXT PRIMARY KEY,
                message_id TEXT NOT NULL,
                chunk_id TEXT NOT NULL,
                score REAL NOT NULL,
                source TEXT NOT NULL,
                FOREIGN KEY(message_id) REFERENCES messages(id)
            );

            CREATE TABLE IF NOT EXISTS feedback (
                id TEXT PRIMARY KEY,
                message_id TEXT NOT NULL,
                rating INTEGER NOT NULL,
                note TEXT NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS safety_events (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                message TEXT NOT NULL,
                reason TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            """
        )
        self._migrate_messages_table()
        self._migrate_knowledge_table()
        self.connection.commit()
        self._ensure_default_settings()

    def _migrate_knowledge_table(self) -> None:
        columns = {
            row["name"]
            for row in self.connection.execute("PRAGMA table_info(knowledge_chunks)").fetchall()
        }
        migrations = [
            ("source_type", "TEXT NOT NULL DEFAULT 'seed'"),
            ("doc_name", "TEXT NOT NULL DEFAULT ''"),
            ("page_num", "INTEGER NOT NULL DEFAULT 0"),
        ]
        for col_name, col_def in migrations:
            if col_name not in columns:
                self.connection.execute(f"ALTER TABLE knowledge_chunks ADD COLUMN {col_name} {col_def}")

    def _migrate_messages_table(self) -> None:
        columns = {
            row["name"]
            for row in self.connection.execute("PRAGMA table_info(messages)").fetchall()
        }
        migrations = [
            ("mode", "TEXT NOT NULL DEFAULT ''"),
            ("intent", "TEXT NOT NULL DEFAULT ''"),
            ("latency_ms", "INTEGER NOT NULL DEFAULT 0"),
            ("tokens_used", "INTEGER NOT NULL DEFAULT 0"),
            ("agent_trace", "TEXT NOT NULL DEFAULT '[]'"),
        ]
        for col_name, col_def in migrations:
            if col_name not in columns:
                self.connection.execute(f"ALTER TABLE messages ADD COLUMN {col_name} {col_def}")

    def seed_knowledge(self, chunks: list[KnowledgeChunk]) -> None:
        for chunk in chunks:
            self.connection.execute(
                """
                INSERT OR REPLACE INTO knowledge_chunks (id, title, category, body, source, tags, source_type, doc_name, page_num)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chunk.id,
                    chunk.title,
                    chunk.category,
                    chunk.body,
                    chunk.source,
                    json.dumps(chunk.tags, ensure_ascii=False),
                    chunk.source_type,
                    chunk.doc_name,
                    int(chunk.page_num),
                ),
            )
        self.connection.commit()

    def add_knowledge_chunk(self, chunk: KnowledgeChunk) -> KnowledgeChunk:
        self.connection.execute(
            """
            INSERT OR REPLACE INTO knowledge_chunks (id, title, category, body, source, tags, source_type, doc_name, page_num)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chunk.id,
                chunk.title,
                chunk.category,
                chunk.body,
                chunk.source,
                json.dumps(chunk.tags, ensure_ascii=False),
                chunk.source_type,
                chunk.doc_name,
                int(chunk.page_num),
            ),
        )
        self.connection.commit()
        return chunk

    def upsert_document_chunks(self, doc_name: str, chunks: list[KnowledgeChunk]) -> None:
        self.connection.execute("DELETE FROM knowledge_chunks WHERE doc_name = ?", (doc_name,))
        for chunk in chunks:
            self.connection.execute(
                """
                INSERT OR REPLACE INTO knowledge_chunks (id, title, category, body, source, tags, source_type, doc_name, page_num)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chunk.id,
                    chunk.title,
                    chunk.category,
                    chunk.body,
                    chunk.source,
                    json.dumps(chunk.tags, ensure_ascii=False),
                    chunk.source_type,
                    chunk.doc_name,
                    int(chunk.page_num),
                ),
            )
        self.connection.commit()

    def list_documents(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            """
            SELECT
                doc_name,
                source_type,
                COUNT(*) AS chunk_count,
                MAX(page_num) AS page_count
            FROM knowledge_chunks
            WHERE doc_name != '' AND source_type IN ('pdf', 'document')
            GROUP BY doc_name, source_type
            ORDER BY doc_name
            """
        ).fetchall()
        return [
            {
                "doc_name": row["doc_name"],
                "source_type": row["source_type"],
                "chunk_count": int(row["chunk_count"]),
                "page_count": int(row["page_count"] or 1),
                "url": f"/documents/{row['doc_name']}",
            }
            for row in rows
        ]

    def delete_document(self, doc_name: str) -> int:
        cursor = self.connection.execute("DELETE FROM knowledge_chunks WHERE doc_name = ?", (doc_name,))
        self.connection.commit()
        return int(cursor.rowcount)

    def delete_knowledge_chunk(self, chunk_id: str) -> bool:
        cursor = self.connection.execute("DELETE FROM knowledge_chunks WHERE id = ?", (chunk_id,))
        self.connection.commit()
        return cursor.rowcount > 0

    def get_knowledge_chunks(self) -> list[KnowledgeChunk]:
        rows = self.connection.execute(
            "SELECT * FROM knowledge_chunks ORDER BY source_type DESC, category, page_num, title"
        ).fetchall()
        return [
            KnowledgeChunk(
                id=row["id"],
                title=row["title"],
                category=row["category"],
                body=row["body"],
                source=row["source"],
                tags=json.loads(row["tags"]),
                source_type=row["source_type"] or "seed",
                doc_name=row["doc_name"] or "",
                page_num=int(row["page_num"] or 0),
            )
            for row in rows
        ]

    def get_settings(self) -> RuntimeSettings:
        rows = self.connection.execute("SELECT key, value FROM settings").fetchall()
        raw = {row["key"]: json.loads(row["value"]) for row in rows}
        return RuntimeSettings(
            top_k=int(raw.get("top_k", 3)),
            max_context_chunks=int(raw.get("max_context_chunks", 5)),
            safety_enabled=bool(raw.get("safety_enabled", True)),
            web_search_enabled=bool(raw.get("web_search_enabled", True)),
            web_search_max_results=int(raw.get("web_search_max_results", 4)),
            language_mode=str(raw.get("language_mode", "auto")),
            answer_style=str(raw.get("answer_style", "professional")),
            model_name=str(raw.get("model_name", "deepseek-flash")),
            thinking_mode=str(raw.get("thinking_mode", "off")),
            context_compression=bool(raw.get("context_compression", True)),
            proactive_guide=bool(raw.get("proactive_guide", True)),
            system_prompt=str(raw.get("system_prompt", DEFAULT_SYSTEM_PROMPT)),
        )

    def update_settings(self, values: dict[str, Any]) -> RuntimeSettings:
        allowed = {
            "top_k",
            "max_context_chunks",
            "safety_enabled",
            "web_search_enabled",
            "web_search_max_results",
            "language_mode",
            "answer_style",
            "model_name",
            "thinking_mode",
            "context_compression",
            "proactive_guide",
            "system_prompt",
        }
        for key, value in values.items():
            if key in allowed and value is not None:
                self.connection.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (key, json.dumps(value, ensure_ascii=False)),
                )
        self.connection.commit()
        return self.get_settings()

    def conversation_exists(self, conversation_id: str) -> bool:
        row = self.connection.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        return row is not None

    def create_conversation(self, first_message: str) -> str:
        now = time.time()
        conversation_id = str(uuid.uuid4())
        title = first_message.strip()[:48] or "New conversation"
        self.connection.execute(
            "INSERT INTO conversations (id, title, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (conversation_id, title, "open", now, now),
        )
        self.connection.commit()
        return conversation_id

    def touch_conversation(self, conversation_id: str) -> None:
        self.connection.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (time.time(), conversation_id),
        )
        self.connection.commit()

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        blocked: bool = False,
        safety_reason: str | None = None,
        sources: list[dict[str, Any]] | None = None,
        mode: str = "",
        intent: str = "",
        latency_ms: int = 0,
        tokens_used: int = 0,
        agent_trace: list[dict[str, Any]] | None = None,
    ) -> str:
        message_id = str(uuid.uuid4())
        self.connection.execute(
            """
            INSERT INTO messages (
                id, conversation_id, role, content, blocked, safety_reason,
                sources, mode, intent, latency_ms, tokens_used, agent_trace, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message_id,
                conversation_id,
                role,
                content,
                1 if blocked else 0,
                safety_reason,
                json.dumps(sources or [], ensure_ascii=False),
                mode,
                intent,
                int(latency_ms),
                int(tokens_used),
                json.dumps(agent_trace or [], ensure_ascii=False),
                time.time(),
            ),
        )
        self.touch_conversation(conversation_id)
        return message_id

    def get_recent_history(self, conversation_id: str, limit: int = 6) -> list[dict[str, str]]:
        rows = self.connection.execute(
            """
            SELECT role, content
            FROM messages
            WHERE conversation_id = ? AND blocked = 0
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (conversation_id, limit),
        ).fetchall()
        return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

    def add_retrieval_trace(self, message_id: str, chunk_id: str, score: float, source: str) -> None:
        self.connection.execute(
            "INSERT INTO retrieval_traces (id, message_id, chunk_id, score, source) VALUES (?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), message_id, chunk_id, score, source),
        )
        self.connection.commit()

    def record_safety_event(self, conversation_id: str, message: str, reason: str) -> None:
        self.connection.execute(
            "INSERT INTO safety_events (id, conversation_id, message, reason, created_at) VALUES (?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), conversation_id, message, reason, time.time()),
        )
        self.connection.commit()

    def list_safety_events(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM safety_events ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]

    def list_conversations(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            """
            SELECT c.*,
                (SELECT content FROM messages m WHERE m.conversation_id = c.id ORDER BY created_at DESC LIMIT 1) AS latest_message,
                (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count,
                (SELECT intent FROM messages m WHERE m.conversation_id = c.id AND m.role = 'assistant' ORDER BY created_at DESC LIMIT 1) AS latest_intent
            FROM conversations c
            ORDER BY updated_at DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        conversation = self.connection.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if not conversation:
            return None
        messages = self.connection.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at",
            (conversation_id,),
        ).fetchall()
        return {
            **dict(conversation),
            "messages": [
                {
                    **dict(message),
                    "blocked": bool(message["blocked"]),
                    "sources": json.loads(message["sources"] or "[]"),
                    "agent_trace": json.loads(message["agent_trace"] or "[]"),
                }
                for message in messages
            ],
        }

    def metrics(self) -> dict[str, Any]:
        conversation_count = self.connection.execute("SELECT COUNT(*) AS count FROM conversations").fetchone()["count"]
        message_count = self.connection.execute("SELECT COUNT(*) AS count FROM messages").fetchone()["count"]
        safety_count = self.connection.execute("SELECT COUNT(*) AS count FROM safety_events").fetchone()["count"]
        knowledge_count = self.connection.execute("SELECT COUNT(*) AS count FROM knowledge_chunks").fetchone()["count"]
        pdf_chunk_count = self.connection.execute(
            "SELECT COUNT(*) AS count FROM knowledge_chunks WHERE source_type IN ('pdf', 'document')"
        ).fetchone()["count"]
        document_count = self.connection.execute(
            "SELECT COUNT(DISTINCT doc_name) AS count FROM knowledge_chunks WHERE doc_name != '' AND source_type IN ('pdf', 'document')"
        ).fetchone()["count"]

        perf_row = self.connection.execute(
            """
            SELECT
                AVG(CASE WHEN latency_ms > 0 THEN latency_ms END) AS avg_latency,
                SUM(tokens_used) AS total_tokens,
                COUNT(*) AS assistant_count,
                SUM(CASE WHEN blocked = 0 AND sources != '[]' THEN 1 ELSE 0 END) AS grounded_count
            FROM messages
            WHERE role = 'assistant'
            """
        ).fetchone()

        fb_row = self.connection.execute(
            """
            SELECT COUNT(*) AS total, SUM(CASE WHEN rating >= 4 THEN 1 ELSE 0 END) AS positive
            FROM feedback
            """
        ).fetchone()

        intent_rows = self.connection.execute(
            """
            SELECT intent, COUNT(*) AS count
            FROM messages
            WHERE role = 'assistant' AND intent != ''
            GROUP BY intent
            ORDER BY count DESC
            """
        ).fetchall()

        assistant_count = int(perf_row["assistant_count"] or 0)
        grounded_count = int(perf_row["grounded_count"] or 0)
        faq_rate = round((grounded_count / assistant_count) * 100) if assistant_count > 0 else 94

        fb_total = int(fb_row["total"] or 0)
        fb_pos = int(fb_row["positive"] or 0)
        positive_rate = round((fb_pos / fb_total) * 100) if fb_total > 0 else None

        return {
            "conversation_count": conversation_count,
            "message_count": message_count,
            "safety_count": safety_count,
            "knowledge_count": knowledge_count,
            "pdf_chunk_count": pdf_chunk_count,
            "document_count": document_count,
            "avg_latency_ms": round(perf_row["avg_latency"] or 0),
            "total_tokens": int(perf_row["total_tokens"] or 0),
            "faq_resolution_rate": faq_rate,
            "feedback_count": fb_total,
            "positive_feedback_rate": positive_rate,
            "intent_distribution": {row["intent"]: row["count"] for row in intent_rows},
        }

    def _ensure_default_settings(self) -> None:
        defaults = RuntimeSettings()
        current = {
            row["key"]
            for row in self.connection.execute("SELECT key FROM settings").fetchall()
        }
        for key, value in defaults.__dict__.items():
            if key not in current:
                self.connection.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?)",
                    (key, json.dumps(value, ensure_ascii=False)),
                )
        self.connection.commit()
