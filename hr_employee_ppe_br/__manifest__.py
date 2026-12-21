# Copyright 2026 Escodoo
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

{
    "name": "Personal Protective Equipment (PPE) - CA, Lot and Signature (NR-6)",
    "summary": "CA, lot and employee signature for PPE deliveries",
    "version": "18.0.1.0.0",
    "author": "Escodoo, Dener William, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/hr",
    "license": "AGPL-3",
    "category": "Human Resources",
    "images": ["static/description/banner.png"],
    "depends": [
        "hr_employee_ppe",
        "hr_personal_equipment_stock",
        "stock",
    ],
    "data": [
        "views/stock_lot_views.xml",
        "views/hr_personal_equipment_views.xml",
        "views/hr_personal_equipment_request_views.xml",
        "reports/hr_employee_ppe_br_report_template.xml",
    ],
    "installable": True,
}
