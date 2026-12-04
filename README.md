# Best Hospitality Guest Relationship Hub

An agentic CRM simulation for hotel, dining, and guest-experience teams. It
combines a local SQLite CRM, a tool-using concierge workflow, reservation and
loyalty tracking, follow-up tasks, and personalized campaign previews in a
Gradio web UI.

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/PSivaMallikarjun/CloudKitchenAI/blob/main/notebooks/hospitality_crm_colab.ipynb)

## What it includes

- **Guest profiles:** create, search, segment, and update preference-tagged
  profiles.
- **Reservations:** confirm guest experiences, record bookings, complete
  reservations, and award loyalty points.
- **Concierge agent:** plans and executes local CRM tools for guest lookup,
  reservation history, personalized offer suggestions, CRM follow-ups, and
  dashboard summaries. The planner is deterministic and requires no paid AI
  service or API key.
- **Campaign studio:** previews segment-based personalized drafts without
  sending email or SMS.
- **Dashboard:** tracks guests, bookings, upcoming reservations, completed
  booking revenue, and open follow-ups.
- **Persistence:** SQLite stores CRM demo data across app restarts. Google
  Colab's runtime storage is temporary.

## Run in Google Colab

1. Open [`notebooks/hospitality_crm_colab.ipynb`](notebooks/hospitality_crm_colab.ipynb)
   with the **Open in Colab** badge.
2. Run the setup cell to clone the repository, then run the dependency cell.
3. Run the launch cell. Gradio prints a temporary public `gradio.live` URL.
4. Use the synthetic demo profiles or add test records in the CRM tabs.

The shared Colab URL is temporary and has no authentication. **Do not enter
real guest PII, payment details, passwords, or confidential business data.**
The included customer records are synthetic.

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open the local Gradio URL shown in the terminal. To choose another SQLite file,
set `HOSPITALITY_CRM_DB` before starting the app.

## Verify

```powershell
python -m unittest discover -s tests -v
```

## Scope and limitations

This is a functional learning/demo app, not a production hospitality CRM. The
agent uses a transparent deterministic planner and local tools; it does not
call an LLM, send messages, process payments, or connect to a PMS. Add
authentication, authorization, encrypted secrets, consent management, audit
retention, backups, and a managed database before using real customer data.
