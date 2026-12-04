# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

{
    "name": "HR Remote Work Request",
    "summary": "Employees request remote work days and HR approves them",
    "version": "17.0.1.0.0",
    "license": "AGPL-3",
    "author": "ForgeFlow, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/hr",
    "category": "Human Resources/Employees",
    "depends": ["hr", "mail"],
    "data": [
        "security/hr_remote_work_request_security.xml",
        "security/ir.model.access.csv",
        "data/mail_message_subtype_data.xml",
        "views/hr_remote_work_request_views.xml",
        "views/hr_employee_views.xml",
        "views/res_users_views.xml",
    ],
}
