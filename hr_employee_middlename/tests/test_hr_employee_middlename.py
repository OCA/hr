# Copyright 2026 ARCME
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import ValidationError
from odoo.tests import Form, TransactionCase


class TestEmployeeMiddlename(TransactionCase):
    def setUp(self):
        super().setUp()
        self._set_order("first_last")
        self.employee = self.env["hr.employee"].create(
            {"firstname": "Laura", "middlename": "Sofia", "lastname": "Mejia"}
        )

    def _set_order(self, order):
        self.env["ir.config_parameter"].sudo().set_param("employee_names_order", order)

    def _assert_parts(self, employee, *expected):
        self.assertEqual(
            (employee.firstname, employee.middlename, employee.lastname), expected
        )

    def test_create_and_write(self):
        self.assertEqual(self.employee.name, "Laura Sofia Mejia")
        self.employee.write({"middlename": "Andrea"})
        self.assertEqual(self.employee.name, "Laura Andrea Mejia")
        self.employee.write({"middlename": False})
        self.assertEqual(self.employee.name, "Laura Mejia")

    def test_write_name(self):
        self.employee.write({"name": "  Ana  Maria Diaz "})
        self._assert_parts(self.employee, "Ana", "Maria", "Diaz")
        self.employee.write({"name": "Ana Diaz"})
        self._assert_parts(self.employee, "Ana", False, "Diaz")

    def test_write_same_name_keeps_parts(self):
        self.employee.write({"middlename": False, "lastname": "Sofia Mejia"})
        self.employee.write({"name": "Laura Sofia Mejia"})
        self._assert_parts(self.employee, "Laura", False, "Sofia Mejia")

    def test_write_several_records(self):
        other = self.env["hr.employee"].create({"name": "Ana Diaz"})
        (self.employee | other).write({"middlename": "Luz"})
        self.assertEqual(self.employee.name, "Laura Luz Mejia")
        self.assertEqual(other.name, "Ana Luz Diaz")

    def test_orders(self):
        cases = {
            "first_last": "Laura Sofia Mejia",
            "last_first": "Mejia Laura Sofia",
            "last_first_comma": "Mejia, Laura Sofia",
        }
        for order, name in cases.items():
            self._set_order(order)
            employee = self.env["hr.employee"].create({"name": name})
            self._assert_parts(employee, "Laura", "Sofia", "Mejia")
            self.assertEqual(employee.name, name)

    def test_one_word(self):
        employee = self.env["hr.employee"].create({"name": "Mejia"})
        self._assert_parts(employee, False, False, "Mejia")

    def test_no_name(self):
        with self.assertRaises(ValidationError):
            self.env["hr.employee"].create({})

    def test_onchange(self):
        with Form(self.employee) as form:
            form.middlename = "Andrea"
            self.assertEqual(form.name, "Laura Andrea Mejia")
