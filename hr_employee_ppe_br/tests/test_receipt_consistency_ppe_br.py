# Copyright 2026 Escodoo
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import base64

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import Form, TransactionCase, new_test_user, tagged

SIGNATURE = base64.b64encode(b"fake-signature-image")
REPORT_NAME = "hr_employee_ppe.hr_employee_ppe_report_template"


@tagged("post_install", "-at_install")
class TestHrEmployeePpeBrReceiptConsistency(TransactionCase):
    """The signed receipt matches the stock delivery, lists every PPE delivered
    and can be printed by HR (scenarios reported in the review of PR 1691)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = cls._create_product("Capacete", is_ppe=True)
        cls.product_other = cls._create_product("Protetor Facial", is_ppe=True)
        cls.product_common = cls._create_product("Caderno", is_ppe=False)
        cls.employee = cls.env["hr.employee"].create({"name": "Funcionário Recibo"})
        cls.location_stock = cls.env.ref("stock.stock_location_stock")
        cls.location_customers = cls.env.ref("stock.stock_location_customers")
        cls.lot_a = cls._create_lot(cls.product, "RECEIPT-A", "11111")
        cls.lot_b = cls._create_lot(cls.product, "RECEIPT-B", "22222")
        cls.lot_other = cls._create_lot(cls.product_other, "RECEIPT-C", "33333")
        cls.hr_user = new_test_user(
            cls.env, login="ppe_br_hr_officer", groups="hr.group_hr_user"
        )
        cls.stock_user = new_test_user(
            cls.env, login="ppe_br_stock_user", groups="stock.group_stock_user"
        )

    @classmethod
    def _create_product(cls, name, is_ppe):
        template = cls.env["product.template"].create(
            {
                "name": name,
                "type": "consu",
                "is_ppe": is_ppe,
                "is_storable": True,
                "tracking": "lot",
            }
        )
        return template.product_variant_id

    @classmethod
    def _create_lot(cls, product, name, ca_number):
        return cls.env["stock.lot"].create(
            {
                "name": name,
                "product_id": product.id,
                "ca_number": ca_number,
                "ca_expiration_date": "2099-12-31",
            }
        )

    def _create_request(self, *lines):
        """Create a request from (product, is_ppe flag of the line) pairs."""
        return self.env["hr.personal.equipment.request"].create(
            {
                "employee_id": self.employee.id,
                "location_id": self.location_customers.id,
                "line_ids": [
                    (0, 0, {"product_id": product.id, "quantity": 1, "is_ppe": is_ppe})
                    for product, is_ppe in lines
                ],
            }
        )

    def _create_move_line(self, line, lot):
        """Create the pending stock move of the line and return its move line."""
        move = self.env["stock.move"].create(
            {
                "name": "PPE delivery",
                "product_id": line.product_id.id,
                "product_uom_qty": 1,
                "product_uom": line.product_id.uom_id.id,
                "location_id": self.location_stock.id,
                "location_dest_id": self.location_customers.id,
                "personal_equipment_id": line.id,
            }
        )
        return self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": line.product_id.id,
                "lot_id": lot.id,
                "quantity": 1,
                "location_id": self.location_stock.id,
                "location_dest_id": self.location_customers.id,
            }
        )

    def _deliver(self, line, lot):
        """Deliver the line through a done stock move and return its move line."""
        move_line = self._create_move_line(line, lot)
        move_line.move_id.state = "done"
        line.validate_allocation()
        return move_line

    def _clear_cache(self):
        # Values cached by the superuser would hide missing access rights.
        self.env.flush_all()
        self.env.invalidate_all()

    def _render_receipt(self, request, user=None):
        self._clear_cache()
        report = self.env["ir.actions.report"].with_user(user or self.env.user)
        return report._render_qweb_html(REPORT_NAME, request.ids)[0].decode()

    # Scenario 1: the lot of the receipt must match the lot delivered in stock

    def test_lot_cannot_change_after_stock_delivery(self):
        line = self._create_request((self.product, True)).line_ids
        self._deliver(line, self.lot_a)
        with self.assertRaises(ValidationError):
            line.lot_id = self.lot_b

    def test_signature_refused_when_stock_lot_differs(self):
        """The stock lot may be corrected before the signature, but the receipt
        cannot be signed while it still shows the previous lot."""
        request = self._create_request((self.product, True))
        move_line = self._deliver(request.line_ids, self.lot_a)
        move_line.lot_id = self.lot_b
        self.assertEqual(request.line_ids.lot_id, self.lot_a)
        with self.assertRaises(ValidationError):
            request.employee_signature = SIGNATURE

    def test_manual_lot_without_stock_move_can_change(self):
        """Without a stock move there is no delivered lot to match."""
        line = self._create_request((self.product, True)).line_ids
        line.lot_id = self.lot_a
        line.validate_allocation()
        line.lot_id = self.lot_b
        self.assertEqual(line.lot_id, self.lot_b)
        self.assertEqual(line.lot_name_snapshot, "RECEIPT-B")
        self.assertEqual(line.ca_number_snapshot, "22222")

    def test_delivered_line_refuses_change_to_expired_lot(self):
        line = self._create_request((self.product, True)).line_ids
        line.lot_id = self.lot_a
        line.validate_allocation()
        self.lot_b.ca_expiration_date = "2020-01-01"
        with self.assertRaises(ValidationError):
            line.lot_id = self.lot_b

    def test_line_follows_lot_corrected_in_stock(self):
        """After a correction in stock, the line takes the new lot and is signed."""
        request = self._create_request((self.product, True))
        line = request.line_ids
        self._deliver(line, self.lot_a).lot_id = self.lot_b
        line.lot_id = self.lot_b
        self.assertEqual(line.ca_number_snapshot, "22222")
        request.employee_signature = SIGNATURE
        self.assertTrue(request.signature_date)

    def _transfer_two_lines(self):
        """Accept a request with two lines and transfer it, one lot per line."""
        warehouse = self.env.ref("stock.warehouse0")
        location = self.env["stock.location"].create(
            {
                "name": "PPE of employees",
                "location_id": warehouse.view_location_id.id,
                "usage": "transit",
                "is_personal_equipment_location": True,
            }
        )
        self.product.route_ids = self.env["stock.route"].create(
            {
                "name": "PPE route",
                "product_selectable": True,
                "rule_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "PPE rule",
                            "location_src_id": self.location_stock.id,
                            "location_dest_id": location.id,
                            "action": "pull",
                            "picking_type_id": warehouse.int_type_id.id,
                            "procure_method": "make_to_stock",
                            "warehouse_id": warehouse.id,
                        },
                    )
                ],
            }
        )
        lots = self.lot_a | self.lot_b
        for lot in lots:
            self.env["stock.quant"]._update_available_quantity(
                self.product, self.location_stock, 1, lot_id=lot
            )
        request = self._create_request((self.product, True), (self.product, True))
        request.location_id = location
        request.line_ids.product_uom_id = self.product.uom_id
        request.accept_request()
        picking = request.picking_ids
        self.assertEqual(len(picking), 1)
        for line, lot in zip(request.line_ids, lots, strict=True):
            line.move_ids.move_line_ids.unlink()
            line.move_ids.move_line_ids = [
                (
                    0,
                    0,
                    {
                        "product_id": self.product.id,
                        "lot_id": lot.id,
                        "quantity": 1,
                        "picking_id": picking.id,
                        "location_id": self.location_stock.id,
                        "location_dest_id": location.id,
                    },
                )
            ]
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        return request

    def test_lot_recorded_through_picking(self):
        """Full flow, without shortcuts: accept, transfer and sign.

        Two lines of the same product make the picking validate each line more
        than once, which must not be refused by the rules on the lot."""
        request = self._transfer_two_lines()
        lots = self.lot_a | self.lot_b
        self.assertEqual(request.line_ids.mapped("state"), ["valid", "valid"])
        self.assertEqual(request.line_ids.mapped("lot_id"), lots)
        self.assertEqual(
            request.line_ids.mapped("ca_number_snapshot"), ["11111", "22222"]
        )
        request.employee_signature = SIGNATURE
        self.assertTrue(request.signature_date)

    def test_receipt_keeps_lot_name_after_rename(self):
        """The receipt keeps the lot name of the delivery, as it does for the CA."""
        request = self._create_request((self.product, True))
        self._deliver(request.line_ids, self.lot_a)
        self.lot_a.name = "RENAMED"
        html = self._render_receipt(request)
        self.assertIn("RECEIPT-A", html)
        self.assertNotIn("RENAMED", html)

    # Scenario 2: HR officer without Inventory access

    def test_hr_user_without_stock_prints_receipt(self):
        self.assertFalse(self.hr_user.has_group("stock.group_stock_user"))
        request = self._create_request((self.product, True))
        self._deliver(request.line_ids, self.lot_a)
        html = self._render_receipt(request, user=self.hr_user)
        self.assertIn("RECEIPT-A", html)
        self.assertIn("11111", html)

    def test_hr_user_without_stock_signs_request(self):
        request = self._create_request((self.product, True))
        self._deliver(request.line_ids, self.lot_a)
        self._clear_cache()
        request.with_user(self.hr_user).employee_signature = SIGNATURE
        self.assertTrue(request.signature_date)

    def test_hr_user_without_stock_validates_allocation(self):
        line = self._create_request((self.product, True)).line_ids
        self._clear_cache()
        line.with_user(self.hr_user).validate_allocation()
        self.assertEqual(line.state, "valid")

    # Inventory user without HR access

    def test_stock_user_without_hr_changes_lot_of_pending_delivery(self):
        self.assertFalse(self.stock_user.has_group("hr.group_hr_user"))
        request = self._create_request((self.product, True))
        move_line = self._create_move_line(request.line_ids, self.lot_a)
        self._clear_cache()
        move_line.with_user(self.stock_user).lot_id = self.lot_b
        self.assertEqual(move_line.lot_id, self.lot_b)

    def test_stock_user_without_hr_cannot_change_lot_after_signature(self):
        request = self._create_request((self.product, True))
        move_line = self._deliver(request.line_ids, self.lot_a)
        request.employee_signature = SIGNATURE
        self._clear_cache()
        with self.assertRaises(ValidationError):
            move_line.with_user(self.stock_user).lot_id = self.lot_b

    # Scenario 3: PPE is defined by the product, not by the flag of the line

    def test_receipt_lists_ppe_line_without_flag(self):
        request = self._create_request(
            (self.product, True), (self.product_other, False)
        )
        flagged, unflagged = request.line_ids
        self._deliver(flagged, self.lot_a)
        self._deliver(unflagged, self.lot_other)
        html = self._render_receipt(request)
        self.assertIn("RECEIPT-A", html)
        self.assertIn("Protetor Facial", html)
        self.assertIn("RECEIPT-C", html)

    def test_request_with_only_unflagged_ppe_contains_ppe(self):
        """contains_ppe shows the signature tab and the print button."""
        request = self._create_request((self.product, False))
        self.assertTrue(request.contains_ppe)

    def test_receipt_printed_with_only_unflagged_ppe(self):
        request = self._create_request((self.product, False))
        self._deliver(request.line_ids, self.lot_a)
        self.assertIn("RECEIPT-A", self._render_receipt(request))

    def test_line_form_shows_lot_without_flag(self):
        line = self._create_request((self.product, False)).line_ids
        # Form refuses to write on an invisible field.
        with Form(line) as line_form:
            line_form.lot_id = self.lot_a
        self.assertEqual(line.lot_id, self.lot_a)

    def test_receipt_omits_product_that_is_not_ppe(self):
        request = self._create_request(
            (self.product, True), (self.product_common, False)
        )
        self._deliver(request.line_ids[0], self.lot_a)
        html = self._render_receipt(request)
        self.assertIn("Capacete", html)
        self.assertNotIn("Caderno", html)

    def test_request_without_ppe_does_not_contain_ppe(self):
        request = self._create_request((self.product_common, False))
        self.assertFalse(request.contains_ppe)

    # The signed receipt keeps the employee and the date of the signature

    def _create_signed_request(self):
        request = self._create_request((self.product, True))
        self._deliver(request.line_ids, self.lot_a)
        request.employee_signature = SIGNATURE
        return request

    def test_signed_request_refuses_employee_change(self):
        request = self._create_signed_request()
        other = self.env["hr.employee"].create({"name": "Outro Funcionário"})
        with self.assertRaises(ValidationError):
            request.employee_id = other

    def test_signed_request_refuses_clearing_only_signature_date(self):
        """Clearing the date alone would unlock the items of a signed receipt."""
        request = self._create_signed_request()
        with self.assertRaises(ValidationError):
            request.signature_date = False

    def test_replacing_signature_ignores_given_date(self):
        request = self._create_signed_request()
        signature_date = request.signature_date
        request.write({"employee_signature": SIGNATURE, "signature_date": False})
        self.assertEqual(request.signature_date, signature_date)

    def test_employee_can_change_when_signature_is_removed(self):
        request = self._create_signed_request()
        other = self.env["hr.employee"].create({"name": "Outro Funcionário"})
        request.write({"employee_signature": False, "employee_id": other.id})
        self.assertEqual(request.employee_id, other)
        self.assertFalse(request.signature_date)

    # The signed receipt keeps its lines when the product is changed later

    def test_signed_receipt_reprinted_after_product_is_no_longer_ppe(self):
        request = self._create_signed_request()
        self.product.is_ppe = False
        self._clear_cache()
        self.assertTrue(request.contains_ppe)
        self.assertIn("RECEIPT-A", self._render_receipt(request, user=self.hr_user))

    def test_signed_receipt_keeps_product_name_after_rename(self):
        request = self._create_signed_request()
        self.product.name = "Renomeado"
        html = self._render_receipt(request, user=self.hr_user)
        self.assertIn("Capacete", html)
        self.assertNotIn("Renomeado", html)

    def test_unsigned_receipt_follows_product_name(self):
        request = self._create_signed_request()
        request.employee_signature = False
        self.product.name = "Renomeado"
        html = self._render_receipt(request)
        self.assertIn("Renomeado", html)
        self.assertNotIn("Capacete", html)

    def test_signed_request_refuses_indications_change(self):
        request = self._create_signed_request()
        with self.assertRaises(ValidationError):
            request.line_ids.indications = "Outra"

    def test_signed_receipt_omits_product_that_becomes_ppe(self):
        request = self._create_request(
            (self.product, True), (self.product_common, False)
        )
        self._deliver(request.line_ids[0], self.lot_a)
        request.employee_signature = SIGNATURE
        self.product_common.is_ppe = True
        self.assertNotIn("Caderno", self._render_receipt(request))

    def test_request_created_signed_keeps_receipt_lines(self):
        request = self.env["hr.personal.equipment.request"].create(
            {
                "employee_id": self.employee.id,
                "location_id": self.location_customers.id,
                "employee_signature": SIGNATURE,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "lot_id": self.lot_a.id,
                            "state": "valid",
                        },
                    )
                ],
            }
        )
        self.product.is_ppe = False
        self.assertTrue(request.contains_ppe)
        self.assertIn("Capacete", self._render_receipt(request))

    def test_unsigned_request_follows_product(self):
        """Without a signature, the receipt follows the product again."""
        request = self._create_signed_request()
        request.employee_signature = False
        self.product.is_ppe = False
        self.assertFalse(request.contains_ppe)

    # The signature checks the lines as they are after the same save

    def test_signature_refused_with_pending_line_added_in_same_save(self):
        request = self._create_request((self.product, True))
        self._deliver(request.line_ids, self.lot_a)
        with self.assertRaises(ValidationError):
            request.write(
                {
                    "employee_signature": SIGNATURE,
                    "line_ids": [(0, 0, {"product_id": self.product_other.id})],
                }
            )
        self.assertFalse(request.signature_date)
        self.assertEqual(len(request.line_ids), 1)

    def test_signature_refused_with_lot_removed_in_same_save(self):
        request = self._create_request((self.product, True))
        line = request.line_ids
        line.lot_id = self.lot_a
        line.validate_allocation()
        with self.assertRaises(ValidationError):
            request.write(
                {
                    "employee_signature": SIGNATURE,
                    "line_ids": [(1, line.id, {"lot_id": False})],
                }
            )
        self.assertFalse(request.signature_date)

    def test_signature_accepted_with_lot_set_in_same_save(self):
        request = self._create_request((self.product, True))
        line = request.line_ids
        line.validate_allocation()
        request.write(
            {
                "employee_signature": SIGNATURE,
                "line_ids": [(1, line.id, {"lot_id": self.lot_a.id})],
            }
        )
        self.assertTrue(request.signature_date)
        self.assertEqual(line.ca_number_snapshot, "11111")

    def test_signature_accepted_with_pending_line_removed_in_same_save(self):
        request = self._create_request((self.product, True), (self.product_other, True))
        delivered, pending = request.line_ids
        self._deliver(delivered, self.lot_a)
        request.write(
            {"employee_signature": SIGNATURE, "line_ids": [(2, pending.id, 0)]}
        )
        self.assertTrue(request.signature_date)
        self.assertEqual(request.line_ids, delivered)

    # No other path changes the lines of a signed request

    def test_line_cannot_leave_signed_request(self):
        request = self._create_signed_request()
        other = self._create_request((self.product_other, True))
        with self.assertRaises(ValidationError):
            request.line_ids.equipment_request_id = other
        self.assertEqual(len(request.line_ids), 1)

    def test_line_cannot_enter_signed_request(self):
        request = self._create_signed_request()
        other = self._create_request((self.product_other, True))
        with self.assertRaises(ValidationError):
            other.line_ids.equipment_request_id = request
        self.assertEqual(len(request.line_ids), 1)

    def test_line_moves_between_unsigned_requests(self):
        request = self._create_request((self.product, True))
        other = self._create_request((self.product_other, True))
        request.line_ids.equipment_request_id = other
        self.assertEqual(len(other.line_ids), 2)

    def test_signed_request_refuses_line_from_context_default(self):
        request = self._create_signed_request()
        lines = self.env["hr.personal.equipment"].with_context(
            default_equipment_request_id=request.id
        )
        with self.assertRaises(ValidationError):
            lines.create({"product_id": self.product.id})
        self.assertEqual(len(request.line_ids), 1)

    def test_signed_request_cannot_be_cancelled(self):
        request = self._create_signed_request()
        with self.assertRaises(ValidationError):
            request.cancel_request()
        self.assertEqual(request.line_ids.state, "valid")

    def test_request_can_be_cancelled_when_signature_is_removed(self):
        request = self._create_signed_request()
        request.employee_signature = False
        request.cancel_request()
        self.assertEqual(request.state, "cancelled")

    # The stock delivery of a signed request is locked, its other moves are not

    def test_signed_delivery_refuses_stock_quantity_change(self):
        request = self._create_request((self.product, True))
        move_line = self._deliver(request.line_ids, self.lot_a)
        request.employee_signature = SIGNATURE
        with self.assertRaises(ValidationError):
            move_line.quantity = 5
        with self.assertRaises(ValidationError):
            move_line.move_id.quantity = 5
        self.assertEqual(move_line.quantity, 1)

    def test_signed_delivery_refuses_second_lot(self):
        request = self._create_request((self.product, True))
        move = self._deliver(request.line_ids, self.lot_a).move_id
        request.employee_signature = SIGNATURE
        with self.assertRaises(ValidationError):
            self.env["stock.move.line"].create(
                {
                    "move_id": move.id,
                    "product_id": self.product.id,
                    "lot_id": self.lot_b.id,
                    "quantity": 1,
                    "location_id": self.location_stock.id,
                    "location_dest_id": self.location_customers.id,
                }
            )
        self.assertEqual(move.move_line_ids.lot_id, self.lot_a)

    def test_unsigned_delivery_quantity_can_be_corrected(self):
        request = self._create_request((self.product, True))
        move_line = self._deliver(request.line_ids, self.lot_a)
        move_line.quantity = 2
        self.assertEqual(move_line.quantity, 2)

    def _return_delivery(self, request):
        """Return both lines of a request made by _transfer_two_lines."""
        picking = request.picking_ids
        wizard = (
            self.env["stock.return.picking"]
            .with_context(active_id=picking.id, active_model="stock.picking")
            .create({})
        )
        wizard.product_return_moves.quantity = 1
        return_picking = self.env["stock.picking"].browse(
            wizard.action_create_returns()["res_id"]
        )
        for move, lot in zip(
            return_picking.move_ids, self.lot_a | self.lot_b, strict=True
        ):
            move.move_line_ids.lot_id = lot
            move.quantity = 1
        return_picking.move_ids.picked = True
        return_picking.button_validate()
        self.assertEqual(return_picking.state, "done")

    def test_signed_delivery_can_be_returned(self):
        request = self._transfer_two_lines()
        request.employee_signature = SIGNATURE
        self._return_delivery(request)
        self.assertTrue(request.signature_date)
        self.assertEqual(
            request.line_ids.mapped("lot_name_snapshot"), ["RECEIPT-A", "RECEIPT-B"]
        )

    def test_unsigned_delivery_with_expired_ca_can_be_returned(self):
        """An expired CA refuses the delivery, not the return of the PPE."""
        request = self._transfer_two_lines()
        (self.lot_a | self.lot_b).ca_expiration_date = "2020-01-01"
        # One PPE is also past its own expiry date, as set by the cron.
        request.line_ids[1].state = "expired"
        self._return_delivery(request)
        self.assertEqual(
            request.line_ids.mapped("ca_expiration_date_snapshot"),
            [fields.Date.to_date("2099-12-31")] * 2,
        )

    def test_expired_ca_refused_when_stock_delivers_another_lot(self):
        """A line validated by hand is still checked by its stock delivery."""
        line = self._create_request((self.product, True)).line_ids
        line.lot_id = self.lot_a
        line.validate_allocation()
        self.lot_b.ca_expiration_date = "2020-01-01"
        with self.assertRaises(ValidationError):
            self._deliver(line, self.lot_b)
