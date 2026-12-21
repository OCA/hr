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
            rec._ppe_br_check_can_sign()
            # Bypass this model's write(): the signature is set once, here.
            super(HrPersonalEquipmentRequest, rec).write(
                {
                    "employee_signature": signature["employee_signature"],
                    "signature_date": signature["signature_date"]
                    or fields.Datetime.now(),
                }
            )
        return records

    def write(self, vals):
        if "employee_signature" not in vals:
            return super().write(vals)
        if not vals["employee_signature"]:
            return super().write(dict(vals, signature_date=False))
        # Only a first signature sets the date; replacing the image keeps it.
        to_sign = self.filtered(lambda rec: not rec.employee_signature)
        to_sign._ppe_br_check_can_sign()
        res = super().write(vals)
        to_sign.signature_date = fields.Datetime.now()
        return res
