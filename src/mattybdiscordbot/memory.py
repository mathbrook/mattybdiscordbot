"""
Simple memory manager for short-term conversation context and long-term user facts.
Uses SQLite for persistence.
"""
from __future__ import annotations

import sqlite3
import time
import logging
import os
import asyncio
import math
import re
from typing import List, Tuple, Optional

from . import config

logger = logging.getLogger("mattybdiscordbot.memory")

INIT_SQL = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  content TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_channel ON messages(channel_id, id);
CREATE INDEX IF NOT EXISTS idx_messages_user_channel ON messages(user_id, channel_id, created_at);
CREATE INDEX IF NOT EXISTS idx_messages_cleanup ON messages(created_at);

CREATE TABLE IF NOT EXISTS user_facts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  fact TEXT NOT NULL,
  confidence REAL NOT NULL DEFAULT 0.6,
  last_seen INTEGER NOT NULL,
  embedding BLOB
);
CREATE INDEX IF NOT EXISTS idx_user_facts_user ON user_facts(user_id, last_seen);
CREATE INDEX IF NOT EXISTS idx_user_facts_confidence ON user_facts(user_id, confidence);

CREATE TABLE IF NOT EXISTS channel_activity (
  channel_id TEXT PRIMARY KEY,
  last_activity INTEGER NOT NULL,
  message_count INTEGER NOT NULL DEFAULT 0
);
"""

def cosine_similarity(a: List[float], b: List[float]) -> float:
    """Calculate cosine similarity between two vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    
    dot_product = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    
    if norm_a == 0 or norm_b == 0:
        return 0.0
    
    return dot_product / (norm_a * norm_b)

def is_valuable_fact(text: str) -> bool:
    """Determine if a text snippet is a valuable user fact worth storing."""
    if not text or len(text) < config.MEMORY_MIN_FACT_LENGTH:
        return False
    
    if len(text) > config.MEMORY_MAX_FACT_LENGTH:
        return False
    
    text_lower = text.lower().strip()
    
    # Exclude patterns (commands, reactions, etc.)
    for pattern in config.MEMORY_EXCLUDE_PATTERNS:
        if re.match(pattern, text_lower):
            return False
    
    # Must contain at least one valuable keyword to be considered
    has_valuable_keyword = any(keyword in text_lower for keyword in config.MEMORY_VALUABLE_KEYWORDS)
    if not has_valuable_keyword:
        return False
    
    # Avoid meta-conversation about the bot or conversation itself
    meta_words = ['conversation', 'talking', 'chat', 'message', 'discord', 'bot', 'ai', 'llm', 'digest', 'fact', 'memory']
    if any(word in text_lower for word in meta_words):
        return False
    
    # Avoid temporal/situational statements
    temporal_words = ['now', 'today', 'yesterday', 'tomorrow', 'currently', 'just', 'right now', 'at the moment']
    if any(word in text_lower for word in temporal_words):
        return False
    
    return True

def extract_user_identifiers(text: str, user_id: str) -> str:
    """Clean up user mentions and IDs in text to make facts more readable."""
    # Replace user ID with placeholder
    text = re.sub(rf'\b{re.escape(user_id)}\b', '[USER]', text)
    
    # Clean up Discord mentions
    text = re.sub(r'<@!?\d+>', '[USER]', text)
    
    # Clean up channel mentions
    text = re.sub(r'<#\d+>', '[CHANNEL]', text)
    
    return text.strip()

