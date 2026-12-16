# Copyright 2026 Heliconia Solutions Pvt. Ltd. (https://www.heliconia.io)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class HrJob(models.Model):
    _inherit = "hr.job"
    _parent_store = True

    parent_id = fields.Many2one(
        "hr.job",
        string="Reports To",
        index=True,
        ondelete="restrict",
        check_company=True,
    )
    parent_path = fields.Char(index=True)
    child_ids = fields.One2many("hr.job", "parent_id", string="Direct Reports")
    child_count = fields.Integer(compute="_compute_child_count")
    hierarchy_color = fields.Integer(compute="_compute_hierarchy_color")

    @api.constrains("parent_id", "company_id")
    def _check_parent_company(self):
        self._check_company(["parent_id"])

    @api.depends("child_ids")
    def _compute_child_count(self):
        for job in self:
            job.child_count = len(job.child_ids)

    @api.depends("department_id.color")
    def _compute_hierarchy_color(self):
        for job in self:
            job.hierarchy_color = job.department_id.color or (
                (job.id % 11) + 1 if job.id else 0
            )

    def action_open_job(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": "hr.job",
            "res_id": self.id,
            "view_mode": "form",
        }

    def action_open_employees(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Employees - %s", self.name),
            "res_model": "hr.employee",
            "view_mode": "kanban,list,form",
            "domain": [("job_id", "=", self.id)],
            "context": {"default_job_id": self.id},
        }
