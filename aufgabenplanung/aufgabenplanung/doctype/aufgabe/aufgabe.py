# Copyright (c) 2026, david-loe and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from aufgabenplanung.utils import (
	ROLE_EINREICHER,
	STATUS_ABGELEHNT,
	STATUS_EINGEREICHT,
	STATUS_ERLEDIGT,
	STATUS_IN_ARBEIT,
	STATUS_ZU_ERLEDIGEN,
	get_enabled_users_with_role,
	get_hauptbearbeiter,
	is_bearbeiter,
	is_einreicher,
	is_planer,
	user_ids_from_rows,
	validate_bearbeiter_rows,
)

BEARBEITER_TRANSITIONS = {
	(STATUS_ZU_ERLEDIGEN, STATUS_ZU_ERLEDIGEN),
	(STATUS_ZU_ERLEDIGEN, STATUS_IN_ARBEIT),
	(STATUS_ZU_ERLEDIGEN, STATUS_ERLEDIGT),
	(STATUS_IN_ARBEIT, STATUS_IN_ARBEIT),
	(STATUS_IN_ARBEIT, STATUS_ERLEDIGT),
}

SYSTEM_EDITABLE_FIELDS = {
	"beschreibung",
	"status",
	"hauptbearbeiter",
	"geprueft_von",
	"geprueft_am",
	"erledigt_am",
	"modified",
	"modified_by",
	"creation",
	"owner",
	"docstatus",
}


class Aufgabe(Document):
	def validate(self):
		self._validate_bearbeiter()
		self._apply_creation_defaults()
		self._apply_derived_fields()
		self._apply_audit_fields()
		self._validate_bearbeiter_edit_scope()

	def after_insert(self):
		self._apply_auto_initial_state()

		if self.status == STATUS_EINGEREICHT:
			self._notify_planer_on_submission()
		self._notify_new_assignments(previous_assignees=set())

	def on_update(self):
		previous = self.get_doc_before_save()
		if previous:
			self._notify_new_assignments(previous_assignees=user_ids_from_rows(previous.bearbeiter))

	def _validate_bearbeiter(self):
		validate_bearbeiter_rows(self.bearbeiter)

	def _apply_creation_defaults(self):
		if not self.is_new():
			return

		if is_planer():
			self._prepare_initial_planer_state()
			return

		if not is_einreicher():
			frappe.throw(
				_("Nur Benutzer mit der Rolle {0} dürfen neue Aufgaben einreichen.").format(
					ROLE_EINREICHER
				)
			)

		self.status = STATUS_EINGEREICHT
		self.eingereicht_von = frappe.session.user

	def _prepare_initial_planer_state(self):
		target_status = self.status or STATUS_ZU_ERLEDIGEN
		auto_statuses = {STATUS_ZU_ERLEDIGEN, STATUS_ABGELEHNT}

		if target_status in auto_statuses:
			self._auto_initial_status = target_status
			self.status = STATUS_EINGEREICHT
			if not self.eingereicht_von:
				self.eingereicht_von = frappe.session.user
			return

		if not self.status:
			self.status = STATUS_EINGEREICHT
			self.eingereicht_von = frappe.session.user

	def _apply_auto_initial_state(self):
		target_status = getattr(self, "_auto_initial_status", None)
		if not target_status and self.status == STATUS_EINGEREICHT and is_planer(self.owner):
			target_status = STATUS_ZU_ERLEDIGEN

		if not target_status or self.status == target_status:
			return

		values = {"status": target_status}
		if target_status in (STATUS_ZU_ERLEDIGEN, STATUS_ABGELEHNT):
			values["geprueft_von"] = frappe.session.user
			values["geprueft_am"] = now_datetime()

		frappe.db.set_value(self.doctype, self.name, values, update_modified=False)
		self.reload()

	def _apply_derived_fields(self):
		self.hauptbearbeiter = get_hauptbearbeiter(self.bearbeiter)

	def _apply_audit_fields(self):
		previous = self.get_doc_before_save() if not self.is_new() else None
		now = now_datetime()
		previous_status = previous.status if previous else None

		if self.status in (STATUS_ZU_ERLEDIGEN, STATUS_ABGELEHNT):
			if previous_status != self.status:
				self.geprueft_von = frappe.session.user
				self.geprueft_am = now

		if self.status == STATUS_ERLEDIGT:
			if previous_status != STATUS_ERLEDIGT:
				self.erledigt_am = now
		elif previous_status == STATUS_ERLEDIGT:
			self.erledigt_am = None

	def _validate_bearbeiter_edit_scope(self):
		if self.is_new() or is_planer():
			return

		if not is_bearbeiter():
			return

		previous = self.get_doc_before_save()
		if not previous:
			return

		if (previous.status, self.status) not in BEARBEITER_TRANSITIONS:
			frappe.throw(
				_("Aufgabenbearbeiter dürfen Aufgaben nur von {0} oder {1} aus bearbeiten.").format(
					frappe.bold(STATUS_ZU_ERLEDIGEN), frappe.bold(STATUS_IN_ARBEIT)
				)
			)

		for fieldname in self.meta.get_valid_columns():
			if fieldname in SYSTEM_EDITABLE_FIELDS:
				continue
			if getattr(previous, fieldname, None) != getattr(self, fieldname, None):
				frappe.throw(
					_("Aufgabenbearbeiter dürfen nur Beschreibung und Status ändern.")
				)

		if self._rows_as_tuples(previous.bearbeiter) != self._rows_as_tuples(self.bearbeiter):
			frappe.throw(_("Aufgabenbearbeiter dürfen Zuweisungen nicht ändern."))

	def _rows_as_tuples(self, rows) -> list[tuple[str, int, str | None]]:
		return [
			(row.bearbeiter, int(row.hauptverantwortlich or 0), row.bemerkung or None)
			for row in rows or []
		]

	def _notify_planer_on_submission(self):
		if self.status != STATUS_EINGEREICHT:
			return

		recipients = get_enabled_users_with_role("Aufgabenplaner")
		if not recipients:
			return

		subject = _("{0} wurde neu eingereicht").format(frappe.bold(self.titel))
		self._create_notification_logs(recipients, subject)

	def _notify_new_assignments(self, previous_assignees: set[str]):
		current_assignees = user_ids_from_rows(self.bearbeiter)
		new_assignees = sorted(current_assignees - previous_assignees)
		if not new_assignees:
			return

		subject = _("{0} wurde Ihnen zugewiesen").format(frappe.bold(self.titel))
		self._create_notification_logs(new_assignees, subject)

	def _create_notification_logs(self, recipients: list[str], subject: str):
		for recipient in recipients:
			if recipient == frappe.session.user:
				continue
			frappe.get_doc(
				{
					"doctype": "Notification Log",
					"type": "Alert",
					"document_type": self.doctype,
					"document_name": self.name,
					"subject": subject,
					"for_user": recipient,
					"from_user": frappe.session.user,
					"email_content": self.beschreibung or "",
				}
			).insert(ignore_permissions=True)


