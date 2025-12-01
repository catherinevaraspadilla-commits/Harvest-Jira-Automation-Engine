# Harvest → Jira Sync (Python)

Minimal, deterministic sync engine that integrates Harvest (time-tracking) with Jira (issue hierarchy).  
A practical example of building **production-ready connectors**, **API orchestration**, and **idempotent data pipelines**.

## Running the sync

```bash
python -m src.harvest_jira_sync.sync

or

streamlit run src/harvest_jira_sync/ui_app.py
```

# 📘 Internal Developer 
Harvest → Jira Sync Engine (src/harvest_jira_sync)

This folder contains the core synchronization engine and Streamlit UI used to integrate Harvest Clients & Projects with Jira Epics & Stories.  
It is designed as a minimal, deterministic, and environment-driven module.

## 1. Directory Structure

```
src/
└── harvest_jira_sync/
    ├── __init__.py
    ├── config.py
    ├── sync.py
    └── ui_app.py
```

### Component roles

| File        | Purpose |
|-------------|---------|
| __init__.py | Exposes public functions (sync_harvest_to_jira, repair_story_parents). |
| config.py   | Loads environment variables, defines Jira/Harvest constants, resolves paths. |
| sync.py     | Core synchronisation logic and API clients (Harvest → Jira). |
| ui_app.py   | Optional Streamlit-based UI wrapper for executing the sync interactively. |

## 2. Configuration Model

All secrets and environment-dependent values come from `.env` in the project root.

### Loaded from .env

```
HARVEST_ACCOUNT_ID
HARVEST_ACCESS_TOKEN
JIRA_BASE_URL
JIRA_EMAIL
JIRA_API_TOKEN
JIRA_PROJECT_KEY
```

Injected at runtime by `config.py`:

```
HARVEST_ACCOUNT_ID = os.getenv("HARVEST_ACCOUNT_ID")
HARVEST_ACCESS_TOKEN = os.getenv("HARVEST_ACCESS_TOKEN")
JIRA_BASE_URL = os.getenv("JIRA_BASE_URL")
...
```

### Hardcoded engine parameters (do NOT externalise)

Located in `config.py`:

```
EPIC_ISSUE_TYPE_NAME = "Client"
STORY_ISSUE_TYPE_NAME = "Project"

FIELD_START_DATE = "customfield_10015"
FIELD_DUE_DATE = "duedate"

EPIC_NAME_FIELD = None
EPIC_LINK_FIELD = None
```

These values are tied to the structure of the target Jira project and must not be modified dynamically.

## 3. Mapping File Model

To prevent duplicate issue creation, the sync maintains a persistent JSON mapping at:

```
harvest_jira_mapping.json
```

### Format

```
{
  "clients": { "<harvest_client_id>": "<jira_epic_key>" },
  "projects": { "<harvest_project_id>": "<jira_story_key>" }
}
```

### Behaviour

- Regenerated on every sync run (clean snapshot).  
- Loaded via: `load_mapping()`  
- Written via: `save_mapping()`  

Mapping path:

```
MAPPING_PATH = ROOT_DIR / "harvest_jira_mapping.json"
```

## 4. Sync Execution Flow  
(Core logic in `sync.py`)

### Step 1 — Validate configuration

```
validate_config()
```

Ensures mandatory credentials exist.

### Step 2 — Load existing Jira issues

```
epics, stories = load_existing_epics_and_stories()
```

Jira is queried for:

- Epics where issue type = `"Client"`  
- Stories where issue type = `"Project"`

These are cached in memory keyed by summary.

### Step 3 — Fetch Harvest data

```
clients = harvest_get_clients()
projects = harvest_get_projects()
```

Harvest is queried for all active clients & projects.  
Projects are grouped by client name for later parent assignment.

### Step 4 — Create or update Jira Epics

Each Harvest client becomes one Jira Epic, with start date from `created_at`.  
If an Epic with the same summary exists → update dates, do not recreate.

### Step 5 — Create or update Jira Stories

Each Harvest project becomes one Jira Story, parented under the correct Epic.

Dates:

- Start Date ← `starts_on`  
- Due Date ← `ends_on`

If Story exists → update + re-parent.  
If not → create new Story.

### Step 6 — Persist mapping state

```
save_mapping(mapping)
```

## 5. Repair Mode

Function:

```
repair_story_parents()
```

Reconstructs Story → Epic relationships using:

- Mapping file  
- Harvest project → client structure  

Used when Jira hierarchy becomes inconsistent.

## 6. Running the Sync

### CLI

From project root:

```
python -m harvest_jira_sync.sync
```

Executes `sync_harvest_to_jira()`.

### Streamlit UI

```
streamlit run src/harvest_jira_sync/ui_app.py
```

Displays:

- Execution status  
- Full stdout log  
- Mapping summary  

## 7. API Notes

### Harvest Endpoints Used

```
/v2/clients
/v2/projects
```

### Jira Endpoints Used

```
POST /rest/api/3/issue
PUT /rest/api/3/issue/{key}
GET /rest/api/3/search/jql
```

Authentication:

```
HTTPBasicAuth(email, api_token)
```

## 8. Development Notes

Coding guarantees:

- No silent duplication of Jira issues.  
- Deterministic mapping file structure.  
- Idempotent sync execution.  
- Explicit parent field (`fields["parent"]`) for Story → Epic hierarchy.  
- No legacy "Epic Link" usage unless explicitly added.

### Logs

The engine uses `print()` for visibility, designed to be consumed by Streamlit.

## 9. Extensibility

| Feature | Location | How to extend |
|---------|----------|----------------|
| New Jira fields | sync.py create/update methods | Add fields to `fields` dict |
| Additional Harvest metadata | Harvest API helper functions | Update payload + mapping |
| Scheduled sync | External cron or GitHub Action | Call `sync_harvest_to_jira()` |
| Multiple Jira projects | Config + routing logic | Route based on Harvest client code |

## 10. Troubleshooting

| Error | Cause | Fix |
|-------|--------|------|
| Missing required env vars | .env incomplete | Check `validate_config()` output |
| python-dotenv could not parse line | Invalid .env syntax | Ensure strictly KEY=value |
| Stories not under Epics | Jira issue type not supporting parent | Convert Jira project to team-managed |
| Nothing created | No active Harvest clients/projects | Check Harvest UI |
