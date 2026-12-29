# Copyright 2026 ARCME
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "HR Employee Middle Name and Second Last Name",
    "summary": "Compose the employee name with middle name and second last name",
    "version": "18.0.1.0.0",
    "license": "AGPL-3",
    "author": "ARCME, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/hr",
    "category": "Human Resources",
    "depends": ["hr_employee_middlename", "hr_employee_second_lastname"],
    "post_init_hook": "post_init_hook",
    "auto_install": True,
    "installable": True,
}
