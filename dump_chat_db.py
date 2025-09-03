#!/usr/bin/env python3
"""
Complete dump of iMessage chat.db database
Dumps all tables, their structures, and contents to a text file
"""

import sqlite3
import os
from datetime import datetime

# iMessage database path (use default macOS location)
DB_PATH = os.path.expanduser("~/Library/Messages/chat.db")

def test_database_access():
    """Test if we can access the database"""
    print("🔍 Testing database access...")

    if not os.path.exists(DB_PATH):
        print(f"❌ Database file does not exist: {DB_PATH}")
        return False

    print(f"✅ Database file exists: {DB_PATH}")
    print(f"📊 File size: {os.path.getsize(DB_PATH)} bytes")

    try:
        # Try the same URI approach as our main app
        uri = f"file:{DB_PATH}?mode=ro&immutable=1&nolock=1"
        conn = sqlite3.connect(uri, uri=True)
        cursor = conn.cursor()

        # Test basic query
        cursor.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'")
        table_count = cursor.fetchone()[0]
        print(f"✅ Database accessible! Found {table_count} tables")

        conn.close()
        return True

    except Exception as e:
        print(f"❌ Database access failed: {e}")

        # Try alternative approaches
        print("🔄 Trying alternative connection methods...")

        try:
            # Try without URI
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'")
            table_count = cursor.fetchone()[0]
            print(f"✅ Alternative method works! Found {table_count} tables")
            conn.close()
            return True
        except Exception as e2:
            print(f"❌ Alternative method also failed: {e2}")
            return False

def dump_database():
    """Dump the entire chat.db database to a text file"""

    # First test access
    if not test_database_access():
        print("\n💡 Troubleshooting tips:")
        print("1. Make sure Terminal has Full Disk Access in System Settings")
        print("2. Or run: sudo python3 dump_chat_db.py")
        print("3. Or copy the database to current directory first")
        return

    output_file = "chat_db_dump.txt"
    print(f"\n📤 Starting database dump to: {output_file}")

    try:
        # Connect to database using the working method
        uri = f"file:{DB_PATH}?mode=ro&immutable=1&nolock=1"
        conn = sqlite3.connect(uri, uri=True)
        cursor = conn.cursor()

        with open(output_file, 'w', encoding='utf-8') as f:
            # Header
            f.write("=" * 80 + "\n")
            f.write("iMESSAGE DATABASE DUMP\n")
            f.write(f"Generated: {datetime.now()}\n")
            f.write(f"Database: {DB_PATH}\n")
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

                    # Get sample data (limit to avoid huge files)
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
                        last_rows.reverse()  # Put in chronological order

                        f.write("FIRST 10 ROWS:\n")
                        for i, row in enumerate(first_rows):
                            f.write(f"  Row {i+1}: {row}\n")

                        f.write("\nLAST 10 ROWS:\n")
                        for i, row in enumerate(last_rows):
                            f.write(f"  Row {row_count-9+i}: {row}\n")

                    f.write("\n")

                except Exception as e:
                    f.write(f"Error processing table {table_name}: {e}\n\n")

            # Special analysis for key tables
            f.write("=" * 80 + "\n")
            f.write("SPECIAL ANALYSIS\n")
            f.write("=" * 80 + "\n\n")

            # Chat analysis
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
                cursor.execute("SELECT chat_identifier FROM chat WHERE chat_identifier IS NOT NULL ORDER BY ROWID DESC LIMIT 20")
                sample_chats = cursor.fetchall()
                f.write("RECENT CHAT IDENTIFIERS:\n")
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
                    oldest_date = datetime.fromtimestamp(oldest/1000000000 + 978307200)  # Convert from Mac epoch
                    f.write(f"  Oldest message: {oldest_date}\n")
                if newest:
                    newest_date = datetime.fromtimestamp(newest/1000000000 + 978307200)
                    f.write(f"  Newest message: {newest_date}\n")
                f.write("\n")

                # Recent messages sample
                cursor.execute("""
                    SELECT datetime(m.date/1000000000 + 978307200, 'unixepoch') as msg_date,
                           m.text, c.chat_identifier
                    FROM message m
                    JOIN chat_message_join cmj ON m.ROWID = cmj.message_id
                    JOIN chat c ON cmj.chat_id = c.ROWID
                    WHERE m.text IS NOT NULL AND m.text != ''
                    ORDER BY m.date DESC LIMIT 10
                """)
                recent_msgs = cursor.fetchall()

                f.write("RECENT MESSAGES:\n")
                for msg_date, text, chat_id in recent_msgs:
                    truncated_text = text[:100] + "..." if len(text) > 100 else text
                    f.write(f"  {msg_date} | {chat_id} | {truncated_text}\n")
                f.write("\n")

            except Exception as e:
                f.write(f"Error analyzing messages: {e}\n\n")

        conn.close()

        print("✅ Database dump completed successfully!")
        print(f"📄 Output saved to: {output_file}")
        print(f"📊 File size: {os.path.getsize(output_file)} bytes")

    except Exception as e:
        print(f"❌ Error: {e}")
        print("Make sure you have Full Disk Access permission for the app")

if __name__ == "__main__":
    dump_database()
