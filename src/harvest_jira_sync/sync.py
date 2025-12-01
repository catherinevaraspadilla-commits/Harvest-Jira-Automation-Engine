# src/harvest_jira_sync/sync.py

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Any, List, Optional

import requests
from requests.auth import HTTPBasicAuth

from .config import (
    HARVEST_ACCOUNT_ID,
    HARVEST_ACCESS_TOKEN,
    JIRA_BASE_URL,
    JIRA_EMAIL,
    JIRA_API_TOKEN,
    JIRA_PROJECT_KEY,
    EPIC_ISSUE_TYPE_NAME,
    STORY_ISSUE_TYPE_NAME,
    FIELD_START_DATE,
    FIELD_DUE_DATE,
    EPIC_NAME_FIELD,
    EPIC_LINK_FIELD,
    MAPPING_PATH,
    validate_config,
)

"""
Harvest → Jira sync script.

- Creates Epics in Jira from Harvest clients
- Creates Stories in Jira from Harvest projects
- Keeps a mapping file (harvest_jira_mapping.json) to avoid duplicates
- Can repair Story → Epic parent relationships using existing mapping
"""

# ==========================
# 🔧 Helpers: mapping file
# ==========================

def load_mapping(path: Path = MAPPING_PATH) -> Dict[str, Dict[str, str]]:
    """Load mapping file from disk or return an empty structure."""
    path = Path(path)
    if not path.exists():
        return {"clients": {}, "projects": {}}

    try:
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            # Empty file → treat as no mapping
            return {"clients": {}, "projects": {}}
        return json.loads(content)
    except json.JSONDecodeError:
        # Corrupt or invalid JSON → treat as empty mapping
        print("[WARN] Mapping file is invalid JSON. Starting with empty mapping.")
        return {"clients": {}, "projects": {}}


def save_mapping(mapping: Dict[str, Dict[str, str]], path: Path = MAPPING_PATH) -> None:
    """Persist mapping structure to disk as JSON."""
    path.write_text(json.dumps(mapping, indent=2), encoding="utf-8")


# ==========================
# 🌐 Harvest API
# ==========================

HARVEST_HEADERS = {
    "Authorization": f"Bearer {HARVEST_ACCESS_TOKEN}",
    "Harvest-Account-Id": HARVEST_ACCOUNT_ID,
    "User-Agent": "Harvest-Jira-Sync (sync_harvest_to_jira)",
}


def harvest_get_clients() -> List[Dict[str, Any]]:
    """Return active Harvest clients."""
    url = "https://api.harvestapp.com/v2/clients?is_active=true&per_page=100"
    resp = requests.get(url, headers=HARVEST_HEADERS)
    resp.raise_for_status()
    data = resp.json()
    return data.get("clients", [])


def harvest_get_projects() -> List[Dict[str, Any]]:
    """Return active Harvest projects."""
    url = "https://api.harvestapp.com/v2/projects?is_active=true&per_page=100"
    resp = requests.get(url, headers=HARVEST_HEADERS)
    resp.raise_for_status()
    data = resp.json()
    return data.get("projects", [])


# ==========================
# 🧩 Jira API
# ==========================

JIRA_AUTH = HTTPBasicAuth(JIRA_EMAIL, JIRA_API_TOKEN)
JIRA_HEADERS = {
    "Accept": "application/json",
    "Content-Type": "application/json",
}


def jira_search_issues(jql: str, fields=None, max_results: int = 1000) -> list[dict]:
    """
    Generic JQL search using the NEW Jira endpoint /rest/api/3/search/jql.
    Returns list of issues with at least 'key' and 'fields'.
    """
    url = f"{JIRA_BASE_URL}/rest/api/3/search/jql"
    params = {
        "jql": jql,
        "maxResults": max_results,
    }
    if fields:
        params["fields"] = ",".join(fields)

    resp = requests.get(url, headers=JIRA_HEADERS, auth=JIRA_AUTH, params=params)

    if resp.status_code != 200:
        print("[JIRA SEARCH ERROR]")
        print("Status:", resp.status_code)
        print("Body:", resp.text)
        resp.raise_for_status()

    data = resp.json()
    issues = data.get("issues", [])
    return issues


