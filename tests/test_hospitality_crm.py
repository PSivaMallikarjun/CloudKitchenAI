import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from hospitality_crm import HospitalityAgent, HospitalityCRM


class HospitalityCRMTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.crm = HospitalityCRM(Path(self.temp_dir.name) / "crm.sqlite3")
        self.crm.seed_demo_data()
        self.agent = HospitalityAgent(self.crm)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_seed_is_idempotent_and_dashboard_reconciles(self):
        initial = self.crm.dashboard()
        self.crm.seed_demo_data()
        self.assertEqual(self.crm.dashboard(), initial)
        self.assertEqual(initial["guest_count"], 5)
        self.assertEqual(initial["booking_count"], 5)
        self.assertEqual(initial["completed_revenue"], 565.0)

    def test_guest_create_update_and_duplicate_email_guard(self):
        guest = self.crm.add_guest(
            "  Priya Shah ",
            "PRIYA.SHAH@example.com",
            "+91 98765 43210",
            "New",
            [" Vegan ", "vegan", "wellness"],
        )
        self.assertEqual(guest["name"], "Priya Shah")
        self.assertEqual(guest["preferences"], ["vegan", "wellness"])
        with self.assertRaises(sqlite3.IntegrityError):
            self.crm.add_guest("Duplicate", "priya.shah@example.com")
        updated = self.crm.update_guest(guest["email"], "VIP", ["spa"])
        self.assertEqual(updated["segment"], "VIP")
        self.assertEqual(updated["preferences"], ["spa"])

    def test_booking_completion_updates_loyalty_atomically(self):
        guest_before = self.crm.get_guest("maya.iyer@example.com")
        booking = self.crm.create_booking(
            "maya.iyer@example.com",
            (date.today() + timedelta(days=3)).isoformat(),
            "Dinner",
            129.0,
            "Vegetarian menu",
        )
        self.assertEqual(booking["status"], "Confirmed")
        result = self.crm.complete_booking(booking["booking_id"])
        guest_after = self.crm.get_guest("maya.iyer@example.com")
        self.assertEqual(result["loyalty_points_earned"], 12)
        self.assertEqual(guest_after["visit_count"], guest_before["visit_count"] + 1)
        self.assertEqual(guest_after["loyalty_points"], guest_before["loyalty_points"] + 12)
        with self.assertRaisesRegex(ValueError, "Only confirmed"):
            self.crm.complete_booking(booking["booking_id"])

    def test_agent_selects_tools_for_offer_booking_and_follow_up(self):
        offer = self.agent.run("Recommend a personalized offer for Maya Iyer")
        self.assertEqual(offer["plan"], ["lookup_guest", "recommend_offer"])
        self.assertIn("plant-forward", offer["answer"])
        reservation = self.agent.run("Show reservations for rohan.kapoor@example.com")
        self.assertEqual(reservation["plan"], ["lookup_guest", "list_bookings"])
        self.assertTrue(reservation["tool_calls"][1]["result"])
        follow_up = self.agent.run("Create a follow-up for elena.dsouza@example.com about her welcome visit")
        self.assertEqual(follow_up["plan"], ["lookup_guest", "create_follow_up"])
        self.assertIn("Created follow-up", follow_up["answer"])
        self.assertEqual(len(self.crm.list_follow_ups()), 1)

    def test_agent_requests_exact_guest_reference_and_campaign_only_previews(self):
        response = self.agent.run("Recommend an offer")
        self.assertIn("exact name or email", response["answer"])
        audience = self.crm.campaign_audience("VIP", "VIP return", "a suite upgrade")
        self.assertEqual(len(audience), 1)
        self.assertIn("Aarav", audience[0]["personalized_message"])

    def test_invalid_inputs_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "valid email"):
            self.crm.add_guest("Invalid", "not-an-email")
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            self.crm.create_booking("maya.iyer@example.com", "next Friday", "Dinner", 100)


if __name__ == "__main__":
    unittest.main()
