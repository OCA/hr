# Copyright 2026 Tecnativa - Víctor Martínez
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import models


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    def _can_return_content(self, field_name=None, access_token=None):
        # Read the fields with sudo, like the core implementation: users without
        # read access on ir.attachment (e.g. the public user serving website
        # images) must reach super(), which allows public attachments.
        attachment_sudo = self.sudo().with_context(prefetch_fields=False)
        if (
            attachment_sudo.res_model == "hr.employee"
            and attachment_sudo.res_id
            and attachment_sudo.res_id in self.env.user.sudo().employee_ids.ids
        ):
            return True
        return super()._can_return_content(field_name, access_token)
