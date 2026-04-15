# Copyright (c) 2026, david-loe and contributors
# For license information, please see license.txt

import frappe
from frappe.tests import IntegrationTestCase


class TestEinsatzobjekt(IntegrationTestCase):
	def test_name_uses_titel(self):
		kategorie = frappe.get_doc(
			{"doctype": "Einsatzobjekt Kategorie", "bezeichnung": f"Kat-{frappe.generate_hash(length=6)}"}
		).insert(ignore_permissions=True)
		objekt = frappe.get_doc(
			{
				"doctype": "Einsatzobjekt",
				"titel": f"Objekt {frappe.generate_hash(length=6)}",
				"kategorie": kategorie.name,
			}
		).insert(ignore_permissions=True)

		self.assertEqual(objekt.name, objekt.titel)
