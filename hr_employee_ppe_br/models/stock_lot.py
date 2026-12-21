# Copyright 2026 Escodoo
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class StockLot(models.Model):
    _inherit = "stock.lot"

    ca_number = fields.Char(string="CA number")
    ca_expiration_date = fields.Date(string="CA expiration date")
    ca_document = fields.Binary(
        string="CA certificate (PDF or image)",
        attachment=True,
    )
    ca_document_filename = fields.Char(string="CA certificate filename")
    is_ca_expired = fields.Boolean(
        string="CA expired",
        compute="_compute_is_ca_expired",
    )

    @api.depends("ca_expiration_date")
    def _compute_is_ca_expired(self):
        today = fields.Date.context_today(self)
        for lot in self:
            lot.is_ca_expired = bool(
                lot.ca_expiration_date and lot.ca_expiration_date < today
            )