def load_existing_epics_and_stories():
    """
    Load all Epics and Stories in the Jira project and index by summary.

    Key = exact summary string (e.g. "[CODE] Name").
    Value = issue key (e.g. "AAA-123").
    """
    epics = jira_search_issues(
        f'project = "{JIRA_PROJECT_KEY}" AND issuetype = "{EPIC_ISSUE_TYPE_NAME}"',
        fields=["summary"],
    )
    stories = jira_search_issues(
        f'project = "{JIRA_PROJECT_KEY}" AND issuetype = "{STORY_ISSUE_TYPE_NAME}"',
        fields=["summary"],
    )

    epic_by_summary = {
        issue["fields"]["summary"].strip(): issue["key"] for issue in epics
    }
    story_by_summary = {
        issue["fields"]["summary"].strip(): issue["key"] for issue in stories
    }

    print(f"[JIRA] Loaded {len(epic_by_summary)} epics and {len(story_by_summary)} stories.")
    return epic_by_summary, story_by_summary


def jira_create_issue(fields: Dict[str, Any]) -> str:
    """Create a Jira issue with the given fields; return its key."""
    url = f"{JIRA_BASE_URL}/rest/api/3/issue"
    resp = requests.post(url, headers=JIRA_HEADERS, auth=JIRA_AUTH, json={"fields": fields})
    if resp.status_code != 201:
        raise RuntimeError(f"Jira create issue failed: {resp.status_code}, {resp.text}")
    issue_key = resp.json().get("key")
    print(f"[JIRA] Created issue {issue_key} ({fields['issuetype']['name']} – {fields.get('summary')})")
    return issue_key


def jira_update_issue_dates(issue_key: str, start_iso: Optional[str], due_iso: Optional[str]) -> None:
    """
    Update Start Date and/or Due Date for an existing issue.
    """
    url = f"{JIRA_BASE_URL}/rest/api/3/issue/{issue_key}"
    fields: Dict[str, Any] = {}
    if start_iso:
        fields[FIELD_START_DATE] = start_iso
    if due_iso:
        fields[FIELD_DUE_DATE] = due_iso

    if not fields:
        print(f"[JIRA] {issue_key}: no dates to update.")
        return

    resp = requests.put(url, headers=JIRA_HEADERS, auth=JIRA_AUTH, json={"fields": fields})
    if resp.status_code == 204:
        print(f"[JIRA] Updated {issue_key}: Start={fields.get(FIELD_START_DATE)}, Due={fields.get(FIELD_DUE_DATE)}")
    else:
        print(f"[JIRA] ERROR updating {issue_key}: {resp.status_code}, {resp.text}")


def create_epic_for_client(client: Dict[str, Any]) -> Dict[str, Any]:
    """
    Create Jira Epic from Harvest client.
    Epic name/summary = "[code] name" if code exists, else "name".
    Start date = client.created_at (date part).
    """
    raw_name = client["name"]
    code = client.get("code")
    display_name = f"[{code}] {raw_name}" if code else raw_name

    harvest_client_id = client["id"]

    created_at = client.get("created_at")
    start_iso = None
    if created_at and "T" in created_at:
        start_iso = created_at.split("T")[0]

    fields: Dict[str, Any] = {
        "project": {"key": JIRA_PROJECT_KEY},
        "summary": display_name,
        "issuetype": {"name": EPIC_ISSUE_TYPE_NAME},
        "description": {
            "type": "doc",
            "version": 1,
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {
                            "type": "text",
                            "text": f"Auto-created from Harvest client {raw_name} (ID {harvest_client_id})."
                        }
                    ],
                }
            ],
        },
    }

    # Optional: Epic Name field (company-managed Jira)
    if EPIC_NAME_FIELD:
        fields[EPIC_NAME_FIELD] = display_name

    # Start Date only (no due for clients)
    if start_iso:
        fields[FIELD_START_DATE] = start_iso

    key = jira_create_issue(fields)
    return {"key": key, "fields": fields}


