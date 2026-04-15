# Copyright (c) 2026, david-loe and contributors
# For license information, please see license.txt

from __future__ import annotations

from datetime import date

import frappe
from frappe.utils import get_first_day_of_week, get_last_day_of_week, getdate

from aufgabenplanung.utils import (
	OFFENE_STATUS,
	STATUS_EINGEREICHT,
	STATUS_ERLEDIGT,
	STATUS_IN_ARBEIT,
	STATUS_ZU_ERLEDIGEN,
	is_bearbeiter,
	is_einreicher,
	is_planer,
)


def _task_visibility_clause(user: str):
	clauses = []
	if is_bearbeiter(user):
		clauses.append(
			"exists (select 1 from `tabAufgaben Bearbeiter` bearbeiter "
			"where bearbeiter.parent = task.name and bearbeiter.parenttype = 'Aufgabe' "
			"and bearbeiter.bearbeiter = %(user)s)"
		)
	if is_einreicher(user):
		clauses.append("task.eingereicht_von = %(user)s")
	return "(" + " or ".join(clauses) + ")" if clauses else "1=0"


def _count_tasks(
	*,
	user: str,
	statuses: tuple[str, ...] | None = None,
	assigned_only: bool = False,
	deadline_operator: str | None = None,
	deadline_value: date | None = None,
	completed_between: tuple[date, date] | None = None,
):
	conditions = []
	values: dict[str, object] = {"user": user}

	if assigned_only:
		conditions.append(
			"exists (select 1 from `tabAufgaben Bearbeiter` bearbeiter "
			"where bearbeiter.parent = task.name and bearbeiter.parenttype = 'Aufgabe' "
			"and bearbeiter.bearbeiter = %(user)s)"
		)
	elif not is_planer(user):
		conditions.append(_task_visibility_clause(user))

	if statuses:
		conditions.append("task.status in %(statuses)s")
		values["statuses"] = statuses

	if deadline_operator and deadline_value:
		conditions.append(f"task.deadline is not null and task.deadline {deadline_operator} %(deadline_value)s")
		values["deadline_value"] = deadline_value

	if completed_between:
		conditions.append("date(task.erledigt_am) between %(start)s and %(end)s")
		values["start"], values["end"] = completed_between

	where = " and ".join(conditions) if conditions else "1=1"
	return frappe.db.sql(
		f"select count(distinct task.name) from `tabAufgabe` task where {where}",
		values,
	)[0][0]


def _make_response(value: int, route: list[str], route_options: dict | None = None):
	response = {"value": value, "route": route}
	if route_options:
		response["route_options"] = route_options
	return response


def _aufgabe_route(route_options: dict | None = None):
	return _make_response(0, ["List", "Aufgabe", "List"], route_options)


@frappe.whitelist()
def get_meine_offenen_aufgaben(filters=None):
	value = _count_tasks(user=frappe.session.user, statuses=(STATUS_ZU_ERLEDIGEN,), assigned_only=True)
	response = _aufgabe_route({"status": ["=", STATUS_ZU_ERLEDIGEN]})
	response["value"] = value
	return response


@frappe.whitelist()
def get_meine_aufgaben_in_arbeit(filters=None):
	value = _count_tasks(user=frappe.session.user, statuses=(STATUS_IN_ARBEIT,), assigned_only=True)
	response = _aufgabe_route({"status": ["=", STATUS_IN_ARBEIT]})
	response["value"] = value
	return response


@frappe.whitelist()
def get_meine_ueberfaelligen_aufgaben(filters=None):
	today = getdate()
	value = _count_tasks(
		user=frappe.session.user,
		statuses=OFFENE_STATUS,
		assigned_only=True,
		deadline_operator="<",
		deadline_value=today,
	)
	response = _aufgabe_route(
		{
			"status": ["in", list(OFFENE_STATUS)],
			"deadline": ["<", today],
		}
	)
	response["value"] = value
	return response


@frappe.whitelist()
def get_meine_heute_faelligen_aufgaben(filters=None):
	today = getdate()
	value = _count_tasks(
		user=frappe.session.user,
		statuses=OFFENE_STATUS,
		assigned_only=True,
		deadline_operator="=",
		deadline_value=today,
	)
	response = _aufgabe_route(
		{
			"status": ["in", list(OFFENE_STATUS)],
			"deadline": ["=", today],
		}
	)
	response["value"] = value
	return response


@frappe.whitelist()
def get_eingereichte_aufgaben(filters=None):
	value = _count_tasks(user=frappe.session.user, statuses=(STATUS_EINGEREICHT,))
	response = _aufgabe_route({"status": ["=", STATUS_EINGEREICHT]})
	response["value"] = value
	return response


@frappe.whitelist()
def get_zu_erledigende_aufgaben(filters=None):
	value = _count_tasks(user=frappe.session.user, statuses=(STATUS_ZU_ERLEDIGEN,))
	response = _aufgabe_route({"status": ["=", STATUS_ZU_ERLEDIGEN]})
	response["value"] = value
	return response


@frappe.whitelist()
def get_aufgaben_in_arbeit(filters=None):
	value = _count_tasks(user=frappe.session.user, statuses=(STATUS_IN_ARBEIT,))
	response = _aufgabe_route({"status": ["=", STATUS_IN_ARBEIT]})
	response["value"] = value
	return response


@frappe.whitelist()
def get_ueberfaellige_aufgaben(filters=None):
	today = getdate()
	value = _count_tasks(
		user=frappe.session.user,
		statuses=OFFENE_STATUS,
		deadline_operator="<",
		deadline_value=today,
	)
	response = _aufgabe_route(
		{
			"status": ["in", list(OFFENE_STATUS)],
			"deadline": ["<", today],
		}
	)
	response["value"] = value
	return response


@frappe.whitelist()
def get_heute_faellige_aufgaben(filters=None):
	today = getdate()
	value = _count_tasks(
		user=frappe.session.user,
		statuses=OFFENE_STATUS,
		deadline_operator="=",
		deadline_value=today,
	)
	response = _aufgabe_route(
		{
			"status": ["in", list(OFFENE_STATUS)],
			"deadline": ["=", today],
		}
	)
	response["value"] = value
	return response


@frappe.whitelist()
def get_erledigt_diese_woche(filters=None):
	today = getdate()
	start = get_first_day_of_week(today)
	end = get_last_day_of_week(today)
	value = _count_tasks(
		user=frappe.session.user,
		statuses=(STATUS_ERLEDIGT,),
		completed_between=(start, end),
	)
	response = _aufgabe_route({"status": ["=", STATUS_ERLEDIGT]})
	response["value"] = value
	return response


@frappe.whitelist()
def get_aktive_wiederkehrende_aufgaben(filters=None):
	if not is_planer():
		return {"value": 0}

	value = frappe.db.count("Wiederkehrende Aufgabe", {"aktiv": 1})
	return {
		"value": value,
		"route": ["List", "Wiederkehrende Aufgabe", "List"],
		"route_options": {"aktiv": ["=", 1]},
	}
