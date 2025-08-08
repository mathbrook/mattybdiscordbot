"""
Configuration module for the Discord bot.
Loads environment variables from .env file and provides them as constants.
"""

import os
from dotenv import load_dotenv
from typing import List

# Load environment variables from .env file
load_dotenv()

# Discord Configuration
DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "")
DISCORD_TEST_CHANNEL_ID = os.getenv("DISCORD_TEST_CHANNEL_ID", "")
DISCORD_PRETTIEST_USER_ID = os.getenv("DISCORD_PRETTIEST_USER_ID", "")

# Keywords for bot responses (comma-separated in .env file)
_keywords_str = os.getenv("DISCORD_KEYWORDS", "balls,mathbrook,stinkypascal,pascal,stinky,math,brook,anime")
DISCORD_KEYWORDS: List[str] = [keyword.strip() for keyword in _keywords_str.split(",") if keyword.strip()]

# Last.fm Configuration
LASTFM_API_KEY = os.getenv("LASTFM_API_KEY", "")
LASTFM_SHARED_SECRET = os.getenv("LASTFM_SHARED_SECRET", "")
LASTFM_USERNAME = os.getenv("LASTFM_USERNAME", "")
LASTFM_PASSWORD = os.getenv("LASTFM_PASSWORD", "")
LASTFM_ENABLED = os.getenv("LASTFM_ENABLED", "false").lower() == "true"
LASTFM_ANNOUNCEMENT_INTERVAL = int(os.getenv("LASTFM_ANNOUNCEMENT_INTERVAL", "30"))
LASTFM_BROADCASTING_DEFAULT = os.getenv("LASTFM_BROADCASTING_DEFAULT", "false").lower() == "true"

# Ollama Configuration
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
OLLAMA_ENABLED = os.getenv("OLLAMA_ENABLED", "false").lower() == "true"
OLLAMA_TRIGGER_CHANCE = float(os.getenv("OLLAMA_TRIGGER_CHANCE", "0.1"))
# OLLAMA_SYSTEM_PROMPT will be loaded from get_system_prompt() function

# AI Generation Settings for different use cases
# Chat responses - Creative and chaotic for entertainment
OLLAMA_CHAT_OPTIONS = {
    'temperature': 1.3,
    'num_predict': 300,
    'top_p': 0.98,
    'top_k': 30,
    'repeat_penalty': 1.02,
    'presence_penalty': 0.8,
    'frequency_penalty': 0.9,
    'mirostat': 2,
    'mirostat_tau': 8.0,
    'mirostat_eta': 0.2
}

# Mention responses - Faster, slightly more focused for @ replies
OLLAMA_MENTION_OPTIONS = {
    'temperature': 1.2,
    'num_predict': 250,
    'top_p': 0.95,
    'top_k': 30,
    'repeat_penalty': 1.02,
    'presence_penalty': 0.7,
    'frequency_penalty': 0.8,
    'mirostat': 2,
    'mirostat_tau': 7.0,
    'mirostat_eta': 0.15
}

# Debug analysis - More focused and analytical
OLLAMA_DEBUG_OPTIONS = {
    'temperature': 0.3,
    'num_predict': 800,
    'top_p': 0.8,
    'repeat_penalty': 1.0
}

# Introspection - Balanced creativity and analysis
OLLAMA_INTROSPECT_OPTIONS = {
    'temperature': 0.5,
    'num_predict': 600,
    'top_p': 0.9,
    'repeat_penalty': 1.05
}

# Ask command - Helpful but still fun
OLLAMA_ASK_OPTIONS = {
    'temperature': 0.7,
    'num_predict': 400,
    'top_p': 0.9,
    'repeat_penalty': 1.1
}

# Memory System Configuration
MEMORY_ENABLED = os.getenv("MEMORY_ENABLED", "true").lower() == "true"
MEMORY_FACTS_ENABLED = os.getenv("MEMORY_FACTS_ENABLED", "true").lower() == "true"  # Separate toggle for fact extraction
MEMORY_DB_PATH = os.getenv("MEMORY_DB_PATH", "./data/memory.sqlite")
MEMORY_SHORT_WINDOW = int(os.getenv("MEMORY_SHORT_WINDOW", "15"))  # last N msgs per channel
MEMORY_USER_TOP_K = int(os.getenv("MEMORY_USER_TOP_K", "5"))       # top K user facts
MEMORY_DIGEST_INTERVAL = int(os.getenv("MEMORY_DIGEST_INTERVAL", "60"))  # seconds
MEMORY_EMBEDDING_MODEL = os.getenv("MEMORY_EMBEDDING_MODEL", "mxbai-embed-large")

# Fact extraction configuration
MEMORY_MIN_MESSAGES_FOR_DIGEST = int(os.getenv("MEMORY_MIN_MESSAGES_FOR_DIGEST", "5"))
MEMORY_MIN_FACT_LENGTH = int(os.getenv("MEMORY_MIN_FACT_LENGTH", "10"))
MEMORY_MAX_FACT_LENGTH = int(os.getenv("MEMORY_MAX_FACT_LENGTH", "100"))
MEMORY_SIMILARITY_THRESHOLD = float(os.getenv("MEMORY_SIMILARITY_THRESHOLD", "0.82"))