def create_story_for_project(project: Dict[str, Any], epic_key: str) -> Dict[str, Any]:
    """
    Create Jira Story-like issue from Harvest project and link it under the Epic
    using the parent field (Story → Epic hierarchy).

    Story summary = "[code] name" if code exists, else "name".
    Dates from starts_on / ends_on.
    """
    raw_name = project["name"]
    code = project.get("code")
    display_name = f"[{code}] {raw_name}" if code else raw_name

    harvest_project_id = project["id"]

    start_iso = project.get("starts_on")
    end_iso = project.get("ends_on")

    fields: Dict[str, Any] = {
        "project": {"key": JIRA_PROJECT_KEY},
        "summary": display_name,
        "issuetype": {"name": STORY_ISSUE_TYPE_NAME},
        "description": {
            "type": "doc",
            "version": 1,
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {
                            "type": "text",
                            "text": f"Auto-created from Harvest project {raw_name} (ID {harvest_project_id})."
                        }
                    ],
                }
            ],
        },
    }

    # Link Story under Epic via parent
    if epic_key:
        fields["parent"] = {"key": epic_key}

    if start_iso:
        fields[FIELD_START_DATE] = start_iso
    if end_iso:
        fields[FIELD_DUE_DATE] = end_iso

    key = jira_create_issue(fields)
    return {"key": key, "fields": fields}


def jira_set_story_parent(story_key: str, epic_key: str):
    """
    Set the parent (Epic) for an existing Story.

    This works in team-managed projects where Story can have an Epic parent.
    """
    url = f"{JIRA_BASE_URL}/rest/api/3/issue/{story_key}"
    payload = {
        "fields": {
            "parent": {"key": epic_key}
        }
    }

    resp = requests.put(url, headers=JIRA_HEADERS, auth=JIRA_AUTH, json=payload)

    if resp.status_code == 204:
        print(f"[OK] Set parent of Story {story_key} → Epic {epic_key}")
    else:
        print(f"[ERROR] Could not set parent for Story {story_key} to Epic {epic_key}")
        print("Status:", resp.status_code)
        print("Body:", resp.text)


def test_jira_search_basic():
    """Quick manual test to confirm Jira connectivity & JQL."""
    jql = f'project = "{JIRA_PROJECT_KEY}" ORDER BY created DESC'
    issues = jira_search_issues(jql, fields=["summary"], max_results=5)
    print(f"[TEST] Got {len(issues)} issues")
    for i in issues:
        print(i["key"], "->", i["fields"]["summary"])


# ==========================
# 🔁 Main sync logic
# ==========================

