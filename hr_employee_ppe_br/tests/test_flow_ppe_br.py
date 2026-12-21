# Copyright 2026 Escodoo
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import base64

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

FUTURE_DATE = "2099-12-31"
SIGNATURE = base64.b64encode(b"fake-signature-image")


@tagged("post_install", "-at_install")
class TestHrEmployeePpeBrFlow(TransactionCase):
    """Process-level tests: the rules hold through every path that changes the
    request, not only through the line record itself (QA review, P1 items)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = (
            cls.env["product.template"]
            .create(
                {
                    "name": "Protetor Auricular",
                    "type": "consu",
                    "is_ppe": True,
                    "is_storable": True,
                    "tracking": "lot",
                }
            )
            .product_variant_id
        )
        cls.product_common = (
            cls.env["product.template"]
            .create({"name": "Caneca", "type": "consu", "is_storable": True})
            .product_variant_id
        )
        cls.employee = cls.env["hr.employee"].create({"name": "Funcionário Fluxo"})
        cls.location_stock = cls.env.ref("stock.stock_location_stock")
        cls.lot = cls.env["stock.lot"].create(
            {
                "name": "FLOW-LOT",
                "product_id": cls.product.id,
                "ca_number": "77777",
                "ca_expiration_date": FUTURE_DATE,
            }
        )

    def _new_request(self):
        """Create a request with one PPE line."""
        line_vals = [
            (
                0,
                0,
                {
                    "product_id": self.product.id,
                    "employee_id": self.employee.id,
                    "quantity": 1,
                    "is_ppe": True,
                },
            )
        ]
        return self.env["hr.personal.equipment.request"].create(
            {
                "employee_id": self.employee.id,
                "location_id": self.location_stock.id,
                "line_ids": line_vals,
            }
        )

    def _deliver(self, line):
        line.lot_id = self.lot
        line.validate_allocation()

    # P1 item 1: removing an item is allowed while the request is not signed
    def test_unsigned_line_can_be_removed(self):
        request = self._new_request()
        line = request.line_ids
        line.unlink()
        self.assertFalse(line.exists())
        self.assertFalse(request.line_ids)

    # P1 item 2: the lock also holds when the change comes from the request
    def test_signed_request_refuses_changes_through_parent_write(self):
        request = self._new_request()
        line = request.line_ids
        self._deliver(line)
        request.employee_signature = SIGNATURE
        with self.assertRaises(ValidationError):
            request.write({"line_ids": [(2, line.id)]})
        with self.assertRaises(ValidationError):
            request.write({"line_ids": [(1, line.id, {"quantity": 9})]})
        with self.assertRaises(ValidationError):
            request.write(
                {
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "product_id": self.product.id,
                                "employee_id": self.employee.id,
                                "quantity": 1,
                            },
                        )
                    ]
                }
            )
        self.assertEqual(line.quantity, 1)
        self.assertEqual(request.line_ids, line)

    # P1 item 3: signing on create follows the same rules as signing on write
    def test_create_with_signature_refuses_ppe_line_without_lot(self):
        with self.assertRaises(ValidationError):
            self.env["hr.personal.equipment.request"].create(
                {
                    "employee_id": self.employee.id,
                    "location_id": self.location_stock.id,
                    "employee_signature": SIGNATURE,
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "product_id": self.product.id,
                                "employee_id": self.employee.id,
                                "quantity": 1,
                                "is_ppe": True,
                            },
                        )
                    ],
                }
            )

    def test_create_with_signature_sets_date_when_no_ppe_is_pending(self):
        request = self.env["hr.personal.equipment.request"].create(
            {
                "employee_id": self.employee.id,
                "location_id": self.location_stock.id,
                "employee_signature": SIGNATURE,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product_common.id,
                            "employee_id": self.employee.id,
                            "quantity": 1,
                        },
                    )
                ],
            }
        )
        self.assertTrue(request.signature_date)

    # P1 item 4: an unsigned receipt shows the blank signature block
    def test_report_unsigned_shows_blank_signature_block(self):
        request = self._new_request()
        self._deliver(request.line_ids)
        report = self.env["ir.actions.report"]._get_report_from_name(
            "hr_employee_ppe.hr_employee_ppe_report_template"
        )
        html_unsigned = report._render_qweb_html(report.report_name, request.ids)[
            0
        ].decode()
        self.assertIn("Signature:", html_unsigned)
        self.assertIn("Employee: ", html_unsigned)
        images_unsigned = html_unsigned.count("data:image/")

        request.employee_signature = SIGNATURE
        html_signed = report._render_qweb_html(report.report_name, request.ids)[
            0
        ].decode()
        self.assertEqual(html_signed.count("data:image/"), images_unsigned + 1)

    # P1 item 5: a cancelled PPE line blocks signing, as the spec reads
    # ("alguma linha de EPI não entregue"). The message must name the line.
    def test_signature_refused_with_cancelled_ppe_line(self):
        request = self._new_request()
        line = request.line_ids
        self._deliver(line)
        line.state = "cancelled"
        with self.assertRaises(ValidationError) as cm:
            request.employee_signature = SIGNATURE
        self.assertIn(line.display_name, str(cm.exception))
        self.assertFalse(request.signature_date)

    # Line 53 of hr_personal_equipment.py: onchange without a lot does nothing
    def test_onchange_without_lot_returns_nothing(self):
        line = self._new_request().line_ids
        self.assertIsNone(line._onchange_lot_id_ca())
        self.assertFalse(line.ca_number_snapshot)

    # Line 95 of hr_personal_equipment.py: a PPE line not delivered yet has no CA check
    def test_ppe_line_without_lot_skips_ca_check(self):
        line = self._new_request().line_ids
        line.validate_allocation()
        self.assertFalse(line.lot_id)
        self.assertFalse(line.ca_number_snapshot)

    # QA item 6: after signature the lot of the stock move line of a delivery is locked
    def test_signed_delivery_lot_cannot_change_in_stock(self):
        request = self._new_request()
        line = request.line_ids
        stock = self.location_stock
        customers = self.env.ref("stock.stock_location_customers")
        move = self.env["stock.move"].create(
            {
                "name": "PPE delivery",
                "product_id": self.product.id,
                "product_uom_qty": 1,
                "product_uom": self.product.uom_id.id,
                "location_id": stock.id,
                "location_dest_id": customers.id,
                "personal_equipment_id": line.id,
            }
        )
        move_line = self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": self.product.id,
                "lot_id": self.lot.id,
                "quantity": 1,
                "location_id": stock.id,
                "location_dest_id": customers.id,
            }
        )
        move.state = "done"
        line.validate_allocation()
        request.employee_signature = SIGNATURE
        other = self.env["stock.lot"].create(
            {
                "name": "FLOW-OTHER",
                "product_id": self.product.id,
                "ca_number": "88888",
                "ca_expiration_date": FUTURE_DATE,
            }
        )
        with self.assertRaises(ValidationError):
            move_line.lot_id = other
        self.assertEqual(move_line.lot_id, self.lot)
        self.assertEqual(line.lot_id, self.lot)

    # The lock is limited to deliveries of signed requests: other stock moves stay free
    def test_lot_of_move_without_equipment_can_change(self):
        stock = self.location_stock
        customers = self.env.ref("stock.stock_location_customers")
        move = self.env["stock.move"].create(
            {
                "name": "Plain delivery",
                "product_id": self.product.id,
                "product_uom_qty": 1,
                "product_uom": self.product.uom_id.id,
                "location_id": stock.id,
                "location_dest_id": customers.id,
            }
        )
        move_line = self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": self.product.id,
                "lot_id": self.lot.id,
                "quantity": 1,
                "location_id": stock.id,
                "location_dest_id": customers.id,
            }
        )
        other = self.env["stock.lot"].create(
            {"name": "FLOW-PLAIN", "product_id": self.product.id}
        )
        move_line.lot_id = other
        self.assertEqual(move_line.lot_id, other)

    # A signature date given by the caller on create is kept, not replaced
    def test_create_with_signature_keeps_given_date(self):
        given = "2026-01-15 10:00:00"
        request = self.env["hr.personal.equipment.request"].create(
            {
                "employee_id": self.employee.id,
                "location_id": self.location_stock.id,
                "employee_signature": SIGNATURE,
                "signature_date": given,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product_common.id,
                            "employee_id": self.employee.id,
                            "quantity": 1,
                        },
                    )
                ],
            }
        )
        self.assertEqual(str(request.signature_date), given)

    # The lock is on the lot only: other writes on a signed delivery line still work
    def test_signed_delivery_move_line_other_fields_writable(self):
        request = self._new_request()
        line = request.line_ids
        stock = self.location_stock
        customers = self.env.ref("stock.stock_location_customers")
        move = self.env["stock.move"].create(
            {
                "name": "PPE delivery",
                "product_id": self.product.id,
                "product_uom_qty": 1,
                "product_uom": self.product.uom_id.id,
                "location_id": stock.id,
                "location_dest_id": customers.id,
                "personal_equipment_id": line.id,
            }
        )
        move_line = self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": self.product.id,
                "lot_id": self.lot.id,
                "quantity": 1,
                "location_id": stock.id,
                "location_dest_id": customers.id,
            }
        )
        move.state = "done"
        line.validate_allocation()
        request.employee_signature = SIGNATURE
        move_line.write({"quantity": 1})
        self.assertEqual(move_line.quantity, 1)
        self.assertEqual(move_line.lot_id, self.lot)

    # The flag the form uses to lock the lot field follows the request signature
    def test_is_request_signed_follows_signature(self):
        request = self._new_request()
        line = request.line_ids
        self.assertFalse(line.is_request_signed)
        self._deliver(line)
        request.employee_signature = SIGNATURE
        self.assertTrue(line.is_request_signed)
        request.employee_signature = False
        self.assertFalse(line.is_request_signed)
