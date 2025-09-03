"""
Configuration file for iMessage Copilot Dashboard
"""
import os
import sys
from dotenv import load_dotenv


def _load_env_files() -> None:
    """Load .env from sensible locations for both dev and bundled apps."""
    candidates = []
    # 1) Current working directory
    candidates.append(os.path.join(os.getcwd(), '.env'))
    # 2) Directory of this file
    candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))
    # 3) PyInstaller temp bundle directory
    if hasattr(sys, '_MEIPASS'):
        candidates.append(os.path.join(getattr(sys, '_MEIPASS'), '.env'))
    # Load the first one that exists (without overriding existing env)
    for path in candidates:
        if os.path.exists(path):
            load_dotenv(dotenv_path=path, override=False)
            break


# Load environment variables from .env (if found)
_load_env_files()

# Gemini API Configuration
GEMINI_API_KEY = os.getenv('GOOGLE_GEMINI_API_KEY')

if not GEMINI_API_KEY:
    raise ValueError("GOOGLE_GEMINI_API_KEY environment variable is required")

# iMessage Database Path (macOS default location) - allow override via env
IMESSAGE_DB_PATH = os.path.expanduser(os.getenv("IMESSAGE_DB_PATH", "~/Library/Messages/chat.db"))

# Application Settings
DEFAULT_CHAT_LIMIT = 10
DEFAULT_MESSAGE_LIMIT = 8
