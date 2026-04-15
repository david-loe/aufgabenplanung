frappe.ui.form.on("Wiederkehrende Aufgabe", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}

		if (frappe.user_roles.includes("Aufgabenplaner")) {
			frm.add_custom_button(__("Aufgabe jetzt erzeugen"), async () => {
				frm.disable_save();
				await frappe.call({
					method: "aufgabenplanung.aufgabenplanung.doctype.wiederkehrende_aufgabe.wiederkehrende_aufgabe.create_next_task_now",
					args: {
						docname: frm.doc.name,
					},
				});
				await frm.reload_doc();
				frm.enable_save();
			});
		}
	},
});
