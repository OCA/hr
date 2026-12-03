# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    remote_work_request_count = fields.Integer(
        compute="_compute_remote_work_request_count"
    )

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ["remote_work_request_count"]

    def _compute_remote_work_request_count(self):
        data = self.env["hr.remote.work.request"]._read_group(
            [("employee_id.user_id", "in", self.ids)], ["employee_id"], ["__count"]
        )
        counts = {}
        for employee, count in data:
            user_id = employee.sudo().user_id.id
            counts[user_id] = counts.get(user_id, 0) + count
        for user in self:
            user.remote_work_request_count = counts.get(user.id, 0)
