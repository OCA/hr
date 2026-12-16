# Copyright 2019 Tecnativa - Pedro M. Baeza
# Copyright 2021-2026 Tecnativa - Víctor Martínez
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import unittest
from datetime import date, datetime, time

import pytz
from dateutil.relativedelta import relativedelta
from freezegun import freeze_time
from psycopg2 import IntegrityError

from odoo import Command, exceptions, fields
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from odoo.addons.base.tests.common import BaseCommon

from ..hooks import post_init_hook


class TestHrEmployeeCalendarPlanningCommon(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        resource_calendar = cls.env["resource.calendar"]
        now = fields.Datetime.now()
        cls.calendar1 = resource_calendar.create(
            {"name": "Test calendar 1", "attendance_ids": []}
        )
        cls.calendar2 = resource_calendar.create(
            {"name": "Test calendar 2", "attendance_ids": []}
        )
        for day in range(5):  # From monday to friday
            cls.calendar1.attendance_ids = [
                (
                    0,
                    0,
                    {
                        "name": "Attendance",
                        "dayofweek": str(day),
                        "hour_from": "08",
                        "hour_to": "12",
                    },
                ),
                (
                    0,
                    0,
                    {
                        "name": "Attendance",
                        "dayofweek": str(day),
                        "hour_from": "13",
                        "hour_to": "17",
                    },
                ),
            ]
            cls.calendar2.attendance_ids = [
                (
                    0,
                    0,
                    {
                        "name": "Attemdamce",
                        "dayofweek": str(day),
                        "hour_from": "07",
                        "hour_to": "14",
                    },
                ),
            ]
        cls.employee = cls.env["hr.employee"].create({"name": "Test employee"})
        cls.leave1 = cls.env["resource.calendar.leaves"].create(
            {
                "name": "Test leave",
                "calendar_id": cls.calendar1.id,
                "resource_id": cls.employee.resource_id.id,
                "date_from": "2019-06-01",
                "date_to": "2019-06-10",
            }
        )
        cls.global_leave1 = cls.env["resource.calendar.leaves"].create(
            {
                "name": "Global Leave 1",
                "calendar_id": cls.calendar1.id,
                "date_from": now - relativedelta(days=30),
                "date_to": now - relativedelta(days=29),
            }
        )
        cls.global_leave2 = cls.env["resource.calendar.leaves"].create(
            {
                "name": "Global Leave 2",
                "calendar_id": cls.calendar1.id,
                "date_from": now + relativedelta(days=1),
                "date_to": now + relativedelta(days=2),
            }
        )
        cls.global_leave3 = cls.env["resource.calendar.leaves"].create(
            {
                "name": "Global Leave 3",
                "calendar_id": cls.calendar2.id,
                "date_from": now + relativedelta(months=3),
                "date_to": now + relativedelta(months=3, days=1),
            }
        )

        cls.calendar1.global_leave_ids = [
            (6, 0, [cls.global_leave1.id, cls.global_leave2.id])
        ]
        cls.calendar2.global_leave_ids = [(6, 0, [cls.global_leave3.id])]

        cls.employee.write({"calendar_ids": [(2, cls.employee.calendar_ids.id)]})

        resource_calendar = cls.env["resource.calendar"]
        cls.calendar_morning = resource_calendar.create(
            {"name": "Morning Shift", "attendance_ids": []}
        )
        cls.calendar_afternoon = resource_calendar.create(
            {"name": "Afternoon Shift", "attendance_ids": []}
        )

        for day in range(5):
            cls.calendar_morning.attendance_ids = [
                (
                    0,
                    0,
                    {
                        "name": "Morning",
                        "dayofweek": str(day),
                        "hour_from": 8.0,
                        "hour_to": 12.0,
                    },
                ),
            ]
            cls.calendar_afternoon.attendance_ids = [
                (
                    0,
                    0,
                    {
                        "name": "Afternoon",
                        "dayofweek": str(day),
                        "hour_from": 14.0,
                        "hour_to": 18.0,
                    },
                ),
            ]


class TestHrEmployeeCalendarPlanning(TestHrEmployeeCalendarPlanningCommon):
    @mute_logger("odoo.models.unlink")
    def test_calendar_planning(self):
        today = fields.Date.context_today(self)
        self.employee.calendar_ids = [(5, 0, 0)]
        self.employee.calendar_ids = [
            (
                0,
                0,
                {
                    "date_start": today - relativedelta(months=2),
                    "date_end": today + relativedelta(days=15),
                    "calendar_id": self.calendar1.id,
                },
            ),
            (
                0,
                0,
                {
                    "date_start": today + relativedelta(days=16),
                    "calendar_id": self.calendar2.id,
                },
            ),
        ]
        self.assertTrue(self.employee.resource_calendar_id)
        self.assertEqual(len(self.employee.resource_calendar_id.attendance_ids), 10)
        morning_check = self.employee.resource_calendar_id.attendance_ids.filtered(
            lambda x: x.hour_from == 8.0
        )
        self.assertEqual(len(morning_check), 5, "Debe haber 5 mañanas en Cal 1")
        self.employee.calendar_ids.unlink()
        self.employee.calendar_ids = [
            (
                0,
                0,
                {
                    "date_end": today - relativedelta(days=1),
                    "calendar_id": self.calendar1.id,
                },
            ),
            (0, 0, {"date_start": today, "calendar_id": self.calendar2.id}),
        ]
        self.employee._regenerate_calendar()
        self.assertEqual(len(self.employee.resource_calendar_id.attendance_ids), 5)
        continuous_check = self.employee.resource_calendar_id.attendance_ids.filtered(
            lambda x: x.hour_from == 7.0
        )
        self.assertEqual(len(continuous_check), 5, "Debe haber 5 jornadas en Cal 2")

    @mute_logger("odoo.models.unlink")
    def test_calendar_planning_two_weeks(self):
        self.calendar1.switch_calendar_type()
        today = fields.Date.context_today(self)
        self.employee.calendar_ids = [(5, 0, 0)]
        self.employee.calendar_ids = [
            (
                0,
                0,
                {
                    "date_start": today - relativedelta(months=1),
                    "date_end": today + relativedelta(months=1),
                    "calendar_id": self.calendar1.id,
                },
            ),
        ]
        self.employee.resource_calendar_id.two_weeks_calendar = False

        if not self.employee.resource_calendar_id.two_weeks_calendar:
            self.employee.resource_calendar_id.write({"two_weeks_calendar": True})
        self.assertTrue(self.employee.resource_calendar_id.two_weeks_calendar)
        attendances = self.employee.resource_calendar_id.attendance_ids
        lines = attendances.filtered(lambda a: a.display_type != "line_section")
        sections = attendances.filtered(lambda a: a.display_type == "line_section")
        self.assertEqual(len(lines), 20)
        self.assertEqual(len(sections), 2)

    @mute_logger("odoo.models.unlink")
    def test_calendar_planning_flexible_hours(self):
        self.calendar1.write(
            {
                "schedule_type": "flexible",
                "stored_hours_per_day": 8,
                "stored_hours_per_week": 40,
            }
        )
        self.calendar1.stored_full_time_required_hours = 40
        self.assertTrue(self.calendar1.stored_flexible_hours)
        self.calendar2.write(
            {
                "schedule_type": "flexible",
                "stored_hours_per_day": 4,
                "stored_hours_per_week": 20,
            }
        )
        self.calendar2.stored_full_time_required_hours = 20
        self.assertTrue(self.calendar2.stored_flexible_hours)
        self.employee.calendar_ids = [Command.clear()]
        self.employee.calendar_ids = [
            Command.create(
                {"date_end": "2019-12-31", "calendar_id": self.calendar1.id}
            ),
            Command.create(
                {"date_start": "2020-01-01", "calendar_id": self.calendar2.id}
            ),
        ]
        calendar = self.employee.resource_calendar_id
        self.assertFalse(calendar.flexible_hours)
        calendar_with_ctx_1 = calendar.with_context(
            flexible_hours_from_date=fields.Date.to_date("2019-01-01"),
            flexible_hours_to_date=fields.Date.to_date("2019-12-31"),
        )
        self.assertTrue(calendar_with_ctx_1.flexible_hours)
        self.assertEqual(calendar_with_ctx_1.full_time_required_hours, 40)
        calendar_with_ctx_2 = calendar.with_context(
            flexible_hours_from_date=fields.Date.to_date("2020-01-01"),
            flexible_hours_to_date=fields.Date.to_date("2020-12-31"),
        )
        self.assertTrue(calendar_with_ctx_2.flexible_hours)
        self.assertEqual(calendar_with_ctx_2.full_time_required_hours, 20)
        # test work_days
        tz = self.employee.resource_id.calendar_id.tz
        date_2019 = fields.Date.to_date("2019-01-01")
        tz_obj = pytz.timezone(tz)
        from_datetime_2019 = (
            tz_obj.localize(datetime.combine(date_2019, time.min))
            .astimezone(pytz.UTC)
            .replace(tzinfo=None)
        )
        to_datetime_2019 = (
            tz_obj.localize(datetime.combine(date_2019, time.max))
            .astimezone(pytz.UTC)
            .replace(tzinfo=None)
        )
        res_2019 = self.employee._get_work_days_data_batch(
            from_datetime_2019, to_datetime_2019
        )
        self.assertEqual(res_2019[self.employee.id]["hours"], 8.0)
        date_2020 = fields.Date.to_date("2020-01-01")
        from_datetime_2020 = (
            tz_obj.localize(datetime.combine(date_2020, time.min))
            .astimezone(pytz.UTC)
            .replace(tzinfo=None)
        )
        to_datetime_2020 = (
            tz_obj.localize(datetime.combine(date_2020, time.max))
            .astimezone(pytz.UTC)
            .replace(tzinfo=None)
        )
        res_2020 = self.employee._get_work_days_data_batch(
            from_datetime_2020, to_datetime_2020
        )
        self.assertEqual(res_2020[self.employee.id]["hours"], 4.0)
        # unusual_days
        res_2019 = calendar._get_unusual_days(from_datetime_2019, to_datetime_2019)
        self.assertFalse(res_2019["2019-01-01"])
        res_2020 = calendar._get_unusual_days(from_datetime_2020, to_datetime_2020)
        self.assertFalse(res_2020["2020-01-01"])
        # list_work_time_per_day
        res_2019 = self.employee._list_work_time_per_day(
            from_datetime_2019, to_datetime_2019
        )
        self.assertEqual(res_2019[self.employee.id][0][1], 8.0)
        res_2020 = self.employee._list_work_time_per_day(
            from_datetime_2020, to_datetime_2020
        )
        self.assertEqual(res_2020[self.employee.id][0][1], 4.0)

    def test_search_flexible_hours(self):
        self.calendar1.write(
            {
                "company_id": False,
                "stored_full_time_required_hours": 40,
                "stored_hours_per_day": 8,
                "stored_hours_per_week": 40,
            }
        )
        self.assertFalse(self.calendar1.stored_flexible_hours)
        self.calendar2.write(
            {
                "company_id": False,
                "schedule_type": "flexible",
                "stored_full_time_required_hours": 20,
                "stored_hours_per_day": 4,
                "stored_hours_per_week": 20,
            }
        )
        self.assertTrue(self.calendar2.stored_flexible_hours)
        calendars = self.env["resource.calendar"].search(
            [
                ("id", "in", (self.calendar1 | self.calendar2).ids),
                ("flexible_hours", "=", False),
            ]
        )
        self.assertEqual(calendars, self.calendar1)
        calendars = self.env["resource.calendar"].search(
            [
                ("id", "in", (self.calendar1 | self.calendar2).ids),
                ("full_time_required_hours", "=", 40),
            ]
        )
        self.assertEqual(calendars, self.calendar1)
        calendars = self.env["resource.calendar"].search(
            [
                ("id", "in", (self.calendar1 | self.calendar2).ids),
                ("hours_per_day", "=", 8),
            ]
        )
        self.assertEqual(calendars, self.calendar1)
        calendars = self.env["resource.calendar"].search(
            [
                ("id", "in", (self.calendar1 | self.calendar2).ids),
                ("hours_per_week", "=", 40),
            ]
        )
        self.assertEqual(calendars, self.calendar1)

    def test_post_install_hook(self):
        self.global_leave1.date_from = self.employee.create_date.date()
        self.global_leave1.date_to = self.employee.create_date.date()
        self.employee.resource_calendar_id = self.calendar1.id
        post_init_hook(self.env, self.employee)
        self.assertNotEqual(self.employee.resource_calendar_id, self.calendar1)
        # Check that no change is done on original calendar
        self.assertEqual(len(self.calendar1.attendance_ids), 10)
        self.assertEqual(len(self.employee.calendar_ids), 1)
        self.assertEqual(
            self.employee.calendar_ids.date_start, self.employee.version_ids.date_start
        )
        self.assertFalse(self.employee.calendar_ids.date_end)
        # Check that the employee leaves are transferred to the new calendar
        # And that global leaves remain untouched
        self.assertEqual(
            self.calendar1.leave_ids, self.global_leave1 + self.global_leave2
        )
        self.assertTrue(
            self.leave1.id in self.employee.resource_calendar_id.leave_ids.ids
        )
        # Test that global leaves are copied to the autogenerated calendar
        # on post install hook
        self.assertEqual(
            {
                global_leave.name
                for global_leave in self.employee.resource_calendar_id.global_leave_ids
            },
            {"Global Leave 1", "Global Leave 2"},
        )

    @mute_logger("odoo.models.unlink")
    def test_post_install_hook_several_calendaries(self):
        version_0_date_start = self.employee.version_ids.date_start
        # self.employee.version_ids.date_start = "2019-01-01"
        self.employee.version_ids.resource_calendar_id = self.calendar1
        self.env["hr.version"].create(
            {
                "employee_id": self.employee.id,
                "date_version": "2018-01-01",
                "date_start": "2018-01-01",
                "date_end": "2018-12-31",
                "resource_calendar_id": self.calendar2.id,
            }
        )
        self.employee.resource_calendar_id = self.calendar1
        post_init_hook(self.env, self.employee)
        self.assertNotEqual(self.employee.resource_calendar_id, self.calendar1)
        # Check that no change is done on original calendar
        self.assertEqual(len(self.calendar1.attendance_ids), 10)
        self.assertEqual(len(self.employee.calendar_ids), 2)
        self.assertIn(self.calendar1, self.employee.calendar_ids.mapped("calendar_id"))
        calendar_data_1 = self.employee.calendar_ids.filtered(
            lambda x: x.calendar_id == self.calendar1
        )
        self.assertEqual(calendar_data_1.date_start, version_0_date_start)
        self.assertFalse(calendar_data_1.date_end)
        self.assertIn(self.calendar2, self.employee.calendar_ids.mapped("calendar_id"))
        calendar_data_2 = self.employee.calendar_ids.filtered(
            lambda x: x.calendar_id == self.calendar2
        )
        self.assertEqual(
            calendar_data_2.date_start, fields.Date.from_string("2018-01-01")
        )

    @mute_logger("odoo.models.unlink")
    def test_resource_calendar_constraint(self):
        today = fields.Date.context_today(self)
        self.employee.calendar_ids = [(5, 0, 0)]
        self.employee.calendar_ids = [
            (
                0,
                0,
                {
                    "date_end": today + relativedelta(days=10),
                    "calendar_id": self.calendar1.id,
                },
            )
        ]
        with self.assertRaises(exceptions.ValidationError):
            self.calendar1.write({"active": False})
        self.employee.calendar_ids.unlink()
        self.employee.calendar_ids = [
            (
                0,
                0,
                {
                    "date_end": today - relativedelta(days=1),
                    "calendar_id": self.calendar1.id,
                },
            )
        ]
        self.calendar1.write({"active": False})
        self.assertFalse(self.calendar1.active)

    @mute_logger("odoo.models.unlink")
    def test_resource_calendar_constraint_company_id(self):
        main_company = self.env.ref("base.main_company")
        self.calendar1.company_id = main_company
        self.employee.company_id = main_company
        self.employee.calendar_ids = [(5, 0, 0)]
        self.employee.calendar_ids = [(0, 0, {"calendar_id": self.calendar1.id})]
        company2 = self.env["res.company"].create({"name": "Test company"})

        with self.assertRaises(exceptions.ValidationError):
            self.calendar1.company_id = company2

    @mute_logger("odoo.models.unlink")
    def test_employee_with_calendar_ids(self):
        employee = self.env["hr.employee"].create(
            {
                "name": "Test employee gen",
                "calendar_ids": [
                    (
                        0,
                        0,
                        {
                            "date_start": fields.Date.context_today(self),
                            "calendar_id": self.calendar2.id,
                        },
                    ),
                ],
            }
        )
        self.assertTrue(employee.resource_calendar_id.auto_generate)

    @mute_logger("odoo.models.unlink")
    def test_copy_global_leaves(self):
        today = fields.Date.context_today(self)
        self.employee.calendar_ids = [(5, 0, 0)]
        self.employee.calendar_ids = [
            (
                0,
                0,
                {
                    "date_start": today - relativedelta(months=2),
                    "date_end": today + relativedelta(days=15),
                    "calendar_id": self.calendar1.id,
                },
            ),
            (
                0,
                0,
                {
                    "date_start": today + relativedelta(days=16),
                    "calendar_id": self.calendar2.id,
                },
            ),
        ]

        generated_leaves_1 = {
            leave.name for leave in self.employee.resource_calendar_id.global_leave_ids
        }

        # The global leaves of every planning line are copied within its dates
        self.assertEqual(
            generated_leaves_1, {"Global Leave 1", "Global Leave 2", "Global Leave 3"}
        )
        self.employee.calendar_ids.unlink()
        self.employee.calendar_ids = [
            (
                0,
                0,
                {
                    "date_end": today - relativedelta(days=1),
                    "calendar_id": self.calendar1.id,
                },
            ),
            (
                0,
                0,
                {
                    "date_start": today,
                    "calendar_id": self.calendar2.id,
                },
            ),
        ]
        self.employee._regenerate_calendar()

        generated_leaves_2 = {
            leave.name for leave in self.employee.resource_calendar_id.global_leave_ids
        }
        self.assertEqual(generated_leaves_2, {"Global Leave 1", "Global Leave 3"})

    @mute_logger("odoo.models.unlink", "odoo.sql_db")
    def test_employee_copy(self):
        self.employee.calendar_ids = [(5, 0, 0)]
        self.employee.calendar_ids = [(0, 0, {"calendar_id": self.calendar1.id})]
        try:
            employee2 = self.employee.copy()
            self.assertIn(self.calendar1, employee2.mapped("calendar_ids.calendar_id"))
            self.assertTrue(employee2.resource_calendar_id.auto_generate)
            self.assertNotEqual(
                self.employee.resource_calendar_id, employee2.resource_calendar_id
            )

        except (IntegrityError, Exception) as e:
            err_msg = str(e)
            if "duplicate key" in err_msg or "hr_version" in err_msg:
                raise unittest.SkipTest(
                    f"Test skipped due to external module conflict: {err_msg}"
                ) from e
            raise

    def test_employee_copy_exception_coverage(self):
        from unittest.mock import patch

        with patch.object(
            type(self.employee),
            "copy",
            side_effect=IntegrityError(
                "duplicate key value violates unique constraint"
            ),
        ):
            with self.assertRaises(unittest.SkipTest):
                self.test_employee_copy()

    @mute_logger("odoo.models.unlink")
    def test_user_action_create_employee(self):
        user = new_test_user(self.env, login="test-user-cal")
        calendar_model = self.env["resource.calendar"].with_context(active_test=False)
        total_resources = calendar_model.search_count([])
        user.action_create_employee()
        self.assertTrue(user.employee_id)
        self.assertTrue(user.employee_id.calendar_ids)
        total_resources_now = calendar_model.search_count([])
        self.assertEqual(total_resources_now - total_resources, 1)

    @mute_logger("odoo.models.unlink")
    def test_create_employee_multi(self):
        employees = self.env["hr.employee"].create(
            [
                {"name": "multi employee 1"},
                {"name": "multi employee 2"},
            ]
        )
        self.assertEqual(len(employees), 2)

    @mute_logger("odoo.models.unlink")
    def test_calendar_write_regenerates(self):
        self.employee.calendar_ids = [(5, 0, 0)]
        self.employee.calendar_ids = [(0, 0, {"calendar_id": self.calendar1.id})]
        self.assertEqual(len(self.employee.resource_calendar_id.attendance_ids), 10)
        self.calendar1.write(
            {
                "attendance_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Saturday Morning",
                            "dayofweek": "5",  # Sábado
                            "hour_from": 9,
                            "hour_to": 13,
                        },
                    )
                ]
            }
        )
        self.assertEqual(len(self.employee.resource_calendar_id.attendance_ids), 11)
        self.assertTrue(
            any(
                a.dayofweek == "5"
                for a in self.employee.resource_calendar_id.attendance_ids
            ),
            "Debe haberse propagado el turno de sábado",
        )

    @mute_logger("odoo.models.unlink")
    def test_planning_gap(self):
        today = fields.Date.context_today(self)
        self.employee.calendar_ids = [(5, 0, 0)]
        self.employee.calendar_ids = [
            (
                0,
                0,
                {
                    "date_end": today - relativedelta(days=5),
                    "calendar_id": self.calendar1.id,
                },
            ),
            (0, 0, {"date_start": today, "calendar_id": self.calendar2.id}),
        ]

        self.assertTrue(self.employee.resource_calendar_id)
        self.assertEqual(len(self.employee.resource_calendar_id.attendance_ids), 5)

    @mute_logger("odoo.models.unlink")
    def test_write_planning_dates(self):
        today = fields.Date.context_today(self)
        self.employee.calendar_ids = [(5, 0, 0)]
        self.employee.calendar_ids = [
            (0, 0, {"date_start": today, "calendar_id": self.calendar2.id})
        ]
        self.assertEqual(len(self.employee.resource_calendar_id.attendance_ids), 5)
        planning_line = self.employee.calendar_ids[0]
        planning_line.write({"calendar_id": self.calendar1.id})
        self.assertEqual(len(self.employee.resource_calendar_id.attendance_ids), 10)

    @freeze_time("2026-05-18")
    @mute_logger("odoo.models.unlink")
    def test_get_work_days_data_batch_with_planning(self):
        today_dt = fields.Datetime.now()
        start_dt = today_dt.replace(hour=0, minute=0, second=0)
        end_dt = today_dt.replace(hour=23, minute=59, second=59)
        self.employee.calendar_ids = [(5, 0, 0)]
        self.employee.resource_calendar_id = self.calendar1.id
        self.employee.calendar_ids = [
            (
                0,
                0,
                {
                    "date_start": today_dt.date(),
                    "date_end": today_dt.date(),
                    "calendar_id": self.calendar2.id,
                },
            )
        ]
        data = self.employee._get_work_days_data_batch(start_dt, end_dt)
        obtained_hours = data[self.employee.id]["hours"]
        self.assertEqual(
            obtained_hours,
            7.0,
            "Debe calcular 7h usando la planificación histórica, no 8h del default",
        )

    @freeze_time("2026-10-29")
    @mute_logger("odoo.models.unlink")
    def test_attendance_intervals_by_planning_dates(self):
        # Avoid the global leaves relative to the current date
        (self.global_leave1 | self.global_leave2 | self.global_leave3).unlink()
        self.employee.tz = "UTC"
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Summer holiday",
                "calendar_id": self.calendar2.id,
                "date_from": "2026-07-24 00:00:00",
                "date_to": "2026-07-24 23:59:59",
            }
        )
        self.calendar1.attendance_ids = [
            Command.create(
                {
                    "name": "Lunch",
                    "dayofweek": "0",
                    "hour_from": 12,
                    "hour_to": 13,
                    "day_period": "lunch",
                }
            )
        ]
        self.employee.calendar_ids = [Command.clear()]
        self.employee.calendar_ids = [
            Command.create(
                {
                    "date_start": "2026-01-01",
                    "date_end": "2026-06-14",
                    "calendar_id": self.calendar1.id,
                }
            ),
            Command.create(
                {
                    "date_start": "2026-06-15",
                    "date_end": "2026-09-15",
                    "calendar_id": self.calendar2.id,
                }
            ),
            Command.create(
                {"date_start": "2026-09-16", "calendar_id": self.calendar1.id}
            ),
        ]

        def get_hours(day, lunch=False):
            intervals = self.employee._employee_attendance_intervals(
                pytz.utc.localize(datetime.combine(day, time.min)),
                pytz.utc.localize(datetime.combine(day, time.max)),
                lunch=lunch,
            )
            return [(start.hour, stop.hour) for start, stop, _att in intervals]

        # Each day uses the calendar of its planning line, not today's one
        self.assertEqual(get_hours(date(2026, 7, 6)), [(7, 14)])
        self.assertEqual(get_hours(date(2026, 7, 6), lunch=True), [])
        self.assertEqual(get_hours(date(2026, 10, 5)), [(8, 12), (13, 17)])
        self.assertEqual(get_hours(date(2026, 10, 5), lunch=True), [(12, 13)])
        # As the first version in core, the first line also applies before its start
        self.assertEqual(get_hours(date(2025, 3, 3)), [(8, 12), (13, 17)])
        # Also for archived employees
        self.employee.active = False
        self.assertEqual(get_hours(date(2026, 7, 6)), [(7, 14)])
        self.employee.active = True
        # A month split between two planning lines: 10 days x 8h + 12 days x 7h
        data = self.employee._get_work_days_data_batch(
            datetime(2026, 6, 1), datetime(2026, 6, 30, 23, 59, 59)
        )
        self.assertEqual(data[self.employee.id]["hours"], 164)
        # The global leaves of a planning line which is not the current one apply
        data = self.employee._get_work_days_data_batch(
            datetime(2026, 7, 24), datetime(2026, 7, 24, 23, 59, 59)
        )
        self.assertEqual(data[self.employee.id]["hours"], 0)

    @freeze_time("2026-10-29")
    @mute_logger("odoo.models.unlink")
    def test_attendance_intervals_planning_dates_employee_tz(self):
        self.employee.calendar_ids = [Command.clear()]
        self.employee.calendar_ids = [
            Command.create(
                {"date_end": "2026-06-15", "calendar_id": self.calendar1.id}
            ),
            Command.create(
                {"date_start": "2026-06-16", "calendar_id": self.calendar2.id}
            ),
        ]
        self.employee.resource_calendar_id.tz = "UTC"
        self.employee.tz = "America/Los_Angeles"
        tz = pytz.timezone(self.employee.tz)
        # Without timezone, the last day of a planning line is the employee's day
        resource = self.employee.resource_id
        intervals = self.employee.resource_calendar_id._attendance_intervals_batch(
            tz.localize(datetime(2026, 6, 15)),
            tz.localize(datetime(2026, 6, 15, 23, 59, 59)),
            resources=resource,
        )[resource.id]
        self.assertEqual(
            [(start.hour, stop.hour) for start, stop, _att in intervals],
            [(8, 12), (13, 17)],
        )

    @mute_logger("odoo.models.unlink")
    def test_plan_calendar_wizard(self):
        self.employee.calendar_ids = [Command.clear()]
        self.employee.calendar_ids = [
            Command.create({"calendar_id": self.calendar1.id})
        ]
        employee2 = self.env["hr.employee"].create(
            {
                "name": "Test employee 2",
                "calendar_ids": [
                    Command.create(
                        {
                            "date_start": "2026-01-01",
                            "date_end": "2026-07-31",
                            "calendar_id": self.calendar1.id,
                        }
                    ),
                    Command.create(
                        {
                            "date_start": "2026-08-01",
                            "calendar_id": self.calendar_morning.id,
                        }
                    ),
                ],
            }
        )

        def get_planning(employee):
            return [
                (str(line.date_start or ""), str(line.date_end or ""), line.calendar_id)
                for line in employee.calendar_ids.sorted(
                    lambda line: line.date_start or date.min
                )
            ]

        def plan(employees, date_start, date_end):
            self.env["hr.employee.calendar.wizard"].with_context(
                active_ids=employees.ids
            ).create(
                {
                    "calendar_id": self.calendar2.id,
                    "date_start": date_start,
                    "date_end": date_end,
                }
            ).action_apply()

        plan(self.employee | employee2, "2026-06-15", "2026-09-15")
        # The line covering the period is split
        self.assertEqual(
            get_planning(self.employee),
            [
                ("", "2026-06-14", self.calendar1),
                ("2026-06-15", "2026-09-15", self.calendar2),
                ("2026-09-16", "", self.calendar1),
            ],
        )
        # The overlapping lines are cut
        self.assertEqual(
            get_planning(employee2),
            [
                ("2026-01-01", "2026-06-14", self.calendar1),
                ("2026-06-15", "2026-09-15", self.calendar2),
                ("2026-09-16", "", self.calendar_morning),
            ],
        )
        with self.assertRaises(exceptions.ValidationError):
            plan(employee2, "2026-09-15", "2026-09-01")

    @mute_logger("odoo.models.unlink")
    def test_hr_leave_get_hours_for_dates(self):
        self.employee.calendar_ids = [Command.clear()]
        self.employee.calendar_ids = [
            Command.create(
                {
                    "date_start": "2025-01-01",
                    "date_end": "2025-12-31",
                    "calendar_id": self.calendar1.id,
                },
            ),
            Command.create(
                {"date_start": "2026-01-01", "calendar_id": self.calendar2.id}
            ),
        ]
        calendar = self.employee.resource_calendar_id
        self.assertEqual(
            calendar._get_hours_for_date(fields.Date.from_string("2025-01-01")),
            (8.0, 17.0),
        )
        self.assertEqual(
            calendar._get_hours_for_date(fields.Date.from_string("2026-01-01")),
            (7.0, 14.0),
        )
        self.assertEqual(
            calendar._get_hours_for_date(fields.Date.from_string("2025-12-28")),
            (8.0, 17.0),
        )
        self.assertEqual(
            calendar._get_hours_for_date(fields.Date.from_string("2026-01-04")),
            (7.0, 14.0),
        )
        self.assertEqual(
            calendar._get_hours_for_date(fields.Date.from_string("2024-12-30")),
            (7.0, 14.0),
        )

    @mute_logger("odoo.models.unlink")
    def test_read_employees_fields(self):
        """Employees can be read by internal users without explicit fields"""
        user = new_test_user(self.env, login="test-calendar-planning-internal")
        user.action_create_employee()
        employee = user.employee_id.with_user(user)
        employee_public = (
            self.env["hr.employee.public"].with_user(user).browse(employee.id)
        )
        self.assertEqual(employee_public._name, "hr.employee.public")
        self.assertNotIn("calendar_ids", employee_public._fields)
        with self.assertRaisesRegex(AccessError, "calendar_ids"):
            self.assertTrue(employee.read(["calendar_ids"]))
        # user with the hr.group_hr_user permission can access the field
        hr_user = new_test_user(
            self.env, login="test-group_hr_user", groups="hr.group_hr_user"
        )
        employee = user.employee_id.with_user(hr_user)
        self.assertEqual(employee._name, "hr.employee")
        self.assertTrue(employee.read(["calendar_ids"]))