class MemoryManager:
    def __init__(self, db_path: str):
        # Simplified path resolution
        if not os.path.isabs(db_path):
            db_path = os.path.abspath(db_path)
        
        self.db_path = db_path
        self._lock = asyncio.Lock()
        
        logger.debug(f"Memory DB path resolved to: {self.db_path}")
        print(f"[Memory] DB path: {self.db_path}")
        
        # Ensure parent directory exists
        try:
            parent = os.path.dirname(self.db_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
                logger.debug(f"Created memory DB directory: {parent}")
        except Exception as e:
            logger.warning(f"Could not prepare memory DB directory: {e}")
            print(f"[Memory] Directory prepare warning: {e}")
        
        # Open database with better error reporting
        try:
            self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self.conn.execute("PRAGMA foreign_keys = ON")
        except Exception as e:
            print(f"[Memory] Failed to open SQLite DB at {self.db_path}: {type(e).__name__}: {e}")
            raise
        
        self.conn.executescript(INIT_SQL)
        self.conn.commit()
        logger.info(f"Memory DB ready at {self.db_path}")
        
        # Start cleanup task
        self._start_cleanup_task()
    
    def _start_cleanup_task(self):
        """Start background cleanup task."""
        try:
            loop = asyncio.get_event_loop()
            loop.create_task(self._periodic_cleanup())
        except RuntimeError:
            # No event loop running yet, cleanup will be started later
            pass
    
    async def _periodic_cleanup(self):
        """Periodic cleanup of old messages."""
        while True:
            try:
                await asyncio.sleep(3600)  # Run every hour
                await self.cleanup_old_messages()
            except Exception as e:
                logger.debug(f"Cleanup task error: {e}")

    def record_message(self, channel_id: str, user_id: str, content: str) -> None:
        """Record a message and update channel activity."""
        if not config.MEMORY_ENABLED or not content:
            return
        
        now = int(time.time())
        try:
            self.conn.execute(
                "INSERT INTO messages(channel_id,user_id,content,created_at) VALUES(?,?,?,?)",
                (channel_id, user_id, content.strip(), now),
            )
            # Update channel activity
            self.conn.execute("""
                INSERT OR REPLACE INTO channel_activity(channel_id, last_activity, message_count) 
                VALUES(?, ?, COALESCE((SELECT message_count FROM channel_activity WHERE channel_id = ?) + 1, 1))
            """, (channel_id, now, channel_id))
            self.conn.commit()
        except Exception as e:
            logger.debug(f"record_message failed: {e}")

    def get_recent_messages(self, channel_id: str, limit: int) -> List[Tuple[str, str]]:
        """Get recent messages from a channel."""
        cur = self.conn.execute(
            "SELECT user_id, content FROM messages WHERE channel_id=? ORDER BY id DESC LIMIT ?",
            (channel_id, limit),
        )
        rows = cur.fetchall()
        rows.reverse()  # most recent last
        return rows

    def get_user_messages(self, user_id: str, channel_id: str, limit: int) -> List[str]:
        """Get recent messages from a specific user in a channel."""
        cur = self.conn.execute(
            "SELECT content FROM messages WHERE user_id=? AND channel_id=? ORDER BY id DESC LIMIT ?",
            (user_id, channel_id, limit),
        )
        messages = [row[0] for row in cur.fetchall()]
        messages.reverse()  # most recent last
        return messages

    def get_recently_active_channels(self, hours: int = 1) -> List[str]:
        """Get channels that have been active in the last N hours."""
        cutoff = int(time.time()) - (hours * 3600)
        cur = self.conn.execute(
            "SELECT channel_id FROM channel_activity WHERE last_activity > ? ORDER BY last_activity DESC",
            (cutoff,)
        )
        return [row[0] for row in cur.fetchall()]

    def get_user_facts(self, user_id: str, top_k: int) -> List[str]:
        """Get top user facts by recency and confidence."""
        cur = self.conn.execute(
            "SELECT fact FROM user_facts WHERE user_id=? ORDER BY last_seen DESC, confidence DESC LIMIT ?",
            (user_id, top_k),
        )
        return [r[0] for r in cur.fetchall()]

    async def cleanup_old_messages(self, days_to_keep: int = 30) -> int:
        """Clean up messages older than specified days."""
        if not config.MEMORY_ENABLED:
            return 0
        
        cutoff = int(time.time()) - (days_to_keep * 24 * 60 * 60)
        cur = self.conn.execute("SELECT COUNT(*) FROM messages WHERE created_at < ?", (cutoff,))
        count_before = cur.fetchone()[0]
        
        if count_before > 0:
            self.conn.execute("DELETE FROM messages WHERE created_at < ?", (cutoff,))
            self.conn.commit()
            logger.info(f"Cleaned up {count_before} old messages (older than {days_to_keep} days)")
        
        return count_before

    async def deduplicate_facts(self, user_id: str, new_facts: List[str]) -> List[str]:
        """Remove duplicate facts using LangChain embeddings if available."""
        if not new_facts:
            return []
        
        try:
            # Import here to avoid circular imports
            from .ollama_client import ollama_client
            
            existing_facts = self.get_user_facts(user_id, 50)
            if not existing_facts:
                return new_facts
            
            filtered_facts = []
            
            for new_fact in new_facts:
                # Use LangChain's improved embedding method
                new_embedding = await ollama_client.embed(new_fact)
                if not new_embedding:
                    # Fallback to simple string matching
                    if not any(new_fact.lower() in existing.lower() or existing.lower() in new_fact.lower() 
                              for existing in existing_facts):
                        filtered_facts.append(new_fact)
                    continue
                
                is_duplicate = False
                for existing_fact in existing_facts:
                    # Use LangChain's embedding for existing facts too
                    existing_embedding = await ollama_client.embed(existing_fact)
                    if existing_embedding:
                        similarity = cosine_similarity(new_embedding, existing_embedding)
                        if similarity > config.MEMORY_SIMILARITY_THRESHOLD:  # Use configurable threshold
                            is_duplicate = True
                            logger.debug(f"Duplicate fact detected (similarity {similarity:.2f}): '{new_fact}' ~ '{existing_fact}'")
                            break
                
                if not is_duplicate:
                    filtered_facts.append(new_fact)
            
            return filtered_facts
            
        except Exception as e:
            logger.debug(f"LangChain deduplication failed, using simple filtering: {e}")
            # Fallback to simple string matching
            return [fact for fact in new_facts 
                   if not any(fact.lower() in existing.lower() or existing.lower() in fact.lower() 
                             for existing in self.get_user_facts(user_id, 20))]

    def upsert_user_facts(self, user_id: str, facts: List[str], confidence: float = 0.7) -> None:
        """Insert or update user facts with deduplication."""
        if not facts:
            return
        
        now = int(time.time())
        for fact in facts:
            fact = fact.strip()
            if not fact or len(fact) < 3:
                continue
            
            # Check for exact match first
            cur = self.conn.execute(
                "SELECT id, confidence FROM user_facts WHERE user_id=? AND fact=?",
                (user_id, fact),
            )
            row = cur.fetchone()
            
            if row:
                # Update existing fact with higher confidence
                new_confidence = min(0.99, row[1] + 0.05)
                self.conn.execute(
                    "UPDATE user_facts SET confidence=?, last_seen=? WHERE id=?",
                    (new_confidence, now, row[0]),
                )
                logger.debug(f"Updated existing fact for {user_id}: {fact} (confidence: {new_confidence:.2f})")
            else:
                # Insert new fact
                self.conn.execute(
                    "INSERT INTO user_facts(user_id,fact,confidence,last_seen) VALUES(?,?,?,?)",
                    (user_id, fact, confidence, now),
                )
                logger.debug(f"Added new fact for {user_id}: {fact} (confidence: {confidence:.2f})")
        
        self.conn.commit()

    def build_appendix(self, channel_id: str, user_id: str) -> str:
        """Build context appendix with user facts and recent conversation."""
        if not config.MEMORY_ENABLED:
            return ""
        
        recent = self.get_recent_messages(channel_id, config.MEMORY_SHORT_WINDOW)
        facts = self.get_user_facts(user_id, config.MEMORY_USER_TOP_K)

        lines: List[str] = []
        
        if facts:
            lines.append("Known about this user:")
            for f in facts:
                lines.append(f"- {f}")
            lines.append("")

        if recent:
            lines.append("Recent conversation (most recent last):")
            for uid, text in recent:
                lines.append(f"<{uid}> {text}")
        
        return "\n".join(lines).strip()

    async def digest_user_from_messages(self, user_id: str, channel_id: str) -> None:
        """Extract facts about a specific user from their recent messages in a channel."""
        if not config.MEMORY_ENABLED or not config.MEMORY_FACTS_ENABLED:
            logger.debug(f"🧠 [DIGEST] Fact extraction disabled (MEMORY_ENABLED={config.MEMORY_ENABLED}, MEMORY_FACTS_ENABLED={config.MEMORY_FACTS_ENABLED})")
            return
        
        # Get messages FROM the target user - use configurable minimum
        user_messages = self.get_user_messages(user_id, channel_id, config.MEMORY_SHORT_WINDOW * 2)
        if len(user_messages) < config.MEMORY_MIN_MESSAGES_FOR_DIGEST:
            logger.debug(f"Not enough messages from user {user_id} in channel {channel_id} for digest ({len(user_messages)} messages)")
            return
        
        # Pre-filter messages to only those that might contain valuable information
        valuable_messages = []
        for msg in user_messages:
            if any(keyword in msg.lower() for keyword in config.MEMORY_VALUABLE_KEYWORDS):
                valuable_messages.append(msg)
        
        if len(valuable_messages) < 2:
            logger.debug(f"Not enough valuable messages from user {user_id} for fact extraction ({len(valuable_messages)} valuable messages)")
            return
        
        # Also get some context from other users for better understanding
        all_recent = self.get_recent_messages(channel_id, config.MEMORY_SHORT_WINDOW)
        context_messages = [f"<{uid}> {txt}" for uid, txt in all_recent if uid != user_id]
        user_msg_text = "\n".join([f"<{user_id}> {msg}" for msg in valuable_messages])
        
        # Build conversation context
        conversation_context = ""
        if context_messages:
            conversation_context = f"Context from other users:\n" + "\n".join(context_messages[:8]) + "\n\n"
        
        conversation_context += f"Target user {user_id} messages:\n{user_msg_text}"
        
        logger.info(f"🧠 [DIGEST] Processing {len(valuable_messages)} valuable messages from user {user_id} in channel {channel_id}")
        
        # Enhanced prompt for better fact extraction
        prompt = (
            f"Analyze the Discord conversation below and extract OBJECTIVE, STABLE facts about user {user_id}.\n\n"
            "FOCUS ON:\n"
            "- Real name, nickname, or identity\n"
            "- Interests, hobbies, or preferences (games, music, shows, etc.)\n"
            "- Skills, profession, or studies\n"
            "- Location or background information\n"
            "- Personality traits or communication style\n\n"
            "EXCLUDE:\n"
            "- Commands or bot interactions\n"
            "- Temporary situations or current activities\n"
            "- References to the conversation itself\n"
            "- Reactions, jokes, or casual responses\n"
            "- Time-specific statements\n\n"
            "Return 1-3 concise facts as bullet points. Each fact should be:\n"
            "- 10-100 characters long\n"
            "- Objectively verifiable\n"
            "- Stable over time\n"
            "- About the person, not their current situation\n\n"
            f"Conversation:\n{conversation_context}\n\n"
            f"Facts about user {user_id}:"
        )
        
        try:
            # Import here to avoid circular imports
            from .ollama_client import ollama_client
            
            result = await ollama_client.ask_with_appendix(
                prompt=prompt,
                appendix="Extract only stable, objective user attributes. Ignore commands, reactions, and temporary statements.",
                use_case="introspect",
            )
            
            if not result:
                logger.debug(f"🧠 [DIGEST] No result from LLM for user {user_id}")
                return
            
            # Parse and validate facts from result
            facts = []
            for line in result.splitlines():
                line = line.strip()
                if not line:
                    continue
                
                # Clean up bullet points and formatting
                fact = line.lstrip("-•*").strip()
                
                # Clean up user identifiers for readability
                fact = extract_user_identifiers(fact, user_id)
                
                # Validate the fact using our improved criteria
                if is_valuable_fact(fact):
                    facts.append(fact)
                else:
                    logger.debug(f"🧠 [DIGEST] Rejected fact for {user_id}: '{fact}' (not valuable)")
            
            if facts:
                # Deduplicate before storing
                filtered_facts = await self.deduplicate_facts(user_id, facts)
                if filtered_facts:
                    self.upsert_user_facts(user_id=user_id, facts=filtered_facts, confidence=0.8)
                    logger.info(f"🧠 [DIGEST] Stored {len(filtered_facts)} new facts for user {user_id}: {', '.join(filtered_facts[:2])}{'...' if len(filtered_facts) > 2 else ''}")
                else:
                    logger.debug(f"🧠 [DIGEST] All facts for user {user_id} were duplicates, nothing stored")
            else:
                logger.debug(f"🧠 [DIGEST] No valid facts extracted for user {user_id}")
                
        except Exception as e:
            logger.error(f"🧠 [DIGEST] Failed to process user {user_id}: {e}")

# Initialize the global memory manager
memory_manager = MemoryManager(config.MEMORY_DB_PATH)
