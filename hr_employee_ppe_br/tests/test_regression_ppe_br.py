# Copyright 2026 Escodoo
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import base64

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

SIGNATURE = base64.b64encode(b"fake-signature-image")
SIGNATURE_2 = base64.b64encode(b"another-signature-image")


@tagged("post_install", "-at_install")
class TestHrEmployeePpeBrRegression(TransactionCase):
    """Regression tests for bugs found while implementing the module."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product_ppe = cls.env["product.template"].create(
            {
                "name": "Óculos de Proteção",
                "type": "consu",
                "is_ppe": True,
                "is_storable": True,
                "tracking": "lot",
            }
        )
        cls.product_ppe = cls.product_ppe.product_variant_id
        cls.product_common = cls.env["product.template"].create(
            {
                "name": "Caneta",
                "type": "consu",
                "is_ppe": False,
                "is_storable": True,
                "tracking": "lot",
            }
        )
        cls.product_common = cls.product_common.product_variant_id
        cls.employee = cls.env["hr.employee"].create({"name": "Regressão"})
        cls.location_stock = cls.env.ref("stock.stock_location_stock")

    def _make_request(self, product, is_ppe_flag):
        return self.env["hr.personal.equipment.request"].create(
            {
                "employee_id": self.employee.id,
                "location_id": self.location_stock.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "employee_id": self.employee.id,
                            "quantity": 1,
                            # The UI sets is_ppe through onchange; RPC does not.
                            "is_ppe": is_ppe_flag,
                        },
                    )
                ],
            }
        )

    def _make_lot(self, product, name, ca_expiration_date):
        return self.env["stock.lot"].create(
            {
                "name": name,
                "product_id": product.id,
                "ca_number": "77777",
                "ca_expiration_date": ca_expiration_date,
            }
        )

    def test_signature_checks_product_not_line_flag(self):
        """A PPE line created without the UI flag must still block the signature.

        Before the fix, the check read line.is_ppe, which is only set by the
        onchange in the UI, so a request created by RPC could be signed without
        any delivery.
        """
        request = self._make_request(self.product_ppe, is_ppe_flag=False)
        self.assertFalse(request.line_ids.is_ppe)
        with self.assertRaises(ValidationError):
            request.employee_signature = SIGNATURE

    def test_non_ppe_line_does_not_need_ca(self):
        """A product that is not PPE is delivered without any CA check."""
        request = self._make_request(self.product_common, is_ppe_flag=False)
        lot = self._make_lot(self.product_common, "PEN-EXPIRED", "2020-01-01")
        line = request.line_ids
        line.lot_id = lot
        line.validate_allocation()
        self.assertFalse(line.ca_number_snapshot)

    def test_replacing_signature_keeps_first_signature_date(self):
        """Replacing the image must not move the date of the first signature."""
        request = self._make_request(self.product_ppe, is_ppe_flag=True)
        lot = self._make_lot(self.product_ppe, "GLASSES-VALID", "2099-12-31")
        line = request.line_ids
        line.lot_id = lot
        line.validate_allocation()
        request.employee_signature = SIGNATURE
        first_date = request.signature_date
        self.assertTrue(first_date)
        request.employee_signature = SIGNATURE_2
        self.assertEqual(request.signature_date, first_date)

    def test_snapshot_survives_ca_change_on_lot(self):
        """The receipt must keep the CA that was valid at delivery."""
        request = self._make_request(self.product_ppe, is_ppe_flag=True)
        lot = self._make_lot(self.product_ppe, "GLASSES-SNAP", "2099-12-31")
        line = request.line_ids
        line.lot_id = lot
        line.validate_allocation()
        lot.write({"ca_number": "NEW-CA", "ca_expiration_date": "2100-01-01"})
        self.assertEqual(line.ca_number_snapshot, "77777")
        self.assertEqual(str(line.ca_expiration_date_snapshot), "2099-12-31")

    def test_signed_request_refuses_new_line(self):
        """Adding an item to a signed request is refused, even through create."""
        request = self._make_request(self.product_ppe, is_ppe_flag=True)
        lot = self._make_lot(self.product_ppe, "GLASSES-NEW", "2099-12-31")
        line = request.line_ids
        line.lot_id = lot
        line.validate_allocation()
        request.employee_signature = SIGNATURE
        with self.assertRaises(ValidationError):
            self.env["hr.personal.equipment"].create(
                {
                    "product_id": self.product_ppe.id,
                    "employee_id": self.employee.id,
                    "equipment_request_id": request.id,
                    "quantity": 1,
                }
            )