def sync_harvest_to_jira() -> None:
    """Main entrypoint: sync Harvest Clients & Projects into Jira."""
    validate_config()

    # Always rebuild mapping from scratch on each run
    if MAPPING_PATH.exists():
        MAPPING_PATH.unlink()
    mapping: Dict[str, Dict[str, str]] = {"clients": {}, "projects": {}}

    epic_by_summary, story_by_summary = load_existing_epics_and_stories()

    print("🔄 Loading Harvest clients and projects...")
    clients = harvest_get_clients()
    projects = harvest_get_projects()

    # Group projects by client name
    projects_by_client_name: Dict[str, List[Dict[str, Any]]] = {}
    for p in projects:
        client_obj = p.get("client")
        if not client_obj:
            continue
        cname = client_obj["name"]
        projects_by_client_name.setdefault(cname, []).append(p)

    print(f"Found {len(clients)} clients and {len(projects)} projects in Harvest.")

    # 1) Sync clients -> Epics
    for client in clients:
        cid = str(client["id"])
        raw_name = client["name"]
        code = client.get("code")
        display_name = f"[{code}] {raw_name}" if code else raw_name

        created_at = client.get("created_at")
        epic_start_iso = None
        if created_at and "T" in created_at:
            epic_start_iso = created_at.split("T")[0]

        existing_epic_key = None

        # Detect existing Epic by summary
        match_key = epic_by_summary.get(display_name.strip())
        if match_key:
            print(f"[MAP ONLY] Found existing Epic {match_key} for client '{display_name}', no creation.")
            mapping["clients"][cid] = match_key
            existing_epic_key = match_key

        if existing_epic_key:
            print(f"[USE EPIC] Client '{raw_name}' mapped to {existing_epic_key}")
            if epic_start_iso:
                jira_update_issue_dates(existing_epic_key, epic_start_iso, None)
            epic_key = existing_epic_key
        else:
            print(f"[CREATE EPIC] Client '{raw_name}' (ID {cid}) as '{display_name}'")
            epic_issue = create_epic_for_client(client)
            epic_key = epic_issue["key"]
            mapping["clients"][cid] = epic_key

        # 2) Sync projects -> Stories
        client_projects = projects_by_client_name.get(raw_name, [])
        for proj in client_projects:
            pid = str(proj["id"])
            proj_raw_name = proj["name"]
            proj_code = proj.get("code")
            proj_display = f"[{proj_code}] {proj_raw_name}" if proj_code else proj_raw_name

            existing_story_key = None

            start_iso = proj.get("starts_on")
            end_iso = proj.get("ends_on")

            match_story_key = story_by_summary.get(proj_display.strip())
            if match_story_key:
                print(f"[MAP ONLY] Found existing Story {match_story_key} for project '{proj_display}'")
                mapping["projects"][pid] = match_story_key
                existing_story_key = match_story_key

            if existing_story_key:
                print(f"[UPDATE STORY] Harvest project '{proj_raw_name}' mapped to {existing_story_key}")
                jira_update_issue_dates(existing_story_key, start_iso, end_iso)
                jira_set_story_parent(existing_story_key, epic_key)
            else:
                print(
                    f"[CREATE STORY] Harvest project '{proj_raw_name}' (ID {pid}) "
                    f"as '{proj_display}' under Epic {epic_key}"
                )
                story_issue = create_story_for_project(proj, epic_key)
                story_key = story_issue["key"]
                mapping["projects"][pid] = story_key

    save_mapping(mapping)
    print("✅ Sync completed. Mapping rebuilt from scratch.")


def repair_story_parents() -> None:
    """
    Fix existing Stories so they are correctly placed under their Epics.

    Uses:
    - mapping['projects'][harvest_project_id] -> Story key
    - mapping['clients'][harvest_client_id] -> Epic key
    - Harvest projects[].client.id to connect project -> client
    """
    validate_config()
    mapping = load_mapping()

    project_map: Dict[str, str] = mapping.get("projects", {})
    client_map: Dict[str, str] = mapping.get("clients", {})

    if not project_map:
        print("[REPAIR] No projects in mapping file. Nothing to repair.")
        return

    if not client_map:
        print("[REPAIR] No clients in mapping file. Nothing to repair.")
        return

    print("[REPAIR] Loading Harvest projects to rebuild Story → Epic parent links...")
    projects = harvest_get_projects()

    fixed = 0
    skipped_no_story = 0
    skipped_no_epic = 0

    for proj in projects:
        harvest_project_id = str(proj["id"])
        story_key = project_map.get(harvest_project_id)

        if not story_key:
            skipped_no_story += 1
            continue

        client_obj = proj.get("client")
        if not client_obj:
            skipped_no_epic += 1
            continue

        harvest_client_id = str(client_obj["id"])
        epic_key = client_map.get(harvest_client_id)

        if not epic_key:
            skipped_no_epic += 1
            continue

        jira_set_story_parent(story_key, epic_key)
        fixed += 1

    print(
        f"[REPAIR DONE] Set parent for {fixed} Stories. "
        f"Skipped {skipped_no_story} (no Story in mapping), "
        f"{skipped_no_epic} (no Epic in mapping)."
    )


if __name__ == "__main__":
    sync_harvest_to_jira()
