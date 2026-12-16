# Copyright 2026 ForgeFlow S.L.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.addons.base.tests.common import BaseCommon


class TestHrAccident(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee = cls.env["hr.employee"].create({"name": "Test Employee"})

    def test_create_accident(self):
        accident = self.env["hr.accident"].create(
            {
                "name": "Fall in warehouse",
                "employee_id": self.employee.id,
                "date": "2026-01-15",
            }
        )
        self.assertEqual(accident.employee_id, self.employee)
        self.assertIn(accident, self.env["hr.accident"].search([]))
