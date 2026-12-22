"""Configuration for the LLM Council."""

import os
from dotenv import load_dotenv

load_dotenv()

# OpenRouter API key
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

# Model sets (OpenRouter identifiers).
# "economy" is the connector's default; "premium" costs about twice as much.
ECONOMY_COUNCIL = [
    "openai/gpt-6.2-sol",
    "google/gemini-helium",
    "anthropic/claude-sonnet-5.6",
    "x-ai/grok-4.7",
]
ECONOMY_CHAIRMAN = "google/gemini-helium"

PREMIUM_COUNCIL = [
    "openai/gpt-6.3-astra",
    "google/gemini-4-argon",
    "anthropic/claude-sonnet-5.6",
    "x-ai/grok-4.7",
]
PREMIUM_CHAIRMAN = "google/gemini-4-argon"

# The local web app uses the premium set
COUNCIL_MODELS = PREMIUM_COUNCIL
CHAIRMAN_MODEL = PREMIUM_CHAIRMAN

# Cheap model for conversation titles
TITLE_MODEL = "google/gemini-helium"

# OpenRouter API endpoint
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

# Data directory for conversation storage
DATA_DIR = "data/conversations"