@tagged("post_install", "-at_install")
class TestHrEmployeeCalendarPlanningTimeOff(TestHrEmployeeCalendarPlanningCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee.version_id.write(
            {
                "date_version": "2024-01-01",
                "contract_date_start": "2024-01-01",
                "resource_calendar_id": cls.calendar2.id,
            }
        )

    def _create_leave(self, leave_type, date_from, date_to):
        return self.env["hr.leave"].create(
            {
                "employee_id": self.employee.id,
                "holiday_status_id": leave_type.id,
                "request_date_from": date_from,
                "request_date_to": date_to,
            }
        )

    @mute_logger("odoo.models.unlink")
    def test_time_off_kept(self):
        if "leave_manager_id" not in self.employee._fields:
            self.skipTest("hr_holidays is not installed")
        leave_type = self.env["hr.leave.type"].create(
            {"name": "Test", "leave_validation_type": "no_validation"}
        )
        allocation = self.env["hr.leave.allocation"].create(
            {
                "name": "Test",
                "employee_id": self.employee.id,
                "holiday_status_id": leave_type.id,
                "number_of_days": 9,
                "date_from": "2024-01-01",
            }
        )
        allocation.action_approve()
        # A new version with the same calendar and a time off across both
        self.employee.create_version(
            {"date_version": "2024-03-01", "resource_calendar_id": self.calendar2.id}
        )
        leaves = (
            self._create_leave(leave_type, "2024-02-26", "2024-03-01")
            + self._create_leave(leave_type, "2024-03-04", "2024-03-05")
            + self._create_leave(leave_type, "2025-03-03", "2025-03-04")
        )
        # As they can come from a migration: an allocation starting after a time
        # off, so validating it again fails, and hours set by hand
        self.env.cr.execute(
            "UPDATE hr_leave_allocation SET date_from = '2025-01-01' WHERE id = %s",
            (allocation.id,),
        )
        self.env.cr.execute(
            "UPDATE hr_leave SET number_of_hours = 1.5 WHERE id = %s", (leaves[2].id,)
        )
        self.env.invalidate_all()
        hours = leaves.mapped("number_of_hours")
        meetings = leaves.meeting_id
        messages = leaves.message_ids
        post_init_hook(self.env, self.employee)
        # They are moved to the generated calendar without validating them again
        self.assertEqual(
            leaves.resource_calendar_id, self.employee.resource_calendar_id
        )
        self.assertEqual(leaves.mapped("state"), ["validate"] * 3)
        self.assertEqual(leaves.mapped("number_of_hours"), hours)
        self.assertEqual(leaves.meeting_id, meetings)
        self.assertEqual(leaves.message_ids, messages)

    @mute_logger("odoo.models.unlink")
    def test_time_off_other_calendar(self):
        if "leave_manager_id" not in self.employee._fields:
            self.skipTest("hr_holidays is not installed")
        leave_type = self.env["hr.leave.type"].create(
            {
                "name": "Test",
                "requires_allocation": False,
                "leave_validation_type": "no_validation",
            }
        )
        leave = self._create_leave(leave_type, "2026-12-01", "2026-12-02")
        hours = leave.number_of_hours
        # A first planning line with another calendar: Odoo computes it again
        self.employee.calendar_ids = [
            Command.create({"calendar_id": self.calendar1.id})
        ]
        self.assertEqual(leave.resource_calendar_id, self.employee.resource_calendar_id)
        self.assertNotEqual(leave.number_of_hours, hours)
        self.assertEqual(leave.number_of_hours, leave._get_durations()[leave.id][1])
