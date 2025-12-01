import os
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

# Correct root directory (project root)
ROOT_DIR = Path(__file__).resolve().parents[2]

# Load .env from project root
ENV_PATH = ROOT_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
else:
    print("[WARN] .env not found, falling back to system environment variables")

# Mapping file path
MAPPING_PATH = ROOT_DIR / "harvest_jira_mapping.json"

# Mapping
MAPPING_PATH = ROOT_DIR / "harvest_jira_mapping.json"

# -------------------------------
# Harvest (from .env)
# -------------------------------
HARVEST_ACCOUNT_ID = os.getenv("HARVEST_ACCOUNT_ID")
HARVEST_ACCESS_TOKEN = os.getenv("HARVEST_ACCESS_TOKEN")

# -------------------------------
# Jira (from .env)
# -------------------------------
JIRA_BASE_URL = os.getenv("JIRA_BASE_URL")
JIRA_EMAIL = os.getenv("JIRA_EMAIL")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN")
JIRA_PROJECT_KEY = os.getenv("JIRA_PROJECT_KEY")

# -------------------------------
# Jira types & fields
# -------------------------------

EPIC_ISSUE_TYPE_NAME = "Client"
STORY_ISSUE_TYPE_NAME = "Project"

FIELD_START_DATE = "customfield_10015"
FIELD_DUE_DATE = "duedate"

EPIC_NAME_FIELD = None         # Because Team-managed
EPIC_LINK_FIELD = None         # Because Team-managed

def validate_config():
    """Pequeña validación para no correr sin credenciales."""
    required = [
        ("HARVEST_ACCOUNT_ID", HARVEST_ACCOUNT_ID),
        ("HARVEST_ACCESS_TOKEN", HARVEST_ACCESS_TOKEN),
        ("JIRA_BASE_URL", JIRA_BASE_URL),
        ("JIRA_EMAIL", JIRA_EMAIL),
        ("JIRA_API_TOKEN", JIRA_API_TOKEN),
        ("JIRA_PROJECT_KEY", JIRA_PROJECT_KEY),
    ]

    missing = [name for name, val in required if not val]

    if missing:
        raise RuntimeError(
            f"Missing required environment variables: {', '.join(missing)}"
        )
