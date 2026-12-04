"""Gradio interface for the Best Hospitality customer relationship demo."""

from __future__ import annotations

import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import gradio as gr

from hospitality_crm import (
    SEGMENTS,
    HospitalityAgent,
    HospitalityCRM,
)

ROOT = Path(__file__).resolve().parent
DATABASE_PATH = Path(os.environ.get("HOSPITALITY_CRM_DB", ROOT / "hospitality_crm.sqlite3"))


def _build_crm() -> HospitalityCRM:
    crm = HospitalityCRM(DATABASE_PATH)
    crm.seed_demo_data()
    return crm


crm = _build_crm()
agent = HospitalityAgent(crm)

GUEST_COLUMNS = ["ID", "Name", "Email", "Phone", "Segment", "Preferences", "Points", "Visits", "Lifetime spend"]
BOOKING_COLUMNS = ["Booking ID", "Guest", "Email", "Service date", "Experience", "Status", "Amount", "Notes"]
FOLLOW_UP_COLUMNS = ["Task ID", "Guest", "Email", "Follow-up", "Due date", "Priority", "Status"]
CAMPAIGN_COLUMNS = ["Name", "Email", "Segment", "Personalized message", "Campaign"]


def _guest_rows(search: str = "", segment: str = "All") -> list[list[Any]]:
    return [
        [
            row["guest_id"], row["name"], row["email"], row["phone"], row["segment"],
            ", ".join(row["preferences"]), row["loyalty_points"], row["visit_count"],
            row["lifetime_spend"],
        ]
        for row in crm.list_guests(search, segment)
    ]


def _booking_rows(email: str = "") -> list[list[Any]]:
    return [
        [
            row["booking_id"], row["name"], row["email"], row["service_date"],
            row["service_type"], row["status"], row["amount"], row["notes"],
        ]
        for row in crm.list_bookings(email)
    ]


def _follow_up_rows() -> list[list[Any]]:
    return [
        [
            row["follow_up_id"], row["name"], row["email"], row["title"],
            row["due_date"], row["priority"], row["status"],
        ]
        for row in crm.list_follow_ups()
    ]


def _error_message(error: Exception) -> str:
    if isinstance(error, sqlite3.IntegrityError):
        return "A guest with that email already exists."
    return str(error)


def _dashboard_values() -> tuple[int, int, int, float, int, list[list[Any]], list[list[Any]]]:
    metrics = crm.dashboard()
    segments = [[row["segment"], row["guests"]] for row in metrics["segments"]]
    return (
        metrics["guest_count"],
        metrics["booking_count"],
        metrics["upcoming_bookings"],
        metrics["completed_revenue"],
        metrics["open_follow_ups"],
        segments,
        _booking_rows(),
    )


def add_guest_ui(name: str, email: str, phone: str, segment: str, preferences: str):
    try:
        crm.add_guest(
            name,
            email,
            phone,
            segment,
            [tag.strip() for tag in (preferences or "").split(",") if tag.strip()],
        )
        return _guest_rows(), f"Added guest profile for {name.strip()}."
    except (ValueError, TypeError, sqlite3.IntegrityError) as error:
        return _guest_rows(), f"Could not add guest: {_error_message(error)}"


def update_guest_ui(email: str, segment: str, preferences: str):
    try:
        guest = crm.update_guest(
            email,
            segment,
            [tag.strip() for tag in (preferences or "").split(",") if tag.strip()],
        )
        return _guest_rows(), f"Updated preferences and segment for {guest['name']}."
    except (ValueError, TypeError) as error:
        return _guest_rows(), f"Could not update guest: {_error_message(error)}"


def search_guests_ui(search: str, segment: str):
    try:
        rows = _guest_rows(search or "", segment or "All")
        return rows, f"Showing {len(rows)} guest profile(s)."
    except (ValueError, TypeError) as error:
        return _guest_rows(), f"Search failed: {_error_message(error)}"


def create_booking_ui(email: str, service_date: str, service_type: str, amount: float, notes: str):
    try:
        booking = crm.create_booking(email, service_date, service_type, amount, notes or "")
        return _booking_rows(), f"Confirmed booking #{booking['booking_id']} for {booking['name']}."
    except (ValueError, TypeError) as error:
        return _booking_rows(), f"Could not create booking: {_error_message(error)}"


def complete_booking_ui(booking_id: float):
    try:
        result = crm.complete_booking(booking_id)
        return _booking_rows(), _guest_rows(), f"Completed booking #{result['booking_id']}; awarded {result['loyalty_points_earned']} loyalty points."
    except (ValueError, TypeError) as error:
        return _booking_rows(), _guest_rows(), f"Could not complete booking: {_error_message(error)}"


