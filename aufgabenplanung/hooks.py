app_name = "aufgabenplanung"
app_title = "Aufgabenplanung"
app_publisher = "david-loe"
app_description = "Simples Aufgabenplanungstool"
app_email = "kontakt@david-loe.de"
app_license = "agpl-3.0"
app_home = "/app/aufgabenplanung"

add_to_apps_screen = [
	{
		"name": "aufgabenplanung",
		"title": "Aufgabenplanung",
		"route": app_home,
	}
]

permission_query_conditions = {
	"Aufgabe": "aufgabenplanung.aufgabenplanung.doctype.aufgabe.aufgabe.get_permission_query_conditions",
}

has_permission = {
	"Aufgabe": "aufgabenplanung.aufgabenplanung.doctype.aufgabe.aufgabe.has_permission",
}

scheduler_events = {
	"daily": [
		"aufgabenplanung.tasks.generate_wiederkehrende_aufgaben",
	]
}

fixtures = [
	{
		"doctype": "Role",
		"filters": [["role_name", "in", ["Aufgabeneinreicher", "Aufgabenbearbeiter", "Aufgabenplaner"]]],
	},
	{
		"doctype": "Workflow",
		"filters": [["name", "in", ["Aufgabe Workflow"]]],
	},
	{
		"doctype": "Workflow State",
		"filters": [
			[
				"name",
				"in",
				["eingereicht", "zu erledigen", "in arbeit", "erledigt", "abgelehnt", "archiviert"],
			]
		],
	},
	{
		"doctype": "Workflow Action Master",
		"filters": [
			[
				"name",
				"in",
				[
					"Freigeben",
					"Ablehnen",
					"In Arbeit nehmen",
					"Direkt erledigen",
					"Erledigen",
					"Archivieren",
				],
			]
		],
	},
]

export_python_type_annotations = True
