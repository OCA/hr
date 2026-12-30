# Copyright 2026 Escodoo
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class HrPersonalEquipmentRequest(models.Model):
    _inherit = "hr.personal.equipment.request"

    employee_signature = fields.Binary(
        string="Employee signature",
        attachment=True,
        copy=False,
    )
    signature_date = fields.Datetime(
        string="Signature date and time",
        readonly=True,
        copy=False,
    )

    @api.depends("line_ids.is_ppe_product")
    def _compute_contains_ppe(self):
        # Overrides the check on line.is_ppe, only set by onchange in the UI.
        for rec in self:
            rec.contains_ppe = any(rec.line_ids.mapped("is_ppe_product"))

    def _ppe_br_check_can_sign(self):
        """A request can only be signed when every PPE line is delivered with a lot."""
        for rec in self:
            # line.is_ppe is only set by onchange in the UI, so check the product.
            ppe_lines = rec.line_ids.filtered(lambda line: line.product_id.is_ppe)
            pending = ppe_lines.filtered(
                lambda line: line.state != "valid" or not line.lot_id
            )
            if pending:
                raise ValidationError(
                    _(
                        "The request cannot be signed while these PPE lines are "
                        "not delivered or have no lot: %s",
                        ", ".join(pending.mapped("display_name")),
                    )
                )
            for line in ppe_lines:
                line._ppe_br_check_lot_matches_stock(line.lot_id.id)

    def _ppe_br_sign(self, vals):
        """Check the lines, record their product and store the signature."""
        self._ppe_br_check_can_sign()
        for line in self.line_ids:
            line.write(
                {
                    "is_ppe_signed": line.product_id.is_ppe,
                    "product_name_signed": line.product_id.name,
                }
            )
        # Bypass this model's write(): it refuses a change of the date alone.
        return super().write(vals)

    def _ppe_br_check_signed_vals(self, vals):
        """Keep the employee, the date and the state of a signed request."""
        if "signature_date" in vals and "employee_signature" not in vals:
            raise ValidationError(
                _("The signature date is set by the signature and cannot be changed.")
            )
        # Removing the signature unlocks the request.
        if not vals.get("employee_signature", True):
            return
        for rec in self.filtered("signature_date"):
            if vals.get("state") == "cancelled":
                raise ValidationError(
                    _(
                        "The equipment request %s is already signed. Remove the "
                        "signature before cancelling it.",
                        rec.display_name,
                    )
                )
            if "employee_id" in vals and rec.employee_id.id != vals["employee_id"]:
                raise ValidationError(
                    _(
                        "The equipment request %s is already signed and its "
                        "employee cannot be changed.",
                        rec.display_name,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        # The signature is stored after the lines exist, so the lines of a request
        # created already signed are accepted. The lock only covers later changes.
        vals_list = [dict(vals) for vals in vals_list]
        signatures = []
        for vals in vals_list:
            signatures.append(
                {
                    "employee_signature": vals.pop("employee_signature", False),
                    "signature_date": vals.pop("signature_date", False),
                }
            )
        records = super().create(vals_list)
        for rec, signature in zip(records, signatures, strict=False):
            if not signature["employee_signature"]:
                continue
            rec._ppe_br_sign(
                {
                    "employee_signature": signature["employee_signature"],
                    "signature_date": signature["signature_date"]
                    or fields.Datetime.now(),
                }
            )
        return records

    def write(self, vals):
        self._ppe_br_check_signed_vals(vals)
        if "employee_signature" not in vals:
            return super().write(vals)
        if not vals["employee_signature"]:
            return super().write(dict(vals, signature_date=False))
        # Only a first signature sets the date; replacing the image keeps it.
        vals = {key: val for key, val in vals.items() if key != "signature_date"}
        to_sign = self.filtered(lambda rec: not rec.employee_signature)
        res = super().write(vals)
        # Sign after the write, so the lines changed in the same save are checked.
        to_sign._ppe_br_sign({"signature_date": fields.Datetime.now()})
        return res
