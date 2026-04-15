frappe.listview_settings["Wiederkehrende Aufgabe"] = {
	add_fields: ["aktiv", "naechstes_soll_datum"],
	filters: [["aktiv", "=", 1]],
	get_indicator(doc) {
		return [doc.aktiv ? __("Aktiv") : __("Inaktiv"), doc.aktiv ? "green" : "gray", "aktiv,=," + doc.aktiv];
	},
};
