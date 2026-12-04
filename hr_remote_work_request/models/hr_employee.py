# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    remote_work_request_ids = fields.One2many(
        comodel_name="hr.remote.work.request", inverse_name="employee_id"
    )
    remote_work_request_count = fields.Integer(
        compute="_compute_remote_work_request_count"
    )

    def _compute_remote_work_request_count(self):
        data = self.env["hr.remote.work.request"]._read_group(
            [("employee_id", "in", self.ids)], ["employee_id"], ["__count"]
        )
        counts = {employee.id: count for employee, count in data}
        for employee in self:
            employee.remote_work_request_count = counts.get(employee.id, 0)

    def action_open_remote_work_requests(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "hr_remote_work_request.action_hr_remote_work_request_my"
        )
        action["domain"] = [("employee_id", "=", self.id)]
        action["context"] = {"default_employee_id": self.id}
        return action
