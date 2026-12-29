# Copyright 2026 ARCME
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import Form, TransactionCase, tagged

from ..models.hr_employee import BACKUP_TABLE

FIELDS = ("firstname", "middlename", "lastname", "lastname2")


@tagged("post_install", "-at_install")
class TestEmployeeFullName(TransactionCase):
    def setUp(self):
        super().setUp()
        self._set_order("first_last")
        self.employee = self.env["hr.employee"].create(
            dict(zip(FIELDS, ("Laura", "Sofia", "Mejia", "Rivera"), strict=True))
        )

    def _set_order(self, order):
        self.env["ir.config_parameter"].sudo().set_param("employee_names_order", order)

    def _parts(self, record):
        return tuple(record[f] or False for f in FIELDS)

    def _partner_has_all_fields(self):
        return all(f in self.env["res.partner"]._fields for f in FIELDS)

    def test_create_and_write(self):
        self.assertEqual(self.employee.name, "Laura Sofia Mejia Rivera")
        self.employee.write({"lastname": "Rojas"})
        self.assertEqual(self.employee.name, "Laura Sofia Rojas Rivera")
        self.employee.write({"middlename": False})
        self.assertEqual(self.employee.name, "Laura Rojas Rivera")

    def test_split_in_every_order(self):
        cases = {
            "first_last": [
                ("Mejia", (False, False, "Mejia", False)),
                ("Laura Mejia", ("Laura", False, "Mejia", False)),
                ("Laura Mejia Rivera", ("Laura", False, "Mejia", "Rivera")),
                ("Laura Sofia Mejia Rivera", ("Laura", "Sofia", "Mejia", "Rivera")),
            ],
            "last_first": [
                ("Mejia", (False, False, "Mejia", False)),
                ("Mejia Laura", ("Laura", False, "Mejia", False)),
                ("Mejia Rivera Laura", ("Laura", False, "Mejia", "Rivera")),
                ("Mejia Rivera Laura Sofia", ("Laura", "Sofia", "Mejia", "Rivera")),
            ],
            "last_first_comma": [
                ("Mejia", (False, False, "Mejia", False)),
                ("Mejia, Laura", ("Laura", False, "Mejia", False)),
                ("Mejia, Laura Sofia", ("Laura", "Sofia", "Mejia", False)),
                ("Mejia Rivera, Laura Sofia", ("Laura", "Sofia", "Mejia", "Rivera")),
            ],
        }
        for order, names in cases.items():
            self._set_order(order)
            for name, parts in names:
                with self.subTest(order=order, name=name):
                    employee = self.env["hr.employee"].create({"name": name})
                    self.assertEqual(self._parts(employee), parts)
                    self.assertEqual(employee.name, name)
                    self.employee.write({"name": name})
                    self.assertEqual(self._parts(self.employee), parts)

    def test_onchange(self):
        with Form(self.employee) as form:
            form.lastname2 = "Diaz"
            self.assertEqual(form.name, "Laura Sofia Mejia Diaz")

    def test_contact_synchronisation(self):
        partner = self.employee.work_contact_id
        if "firstname" not in partner._fields:
            self.skipTest("partner_firstname is not installed")
        if not self._partner_has_all_fields():
            self.skipTest("Contacts cannot hold the four name parts")
        self.assertEqual(self._parts(partner), self._parts(self.employee))
        self.employee.write({"lastname2": "Diaz"})
        self.assertEqual(partner.lastname2, "Diaz")

    def test_three_words_replace_contact_guess(self):
        """The new contact splits the name its own way and must be corrected"""
        if not self._partner_has_all_fields():
            self.skipTest("Contacts cannot hold the four name parts")
        employee = self.env["hr.employee"].create({"name": "Carlos Perez Gomez"})
        expected = ("Carlos", False, "Perez", "Gomez")
        self.assertEqual(self._parts(employee), expected)
        self.assertEqual(self._parts(employee.work_contact_id), expected)

    def test_create_from_contact(self):
        if not self._partner_has_all_fields():
            self.skipTest("Contacts cannot hold the four name parts")
        parts = ("Ana", False, "Diaz", "Rojas")
        partner = self.env["res.partner"].create(
            {k: v for k, v in zip(FIELDS, parts, strict=True) if v}
        )
        employee = self.env["hr.employee"].create(
            {"name": partner.name, "work_contact_id": partner.id}
        )
        self.assertEqual(self._parts(employee), parts)
        self.assertEqual(self._parts(partner), parts)

    def _break_employee(self, employee):
        employee.flush_recordset()
        self.env.cr.execute(
            "UPDATE hr_employee SET firstname = NULL, middlename = NULL, "
            "lastname = NULL, lastname2 = NULL WHERE id = %s",
            (employee.id,),
        )
        employee.invalidate_recordset()

    def test_install_archived_employee(self):
        self.employee.active = False
        partner = self.employee.work_contact_id
        self._break_employee(self.employee)
        self.env["hr.employee"]._install_employee_full_names()
        self.assertEqual(self.employee.name, "Laura Sofia Mejia Rivera")
        self.assertEqual(
            self._parts(self.employee), ("Laura", "Sofia", "Mejia", "Rivera")
        )
        self.assertEqual(partner.name, "Laura Sofia Mejia Rivera")

    def test_install_contact_is_the_reference(self):
        if not self._partner_has_all_fields():
            self.skipTest("Contacts cannot hold the four name parts")
        parts = ("Laura", False, "De La Cruz", "Diaz")
        partner = self.employee.work_contact_id
        partner.write(dict(zip(FIELDS, parts, strict=True)))
        self.env["hr.employee"]._install_employee_full_names()
        self.assertEqual(self._parts(self.employee), parts)
        self.assertEqual(self._parts(partner), parts)
        self.assertEqual(self.employee.name, "Laura De La Cruz Diaz")

    def test_install_restores_backup(self):
        if not self._partner_has_all_fields():
            self.skipTest("Contacts cannot hold the four name parts")
        partner = self.employee.work_contact_id
        partner.flush_recordset()
        self.env.cr.execute(f"DROP TABLE IF EXISTS {BACKUP_TABLE}")
        self.env.cr.execute(
            f"CREATE TABLE {BACKUP_TABLE} AS SELECT id, firstname, middlename, "
            "lastname, lastname2 FROM res_partner WHERE id = %s",
            (partner.id,),
        )
        partner.write({"lastname": "Sofia", "lastname2": "Mejia Rivera"})
        self.env["hr.employee"]._install_employee_full_names()
        expected = ("Laura", "Sofia", "Mejia", "Rivera")
        self.assertEqual(self._parts(partner), expected)
        self.assertEqual(self._parts(self.employee), expected)
        self.env.cr.execute("SELECT to_regclass(%s)", (BACKUP_TABLE,))
        self.assertFalse(self.env.cr.fetchone()[0])
