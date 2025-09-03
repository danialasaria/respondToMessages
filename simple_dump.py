#!/usr/bin/env python3
"""
Simple dump script using the same connection method as our main app
"""

import sys
import os
sys.path.append('.')

from imessage_db import _connect_readonly, get_recent_chats
from config import IMESSAGE_DB_PATH
from datetime import datetime

def simple_dump():
    """Simple dump using our working connection method"""

    print("🔍 Testing database connection using our app's method...")

    try:
        # Use the exact same connection method as our main app
        conn = _connect_readonly()
        cursor = conn.cursor()

        print("✅ Database connection successful!")

        # Get basic info
        cursor.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'")
        table_count = cursor.fetchone()[0]
        print(f"📊 Found {table_count} tables in database")

        # Get all table names
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = [row[0] for row in cursor.fetchall()]

        # Write to file
        with open('simple_db_dump.txt', 'w', encoding='utf-8') as f:
            f.write("=" * 60 + "\n")
            f.write("SIMPLE iMESSAGE DATABASE DUMP\n")
            f.write(f"Generated: {datetime.now()}\n")
            f.write(f"Database: {IMESSAGE_DB_PATH}\n")
            f.write("=" * 60 + "\n\n")

            f.write(f"TOTAL TABLES: {len(tables)}\n\n")

            for table in tables:
                f.write(f"TABLE: {table}\n")
                f.write("-" * 40 + "\n")

                try:
                    # Get row count
                    cursor.execute(f"SELECT COUNT(*) FROM {table}")
                    count = cursor.fetchone()[0]
                    f.write(f"Rows: {count}\n")

                    if count > 0 and count <= 20:
                        # Small table - dump all rows
                        cursor.execute(f"SELECT * FROM {table}")
                        rows = cursor.fetchall()
                        f.write("Data:\n")
                        for i, row in enumerate(rows):
                            f.write(f"  {i+1}: {row}\n")
                    elif count > 20:
                        # Large table - show sample
                        cursor.execute(f"SELECT * FROM {table} LIMIT 5")
                        rows = cursor.fetchall()
                        f.write("First 5 rows:\n")
                        for i, row in enumerate(rows):
                            f.write(f"  {i+1}: {row}\n")

                except Exception as e:
                    f.write(f"Error: {e}\n")

                f.write("\n")

            # Special focus on chat and message tables
            f.write("=" * 60 + "\n")
            f.write("CHAT ANALYSIS\n")
            f.write("=" * 60 + "\n\n")

            try:
                cursor.execute("SELECT COUNT(*) FROM chat WHERE chat_identifier IS NOT NULL")
                chat_count = cursor.fetchone()[0]
                f.write(f"Total chats with identifiers: {chat_count}\n\n")

                cursor.execute("SELECT chat_identifier FROM chat WHERE chat_identifier IS NOT NULL ORDER BY ROWID DESC LIMIT 15")
                chats = cursor.fetchall()
                f.write("Recent chat identifiers:\n")
                for i, (chat_id,) in enumerate(chats):
                    f.write(f"  {i+1}. {chat_id}\n")
                f.write("\n")

            except Exception as e:
                f.write(f"Chat analysis error: {e}\n\n")

            # Message analysis
            f.write("MESSAGE ANALYSIS\n")
            f.write("-" * 40 + "\n\n")

            try:
                cursor.execute("SELECT COUNT(*) FROM message")
                msg_count = cursor.fetchone()[0]
                f.write(f"Total messages: {msg_count}\n\n")

                cursor.execute("""
                    SELECT datetime(m.date/1000000000 + 978307200, 'unixepoch') as msg_date,
                           m.text, c.chat_identifier
                    FROM message m
                    JOIN chat_message_join cmj ON m.ROWID = cmj.message_id
                    JOIN chat c ON cmj.chat_id = c.ROWID
                    WHERE m.text IS NOT NULL AND m.text != ''
                    ORDER BY m.date DESC LIMIT 10
                """)
                messages = cursor.fetchall()
                f.write("Recent messages:\n")
                for msg_date, text, chat_id in messages:
                    truncated = text[:80] + "..." if len(text) > 80 else text
                    f.write(f"  {msg_date} | {chat_id} | {truncated}\n")

            except Exception as e:
                f.write(f"Message analysis error: {e}\n")

        conn.close()

        print("✅ Dump completed successfully!")
        print("📄 File saved: simple_db_dump.txt")

        # Show file size
        size = os.path.getsize('simple_db_dump.txt')
        print(f"📊 File size: {size:,} bytes")

    except Exception as e:
        print(f"❌ Error: {e}")
        print("This suggests the main app's connection method isn't working either")

if __name__ == "__main__":
    simple_dump()

