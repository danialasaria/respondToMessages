"""
iMessage Database Access Module
Provides functions to read from the macOS Messages database safely
"""
import sqlite3
from typing import List, Tuple
from config import IMESSAGE_DB_PATH
import subprocess


def _connect_readonly() -> sqlite3.Connection:
    """
    Open the Messages database in immutable, read-only mode.
    This avoids WAL/lock issues by telling SQLite not to look for -wal/-shm.
    """
    # Build SQLite file URI without over-encoding path separators
    # Path has no spaces by default (~/Library/Messages/chat.db), so raw is fine
    uri = f"file:{IMESSAGE_DB_PATH}?mode=ro&immutable=1&nolock=1"
    return sqlite3.connect(uri, uri=True)


def can_access_db() -> Tuple[bool, str]:
    """Quick check to verify the Messages DB is readable.

    Returns:
        (ok, error_message)
    """
    try:
        conn = _connect_readonly()
        cur = conn.cursor()
        cur.execute("SELECT 1")
        _ = cur.fetchone()
        conn.close()
        return True, ""
    except Exception as e:
        return False, str(e)


def try_fetch_one_message() -> Tuple[bool, dict]:
    """Attempt to fetch a single message row (text + is_from_me).

    Returns:
        (ok, payload) where payload is either {text, is_from_me} or {error, errno?, type}
    """
    import os
    try:
        # quick fs check first
        info = {
            "db_path": IMESSAGE_DB_PATH,
            "db_exists": os.path.exists(IMESSAGE_DB_PATH),
        }
        conn = _connect_readonly()
        cur = conn.cursor()
        cur.execute("SELECT text, is_from_me FROM message WHERE text IS NOT NULL AND text != '' LIMIT 1;")
        row = cur.fetchone()
        conn.close()
        if row:
            return True, {"text": row[0], "is_from_me": bool(row[1]), **info}
        return True, {"text": None, "is_from_me": None, **info}
    except Exception as e:
        payload = {"error": str(e), "type": type(e).__name__}
        try:
            import errno
            if hasattr(e, 'errno') and e.errno is not None:
                payload["errno"] = e.errno
        except Exception:
            pass
        payload["db_path"] = IMESSAGE_DB_PATH
        return False, payload

def get_recent_chats(limit: int = 10) -> List[str]:
    """
    Fetches the most recent chat identifiers from the iMessage database.
    Uses a fallback approach to capture more conversations that might not have
    local message history due to iCloud sync.
    
    Args:
        limit: Maximum number of chats to return
        
    Returns:
        List of chat identifiers (phone numbers, emails, etc.)
    """
    try:
        # Open database in immutable read-only mode for safety
        conn = _connect_readonly()
        cursor = conn.cursor()
        
        # Primary query: get chats ordered by last message timestamp
        primary_query = """
        SELECT DISTINCT c.chat_identifier
        FROM chat c
        JOIN chat_message_join cmj ON c.ROWID = cmj.chat_id
        JOIN message m ON cmj.message_id = m.ROWID
        WHERE c.chat_identifier IS NOT NULL
        ORDER BY m.date DESC
        LIMIT ?
        """
        
        cursor.execute(primary_query, (limit,))
        primary_results = [row[0] for row in cursor.fetchall()]
        
        # If we got enough results, return them
        if len(primary_results) >= limit:
            conn.close()
            return primary_results
        
        # Fallback: get all chats ordered by ROWID (roughly chronological)
        # This captures chats that might not have local message history
        fallback_query = """
        SELECT chat_identifier
        FROM chat
        WHERE chat_identifier IS NOT NULL
        ORDER BY ROWID DESC
        LIMIT ?
        """
        
        cursor.execute(fallback_query, (limit * 5,))  # Get more to filter
        fallback_results = [row[0] for row in cursor.fetchall()]
        
        conn.close()
        
        # Combine results, prioritizing primary query results
        seen = set(primary_results)
        combined = primary_results[:]
        
        for chat_id in fallback_results:
            if chat_id not in seen and len(combined) < limit:
                combined.append(chat_id)
                seen.add(chat_id)
        
        return combined
        
    except sqlite3.Error as e:
        print(f"Database error in get_recent_chats: {e}")
        return []
    except Exception as e:
        print(f"Error in get_recent_chats: {e}")
        return []


