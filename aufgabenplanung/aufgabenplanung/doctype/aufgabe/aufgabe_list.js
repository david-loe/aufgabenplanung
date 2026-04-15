frappe.listview_settings["Aufgabe"] = {
	add_fields: ["status", "prioritaet", "deadline", "hauptbearbeiter", "einsatzobjekt"],
	filters: [["status", "!=", "archiviert"]],
	get_indicator(doc) {
		const colors = {
			eingereicht: "orange",
			"zu erledigen": "blue",
			"in arbeit": "purple",
			erledigt: "green",
			abgelehnt: "red",
			archiviert: "gray",
		};
		return [__(doc.status), colors[doc.status] || "gray", `status,=,${doc.status}`];
	},
};
