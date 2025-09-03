# iMessage Copilot Dashboard

A Flask web application that automatically generates AI-powered draft replies for your most recent iMessage conversations.

## Features

- **Zero-click dashboard**: Automatically loads your 10 most recent conversations and generates drafts
- **AI-powered replies**: Uses Google's Gemini AI to create contextually appropriate message drafts
- **Smart filtering**: Only generates drafts when a reply is actually needed
- **One-click sending**: Send drafts directly from the web interface using AppleScript
- **Real-time updates**: Automatically refreshes after sending messages

## Setup Instructions

### Prerequisites

- macOS (required for iMessage database access)
- Python 3.8+
- Google Gemini API key

### Installation

1. **Clone or download this project**
   ```bash
   cd /path/to/respondToMessages
   ```

2. **Create and activate a virtual environment**
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On macOS/Linux
   # OR on Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up your Gemini API key**
   Copy the example environment file and configure your API key:
   ```bash
   # Copy the example file
   cp .env.example .env

   # Edit the .env file with your API key
   # GOOGLE_GEMINI_API_KEY=your_actual_api_key_here
   ```
   
   To get a Gemini API key:
   - Visit [Google AI Studio](https://makersuite.google.com/app/apikey)
   - Create a new API key
   - Copy the key and add it to the `.env` file

5. **Grant necessary permissions**
   - Allow Terminal (or your Python interpreter) to access Messages in System Preferences > Security & Privacy > Privacy > Full Disk Access
   - Allow Terminal to control Messages app when prompted

### Usage

1. **Start the Flask application**
   ```bash
   # Make sure virtual environment is activated
   source venv/bin/activate
   python app.py
   ```

2. **Open your browser**
   - Navigate to `http://localhost:5000`
   - The dashboard will automatically load and generate drafts for your recent conversations

3. **Review and send drafts**
   - Each conversation card shows the last message and an AI-generated draft (if needed)
   - Click "Send" next to any draft to send it via iMessage
   - The dashboard will automatically refresh after sending

## File Structure

```
respondToMessages/
├── app.py                 # Main Flask application
├── config.py             # Configuration settings
├── imessage_db.py        # iMessage database access functions
├── gemini_client.py      # AI reply generation using Gemini
├── requirements.txt      # Python dependencies
├── .env.example          # Template for environment variables
├── .gitignore           # Git ignore rules for sensitive files
├── templates/
│   └── index.html       # Main dashboard UI
└── README.md            # This file
```

**Note**: The following files are intentionally excluded from version control:
- `.env` (contains your API key - create from `.env.example`)
- Database dump files (contain personal message data)
- Virtual environment files (`venv/`, `env/`)
- Build artifacts (`build/`, `dist/`)
- Cache files and logs

## How It Works

1. **Database Access**: Safely reads from the macOS Messages database (`~/Library/Messages/chat.db`) in read-only mode
2. **Context Analysis**: Analyzes recent message history to determine if a reply is needed
3. **AI Generation**: Uses Google's Gemini AI to generate contextually appropriate draft replies
4. **Message Sending**: Leverages AppleScript to send messages through the Messages app

## Security & Privacy

### Data Protection
- **Read-only database access**: Only reads from your Messages database, never writes or modifies data
- **No message storage**: This application does not store your messages or conversation data
- **Local processing**: All message analysis happens on your local machine
- **Secure API communication**: AI processing uses encrypted HTTPS connections to Google's Gemini API

### Privacy Considerations
- **API key management**: Your Gemini API key is stored locally in a `.env` file (not committed to git)
- **No data collection**: This application does not collect or transmit your personal data
- **macOS permissions**: Only requires access to your Messages database and app control permissions
- **Open source transparency**: All code is visible and auditable

### Security Best Practices
- Use a virtual environment to isolate dependencies
- Keep your `.env` file private and never commit it to version control
- Regularly update your Gemini API key and dependencies
- Only run this application on trusted, personal devices

## Troubleshooting

### Common Issues

1. **"Database error"**: Ensure the Messages app has been opened at least once and you have message history
2. **"Permission denied"**: Grant Full Disk Access to Terminal in System Preferences
3. **"AppleScript error"**: Allow Terminal to control the Messages app when prompted
4. **"API key error"**: Make sure your `GEMINI_API_KEY` environment variable is set correctly

### Debug Mode

The Flask app runs in debug mode by default. Check the terminal output for detailed error messages.

## License

This project is for personal use. Please ensure you comply with Apple's terms of service and respect privacy when using this tool.
