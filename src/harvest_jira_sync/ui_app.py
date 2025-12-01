# src/harvest_jira_sync/ui_streamlit.py

from __future__ import annotations

import sys
from pathlib import Path

# Ensure `src` is on sys.path so `harvest_jira_sync` can be imported
THIS_FILE = Path(__file__).resolve()
SRC_DIR = THIS_FILE.parents[2]  # .../harvest-jira-sync/src

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import io
from contextlib import redirect_stdout, redirect_stderr

import streamlit as st

from src.harvest_jira_sync.sync import (
    sync_harvest_to_jira,
    repair_story_parents,
    test_jira_search_basic,
)

def run_with_captured_output(fn):
    """
    Run a function and capture its stdout/stderr as text.
    Returns (output_text, error_raised: bool)
    """
    buffer = io.StringIO()
    error_raised = False

    try:
        with redirect_stdout(buffer), redirect_stderr(buffer):
            fn()
    except Exception as exc:
        error_raised = True
        print(f"[ERROR] {type(exc).__name__}: {exc}")

    return buffer.getvalue(), error_raised


def main():
    st.set_page_config(page_title="Harvest → Jira Integration Pipeline", layout="centered")

    st.title("Harvest → Jira Integration Pipeline")
    st.write(
        "Minimal Streamlit UI to run the Harvest → Jira sync and repair operations. "
        "This is a thin operator layer on top of the core sync engine."
    )

    st.markdown("### Actions")

    col1, col2, col3 = st.columns(3)

    if col1.button("Run full sync"):
        st.info("Running full sync (Harvest clients/projects → Jira Epics/Stories)...")
        output, had_error = run_with_captured_output(sync_harvest_to_jira)
        st.code(output or "[no output]", language="text")
        if had_error:
            st.error("Sync finished with errors. See logs above.")
        else:
            st.success("Sync finished successfully.")

    if col2.button("Repair Story → Epic parents"):
        st.info("Repairing Story → Epic parent relationships in Jira...")
        output, had_error = run_with_captured_output(repair_story_parents)
        st.code(output or "[no output]", language="text")
        if had_error:
            st.error("Repair finished with errors. See logs above.")
        else:
            st.success("Repair finished successfully.")

    if col3.button("Test Jira connectivity"):
        st.info("Testing Jira connectivity and basic JQL search...")
        output, had_error = run_with_captured_output(test_jira_search_basic)
        st.code(output or "[no output]", language="text")
        if had_error:
            st.error("Test finished with errors. See logs above.")
        else:
            st.success("Jira connectivity test succeeded.")

    st.markdown("---")
    st.caption(
        "This UI is intentionally minimal: it wraps the existing sync engine without adding business logic, "
        "so all behavior stays in the core Python module."
    )


if __name__ == "__main__":
    main()
