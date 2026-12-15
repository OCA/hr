# Copyright 2026 Heliconia Solutions Pvt. Ltd. (https://www.heliconia.io)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestJobHierarchy(BaseCommon):
    _test_user_groups = ("hr.group_hr_user",)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Job = cls.env["hr.job"]
        cls.ceo = Job.create({"name": "CEO"})
        cls.mgr = Job.create({"name": "Manager", "parent_id": cls.ceo.id})
        cls.staff = Job.create({"name": "Staff", "parent_id": cls.mgr.id})

    def test_no_cycle(self):
        with self.assertRaisesRegex(UserError, "loop"):
            self.ceo.parent_id = self.ceo
        with self.assertRaisesRegex(UserError, "loop"):
            self.ceo.parent_id = self.staff

    def test_children_and_parent_path(self):
        self.assertEqual(self.ceo.child_ids, self.mgr)
        self.assertEqual(self.ceo.child_count, 1)
        self.assertEqual(self.mgr.child_ids, self.staff)
        self.assertTrue(self.staff.parent_path.startswith(f"{self.ceo.id}/"))

    def test_parent_company_constraint(self):
        Company = self.env["res.company"].sudo()
        company_b = Company.create({"name": "Company B"})
        Job = self.env["hr.job"].sudo()
        job_a = Job.create({"name": "Job A", "company_id": self.env.company.id})
        job_b = Job.create({"name": "Job B", "company_id": company_b.id})
        with self.assertRaisesRegex(UserError, "company inconsistencies"):
            job_b.with_env(self.env).parent_id = job_a
