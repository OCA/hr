# Copyright 2026 Escodoo
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, models
from odoo.exceptions import ValidationError


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    def write(self, vals):
        # The signed receipt records the lot delivered. Changing the lot of the
        # stock move line afterwards would make the stock diverge from the signed
        # receipt, so it is refused the same way as the line lot itself.
        if "lot_id" in vals:
            signed = self.filtered(
                lambda ml: (
                    ml.move_id.personal_equipment_id.equipment_request_id.signature_date
                )
            )
            if signed:
                raise ValidationError(
                    _(
                        "The equipment request of this delivery is already signed by "
                        "the employee; its lot cannot be changed in stock."
                    )
                )
        return super().write(vals)
