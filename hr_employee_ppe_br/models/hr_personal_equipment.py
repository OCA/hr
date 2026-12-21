# Copyright 2026 Escodoo
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# Fields that define what was delivered and printed. They are locked once the request
# is signed by the employee.
LOCKED_FIELDS = {
    "equipment_request_id",
    "product_id",
    "quantity",
    "lot_id",
    "lot_name_snapshot",
    "ca_number_snapshot",
    "ca_expiration_date_snapshot",
    "is_ppe_signed",
    "product_name_signed",
    "indications",
}


class HrPersonalEquipment(models.Model):
    _inherit = "hr.personal.equipment"

    lot_id = fields.Many2one(
        comodel_name="stock.lot",
        string="Lot",
        domain="[('product_id', '=', product_id)]",
        copy=False,
    )
    # The receipt prints this name: HR users may have no access to stock.lot.
    lot_name_snapshot = fields.Char(
        string="Lot at delivery",
        readonly=True,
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

    # Set by the signature, so a later change of the product keeps the receipt.
    product_name_signed = fields.Char(
        string="Product name at signature",
        readonly=True,
        copy=False,
    )
    is_ppe_signed = fields.Boolean(
        string="PPE at signature",
        readonly=True,
        copy=False,
    )
    # line.is_ppe is only set by onchange in the UI, so the views use the product.
    is_ppe_product = fields.Boolean(
        string="Product is PPE",
        compute="_compute_is_ppe_product",
    )
    is_request_signed = fields.Boolean(
        string="Request signed",
        compute="_compute_is_request_signed",
    )

    @api.depends("equipment_request_id.signature_date")
    def _compute_is_request_signed(self):
        for rec in self:
            rec.is_request_signed = bool(rec.equipment_request_id.signature_date)

    @api.depends(
        "product_id.is_ppe", "is_ppe_signed", "equipment_request_id.signature_date"
    )
    def _compute_is_ppe_product(self):
        for rec in self:
            if rec.equipment_request_id.signature_date:
                rec.is_ppe_product = rec.is_ppe_signed
            else:
                rec.is_ppe_product = rec.product_id.is_ppe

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
        # HR users may have no access to stock.
        moves = self.sudo().move_ids.filtered(lambda m: m.state == "done")
        lots = moves.move_line_ids.lot_id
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
            # The return of a PPE validates its line again: keep what was recorded
            # at delivery, and accept the return of a PPE whose CA has expired.
            recorded = rec.is_request_signed or rec.state in ("valid", "expired")
            lot = rec._ppe_br_lot_from_moves()
            if lot and lot != rec.lot_id:
                rec.lot_id = lot
                recorded = False
            if rec.lot_id and not recorded:
                rec._ppe_br_record_lot()
        return super().validate_allocation()

    def _ppe_br_record_lot(self):
        """Copy the lot name and its CA to the line, refusing an expired CA."""
        for rec in self:
            lot = rec.lot_id.sudo()
            if lot.is_ca_expired:
                raise ValidationError(
                    _(
                        "The CA of lot %(lot)s expired on %(date)s. "
                        "The PPE cannot be delivered with an expired CA.",
                        lot=lot.name,
                        date=lot.ca_expiration_date,
                    )
                )
            rec.write(
                {
                    "lot_name_snapshot": lot.name,
                    "ca_number_snapshot": lot.ca_number,
                    "ca_expiration_date_snapshot": lot.ca_expiration_date,
                }
            )

    def _ppe_br_check_lot_matches_stock(self, lot_id):
        """Refuse a lot other than the one delivered by the stock moves."""
        for rec in self:
            delivered = rec._ppe_br_lot_from_moves()
            if delivered and delivered.id != lot_id:
                raise ValidationError(
                    _(
                        "The PPE %(product)s was delivered in stock with lot "
                        "%(lot)s. The lot of the line must be the same.",
                        product=rec.product_id.display_name,
                        lot=delivered.name,
                    )
                )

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
        changed = self.browse()
        if "lot_id" in vals:
            changed = self.filtered(
                lambda line: line.product_id.is_ppe
                and line.lot_id.id != (vals["lot_id"] or False)
            )
            changed._ppe_br_check_lot_matches_stock(vals["lot_id"])
        res = super().write(vals)
        if "equipment_request_id" in vals:
            # The line may have been moved to a request already signed.
            self._ppe_br_check_not_signed()
        # Keep the recorded CA in line with the lot of an item already delivered.
        changed.filtered(lambda line: line.state == "valid")._ppe_br_record_lot()
        return res

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        # Checked on the records: the request may come from a context default.
        records._ppe_br_check_not_signed()
        return records

    def unlink(self):
        self._ppe_br_check_not_signed()
        return super().unlink()
