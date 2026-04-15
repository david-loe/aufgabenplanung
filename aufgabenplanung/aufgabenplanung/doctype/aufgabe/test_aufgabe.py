# Copyright (c) 2026, david-loe and contributors
# For license information, please see license.txt

from __future__ import annotations

from contextlib import contextmanager

import frappe
from frappe.tests import IntegrationTestCase

from aufgabenplanung.aufgabenplanung.doctype.aufgabe.aufgabe import has_permission
from aufgabenplanung.utils import STATUS_EINGEREICHT, STATUS_IN_ARBEIT, STATUS_ZU_ERLEDIGEN


class TestAufgabe(IntegrationTestCase):
	def setUp(self):
		self.original_user = frappe.session.user
		self.planer = self._make_user("planer@example.com", ["Aufgabenplaner"])
		self.bearbeiter = self._make_user("bearbeiter@example.com", ["Aufgabenbearbeiter"])
		self.einreicher = self._make_user("einreicher@example.com", ["Aufgabeneinreicher"])
		self.other = self._make_user("other@example.com", [])
		self.kategorie = self._make_kategorie()
		self.einsatzobjekt = self._make_einsatzobjekt()

	def tearDown(self):
		frappe.set_user(self.original_user)

	def test_einreicher_creation_forces_submission_status(self):
		with self.as_user(self.einreicher):
			task = self._make_task(status="erledigt")

		self.assertEqual(task.status, STATUS_EINGEREICHT)
		self.assertEqual(task.eingereicht_von, self.einreicher)

	def test_planer_creation_defaults_to_zu_erledigen(self):
		with self.as_user(self.planer):
			task = self._make_task(status=None)

		task.reload()
		self.assertEqual(task.status, STATUS_ZU_ERLEDIGEN)

	def test_task_name_uses_a_series(self):
		with self.as_user(self.planer):
			task = self._make_task(status=STATUS_ZU_ERLEDIGEN)

		self.assertRegex(task.name, r"^A-\d{5}$")

	def test_duplicate_assignees_are_rejected(self):
		with self.as_user(self.planer):
			task = frappe.new_doc("Aufgabe")
			task.update(
				{
					"titel": "Duplikat",
					"prioritaet": "Mittel",
					"einsatzobjekt": self.einsatzobjekt.name,
					"status": STATUS_ZU_ERLEDIGEN,
				}
			)
			task.append("bearbeiter", {"bearbeiter": self.bearbeiter})
			task.append("bearbeiter", {"bearbeiter": self.bearbeiter})
			with self.assertRaises(frappe.ValidationError):
				task.insert()

	def test_bearbeiter_can_only_change_description_and_status(self):
		with self.as_user(self.planer):
			task = self._make_task(status=STATUS_ZU_ERLEDIGEN)

		with self.as_user(self.bearbeiter):
			task = frappe.get_doc("Aufgabe", task.name)
			task.beschreibung = "geändert"
			task.status = STATUS_IN_ARBEIT
			task.save()

			task = frappe.get_doc("Aufgabe", task.name)
			task.prioritaet = "Kritisch"
			with self.assertRaises(frappe.ValidationError):
				task.save()

	def test_permission_rules_for_assignee_and_submitter(self):
		with self.as_user(self.einreicher):
			task = self._make_task(status=STATUS_EINGEREICHT)

		self.assertTrue(has_permission(task, "read", self.einreicher))
		self.assertTrue(has_permission(task, "read", self.bearbeiter))
		self.assertFalse(has_permission(task, "read", self.other))
		self.assertFalse(has_permission(task, "write", self.einreicher))

	def test_notifications_are_created_for_submission_and_assignment_changes(self):
		with self.as_user(self.einreicher):
			task = self._make_task(status=STATUS_EINGEREICHT)

		submitted_notifications = frappe.get_all(
			"Notification Log",
			filters={"document_type": "Aufgabe", "document_name": task.name},
			fields=["subject", "for_user", "type"],
		)
		self.assertTrue(any(row.for_user == self.planer for row in submitted_notifications))
		self.assertTrue(any(row.for_user == self.bearbeiter for row in submitted_notifications))

		with self.as_user(self.planer):
			task = frappe.get_doc("Aufgabe", task.name)
			task.append("bearbeiter", {"bearbeiter": self.other})
			task.save()

		self.assertTrue(
			frappe.db.exists(
				"Notification Log",
				{"document_type": "Aufgabe", "document_name": task.name, "for_user": self.other},
			)
		)

	@contextmanager
	def as_user(self, user: str):
		current = frappe.session.user
		frappe.set_user(user)
		try:
			yield
		finally:
			frappe.set_user(current)

	def _make_task(self, *, status):
		task = frappe.new_doc("Aufgabe")
		task.update(
			{
				"titel": f"Aufgabe {frappe.generate_hash(length=6)}",
				"beschreibung": "Test",
				"prioritaet": "Mittel",
				"einsatzobjekt": self.einsatzobjekt.name,
			}
		)
		if status:
			task.status = status
		task.append("bearbeiter", {"bearbeiter": self.bearbeiter, "hauptverantwortlich": 1})
		task.insert()
		return task

	def _make_kategorie(self):
		name = f"Kategorie-{frappe.generate_hash(length=6)}"
		return frappe.get_doc({"doctype": "Einsatzobjekt Kategorie", "bezeichnung": name}).insert(
			ignore_permissions=True
		)

	def _make_einsatzobjekt(self):
		return frappe.get_doc(
			{
				"doctype": "Einsatzobjekt",
				"titel": f"Objekt-{frappe.generate_hash(length=6)}",
				"kategorie": self.kategorie.name,
			}
		).insert(ignore_permissions=True)

	def _make_user(self, email: str, roles: list[str]):
		if not frappe.db.exists("User", email):
			user = frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": email.split("@")[0],
					"enabled": 1,
					"send_welcome_email": 0,
					"user_type": "System User",
				}
			).insert(ignore_permissions=True)
		else:
			user = frappe.get_doc("User", email)

		user_roles = {row.role for row in user.roles}
		for role in roles:
			if role not in user_roles:
				user.append("roles", {"role": role})
		user.save(ignore_permissions=True)
		return user.name
