# Copyright (c) 2026, david-loe and contributors
# For license information, please see license.txt

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

import frappe
from dateutil.relativedelta import relativedelta
from frappe import _
from frappe.utils import getdate

ROLE_EINREICHER = "Aufgabeneinreicher"
ROLE_BEARBEITER = "Aufgabenbearbeiter"
ROLE_PLANER = "Aufgabenplaner"

STATUS_EINGEREICHT = "eingereicht"
STATUS_ZU_ERLEDIGEN = "zu erledigen"
STATUS_IN_ARBEIT = "in arbeit"
STATUS_ERLEDIGT = "erledigt"
STATUS_ABGELEHNT = "abgelehnt"
STATUS_ARCHIVIERT = "archiviert"

OFFENE_STATUS = (STATUS_ZU_ERLEDIGEN, STATUS_IN_ARBEIT)
BEARBEITER_ERLAUBTE_STATUS = (STATUS_ZU_ERLEDIGEN, STATUS_IN_ARBEIT)


def get_roles(user: str | None = None) -> set[str]:
	user = user or frappe.session.user
	if user == "Administrator":
		return {ROLE_PLANER}
	return set(frappe.get_roles(user))


def has_role(role: str, user: str | None = None) -> bool:
	return role in get_roles(user)


def is_planer(user: str | None = None) -> bool:
	return has_role(ROLE_PLANER, user)


def is_bearbeiter(user: str | None = None) -> bool:
	return has_role(ROLE_BEARBEITER, user)


def is_einreicher(user: str | None = None) -> bool:
	return has_role(ROLE_EINREICHER, user)


def validate_bearbeiter_rows(rows: Iterable, *, label: str = "Bearbeiter"):
	seen: set[str] = set()
	haupt_count = 0
	row_list = list(rows or [])

	if not row_list:
		frappe.throw(_("{0} ist ein Pflichtfeld.").format(label))

	for row in row_list:
		user = getattr(row, "bearbeiter", None)
		if not user:
			frappe.throw(_("{0} darf keinen leeren Bearbeiter enthalten.").format(label))
		if user in seen:
			frappe.throw(_("{0} darf keinen Bearbeiter mehrfach enthalten.").format(label))
		seen.add(user)
		if getattr(row, "hauptverantwortlich", 0):
			haupt_count += 1

	if haupt_count > 1:
		frappe.throw(_("Es darf maximal ein Hauptverantwortlicher gesetzt sein."))


def get_hauptbearbeiter(rows: Iterable) -> str | None:
	row_list = list(rows or [])
	for row in row_list:
		if getattr(row, "hauptverantwortlich", 0):
			return row.bearbeiter
	return row_list[0].bearbeiter if row_list else None


def user_ids_from_rows(rows: Iterable) -> set[str]:
	return {row.bearbeiter for row in rows or [] if getattr(row, "bearbeiter", None)}


def get_enabled_users_with_role(role: str) -> list[str]:
	user_ids = frappe.get_all(
		"Has Role",
		filters={"parenttype": "User", "role": role},
		pluck="parent",
	)
	if not user_ids:
		return []

	return frappe.get_all(
		"User",
		filters={"enabled": 1, "name": ["in", user_ids]},
		pluck="name",
	)


def month_is_in_season(month: int, start_month: int, end_month: int) -> bool:
	if start_month <= end_month:
		return start_month <= month <= end_month
	return month >= start_month or month <= end_month


def add_interval(base_date: date, interval_type: str, interval_value: int) -> date:
	base_date = getdate(base_date)
	if interval_type == "Tage":
		return base_date + relativedelta(days=interval_value)
	if interval_type == "Wochen":
		return base_date + relativedelta(weeks=interval_value)
	if interval_type == "Monate":
		return base_date + relativedelta(months=interval_value)
	if interval_type == "Jahre":
		return base_date + relativedelta(years=interval_value)
	frappe.throw(_("Unbekannter Intervalltyp: {0}").format(interval_type))


def to_int(value) -> int:
	return int(value) if value not in (None, "") else 0
