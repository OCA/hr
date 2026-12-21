# Copyright 2026 Escodoo
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, api, models
from odoo.exceptions import ValidationError


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    def _ppe_br_changes_delivery(self, vals):
        """Return whether vals change the lot or the quantity delivered."""
        self.ensure_one()
        # Choosing a quant also sets the lot.
        return bool(vals.get("quant_id")) or any(
            name in vals
            and vals[name] != self._fields[name].convert_to_write(self[name], self)
            for name in ("lot_id", "quantity", "product_uom_id")
        )

    def _ppe_br_check_not_signed(self):
        """Refuse to change a done delivery whose request is signed.

        The stock would diverge from the signed receipt. Moves not done yet, such
        as the return of the PPE, stay free.
        """
        # Inventory users may have no access to the requests of other employees.
        for move in self.sudo().move_id:
            request = move.personal_equipment_id.equipment_request_id
            if move.state == "done" and request.signature_date:
                raise ValidationError(
                    _(
                        "The equipment request of this delivery is already signed by "
                        "the employee; its lot and quantity cannot be changed in stock."
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._ppe_br_check_not_signed()
        return records

    def write(self, vals):
        self.filtered(
            lambda ml: ml._ppe_br_changes_delivery(vals)
        )._ppe_br_check_not_signed()
        return super().write(vals)
