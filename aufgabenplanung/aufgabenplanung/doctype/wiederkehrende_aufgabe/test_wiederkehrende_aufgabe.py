# Copyright (c) 2026, david-loe and contributors
# For license information, please see license.txt

from __future__ import annotations

from contextlib import contextmanager

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate

from aufgabenplanung.aufgabenplanung.doctype.wiederkehrende_aufgabe.wiederkehrende_aufgabe import (
	create_next_task_now,
	generate_due_tasks_for_all,
)


class TestWiederkehrendeAufgabe(IntegrationTestCase):
	def setUp(self):
		self.original_user = frappe.session.user
		self.planer = self._make_user("planer-rec@example.com", ["Aufgabenplaner"])
		self.bearbeiter = self._make_user("bearbeiter-rec@example.com", ["Aufgabenbearbeiter"])
		self.kategorie = self._make_kategorie()
		self.einsatzobjekt = self._make_einsatzobjekt()

	def tearDown(self):
		frappe.set_user(self.original_user)

	def test_scheduler_generates_backlog_instances(self):
		with self.as_user(self.planer):
			template = self._make_template(startdatum=add_days(getdate(), -10), intervall_typ="Tage", intervall_wert=5)

		generate_due_tasks_for_all()

		tasks = frappe.get_all(
			"Aufgabe",
			filters={"aus_wiederkehrender_aufgabe": template.name},
			fields=["name", "deadline", "manuell_erstellt_aus_vorlage"],
			order_by="deadline asc",
		)
		self.assertEqual(len(tasks), 3)
		self.assertEqual(tasks[-1].deadline, getdate())
		self.assertEqual(tasks[-1].manuell_erstellt_aus_vorlage, 0)

		template.reload()
		self.assertEqual(template.letzte_generierung_fuer, getdate())

	def test_manual_creation_marks_task_as_manual(self):
		with self.as_user(self.planer):
			template = self._make_template(startdatum=add_days(getdate(), 2), intervall_typ="Wochen", intervall_wert=1)
			task_name = create_next_task_now(template.name)

		task = frappe.get_doc("Aufgabe", task_name)
		template.reload()
		self.assertEqual(task.manuell_erstellt_aus_vorlage, 1)
		self.assertEqual(task.wiederkehrendes_soll_datum, add_days(getdate(), 2))
		self.assertTrue(template.naechstes_soll_datum > task.wiederkehrendes_soll_datum)

	def test_seasonal_generation_skips_out_of_range_months(self):
		with self.as_user(self.planer):
			template = self._make_template(
				startdatum=getdate("2026-01-15"),
				intervall_typ="Monate",
				intervall_wert=1,
				saison_aktiv=1,
				saison_von_monat="3",
				saison_bis_monat="4",
			)

		template.reload()
		self.assertEqual(template.naechstes_soll_datum.month, 3)

	@contextmanager
	def as_user(self, user: str):
		current = frappe.session.user
		frappe.set_user(user)
		try:
			yield
		finally:
			frappe.set_user(current)

	def _make_template(self, **overrides):
		doc = frappe.new_doc("Wiederkehrende Aufgabe")
		doc.update(
			{
				"aktiv": 1,
				"titel": f"Vorlage {frappe.generate_hash(length=6)}",
				"beschreibung": "Test",
				"prioritaet": "Mittel",
				"einsatzobjekt": self.einsatzobjekt.name,
				"startdatum": getdate(),
				"intervall_typ": "Tage",
				"intervall_wert": 1,
				"vorlauf_typ": "Tage",
				"vorlauf_wert": 0,
			}
		)
		doc.update(overrides)
		doc.append("bearbeiter", {"bearbeiter": self.bearbeiter, "hauptverantwortlich": 1})
		doc.insert()
		return doc

	def _make_kategorie(self):
		name = f"Kat-{frappe.generate_hash(length=6)}"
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
