"""
Gemini AI Client for generating message replies
"""
import google.generativeai as genai
from typing import List, Tuple
from config import GEMINI_API_KEY


# Configure the Gemini API
genai.configure(api_key=GEMINI_API_KEY)

# Initialize the model (using Gemini 2.0 which has no free tier limits)
model = genai.GenerativeModel('gemini-2.0-flash-exp')


def generate_reply(conversation_history: List[Tuple[str, bool, str]], recent_message: str, thread_hint: str | None = None) -> str:
    """
    Uses the Gemini API to generate a very concise, natural-sounding text message draft
    based on the conversation context.
    
    Args:
        conversation_history: List of (message_text, is_from_me, timestamp) tuples
        recent_message: The most recent message that needs a reply
        
    Returns:
        Generated reply text
    """
    try:
        # Build conversation context (limit to last ~8 turns)
        context_lines = []
        for text, is_from_me, timestamp in conversation_history[-8:]:
            sender = "Me" if is_from_me else "Them"
            context_lines.append(f"{sender} ({timestamp}): {text}")

        conversation_context = "\n".join(context_lines)

        # Create a focused prompt for text message generation
        seed_hint = f"\nThread hint: {thread_hint}" if thread_hint else ""
        prompt = (
            "You are helping me reply to a text. Read the recent context and craft a reply to the last message.\n"
            "Constraints:\n"
            "- 1 sentence (2 max).\n"
            "- Natural, human, concise.\n"
            "- No quotes, no markdown, no emojis unless clearly appropriate.\n"
            "- If a clear reply isn't needed, ask a lightweight clarifying question instead of sending a generic acknowledgement.\n\n"
            f"Context:\n{conversation_context}\n\n"
            f"Last message to reply to:\nThem: {recent_message}\n\n"
            "Reply only with the message text:" + seed_hint
        )

        # Generate response using Gemini with a bit of temperature to avoid identical outputs
        response = model.generate_content(
            prompt,
            generation_config={
                "temperature": 0.8,
                "top_p": 0.95,
                "max_output_tokens": 80,
            },
        )
        
        if getattr(response, "text", None):
            return response.text.strip()
        else:
            # API limit reached or error - return informative fallback
            return "[Gemini API limit reached - try again tomorrow or upgrade plan]"
            
    except Exception as e:
        error_str = str(e).lower()
        if "quota" in error_str or "429" in error_str or "exceeded" in error_str:
            return "[Gemini API daily limit reached - try again tomorrow]"
        else:
            print(f"Error generating reply: {e}")
            return "[AI draft generation error]"


def should_reply_to_message(conversation_history: List[Tuple[str, bool, str]]) -> bool:
    """
    Determines if the last message in the conversation requires a reply.
    
    Args:
        conversation_history: List of (message_text, is_from_me, timestamp) tuples
        
    Returns:
        True if a reply is needed, False otherwise
    """
    if not conversation_history:
        return False
    
    # Check if the last message is from someone else (not from me)
    last_message_text, last_is_from_me, _ = conversation_history[-1]
    
    # Don't reply if the last message was from me
    if last_is_from_me:
        return False
    
    # Don't reply to very short acknowledgments
    short_acknowledgments = ['ok', 'okay', 'k', 'thanks', 'thank you', 'ty', '👍', '👌', 'got it']
    if last_message_text.lower().strip() in short_acknowledgments:
        return False
    
    # Don't reply to messages that are just emojis
    if all(ord(char) > 127 for char in last_message_text.strip() if not char.isspace()):
        return False
    
    return True