def create_follow_up_ui(email: str, title: str, due_date: str, priority: str):
    try:
        task = crm.create_follow_up(email, title, due_date, priority)
        return _follow_up_rows(), f"Created follow-up #{task['follow_up_id']} for {task['guest_name']}."
    except (ValueError, TypeError) as error:
        return _follow_up_rows(), f"Could not create follow-up: {_error_message(error)}"


def campaign_preview_ui(segment: str, campaign_name: str, offer: str):
    try:
        audience = crm.campaign_audience(segment, campaign_name, offer)
        rows = [[item[key] for key in ("name", "email", "segment", "personalized_message", "campaign")] for item in audience]
        message = f"Prepared {len(audience)} personalized draft(s). No messages were sent."
        return rows, message
    except (ValueError, TypeError) as error:
        return [], f"Could not prepare campaign: {_error_message(error)}"


def agent_message_ui(message: str, history: list[dict[str, Any]] | None):
    history = list(history or [])
    try:
        result = agent.run(message)
        tool_lines = "\n".join(f"- `{call['tool']}`" for call in result["tool_calls"])
        response = result["answer"]
        if result["plan"]:
            response += "\n\n**Agent plan and executed CRM tools**\n" + tool_lines
    except (ValueError, TypeError, sqlite3.IntegrityError) as error:
        response = f"I couldn't complete that CRM request: {_error_message(error)}"
    history.extend(
        [
            {"role": "user", "content": message},
            {"role": "assistant", "content": response},
        ]
    )
    return history, ""