def get_chat_context(chat_id: str, message_limit: int = 8) -> List[Tuple[str, bool, str]]:
    """
    Gets recent messages for a specific chat.
    
    Args:
        chat_id: The chat identifier
        message_limit: Number of recent messages to fetch
        
    Returns:
        List of tuples: (message_text, is_from_me, timestamp)
    """
    try:
        # Open database in immutable read-only mode for safety
        conn = _connect_readonly()
        cursor = conn.cursor()
        
        # Query to get recent messages for the specific chat
        query = """
        SELECT m.text, m.is_from_me, datetime(m.date/1000000000 + strftime('%s', '2001-01-01'), 'unixepoch') as formatted_date
        FROM message m
        JOIN chat_message_join cmj ON m.ROWID = cmj.message_id
        JOIN chat c ON cmj.chat_id = c.ROWID
        WHERE c.chat_identifier = ?
        AND m.text IS NOT NULL
        AND m.text != ''
        ORDER BY m.date DESC
        LIMIT ?
        """
        
        cursor.execute(query, (chat_id, message_limit))
        results = cursor.fetchall()
        conn.close()
        
        # Return results in chronological order (oldest first)
        return [(text, bool(is_from_me), timestamp) for text, is_from_me, timestamp in reversed(results)]
        
    except sqlite3.Error as e:
        print(f"Database error in get_chat_context: {e}")
        return []
    except Exception as e:
        print(f"Error in get_chat_context: {e}")
        return []


def get_contact_display_name(chat_id: str) -> str:
    """
    Gets a display name for a chat ID, trying to resolve contact names.
    
    Args:
        chat_id: The chat identifier
        
    Returns:
        Display name or the chat_id if no name found
    """
    try:
        # Open database in immutable read-only mode for safety
        conn = _connect_readonly()
        cursor = conn.cursor()
        
        # Try to get display name from handle table
        query = """
        SELECT h.id, h.service
        FROM handle h
        JOIN chat_handle_join chj ON h.ROWID = chj.handle_id
        JOIN chat c ON chj.chat_id = c.ROWID
        WHERE c.chat_identifier = ?
        LIMIT 1
        """
        
        cursor.execute(query, (chat_id,))
        result = cursor.fetchone()
        conn.close()
        
        if result:
            return result[0]  # Return the handle ID
        else:
            return chat_id  # Fallback to chat_id
            
    except Exception as e:
        print(f"Error in get_contact_display_name: {e}")
        return chat_id


def get_chat_display_name(chat_id: str) -> str:
    """Return chat.display_name for group chats if available."""
    try:
        conn = _connect_readonly()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT display_name FROM chat WHERE chat_identifier = ? LIMIT 1",
            (chat_id,),
        )
        row = cursor.fetchone()
        conn.close()
        if row and row[0]:
            return row[0]
    except Exception as e:
        print(f"Error in get_chat_display_name: {e}")
    return ""


def resolve_display_name_via_messages(identifier: str) -> str:
    """Try to resolve a human-friendly name via the Messages app (AppleScript)."""
    try:
        safe_id = identifier.replace("\\", "\\\\").replace('"', '\\"')
        applescript = f'''
        tell application "Messages"
            try
                set targetService to 1st service whose service type = iMessage
                set targetBuddy to buddy "{safe_id}" of targetService
                set buddyName to name of targetBuddy
                if buddyName is not missing value then
                    return buddyName as text
                else
                    return ""
                end if
            on error
                return ""
            end try
        end tell
        '''
        result = subprocess.run(
            ["osascript", "-e", applescript], capture_output=True, text=True, timeout=3
        )
        if result.returncode == 0:
            name = result.stdout.strip()
            if name and name.lower() != identifier.lower():
                return name
    except Exception as e:
        print(f"AppleScript name resolve error: {e}")
    return ""


def resolve_best_display_name(chat_id: str) -> str:
    """Best-effort display name for a chat: Messages buddy name → chat.display_name → handle id → chat_id."""
    # 1) Messages buddy name (Contacts-aware)
    name = resolve_display_name_via_messages(chat_id)
    if name:
        return name
    # 2) Chat display_name (groups)
    name = get_chat_display_name(chat_id)
    if name:
        return name
    # 3) Handle id fallback
    handle_id = get_contact_display_name(chat_id)
    if handle_id:
        return handle_id
    # 4) Fallback to chat_id
    return chat_id

