# Copyright 2026 Heliconia Solutions Pvt. Ltd. (https://www.heliconia.io)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "HR Job Hierarchy",
    "summary": "Reporting line (hierarchy) and org chart view for job positions",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Employees",
    "development_status": "Alpha",
    "license": "AGPL-3",
    "author": "Heliconia Solutions Pvt. Ltd., Odoo Community Association (OCA)",
    "maintainers": ["BhaveshHeliconia"],
    "website": "https://github.com/OCA/hr",
    "depends": ["hr", "web_hierarchy"],
    "assets": {
        "web.assets_backend_lazy": [
            "hr_job_hierarchy/static/src/**/*",
        ],
    },
    "data": [
        "views/hr_job_views.xml",
    ],
    "installable": True,
    "application": False,
}
