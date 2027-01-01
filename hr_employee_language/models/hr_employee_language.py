# Copyright (C) 2017-Today: Odoo Community Association (OCA)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models


class HrEmployeeLanguage(models.Model):
    _name = "hr.employee.language"
    _description = "HR Employee Language"

    @api.model
    def _get_selection(self):
        """Generate language selection from available languages in DB."""
        # res.lang only holds a few hundred records
        Lang = self.env["res.lang"].with_context(active_test=False)
        langs = Lang.search([])  # pylint: disable=no-search-all
        return [(lang.code, lang.name) for lang in langs]

    name = fields.Selection(_get_selection, string="Language", required=True)
    description = fields.Char()
    employee_id = fields.Many2one("hr.employee", required=True)
    can_read = fields.Boolean(string="Read", default=True)
    can_write = fields.Boolean(string="Write", default=True)
    can_speak = fields.Boolean(string="Speak", default=True)
    can_listen = fields.Boolean(string="Listen", default=True)
