# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from datetime import date

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestHrRemoteWorkRequest(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=False))
        # Models
        cls.Request = cls.env["hr.remote.work.request"]
        # Instances
        cls.user = new_test_user(cls.env, login="rw_employee", groups="base.group_user")
        cls.other_user = new_test_user(
            cls.env, login="rw_other", groups="base.group_user"
        )
        cls.manager = new_test_user(
            cls.env,
            login="rw_manager",
            groups="hr_remote_work_request.group_remote_work_request_manager",
        )
        cls.employee = cls.env["hr.employee"].create(
            {"name": "Remote Employee", "user_id": cls.user.id}
        )
        cls.other_employee = cls.env["hr.employee"].create(
            {"name": "Other Employee", "user_id": cls.other_user.id}
        )

    @classmethod
    def _create_request(cls, user=None, **kwargs):
        vals = {
            "name": "Plumber at home",
            "date_from": date(2026, 12, 14),
            "date_to": date(2026, 12, 15),
        }
        vals.update(kwargs)
        return cls.Request.with_user(user or cls.user).create(vals)

    def test_create_from_form_defaults_to_own_employee(self):
        with Form(self.Request.with_user(self.user)) as form:
            form.name = "Waiting for a delivery"
            form.date_from = date(2026, 12, 21)
            form.date_to = date(2026, 12, 23)
        request = form.save()
        self.assertEqual(request.employee_id, self.employee)
        self.assertEqual(request.state, "pending")
        self.assertEqual(request.number_of_days, 3)
        self.assertIn(self.user.partner_id, request.message_partner_ids)

    def test_manager_creates_for_employee_subscribes_employee(self):
        request = self._create_request(user=self.manager, employee_id=self.employee.id)
        self.assertIn(self.user.partner_id, request.message_partner_ids)

    def test_approve(self):
        request = self._create_request()
        self.env.cr.precommit.run()
        request.with_user(self.manager).action_approve()
        self.env.cr.precommit.run()
        self.assertEqual(request.state, "approved")
        self.assertEqual(request.decision_user_id, self.manager)
        self.assertTrue(request.decision_date)
        self.assertEqual(request.color, 10)
        message = request.message_ids.filtered(
            lambda m: m.subtype_id
            == self.env.ref("hr_remote_work_request.mt_remote_work_request_approved")
        )
        self.assertTrue(message)

    def test_refuse(self):
        request = self._create_request()
        self.env.cr.precommit.run()
        request.with_user(self.manager).action_refuse()
        self.env.cr.precommit.run()
        self.assertEqual(request.state, "refused")
        self.assertEqual(request.decision_user_id, self.manager)
        self.assertEqual(request.color, 1)
        message = request.message_ids.filtered(
            lambda m: m.subtype_id
            == self.env.ref("hr_remote_work_request.mt_remote_work_request_refused")
        )
        self.assertTrue(message)

    def test_reset_to_pending(self):
        request = self._create_request()
        request.with_user(self.manager).action_refuse()
        request.with_user(self.manager).action_reset_to_pending()
        self.assertEqual(request.state, "pending")
        self.assertFalse(request.decision_user_id)
        self.assertFalse(request.decision_date)

    def test_employee_cannot_decide(self):
        request = self._create_request()
        with self.assertRaises(AccessError):
            request.with_user(self.user).action_approve()
        with self.assertRaises(AccessError):
            request.with_user(self.user).action_refuse()
        with self.assertRaises(AccessError):
            request.with_user(self.user).write({"state": "approved"})
        with self.assertRaises(AccessError):
            self._create_request(state="approved")
        request.with_user(self.manager).action_refuse()
        with self.assertRaises(AccessError):
            request.with_user(self.user).action_reset_to_pending()

    def test_employee_cancels_pending_only(self):
        request = self._create_request()
        request.with_user(self.user).action_cancel()
        self.assertEqual(request.state, "cancelled")
        request = self._create_request()
        request.with_user(self.manager).action_approve()
        with self.assertRaises(UserError):
            request.with_user(self.user).action_cancel()
        request.with_user(self.manager).action_cancel()
        self.assertEqual(request.state, "cancelled")

    def test_employee_cannot_modify_decided_request(self):
        request = self._create_request()
        request.with_user(self.manager).action_approve()
        with self.assertRaises(UserError):
            request.with_user(self.user).write({"name": "Changed"})

    def test_employee_cannot_reassign_request(self):
        request = self._create_request()
        with self.assertRaises(AccessError):
            request.with_user(self.user).write({"employee_id": self.other_employee.id})

    def test_employee_sees_only_own_requests(self):
        own_request = self._create_request()
        other_request = self._create_request(user=self.other_user)
        requests = self.Request.with_user(self.user).search([])
        self.assertIn(own_request, requests)
        self.assertNotIn(other_request, requests)
        with self.assertRaises(AccessError):
            other_request.with_user(self.user).action_cancel()
        with self.assertRaises(AccessError):
            self._create_request(employee_id=self.other_employee.id)
        all_requests = self.Request.with_user(self.manager).search([])
        self.assertIn(own_request, all_requests)
        self.assertIn(other_request, all_requests)

    def test_dates(self):
        with self.assertRaises(ValidationError):
            self._create_request(
                date_from=date(2026, 12, 15), date_to=date(2026, 12, 14)
            )

    def test_overlap(self):
        request = self._create_request()
        with self.assertRaises(ValidationError):
            self._create_request(
                date_from=date(2026, 12, 15), date_to=date(2026, 12, 16)
            )
        self._create_request(user=self.other_user)
        request.with_user(self.manager).action_refuse()
        new_request = self._create_request(
            date_from=date(2026, 12, 15), date_to=date(2026, 12, 16)
        )
        with self.assertRaises(ValidationError):
            request.with_user(self.manager).action_reset_to_pending()
        self.assertEqual(new_request.state, "pending")

    def test_counts(self):
        self._create_request()
        self._create_request(date_from=date(2026, 12, 28), date_to=date(2026, 12, 28))
        self._create_request(user=self.other_user)
        self.assertEqual(self.user.with_user(self.user).remote_work_request_count, 2)
        self.assertEqual(self.employee.remote_work_request_count, 2)
        action = self.employee.action_open_remote_work_requests()
        self.assertEqual(action["domain"], [("employee_id", "=", self.employee.id)])

    def test_menu_visible_to_employees(self):
        menu = self.env.ref("hr_remote_work_request.menu_hr_remote_work_request")
        visible_menu_ids = (
            self.env["ir.ui.menu"].with_user(self.user)._visible_menu_ids()
        )
        self.assertIn(menu.id, visible_menu_ids)
