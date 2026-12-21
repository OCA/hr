# Copyright 2026 Escodoo
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import base64

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import format_date

PAST_DATE = "2020-01-01"
FUTURE_DATE = "2099-12-31"
SIGNATURE = base64.b64encode(b"fake-signature-image")


@tagged("post_install", "-at_install")
class TestHrEmployeePpeBr(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product_tmpl = cls.env["product.template"].create(
            {
                "name": "Luva de Vaqueta",
                "type": "consu",
                "is_ppe": True,
                "is_storable": True,
                "tracking": "lot",
            }
        )
        cls.product = cls.product_tmpl.product_variant_id
        cls.employee = cls.env["hr.employee"].create({"name": "Funcionário Teste"})
        cls.location_stock = cls.env.ref("stock.stock_location_stock")
        cls.location_customers = cls.env.ref("stock.stock_location_customers")
        cls.request = cls.env["hr.personal.equipment.request"].create(
            {
                "employee_id": cls.employee.id,
                "location_id": cls.location_stock.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.product.id,
                            "employee_id": cls.employee.id,
                            "quantity": 1,
                            # Set by onchange in the UI; the base receipt depends on it.
                            "is_ppe": True,
                        },
                    )
                ],
            }
        )
        cls.line = cls.request.line_ids
        cls.lot_valid = cls.env["stock.lot"].create(
            {
                "name": "LOT-VALID",
                "product_id": cls.product.id,
                "ca_number": "12345",
                "ca_expiration_date": FUTURE_DATE,
            }
        )
        cls.lot_expired = cls.env["stock.lot"].create(
            {
                "name": "LOT-EXPIRED",
                "product_id": cls.product.id,
                "ca_number": "00001",
                "ca_expiration_date": PAST_DATE,
            }
        )
        cls.lot_other = cls.env["stock.lot"].create(
            {
                "name": "LOT-OTHER",
                "product_id": cls.product.id,
                "ca_number": "54321",
                "ca_expiration_date": FUTURE_DATE,
            }
        )

    # Task 2.1: CA fields on stock.lot
    def test_lot_is_ca_expired(self):
        self.assertTrue(self.lot_expired.is_ca_expired)
        self.assertFalse(self.lot_valid.is_ca_expired)
        lot_no_date = self.env["stock.lot"].create(
            {"name": "LOT-NODATE", "product_id": self.product.id}
        )
        self.assertFalse(lot_no_date.is_ca_expired)

    # Task 3.1: lot domain restricted to the product of the line
    def test_lot_domain_by_product(self):
        domain = self.env["hr.personal.equipment"]._fields["lot_id"].domain
        self.assertEqual(domain, "[('product_id', '=', product_id)]")

    # Task 3.2 and 3.6: snapshot filled at delivery and frozen afterwards
    def test_delivery_snapshot_is_frozen(self):
        self.line.lot_id = self.lot_valid
        self.line.validate_allocation()
        self.assertEqual(self.line.ca_number_snapshot, "12345")
        self.assertEqual(str(self.line.ca_expiration_date_snapshot), FUTURE_DATE)
        self.lot_valid.ca_number = "99999"
        self.assertEqual(self.line.ca_number_snapshot, "12345")

    # Task 3.4: expired CA refuses delivery
    def test_delivery_refused_with_expired_ca(self):
        self.line.lot_id = self.lot_expired
        with self.assertRaises(ValidationError):
            self.line.validate_allocation()

    # Task 3.3: multiple lots delivered on the same line are refused
    def test_delivery_refused_with_multiple_lots(self):
        move = self.env["stock.move"].create(
            {
                "name": "PPE delivery",
                "product_id": self.product.id,
                "product_uom_qty": 2,
                "product_uom": self.product.uom_id.id,
                "location_id": self.location_stock.id,
                "location_dest_id": self.location_customers.id,
                "personal_equipment_id": self.line.id,
            }
        )
        for lot in (self.lot_valid, self.lot_other):
            self.env["stock.move.line"].create(
                {
                    "move_id": move.id,
                    "product_id": self.product.id,
                    "lot_id": lot.id,
                    "quantity": 1,
                    "location_id": self.location_stock.id,
                    "location_dest_id": self.location_customers.id,
                }
            )
        move.state = "done"
        with self.assertRaises(ValidationError):
            self.line.validate_allocation()

    def _create_done_move(self, lots):
        move = self.env["stock.move"].create(
            {
                "name": "PPE delivery",
                "product_id": self.product.id,
                "product_uom_qty": len(lots),
                "product_uom": self.product.uom_id.id,
                "location_id": self.location_stock.id,
                "location_dest_id": self.location_customers.id,
                "personal_equipment_id": self.line.id,
            }
        )
        for lot in lots:
            self.env["stock.move.line"].create(
                {
                    "move_id": move.id,
                    "product_id": self.product.id,
                    "lot_id": lot.id,
                    "quantity": 1,
                    "location_id": self.location_stock.id,
                    "location_dest_id": self.location_customers.id,
                }
            )
        move.state = "done"
        return move

    # Task 3.3: a single lot delivered through stock is recorded on the line
    def test_delivery_takes_single_lot_from_moves(self):
        self._create_done_move([self.lot_valid])
        self.line.validate_allocation()
        self.assertEqual(self.line.lot_id, self.lot_valid)
        self.assertEqual(self.line.ca_number_snapshot, "12345")

    # Task 3.5: onchange warns when the chosen lot has an expired CA
    def test_onchange_warns_expired_ca(self):
        line = self.env["hr.personal.equipment"].new(
            {"product_id": self.product.id, "lot_id": self.lot_expired.id}
        )
        result = line._onchange_lot_id_ca()
        self.assertIn("warning", result)
        line_ok = self.env["hr.personal.equipment"].new(
            {"product_id": self.product.id, "lot_id": self.lot_valid.id}
        )
        self.assertIsNone(line_ok._onchange_lot_id_ca())

    # Task 5.1 and 5.2: receipt shows lot and CA, and the signature block
    def test_report_shows_lot_ca_and_signature(self):
        self.line.lot_id = self.lot_valid
        self.line.validate_allocation()
        report = self.env["ir.actions.report"]._get_report_from_name(
            "hr_employee_ppe.hr_employee_ppe_report_template"
        )

        def render_html():
            content = report._render_qweb_html(report.report_name, self.request.ids)
            return content[0].decode()

        html = render_html()
        self.assertIn("CA expiration date", html)
        self.assertIn("12345", html)
        # The CA validity is printed in the user's date format, not as ISO text.
        self.assertIn(format_date(self.env, fields.Date.to_date(FUTURE_DATE)), html)
        self.assertNotIn(FUTURE_DATE, html)
        # The company logo is already a data URI, so compare image counts.
        images_unsigned = html.count("data:image/")
        self.request.employee_signature = SIGNATURE
        html = render_html()
        self.assertGreater(html.count("data:image/"), images_unsigned)
        self.assertIn("Funcionário Teste", html)

    # Task 4.1 and 4.2: signature needs delivered lines with lot
    def test_sign_requires_delivered_lines_with_lot(self):
        with self.assertRaises(ValidationError):
            self.request.employee_signature = SIGNATURE
        self.line.lot_id = self.lot_valid
        self.line.validate_allocation()
        self.request.employee_signature = SIGNATURE
        self.assertTrue(self.request.signature_date)

    # Task 4.1: signature date is cleared when signature is removed
    def test_signature_removal_clears_date(self):
        self.line.lot_id = self.lot_valid
        self.line.validate_allocation()
        self.request.employee_signature = SIGNATURE
        self.request.employee_signature = False
        self.assertFalse(self.request.signature_date)

    # Task 4.3: signed request locks items that define the delivery
    def test_signed_request_locks_items(self):
        self.line.lot_id = self.lot_valid
        self.line.validate_allocation()
        self.request.employee_signature = SIGNATURE
        with self.assertRaises(ValidationError):
            self.line.lot_id = self.lot_other
        with self.assertRaises(ValidationError):
            self.line.quantity = 5
        with self.assertRaises(ValidationError):
            self.env["hr.personal.equipment"].create(
                {
                    "product_id": self.product.id,
                    "employee_id": self.employee.id,
                    "equipment_request_id": self.request.id,
                    "quantity": 1,
                }
            )
        with self.assertRaises(ValidationError):
            self.line.unlink()

    # Task 4.3: fields outside the delivery stay editable after signature
    def test_signed_request_keeps_other_fields_editable(self):
        self.line.lot_id = self.lot_valid
        self.line.validate_allocation()
        self.request.employee_signature = SIGNATURE
        self.line.indications = "Usar sempre"
        self.assertEqual(self.line.indications, "Usar sempre")
