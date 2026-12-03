# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

STATES = [
    ("pending", "Pending"),
    ("approved", "Approved"),
    ("refused", "Refused"),
    ("cancelled", "Cancelled"),
]
ACTIVE_STATES = ("pending", "approved")
STATE_COLORS = {"pending": 2, "approved": 10, "refused": 1, "cancelled": 0}
DECISION_FIELDS = {"state", "decision_user_id", "decision_date"}


class HrRemoteWorkRequest(models.Model):
    _name = "hr.remote.work.request"
    _description = "Remote Work Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_from desc, id desc"

    name = fields.Char(string="Reason", required=True, tracking=True)
    employee_id = fields.Many2one(
        comodel_name="hr.employee",
        required=True,
        index=True,
        tracking=True,
        default=lambda self: self.env.user.employee_id,
    )
    department_id = fields.Many2one(
        related="employee_id.department_id", store=True, tracking=False
    )
    company_id = fields.Many2one(
        related="employee_id.company_id", store=True, index=True
    )
    date_from = fields.Date(required=True, tracking=True)
    date_to = fields.Date(required=True, tracking=True)
    number_of_days = fields.Integer(
        string="Days", compute="_compute_number_of_days", store=True
    )
    state = fields.Selection(
        selection=STATES,
        default="pending",
        required=True,
        readonly=True,
        copy=False,
        index=True,
        tracking=True,
    )
    decision_user_id = fields.Many2one(
        comodel_name="res.users", string="Decided By", readonly=True, copy=False
    )
    decision_date = fields.Datetime(string="Decided On", readonly=True, copy=False)
    color = fields.Integer(compute="_compute_color")

    @api.depends("date_from", "date_to")
    def _compute_number_of_days(self):
        for request in self:
            if request.date_from and request.date_to:
                request.number_of_days = (request.date_to - request.date_from).days + 1
            else:
                request.number_of_days = 0

    @api.depends("state")
    def _compute_color(self):
        for request in self:
            request.color = STATE_COLORS.get(request.state, 0)

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for request in self:
            if request.date_from > request.date_to:
                raise ValidationError(
                    _("The end date cannot be earlier than the start date.")
                )

    @api.constrains("employee_id", "date_from", "date_to", "state")
    def _check_overlap(self):
        for request in self.filtered(lambda r: r.state in ACTIVE_STATES):
            overlap = self.sudo().search(
                [
                    ("id", "!=", request.id),
                    ("employee_id", "=", request.employee_id.id),
                    ("state", "in", ACTIVE_STATES),
                    ("date_from", "<=", request.date_to),
                    ("date_to", ">=", request.date_from),
                ],
                limit=1,
            )
            if overlap:
                raise ValidationError(
                    _(
                        "%(employee)s already has a remote work request from "
                        "%(date_from)s to %(date_to)s.",
                        employee=request.employee_id.name,
                        date_from=overlap.date_from,
                        date_to=overlap.date_to,
                    )
                )

    def _is_remote_work_manager(self):
        return self.env.su or self.env.user.has_group(
            "hr_remote_work_request.group_remote_work_request_manager"
        )

    def _check_remote_work_manager(self):
        if not self._is_remote_work_manager():
            raise AccessError(
                _("Only remote work managers can perform this operation.")
            )

    def _check_state(self, states):
        if any(request.state not in states for request in self):
            raise UserError(
                _("This action is not allowed in the current state of the request.")
            )

    @api.model_create_multi
    def create(self, vals_list):
        if not self._is_remote_work_manager():
            own_employee_ids = self.env.user.sudo().employee_ids.ids
            for vals in vals_list:
                if (
                    vals.get("state", "pending") != "pending"
                    or (DECISION_FIELDS - {"state"}) & set(vals)
                    or (
                        "employee_id" in vals
                        and vals["employee_id"] not in own_employee_ids
                    )
                ):
                    self._check_remote_work_manager()
        requests = super().create(vals_list)
        for request in requests:
            partner = request.sudo().employee_id.user_id.partner_id
            if partner:
                request.message_subscribe(partner_ids=partner.ids)
        return requests

    def write(self, vals):
        if not self._is_remote_work_manager():
            if (DECISION_FIELDS | {"employee_id"}) & set(vals):
                self._check_remote_work_manager()
            if any(request.state != "pending" for request in self):
                raise UserError(_("Only pending requests can be modified."))
        return super().write(vals)

    def _track_subtype(self, init_values):
        self.ensure_one()
        if "state" in init_values:
            if self.state == "approved":
                return self.env.ref(
                    "hr_remote_work_request.mt_remote_work_request_approved"
                )
            if self.state == "refused":
                return self.env.ref(
                    "hr_remote_work_request.mt_remote_work_request_refused"
                )
        return super()._track_subtype(init_values)

    def action_approve(self):
        self._check_remote_work_manager()
        self._check_state(("pending",))
        self.write(
            {
                "state": "approved",
                "decision_user_id": self.env.uid,
                "decision_date": fields.Datetime.now(),
            }
        )

    def action_refuse(self):
        self._check_remote_work_manager()
        self._check_state(("pending",))
        self.write(
            {
                "state": "refused",
                "decision_user_id": self.env.uid,
                "decision_date": fields.Datetime.now(),
            }
        )

    def action_cancel(self):
        if self._is_remote_work_manager():
            self._check_state(ACTIVE_STATES)
        else:
            self._check_state(("pending",))
        self.sudo().write({"state": "cancelled"})

    def action_reset_to_pending(self):
        self._check_remote_work_manager()
        self._check_state(("refused", "cancelled"))
        self.write(
            {"state": "pending", "decision_user_id": False, "decision_date": False}
        )
