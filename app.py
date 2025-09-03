"""
iMessage Copilot Dashboard - Flask Application
Main application that orchestrates the dashboard functionality
"""
import subprocess
import json
import os
import sys
from flask import Flask, render_template, jsonify, request
from typing import Dict, List, Any

from imessage_db import (
    get_recent_chats,
    get_chat_context,
    resolve_best_display_name,
    can_access_db,
    try_fetch_one_message,
)
from gemini_client import generate_reply, should_reply_to_message
from config import DEFAULT_CHAT_LIMIT, DEFAULT_MESSAGE_LIMIT


def resource_path(relative_path: str) -> str:
    """Get absolute path to resource, works for dev and for PyInstaller."""
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), relative_path)


app = Flask(__name__, template_folder=resource_path('templates'))


def read_version() -> str:
    try:
        with open(resource_path('version.txt'), 'r', encoding='utf-8') as f:
            return f.read().strip()
    except Exception:
        return "dev"


@app.route('/')
def index():
    """Serves the main dashboard page."""
    return render_template('index.html', app_version=read_version())


@app.route('/api/dashboard')
def dashboard():
    """
    The key endpoint that orchestrates the entire dashboard.
    
    Returns:
        JSON response with chat data, context, and AI-generated drafts
    """
    try:
        ok, err = can_access_db()
        if not ok:
            is_bundled = hasattr(sys, '_MEIPASS') or getattr(sys, 'frozen', False)
            return jsonify({
                "success": True,  # do not block UI rendering
                "chats": [],
                "error": {
                    "message": "Messages database not accessible",
                    "db_path": __import__('config').IMESSAGE_DB_PATH,
                    "executable": sys.executable,
                    "process_type": "packaged_app" if is_bundled else "dev_server",
                    "cwd": __import__('os').getcwd(),
                    "uid": __import__('os').geteuid(),
                    "reason": err
                }
            }), 200
        # Determine desired result count and widen the search pool to find more needing-reply chats
        requested_limit = request.args.get('limit', default=DEFAULT_CHAT_LIMIT, type=int)
        search_limit = max(requested_limit, DEFAULT_CHAT_LIMIT) * 10
        # Get a larger pool, then filter down to those needing a reply
        recent_chats = get_recent_chats(search_limit)
        
        dashboard_data = []
        
        for chat_id in recent_chats:
            # Get recent message history for this chat
            chat_history = get_chat_context(chat_id, DEFAULT_MESSAGE_LIMIT)
            
            if not chat_history:
                continue  # Skip chats with no readable messages
            
            # Get display name for the chat (contact/group-aware)
            display_name = resolve_best_display_name(chat_id)
            
            # Get the last message info
            last_message_text, last_is_from_me, last_timestamp = chat_history[-1]
            
            # Determine if we need to generate a reply
            needs_reply = should_reply_to_message(chat_history)
            
            # Skip if last message was from me
            if last_is_from_me:
                continue
            
            # Skip obvious automated messages that don't need replies
            automated_patterns = [
                'verification code',
                'cvs pharmacy',
                'your rx',
                'pickup reminder',
                'delivery notification'
            ]
            
            if any(pattern in last_message_text.lower() for pattern in automated_patterns):
                continue

            # Defer AI generation to per-chat endpoint for faster initial load
            draft = None
            status = "pending_draft"
            
            # Build the chat data object
            chat_data = {
                "chat_id": chat_id,
                "display_name": display_name,
                "last_message": {
                    "text": last_message_text,
                    "is_from_me": last_is_from_me,
                    "timestamp": last_timestamp
                },
                "history": [
                    {
                        "text": text,
                        "is_from_me": is_from_me,
                        "timestamp": timestamp
                    }
                    for text, is_from_me, timestamp in chat_history
                ],
                "draft": draft,
                "status": status
            }
            
            dashboard_data.append(chat_data)
        
        # Trim to requested limit for response payload
        dashboard_data = dashboard_data[:requested_limit]

        # Debug: log filtering stats and reasons
        filtered_reasons = {"last_from_me": 0, "automated": 0, "no_history": 0, "included": 0}

        for chat_id in recent_chats:
            chat_history = get_chat_context(chat_id, DEFAULT_MESSAGE_LIMIT)
            if not chat_history:
                filtered_reasons["no_history"] += 1
                continue

            last_message_text, last_is_from_me, last_timestamp = chat_history[-1]
            if last_is_from_me:
                filtered_reasons["last_from_me"] += 1
                continue

            automated_patterns = [
                'verification code', 'cvs pharmacy', 'your rx', 'pickup reminder', 'delivery notification',
                'spectrum mobile', 'business card'  # Add more patterns to avoid false positives
            ]

            is_automated = any(pattern in last_message_text.lower() for pattern in automated_patterns)
            if is_automated:
                filtered_reasons["automated"] += 1
                continue

            filtered_reasons["included"] += 1

        print(f"Dashboard stats: {len(recent_chats)} total chats found")
        print(f"Filtering breakdown: {filtered_reasons}")
        print(f"Final result: {len(dashboard_data)} conversations shown")

        return jsonify({
            "success": True,
            "chats": dashboard_data
        })
        
    except Exception as e:
        print(f"Error in dashboard endpoint: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route('/api/send', methods=['POST'])
def send_message():
    """
    Sends a message using AppleScript (osascript).
    
    Expected JSON payload:
        {
            "chat_id": "phone_number_or_email",
            "message": "message text to send"
        }
    """
    try:
        data = request.get_json()
        
        if not data or 'chat_id' not in data or 'message' not in data:
            return jsonify({
                "success": False,
                "error": "Missing chat_id or message in request"
            }), 400
        
        chat_id = data['chat_id']
        message = data['message']
        
        # Create AppleScript to send the message
        applescript = f'''
        tell application "Messages"
            set targetService to 1st service whose service type = iMessage
            set targetBuddy to buddy "{chat_id}" of targetService
            send "{message}" to targetBuddy
        end tell
        '''
        
        # Execute the AppleScript
        result = subprocess.run(
            ['osascript', '-e', applescript],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        if result.returncode == 0:
            return jsonify({
                "success": True,
                "message": "Message sent successfully"
            })
        else:
            print(f"AppleScript error: {result.stderr}")
            return jsonify({
                "success": False,
                "error": f"Failed to send message: {result.stderr}"
            }), 500
            
    except subprocess.TimeoutExpired:
        return jsonify({
            "success": False,
            "error": "Message sending timed out"
        }), 500
    except Exception as e:
        print(f"Error in send_message: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route('/api/draft', methods=['POST'])
def generate_draft():
    """Generate a draft for a single chat on demand to avoid blocking initial load."""
    try:
        data = request.get_json()
        if not data or 'chat_id' not in data:
            return jsonify({"success": False, "error": "Missing chat_id"}), 400
        chat_id = data['chat_id']
        history = get_chat_context(chat_id, DEFAULT_MESSAGE_LIMIT)
        if not history:
            return jsonify({"success": False, "error": "No history"}), 200
        last_text, last_is_from_me, _ = history[-1]
        if last_is_from_me:
            return jsonify({"success": True, "draft": None, "status": "awaiting_their_reply"})
        # Add per-thread hint to diversify drafts across threads
        thread_hint = f"{chat_id}:{len(history)}:{history[-1][0][:20]}"
        draft = generate_reply(history, last_text, thread_hint=thread_hint)
        return jsonify({"success": True, "draft": draft, "status": "draft_ready"})
    except Exception as e:
        print(f"Error in generate_draft: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/api/health')
def health_check():
    """Simple health check endpoint."""
    return jsonify({
        "status": "healthy",
        "service": "iMessage Copilot Dashboard",
        "version": read_version()
    })


@app.route('/api/debug/db')
def debug_db():
    """Debug endpoint to check database file visibility and basic query."""
    from config import IMESSAGE_DB_PATH
    import os
    import sqlite3
    info = {"path": IMESSAGE_DB_PATH}
    try:
        info["exists"] = os.path.exists(IMESSAGE_DB_PATH)
        if not info["exists"]:
            return jsonify({"success": False, "info": info}), 200
        conn = sqlite3.connect(f"file:{IMESSAGE_DB_PATH}?mode=ro", uri=True)
        cur = conn.cursor()
        # Get all tables and their row counts
        cur.execute("SELECT name FROM sqlite_master WHERE type='table';")
        all_tables = [r[0] for r in cur.fetchall()]
        info["all_tables"] = all_tables
        
        # Count key tables
        table_info = {}
        for table in ["chat", "message", "handle", "chat_message_join"]:
            try:
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                table_info[table] = cur.fetchone()[0]
            except Exception as e:
                table_info[table] = f"error: {e}"
        
        info["table_counts"] = table_info
        
        # Get sample recent chats
        try:
            cur.execute("""
                SELECT DISTINCT c.chat_identifier, MAX(m.date) as latest
                FROM chat c
                JOIN chat_message_join cmj ON c.ROWID = cmj.chat_id
                JOIN message m ON cmj.message_id = m.ROWID
                WHERE c.chat_identifier IS NOT NULL
                GROUP BY c.chat_identifier
                ORDER BY latest DESC
                LIMIT 10
            """)
            info["sample_recent_chats"] = [{"chat_id": r[0], "latest": r[1]} for r in cur.fetchall()]
        except Exception as e:
            info["sample_recent_chats"] = f"error: {e}"
        conn.close()
        return jsonify({"success": True, "info": info}), 200
    except Exception as e:
        info["error"] = str(e)
        return jsonify({"success": False, "info": info}), 200


@app.route('/api/debug/test_message')
def debug_test_message():
    ok, payload = try_fetch_one_message()
    return jsonify({"success": ok, "result": payload})


@app.route('/api/dump_database')
def dump_database():
    """Dump the entire database contents to a file"""
    try:
        from imessage_db import _connect_readonly
        from datetime import datetime
        import os

        conn = _connect_readonly()
        cursor = conn.cursor()

        output_file = os.path.join(os.getcwd(), "chat_db_dump.txt")

        with open(output_file, 'w', encoding='utf-8') as f:
            # Header
            f.write("=" * 80 + "\n")
            f.write("iMESSAGE DATABASE DUMP (via Flask App)\n")
            f.write(f"Generated: {datetime.now()}\n")
            f.write("=" * 80 + "\n\n")

            # Get all tables
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            tables = cursor.fetchall()

            f.write(f"TOTAL TABLES FOUND: {len(tables)}\n\n")

            # Process each table
            for table_name, in tables:
                f.write("-" * 60 + "\n")
                f.write(f"TABLE: {table_name}\n")
                f.write("-" * 60 + "\n\n")

                try:
                    # Get row count
                    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
                    row_count = cursor.fetchone()[0]
                    f.write(f"Row count: {row_count}\n\n")

                    if row_count == 0:
                        f.write("(Empty table)\n\n")
                        continue

                    # Get table structure
                    cursor.execute(f"PRAGMA table_info({table_name})")
                    columns = cursor.fetchall()

                    f.write("COLUMNS:\n")
                    for col in columns:
                        cid, name, type_, notnull, default, pk = col
                        f.write(f"  {name} ({type_}) {'PRIMARY KEY' if pk else ''}\n")
                    f.write("\n")

                    # Get sample data
                    if row_count <= 50:
                        # Small table - dump all rows
                        cursor.execute(f"SELECT * FROM {table_name}")
                        rows = cursor.fetchall()

                        f.write("ALL DATA:\n")
                        for i, row in enumerate(rows):
                            f.write(f"  Row {i+1}: {row}\n")
                    else:
                        # Large table - dump first and last 10 rows
                        cursor.execute(f"SELECT * FROM {table_name} LIMIT 10")
                        first_rows = cursor.fetchall()

                        cursor.execute(f"SELECT * FROM {table_name} ORDER BY ROWID DESC LIMIT 10")
                        last_rows = cursor.fetchall()
                        last_rows.reverse()

                        f.write("FIRST 10 ROWS:\n")
                        for i, row in enumerate(first_rows):
                            f.write(f"  Row {i+1}: {row}\n")

                        f.write("\nLAST 10 ROWS:\n")
                        for i, row in enumerate(last_rows):
                            f.write(f"  Row {row_count-9+i}: {row}\n")

                    f.write("\n")

                except Exception as e:
                    f.write(f"Error processing table {table_name}: {e}\n\n")

            # Chat analysis
            f.write("=" * 80 + "\n")
            f.write("CHAT ANALYSIS\n")
            f.write("=" * 80 + "\n\n")

            try:
                cursor.execute("""
                    SELECT COUNT(*) as total_chats,
                           COUNT(CASE WHEN chat_identifier LIKE '+1%' THEN 1 END) as phone_chats,
                           COUNT(CASE WHEN chat_identifier LIKE '%@%' THEN 1 END) as email_chats,
                           COUNT(CASE WHEN chat_identifier LIKE 'chat%' THEN 1 END) as group_chats
                    FROM chat WHERE chat_identifier IS NOT NULL
                """)
                chat_stats = cursor.fetchone()
                total_chats, phone_chats, email_chats, group_chats = chat_stats

                f.write("CHAT STATISTICS:\n")
                f.write(f"  Total chats: {total_chats}\n")
                f.write(f"  Phone number chats: {phone_chats}\n")
                f.write(f"  Email chats: {email_chats}\n")
                f.write(f"  Group chats: {group_chats}\n\n")

                # Sample chat identifiers
                cursor.execute("SELECT chat_identifier FROM chat WHERE chat_identifier IS NOT NULL ORDER BY ROWID DESC LIMIT 30")
                sample_chats = cursor.fetchall()
                f.write("ALL CHAT IDENTIFIERS:\n")
                for i, (chat_id,) in enumerate(sample_chats):
                    f.write(f"  {i+1}. {chat_id}\n")
                f.write("\n")

            except Exception as e:
                f.write(f"Error analyzing chats: {e}\n\n")

            # Message analysis
            try:
                cursor.execute("""
                    SELECT COUNT(*) as total_messages,
                           COUNT(DISTINCT chat_id) as chats_with_messages,
                           MIN(date) as oldest_message,
                           MAX(date) as newest_message
                    FROM message
                """)
                msg_stats = cursor.fetchone()
                total_msgs, chats_with_msgs, oldest, newest = msg_stats

                f.write("MESSAGE STATISTICS:\n")
                f.write(f"  Total messages: {total_msgs}\n")
                f.write(f"  Chats with messages: {chats_with_msgs}\n")
                if oldest:
                    oldest_date = datetime.fromtimestamp(oldest/1000000000 + 978307200)
                    f.write(f"  Oldest message: {oldest_date}\n")
                if newest:
                    newest_date = datetime.fromtimestamp(newest/1000000000 + 978307200)
                    f.write(f"  Newest message: {newest_date}\n")
                f.write("\n")

                # Recent messages sample
                cursor.execute("""
                    SELECT datetime(m.date/1000000000 + 978307200, 'unixepoch') as msg_date,
                           m.text, c.chat_identifier, m.is_from_me
                    FROM message m
                    JOIN chat_message_join cmj ON m.ROWID = cmj.message_id
                    JOIN chat c ON cmj.chat_id = c.ROWID
                    WHERE m.text IS NOT NULL AND m.text != ''
                    ORDER BY m.date DESC LIMIT 20
                """)
                recent_msgs = cursor.fetchall()

                f.write("RECENT MESSAGES:\n")
                for msg_date, text, chat_id, is_from_me in recent_msgs:
                    sender = "You" if is_from_me else "Them"
                    truncated_text = text[:100] + "..." if len(text) > 100 else text
                    f.write(f"  {msg_date} | {sender} | {chat_id} | {truncated_text}\n")
                f.write("\n")

            except Exception as e:
                f.write(f"Error analyzing messages: {e}\n")

        conn.close()

        file_size = os.path.getsize(output_file)
        return jsonify({
            "success": True,
            "message": f"Database dump completed successfully! File: {output_file}",
            "file_size": file_size,
            "file_path": output_file
        }), 200

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route('/api/debug/model')
def debug_model():
    """Debug endpoint to check which Gemini model is being used."""
    try:
        from gemini_client import model
        return jsonify({
            "success": True,
            "model_name": model.model_name,
            "model_info": str(model)
        }), 200
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 200


@app.route('/api/debug/conversations')
def debug_conversations():
    """Debug endpoint to analyze conversation queries and see what's available."""
    from imessage_db import _connect_readonly
    try:
        conn = _connect_readonly()
        cur = conn.cursor()

        info = {}

        # Check different query approaches
        # 1. All chats with identifiers
        cur.execute("SELECT COUNT(*) FROM chat WHERE chat_identifier IS NOT NULL")
        info["total_chats_with_identifiers"] = cur.fetchone()[0]

        # 2. Chats with message joins
        cur.execute("""
            SELECT COUNT(DISTINCT c.chat_identifier)
            FROM chat c
            JOIN chat_message_join cmj ON c.ROWID = cmj.chat_id
            WHERE c.chat_identifier IS NOT NULL
        """)
        info["chats_with_message_joins"] = cur.fetchone()[0]

        # 3. Sample of all chat identifiers (most recent by ROWID)
        cur.execute("SELECT chat_identifier FROM chat WHERE chat_identifier IS NOT NULL ORDER BY ROWID DESC LIMIT 30")
        info["sample_all_chats"] = [r[0] for r in cur.fetchall()]

        # 4. Our current query results
        cur.execute("""
            SELECT DISTINCT c.chat_identifier, MAX(m.date) as latest
            FROM chat c
            JOIN chat_message_join cmj ON c.ROWID = cmj.chat_id
            JOIN message m ON cmj.message_id = m.ROWID
            WHERE c.chat_identifier IS NOT NULL
            GROUP BY c.chat_identifier
            ORDER BY latest DESC
            LIMIT 20
        """)
        info["current_query_results"] = [{"chat_id": r[0], "latest": r[1]} for r in cur.fetchall()]

        # 5. Alternative query without requiring messages
        cur.execute("""
            SELECT c.chat_identifier, c.display_name, c.room_name
            FROM chat c
            WHERE c.chat_identifier IS NOT NULL
            ORDER BY c.ROWID DESC
            LIMIT 30
        """)
        info["alternative_query_no_messages"] = [{"chat_id": r[0], "display_name": r[1], "room_name": r[2]} for r in cur.fetchall()]

        # 6. Get recent messages to see filtering
        cur.execute("""
            SELECT c.chat_identifier, c.display_name, m.text, m.is_from_me,
                   datetime(m.date/1000000000 + strftime('%s', '2001-01-01'), 'unixepoch') as formatted_date
            FROM chat c
            JOIN chat_message_join cmj ON c.ROWID = cmj.chat_id
            JOIN message m ON cmj.message_id = m.ROWID
            WHERE c.chat_identifier IS NOT NULL AND m.text IS NOT NULL AND m.text != ''
            ORDER BY m.date DESC
            LIMIT 50
        """)
        recent_messages = cur.fetchall()

        # Group by chat to see latest message per chat
        chat_latest = {}
        for chat_id, display_name, text, is_from_me, timestamp in recent_messages:
            if chat_id not in chat_latest:
                chat_latest[chat_id] = {
                    "display_name": display_name,
                    "last_message": text,
                    "is_from_me": bool(is_from_me),
                    "timestamp": timestamp
                }

        info["recent_chats_with_messages"] = chat_latest

        conn.close()
        return jsonify({"success": True, "info": info}), 200

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 200


@app.route('/api/debug/proc')
def debug_proc():
    import sys, os
    return jsonify({
        "executable": sys.executable,
        "cwd": os.getcwd(),
        "uid": os.getuid(),
        "euid": os.geteuid()
    })


if __name__ == '__main__':
    # Choose port: default 5000; if running as a bundled app, prefer 5050 to avoid conflicts
    import os, sys
    is_bundled = hasattr(sys, '_MEIPASS') or getattr(sys, 'frozen', False)
    port_env = os.environ.get('PORT')
    if port_env and port_env.isdigit():
        port = int(port_env)
    else:
        port = 5050 if is_bundled else 5000
    # Disable debugger and reloader when bundled to suppress dev warnings/popups
    # Auto-open browser once server is up (best-effort)
    try:
        import threading, webbrowser, time
        def _open():
            time.sleep(0.8)
            webbrowser.open_new_tab(f"http://127.0.0.1:{port}")
        threading.Thread(target=_open, daemon=True).start()
    except Exception:
        pass

    app.run(
        debug=not is_bundled,
        host='127.0.0.1',
        port=port,
        use_reloader=False if is_bundled else True,
        threaded=True
    )
