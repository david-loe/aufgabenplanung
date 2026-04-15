# Copyright (c) 2026, david-loe and contributors
# For license information, please see license.txt

from __future__ import annotations

from datetime import timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime

from aufgabenplanung.utils import (
	STATUS_ZU_ERLEDIGEN,
	add_interval,
	get_hauptbearbeiter,
	is_planer,
	month_is_in_season,
	to_int,
	validate_bearbeiter_rows,
)


class WiederkehrendeAufgabe(Document):
	def validate(self):
		validate_bearbeiter_rows(self.bearbeiter)
		self._validate_intervals()
		self.naechstes_soll_datum = self._get_next_pending_due_date()

	def _validate_intervals(self):
		if to_int(self.intervall_wert) <= 0:
			frappe.throw(_("Intervallwert muss größer als 0 sein."))

		if to_int(self.vorlauf_wert) < 0:
			frappe.throw(_("Vorlaufwert darf nicht negativ sein."))

		if self.saison_aktiv and (not self.saison_von_monat or not self.saison_bis_monat):
			frappe.throw(_("Bei aktiver Saison müssen Start- und Endmonat gesetzt sein."))

	def _is_due_date_allowed(self, due_date) -> bool:
		if not self.saison_aktiv:
			return True
		return month_is_in_season(
			getdate(due_date).month,
			to_int(self.saison_von_monat),
			to_int(self.saison_bis_monat),
		)

	def _advance_to_next_due_date(self, due_date):
		next_date = add_interval(getdate(due_date), self.intervall_typ, to_int(self.intervall_wert))
		while not self._is_due_date_allowed(next_date):
			next_date = add_interval(next_date, self.intervall_typ, to_int(self.intervall_wert))
		return next_date

	def _get_next_pending_due_date(self):
		due_date = getdate(self.startdatum)
		if not self._is_due_date_allowed(due_date):
			due_date = self._advance_to_next_due_date(due_date)

		if self.letzte_generierung_fuer:
			due_date = self._advance_to_next_due_date(self.letzte_generierung_fuer)

		return due_date

	def get_generation_horizon(self):
		base_date = getdate()
		if self.vorlauf_typ == "Wochen":
			return base_date + timedelta(weeks=to_int(self.vorlauf_wert))
		return base_date + timedelta(days=to_int(self.vorlauf_wert))

	def create_due_tasks_until(self, horizon_date=None):
		if not self.aktiv:
			self.naechstes_soll_datum = self._get_next_pending_due_date()
			return []

		horizon_date = getdate(horizon_date or self.get_generation_horizon())
		generated = []
		next_due = self._get_next_pending_due_date()

		while next_due and next_due <= horizon_date:
			task = self._create_task_for_due_date(next_due, manually_created=False)
			generated.append(task.name)
			self.letzte_generierung_fuer = next_due
			next_due = self._advance_to_next_due_date(next_due)

		if generated:
			self.letzte_generierung_am = now_datetime()

		self.naechstes_soll_datum = next_due
		self.save(ignore_permissions=True)
		return generated

	def _create_task_for_due_date(self, due_date, manually_created: bool):
		existing = frappe.db.exists(
			"Aufgabe",
			{
				"aus_wiederkehrender_aufgabe": self.name,
				"wiederkehrendes_soll_datum": getdate(due_date),
			},
		)
		if existing:
			return frappe.get_doc("Aufgabe", existing)

		task = frappe.new_doc("Aufgabe")
		task.update(
			{
				"titel": self.titel,
				"beschreibung": self.beschreibung,
				"prioritaet": self.prioritaet,
				"einsatzobjekt": self.einsatzobjekt,
				"status": STATUS_ZU_ERLEDIGEN,
				"deadline": getdate(due_date),
				"aus_wiederkehrender_aufgabe": self.name,
				"wiederkehrendes_soll_datum": getdate(due_date),
				"manuell_erstellt_aus_vorlage": 1 if manually_created else 0,
			}
		)
		for row in self.bearbeiter:
			task.append(
				"bearbeiter",
				{
					"bearbeiter": row.bearbeiter,
					"hauptverantwortlich": row.hauptverantwortlich,
					"bemerkung": row.bemerkung,
				},
			)

		task.hauptbearbeiter = get_hauptbearbeiter(task.bearbeiter)
		task.insert(ignore_permissions=True)
		return task


@frappe.whitelist()
def create_next_task_now(docname: str):
	if not is_planer():
		frappe.throw(_("Nur Aufgabenplaner dürfen Vorlagen sofort erzeugen."), frappe.PermissionError)

	doc = frappe.get_doc("Wiederkehrende Aufgabe", docname)
	if not doc.aktiv:
		frappe.throw(_("Inaktive wiederkehrende Aufgaben können nicht erzeugt werden."))

	next_due = doc._get_next_pending_due_date()
	task = doc._create_task_for_due_date(next_due, manually_created=True)
	doc.letzte_generierung_fuer = next_due
	doc.letzte_generierung_am = now_datetime()
	doc.naechstes_soll_datum = doc._advance_to_next_due_date(next_due)
	doc.save(ignore_permissions=True)
	return task.name


def generate_due_tasks_for_all():
	for name in frappe.get_all(
		"Wiederkehrende Aufgabe",
		filters={"aktiv": 1},
		pluck="name",
	):
		try:
			frappe.get_doc("Wiederkehrende Aufgabe", name).create_due_tasks_until()
		except Exception:
			frappe.log_error(
				title="Recurring Task Generation Failed",
				message=frappe.get_traceback(),
				reference_doctype="Wiederkehrende Aufgabe",
				reference_name=name,
			)
