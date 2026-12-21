# Copyright 2026 Escodoo
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# Fields that define what was delivered. They are locked once the request
# is signed by the employee.
LOCKED_FIELDS = {
    "product_id",
    "quantity",
    "lot_id",
    "ca_number_snapshot",
    "ca_expiration_date_snapshot",
}


class HrPersonalEquipment(models.Model):
    _inherit = "hr.personal.equipment"

    lot_id = fields.Many2one(
        comodel_name="stock.lot",
        string="Lot",
        domain="[('product_id', '=', product_id)]",
        copy=False,
    )
    ca_number_snapshot = fields.Char(
        string="CA at delivery",
        readonly=True,
        store=True,
        copy=False,
    )
    ca_expiration_date_snapshot = fields.Date(
        string="CA expiration at delivery",
        readonly=True,
        store=True,
        copy=False,
    )

    is_request_signed = fields.Boolean(
        string="Request signed",
        compute="_compute_is_request_signed",
    )

    @api.depends("equipment_request_id.signature_date")
    def _compute_is_request_signed(self):
        for rec in self:
            rec.is_request_signed = bool(rec.equipment_request_id.signature_date)

    @api.onchange("lot_id")
    def _onchange_lot_id_ca(self):
        if not self.lot_id:
            return
        self.ca_number_snapshot = self.lot_id.ca_number
        self.ca_expiration_date_snapshot = self.lot_id.ca_expiration_date
        if self.lot_id.is_ca_expired:
            return {
                "warning": {
                    "title": _("CA expired"),
                    "message": _(
                        "The CA of lot %(lot)s expired on %(date)s.",
                        lot=self.lot_id.name,
                        date=self.lot_id.ca_expiration_date,
                    ),
                }
            }

    def _ppe_br_lot_from_moves(self):
        """Return the single lot delivered by the stock moves of this line.

        Raises a ValidationError when the line was delivered with more than
        one lot, because a single CA cannot be guaranteed in that case.
        """
        self.ensure_one()
        lots = self.move_ids.filtered(lambda m: m.state == "done").move_line_ids.lot_id
        if len(lots) > 1:
            raise ValidationError(
                _(
                    "The PPE %(product)s was delivered with more than one lot "
                    "(%(lots)s). Split the delivery by lot so each CA can be recorded.",
                    product=self.product_id.display_name,
                    lots=", ".join(lots.mapped("name")),
                )
            )
        return lots

    def validate_allocation(self):
        for rec in self:
            if not rec.product_id.is_ppe:
                continue
            lot = rec._ppe_br_lot_from_moves()
            if lot:
                rec.lot_id = lot
            if not rec.lot_id:
                continue
            if rec.lot_id.is_ca_expired:
                raise ValidationError(
                    _(
                        "The CA of lot %(lot)s expired on %(date)s. "
                        "The PPE cannot be delivered with an expired CA.",
                        lot=rec.lot_id.name,
                        date=rec.lot_id.ca_expiration_date,
                    )
                )
            rec.ca_number_snapshot = rec.lot_id.ca_number
            rec.ca_expiration_date_snapshot = rec.lot_id.ca_expiration_date
        return super().validate_allocation()

    def _ppe_br_check_not_signed(self, fields_changed=None):
        """Block changes to delivered items when the request is signed."""
        for rec in self:
            request = rec.equipment_request_id
            if not request or not request.signature_date:
                continue
            if fields_changed is None or LOCKED_FIELDS & set(fields_changed):
                raise ValidationError(
                    _(
                        "The equipment request %s is already signed by the "
                        "employee and its delivered items cannot be changed.",
                        request.display_name,
                    )
                )

    def write(self, vals):
        self._ppe_br_check_not_signed(fields_changed=vals.keys())
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            request = self.env["hr.personal.equipment.request"].browse(
                vals.get("equipment_request_id")
            )
            if request.signature_date:
                raise ValidationError(
                    _(
                        "The equipment request %s is already signed by the "
                        "employee and no item can be added to it.",
                        request.display_name,
                    )
                )
        return super().create(vals_list)

    def unlink(self):
        self._ppe_br_check_not_signed()
        return super().unlink()
