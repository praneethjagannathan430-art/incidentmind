"""Settings, read from environment variables (or a .env file)."""

import os

from dotenv import load_dotenv

load_dotenv()

HINDSIGHT_API_URL = os.getenv("HINDSIGHT_API_URL", "https://api.hindsight.ai")
HINDSIGHT_API_KEY = os.getenv("HINDSIGHT_API_KEY", "")
BANK_ID = os.getenv("INCIDENTMIND_BANK_ID", "incidentmind-ledgerly-sre")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
# Recommended models; the second one is used if the first fails.
LLM_MODELS = [
    m.strip()
    for m in os.getenv("INCIDENTMIND_MODELS", "openai/gpt-oss-120b,qwen/qwen3-32b").split(",")
    if m.strip()
]
