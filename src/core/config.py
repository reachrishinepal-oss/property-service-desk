"""
PURPOSE: Load the app's settings from environment variables (the .env file on your Mac).
LAYER:   Infrastructure/Operations
SESSION: S00
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

CONCIERGE_NAME = "contoso-concierge"  # the agent's name in the Foundry project (S05)
REQUIRED = ("FOUNDRY_PROJECT_ENDPOINT", "CHAT_DEPLOYMENT")


@dataclass(frozen=True)
class Settings:
    project_endpoint: str
    chat_deployment: str
    product_name: str
    judge_endpoint: str = ""
    vector_store_id: str = ""  # the rules store that save_concierge.py puts on the agent
    concierge_version: str = ""  # the saved agent version the chat is pinned to
    search_endpoint: str = ""  # the search service that holds the lease knowledge base (Lesson 11)
    lease_kb_connection: str = ""  # the project connection that signs in to it


def get_settings() -> Settings:
    """Return validated settings, or explain exactly what is missing."""
    missing = [name for name in REQUIRED if not os.getenv(name) or "<" in os.getenv(name, "")]
    if missing:
        raise RuntimeError(
            "Missing settings in .env: " + ", ".join(missing)
            + ". Copy .env.example to .env in the capstone folder and fill in your values."
        )
    return Settings(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        chat_deployment=os.environ["CHAT_DEPLOYMENT"],
        product_name=os.getenv("PRODUCT_NAME", "Property Service Desk"),
        judge_endpoint=os.getenv("JUDGE_ENDPOINT", ""),
        vector_store_id="" if "<" in os.getenv("VECTOR_STORE_ID", "<") else os.environ["VECTOR_STORE_ID"],
        concierge_version="" if "<" in os.getenv("CONCIERGE_VERSION", "<") else os.environ["CONCIERGE_VERSION"],
        search_endpoint="" if "<" in os.getenv("SEARCH_ENDPOINT", "<") else os.environ["SEARCH_ENDPOINT"].strip().rstrip("/"),
        lease_kb_connection="" if "<" in os.getenv("LEASE_KB_CONNECTION", "<") else os.environ["LEASE_KB_CONNECTION"].strip(),
    )


def get_judge_endpoint() -> str:
    """Return JUDGE_ENDPOINT, or explain that it is missing (only the eval runner needs it)."""
    endpoint = get_settings().judge_endpoint
    if not endpoint or "<" in endpoint:
        raise RuntimeError(
            "Missing setting in .env: JUDGE_ENDPOINT. Copy it from .env.example and fill in the judge's endpoint."
        )
    return endpoint