def get_permission_query_conditions(user: str | None = None):
	user = user or frappe.session.user
	if is_planer(user):
		return None

	clauses = []
	if is_bearbeiter(user):
		clauses.append(
			"exists (select 1 from `tabAufgaben Bearbeiter` bearbeiter "
			f"where bearbeiter.parent = `tabAufgabe`.name and bearbeiter.parenttype = 'Aufgabe' "
			f"and bearbeiter.bearbeiter = {frappe.db.escape(user)})"
		)

	if is_einreicher(user):
		clauses.append(f"`tabAufgabe`.eingereicht_von = {frappe.db.escape(user)}")

	return " or ".join(f"({clause})" for clause in clauses) if clauses else "1=0"


def has_permission(doc: str | Document | None, ptype: str | None = None, user: str | None = None):
	user = user or frappe.session.user
	ptype = ptype or "read"

	if is_planer(user):
		return True

	if ptype == "create":
		return is_einreicher(user)
	if ptype == "delete":
		return False
	if not doc:
		return is_bearbeiter(user) or is_einreicher(user)

	if isinstance(doc, str):
		doc = frappe.get_doc("Aufgabe", doc)

	if is_bearbeiter(user) and _is_user_assigned(doc, user):
		return ptype in {"read", "write", "print", "report"}

	if is_einreicher(user) and doc.eingereicht_von == user:
		return ptype in {"read", "print", "report"}

	return False


def _is_user_assigned(doc: Document, user: str) -> bool:
	return any(row.bearbeiter == user for row in getattr(doc, "bearbeiter", []))
