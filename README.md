# Harvest → Jira Integration Pipeline

A lightweight, deterministic automation pipeline that synchronizes Harvest (time-tracking) with Jira (issue hierarchy).  
This project demonstrates how I build **operational connectors**, **API-driven orchestration**, and **idempotent automation flows** — core patterns used in DevOps, Platform Engineering, and internal tooling teams.

## What this project demonstrates

### Operational Connector
A connector is a component that reliably links two SaaS systems.  
In this case: **Harvest ↔ Jira**.  
The pipeline handles authentication, API schemas, object mapping, and safe updates — the same responsibilities expected from internal integration services in real companies.

### API Orchestration
This refers to coordinating multiple API calls in a controlled sequence.  
The pipeline:
1. Reads structured data from Harvest  
2. Decides what should exist in Jira  
3. Creates or updates Epics and Stories  
4. Persists mapping to avoid duplication  
5. Reconciles differences on the next run  

This mirrors the workflow logic used in automation systems and backend service orchestration.

### Idempotent Automation Flow
Idempotent means: **running the pipeline multiple times produces the same stable result**.  
No duplicates, no unexpected side effects.  
The system checks what already exists, updates only what is needed, and maintains a consistent state across executions — a key principle in DevOps and ETL pipelines.

---

## Why I built it

To demonstrate my ability to design:
- API-driven automation systems  
- Production-safe workflows with predictable outcomes  
- Clear separation between configuration, core logic, and UI  
- Internal tooling that reduces manual operational work  

This is the kind of work I enjoy: converting repetitive business processes into **reliable, maintainable automation infrastructure**.

## What this project demonstrates

- Solid **API integration engineering** (Harvest REST API + Jira Cloud API).
- Clean **synchronization logic** with mapping persistence.
- Deterministic, idempotent, side-effect-safe workflow.
- Automated creation and update of:
  - Jira Epics ← Harvest Clients  
  - Jira Stories ← Harvest Projects  
- Correct parent/child enforcement inside Jira.
- Internal mapping system to avoid duplicates.

## Why I built it

To show how I design and implement:

- API-driven automation systems  
- Safe and repeatable workflows  
- Clean separation of config, logic, and UI  
- Minimal-surface operational tooling  

This is the type of work takes a repetitive manual process and turning it into a **robust, automated integration layer**.

---

## Technical Highlights

- Python 3.10  
- `requests` for REST interactions  
- Optional Streamlit UI for operators  
- Environment-based configuration (`.env`)  
- Deterministic mapping file (`harvest_jira_mapping.json`)  
- Error-tolerant reconciliation logic with consistent results  

---

## Directory Structure

src/harvest_jira_sync/
│── config.py # Environment loading + fixed metadata
│── sync.py # Core automation engine (Harvest ↔ Jira)
│── ui_app.py # Optional Streamlit UI for operators

yaml
Copy code

---

## Running the Pipeline


```bash
python -m src.harvest_jira_sync.sync

or

streamlit run src/harvest_jira_sync/ui_app.py
```