def build_app() -> gr.Blocks:
    initial_dashboard = _dashboard_values()
    with gr.Blocks(title="Best Hospitality | Guest CRM") as demo:
        gr.Markdown(
            """
            # Best Hospitality · Guest Relationship Hub
            A practical CRM simulation for hotel, dining, and experience teams.
            The concierge agent uses explicit local CRM tools; it does not send
            emails or contact guests.
            """
        )
        with gr.Tab("Dashboard"):
            with gr.Row():
                guest_count = gr.Number(label="Guest profiles", value=initial_dashboard[0], interactive=False)
                booking_count = gr.Number(label="Bookings", value=initial_dashboard[1], interactive=False)
                upcoming_count = gr.Number(label="Upcoming confirmed", value=initial_dashboard[2], interactive=False)
                revenue = gr.Number(label="Completed booking revenue", value=initial_dashboard[3], interactive=False)
                follow_up_count = gr.Number(label="Open follow-ups", value=initial_dashboard[4], interactive=False)
            refresh = gr.Button("Refresh dashboard")
            with gr.Row():
                segment_table = gr.Dataframe(
                    headers=["Segment", "Guests"],
                    value=initial_dashboard[5],
                    label="Guest mix",
                    interactive=False,
                )
                dashboard_bookings = gr.Dataframe(
                    headers=BOOKING_COLUMNS,
                    value=initial_dashboard[6],
                    label="Recent reservations",
                    interactive=False,
                )
            refresh.click(
                fn=_dashboard_values,
                outputs=[guest_count, booking_count, upcoming_count, revenue, follow_up_count, segment_table, dashboard_bookings],
            )
        with gr.Tab("Guest CRM"):
            with gr.Row():
                with gr.Column():
                    gr.Markdown("### Create a guest profile")
                    guest_name = gr.Textbox(label="Full name")
                    guest_email = gr.Textbox(label="Email")
                    guest_phone = gr.Textbox(label="Phone")
                    guest_segment = gr.Dropdown(SEGMENTS, value="New", label="Segment")
                    guest_preferences = gr.Textbox(label="Preferences (comma-separated)", placeholder="vegan, wellness, quiet room")
                    add_guest_button = gr.Button("Add guest", variant="primary")
                    add_guest_status = gr.Markdown()
                with gr.Column():
                    gr.Markdown("### Update an existing profile")
                    update_email = gr.Textbox(label="Guest email")
                    update_segment = gr.Dropdown(SEGMENTS, value="Returning", label="New segment")
                    update_preferences = gr.Textbox(label="Replace preference tags (comma-separated)")
                    update_guest_button = gr.Button("Update profile")
                    update_guest_status = gr.Markdown()
            guest_table = gr.Dataframe(
                headers=GUEST_COLUMNS,
                value=_guest_rows(),
                label="Guest directory",
                interactive=False,
            )
            with gr.Row():
                guest_search = gr.Textbox(label="Search by name or email")
                segment_filter = gr.Dropdown(["All", *SEGMENTS], value="All", label="Filter segment")
                search_button = gr.Button("Search profiles")
                search_status = gr.Markdown()
            add_guest_button.click(
                add_guest_ui,
                inputs=[guest_name, guest_email, guest_phone, guest_segment, guest_preferences],
                outputs=[guest_table, add_guest_status],
            )
            update_guest_button.click(
                update_guest_ui,
                inputs=[update_email, update_segment, update_preferences],
                outputs=[guest_table, update_guest_status],
            )
            search_button.click(
                search_guests_ui,
                inputs=[guest_search, segment_filter],
                outputs=[guest_table, search_status],
            )
        with gr.Tab("Reservations & Follow-ups"):
            with gr.Row():
                with gr.Column():
                    gr.Markdown("### Create a reservation")
                    booking_email = gr.Textbox(label="Guest email")
                    booking_date = gr.Textbox(
                        label="Service date (YYYY-MM-DD)",
                        value=(date.today() + timedelta(days=2)).isoformat(),
                    )
                    booking_service = gr.Textbox(label="Service / experience", placeholder="Suite stay, dining, spa...")
                    booking_amount = gr.Number(label="Estimated amount", value=0, minimum=0)
                    booking_notes = gr.Textbox(label="Guest requests / notes", lines=2)
                    create_booking_button = gr.Button("Confirm reservation", variant="primary")
                    booking_status = gr.Markdown()
                with gr.Column():
                    gr.Markdown("### Complete a confirmed booking")
                    complete_id = gr.Number(label="Booking ID", precision=0, minimum=1)
                    complete_button = gr.Button("Mark completed")
                    complete_status = gr.Markdown()
            booking_table = gr.Dataframe(
                headers=BOOKING_COLUMNS,
                value=_booking_rows(),
                label="Reservation ledger",
                interactive=False,
            )
            create_booking_button.click(
                create_booking_ui,
                inputs=[booking_email, booking_date, booking_service, booking_amount, booking_notes],
                outputs=[booking_table, booking_status],
            )
            complete_button.click(
                complete_booking_ui,
                inputs=[complete_id],
                outputs=[booking_table, guest_table, complete_status],
            )
            gr.Markdown("### Follow-up queue")
            with gr.Row():
                task_email = gr.Textbox(label="Guest email")
                task_title = gr.Textbox(label="Follow-up title")
                task_due_date = gr.Textbox(
                    label="Due date (YYYY-MM-DD)",
                    value=(date.today() + timedelta(days=1)).isoformat(),
                )
                task_priority = gr.Dropdown(["Low", "Normal", "High"], value="Normal", label="Priority")
                task_button = gr.Button("Create follow-up")
            task_status = gr.Markdown()
            follow_up_table = gr.Dataframe(
                headers=FOLLOW_UP_COLUMNS,
                value=_follow_up_rows(),
                label="Open and completed follow-ups",
                interactive=False,
            )
            task_button.click(
                create_follow_up_ui,
                inputs=[task_email, task_title, task_due_date, task_priority],
                outputs=[follow_up_table, task_status],
            )
        with gr.Tab("Concierge Agent"):
            gr.Markdown(
                """
                Ask for a guest lookup, reservation summary, or personalized offer.
                Explicitly say **create/schedule a follow-up** to add a CRM task.
                Every request shows the tools the agent executed.
                """
            )
            chatbot = gr.Chatbot(type="messages", height=430)
            with gr.Row():
                prompt = gr.Textbox(
                    label="CRM request",
                    placeholder="Recommend an offer for aarav.mehta@example.com",
                    scale=8,
                )
                send = gr.Button("Run agent", variant="primary", scale=1)
            clear_chat = gr.Button("Clear conversation")
            send.click(agent_message_ui, inputs=[prompt, chatbot], outputs=[chatbot, prompt])
            prompt.submit(agent_message_ui, inputs=[prompt, chatbot], outputs=[chatbot, prompt])
            clear_chat.click(list, outputs=[chatbot])
            gr.Examples(
                [
                    ["Recommend a personalized offer for Maya Iyer"],
                    ["Show reservations for rohan.kapoor@example.com"],
                    ["Create a follow-up for elena.dsouza@example.com about her welcome visit"],
                    ["Summarize the CRM dashboard"],
                ],
                inputs=prompt,
            )
        with gr.Tab("Campaign Studio"):
            gr.Markdown(
                "Build a segment-based campaign preview with personalized drafts. "
                "The simulator never sends email or SMS."
            )
            with gr.Row():
                campaign_segment = gr.Dropdown(["All", *SEGMENTS], value="VIP", label="Audience segment")
                campaign_name = gr.Textbox(label="Campaign name", value="Weekend return")
                campaign_offer = gr.Textbox(label="Offer", value="a 10% dining credit")
                campaign_button = gr.Button("Preview audience", variant="primary")
            campaign_status = gr.Markdown()
            campaign_table = gr.Dataframe(
                headers=CAMPAIGN_COLUMNS,
                value=[],
                label="Personalized campaign drafts",
                interactive=False,
                wrap=True,
            )
            campaign_button.click(
                campaign_preview_ui,
                inputs=[campaign_segment, campaign_name, campaign_offer],
                outputs=[campaign_table, campaign_status],
            )
    return demo


demo = build_app()


if __name__ == "__main__":
    demo.launch()
