# Copyright (C) 2017-Today: Odoo Community Association (OCA)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class HrEmployeeLanguage(models.Model):
    _name = "hr.employee.language"
    _description = "HR Employee Language"

    def _get_selection(self):
        """
        generate language selection from available on db
        """
        selection = []
        for lang in self.env["res.lang"].with_context(active_test=False).search([]):
            selection.append((lang.code, lang.name))
        return selection

    name = fields.Selection(_get_selection, string="Language", required=True)
    description = fields.Char()
    employee_id = fields.Many2one("hr.employee", string="Employee", required=True)
    can_read = fields.Boolean(string="Read", default=True)
    can_write = fields.Boolean(string="Write", default=True)
    can_speak = fields.Boolean(string="Speak", default=True)
    can_listen = fields.Boolean(string="Listen", default=True)

    def _compute_display_name(self):
        """
        redefine record display_name to show languages name instead languages code
        """
        res = super()._compute_display_name()
        names = {
            lang.code: lang.name
            for lang in self.env["res.lang"]
            .with_context(active_test=False)
            .search([("code", "in", self.mapped("name"))])
        }
        for record in self:
            if names.get(record.name):
                record.display_name = names[record.name]
        return res
