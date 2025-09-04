from odoo.tests.common import TransactionCase


class TestAddLanguage(TransactionCase):
    def test_add_lang(self):
        self.env["res.lang"].create({"code": "xx_XX", "name": "Foo"})
        selection = self.env["hr.employee.language"]._get_selection()
        selection_ck = any(map(lambda t: "xx_XX" in t, selection))
        # Test if a new lang is present
        self.assertEqual(selection_ck, True, "New language is present")

    def test_compute_display_name(self):
        record = self.env["hr.employee.language"].create(
            {
                "name": "en_GB",
                "employee_id": self.env["hr.employee"].create({"name": "Test"}).id,
            }
        )
        self.assertEqual(record.display_name, "English (UK)")
        lang_ref = (
            self.env["res.lang"]
            .with_context(active_test=False)
            .search([("code", "=", "en_GB")], limit=1)
        )
        self.assertEqual(
            lang_ref.name,
            "English (UK)",
            "_compute_display_name not returns right value",
        )