# Patterns to exclude from facts (commands, reactions, etc.)
MEMORY_EXCLUDE_PATTERNS = [
    r'^\?',           # Commands starting with ?
    r'^!',            # Commands starting with !
    r'^/',            # Slash commands
    r'^<@',           # Mentions
    r'^<#',           # Channel references
    r'^<:',           # Custom emojis
    r'^\w+:\s*$',     # Single emoji reactions
    r'^(lol|lmao|haha|wtf|omg|bruh|nice|thanks|thx|ok|okay|yes|no|yeah|nah)$',  # Low-value responses
    r'^\d+$',         # Just numbers
    r'^https?://',    # URLs
    r'^\W*$',         # Only punctuation/symbols
]

# Keywords that indicate valuable user information
MEMORY_VALUABLE_KEYWORDS = [
    'like', 'love', 'hate', 'enjoy', 'prefer', 'favorite', 'favourite',
    'play', 'watch', 'listen', 'read', 'study', 'work', 'live',
    'am', 'is', 'are', 'was', 'were', 'been',
    'name', 'called', 'nickname', 'known',
    'hobby', 'interest', 'passion', 'skill',
    'from', 'born', 'grew up', 'live in',
    'game', 'movie', 'show', 'book', 'music', 'song', 'artist', 'band',
    'programming', 'code', 'developer', 'engineer',
    'student', 'teacher', 'job', 'career'
]

def validate_config() -> None:
    """
    Validate that all required configuration variables are present.
    Raises ValueError if any required variables are missing.
    """
    required_vars = {
        "DISCORD_BOT_TOKEN": DISCORD_BOT_TOKEN,
        "DISCORD_TEST_CHANNEL_ID": DISCORD_TEST_CHANNEL_ID,
        "DISCORD_PRETTIEST_USER_ID": DISCORD_PRETTIEST_USER_ID,
        "LASTFM_API_KEY": LASTFM_API_KEY,
        "LASTFM_SHARED_SECRET": LASTFM_SHARED_SECRET,
        "LASTFM_USERNAME": LASTFM_USERNAME,
        "LASTFM_PASSWORD": LASTFM_PASSWORD,
    }
    
    missing_vars = [name for name, value in required_vars.items() if not value]
    
    if missing_vars:
        raise ValueError(
            f"Missing required environment variables: {', '.join(missing_vars)}\n"
            "Please check your .env file and ensure all required variables are set."
        )

def get_avatar_directory() -> str:
    """Get the avatar directory path."""
    return os.getenv("AVATAR_DIRECTORY", "../assets/avatars/")

def get_log_file_path() -> str:
    """Get the log file path."""
    return os.getenv("LOG_FILE_PATH", "bot.log")

def get_system_prompt() -> str:
    """Get the system prompt from markdown file or fallback to environment variable."""
    prompt_file = os.getenv("OLLAMA_SYSTEM_PROMPT_FILE", "system_prompt.md")
    
    # Try to load from file first
    if os.path.exists(prompt_file):
        try:
            with open(prompt_file, 'r', encoding='utf-8') as f:
                content = f.read()
                
                # Clean up the markdown content
                lines = []
                skip_until_next_section = False
                
                for line in content.split('\n'):
                    stripped = line.strip()
                    
                    # Skip markdown section headers (# ## ### but keep the title)
                    if stripped.startswith('#'):
                        # Keep main title, skip section headers
                        if stripped.startswith('# 🤖 System Prompt:'):
                            continue  # Skip title, we'll add our own intro
                        else:
                            skip_until_next_section = True
                            continue
                    
                    # Skip horizontal rules  
                    if stripped in ['---', '***', '___']:
                        skip_until_next_section = False
                        continue
                        
                    # Skip empty lines after headers
                    if skip_until_next_section and not stripped:
                        continue
                    else:
                        skip_until_next_section = False
                    
                    # Skip markdown comments
                    if '<!--' in line and '-->' in line:
                        continue
                        
                    # Skip "END OF SYSTEM PROMPT" marker and everything after
                    if 'END OF SYSTEM PROMPT' in line:
                        break
                        
                    # Skip example sections (they're too long)
                    if 'Example Responses' in line or 'EXAMPLES' in line:
                        skip_until_next_section = True
                        continue
                    
                    # Keep content lines
                    if not skip_until_next_section:
                        lines.append(line)
                
                # Clean up extra whitespace
                prompt = '\n'.join(lines).strip()
                
                # Remove multiple consecutive newlines
                while '\n\n\n' in prompt:
                    prompt = prompt.replace('\n\n\n', '\n\n')
                
                print(f"🤖 Loaded system prompt from {prompt_file} ({len(prompt)} chars)")
                return prompt
                
        except Exception as e:
            print(f"Warning: Could not load system prompt file {prompt_file}: {e}")
    
    # Fallback to environment variable
    fallback = os.getenv("OLLAMA_SYSTEM_PROMPT", 
                        "You are a helpful Discord bot. Respond conversationally and keep responses under 200 words.")
    print(f"🤖 Using fallback system prompt from .env")
    return fallback

# Load the system prompt using the function
OLLAMA_SYSTEM_PROMPT = get_system_prompt()

# Optional: Auto-validate config on import (uncomment if desired)
# validate_config()
