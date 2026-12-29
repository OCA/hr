# Copyright 2026 ARCME
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging

from odoo import api, models
from odoo.tools import SQL

_logger = logging.getLogger(__name__)

# Optional copy of the contact names, taken before installing (see readme)
BACKUP_TABLE = "hr_employee_names_partner_backup"


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    @api.model
    def _get_employee_name_fields(self):
        return ["firstname", "middlename", "lastname", "lastname2"]

    @api.model
    def _get_name_from_parts(self, parts):
        first = [parts.get("firstname"), parts.get("middlename")]
        first = " ".join(p for p in first if p)
        last = [parts.get("lastname"), parts.get("lastname2")]
        last = " ".join(p for p in last if p)
        order = self._get_names_order()
        if order == "first_last":
            return " ".join(p for p in (first, last) if p)
        separator = ", " if order == "last_first_comma" else " "
        return separator.join(p for p in (last, first) if p)

    @api.model
    def _get_inverse_name(self, name):
        """Split ``name`` into the four parts.

        Same rules as partner_middlename_second_lastname, except that three
        words are read as one first name and two last names.
        """
        result = dict.fromkeys(self._get_employee_name_fields(), False)
        order = self._get_names_order()
        name = self._get_whitespace_cleaned_name(
            name, comma=(order == "last_first_comma")
        )
        if not name:
            return result
        if order == "last_first_comma":
            last, _sep, first = name.partition(",")
            last = last.split(" ", 1) if last else []
            first = first.split(" ", 1) if first else []
            result.update(zip(("lastname", "lastname2"), last, strict=False))
            result.update(zip(("firstname", "middlename"), first, strict=False))
            return result
        words = name.split(" ")
        if len(words) == 1:
            result["lastname"] = name
            return result
        if order == "first_last":
            keys = {
                2: ("firstname", "lastname"),
                3: ("firstname", "lastname", "lastname2"),
            }.get(len(words), ("firstname", "middlename", "lastname", "lastname2"))
        else:
            keys = {
                2: ("lastname", "firstname"),
                3: ("lastname", "lastname2", "firstname"),
            }.get(len(words), ("lastname", "lastname2", "firstname", "middlename"))
        # The last part takes the remaining words
        words = words[: len(keys) - 1] + [" ".join(words[len(keys) - 1 :])]
        result.update(zip(keys, words, strict=True))
        return result

    # hr_employee_second_lastname overrides these methods too

    def _prepare_vals_on_create_firstname_lastname(self, vals):
        self._prepare_name_vals_on_create(vals)

    def _prepare_vals_on_write_firstname_lastname(self, vals):
        self._prepare_name_vals_on_write(vals)

    def _update_partner_firstname(self):
        self._sync_name_to_partner()

    def _inverse_name(self):
        self._split_name_into_fields()

    @api.onchange("firstname", "middlename", "lastname", "lastname2")
    def _onchange_firstname_lastname(self):
        self._set_name_from_parts_onchange()

    # Installation

    @api.model
    def _install_employee_full_names(self):
        """Fill the employee names, taking the contact as the reference.

        The contact is used when it can hold a middle name or a second last
        name. Otherwise the current values are kept, and the full name is split
        only when the employee has none. Contacts are not modified, except to
        restore them from the backup table.
        """
        employees = (
            self.with_context(active_test=False, hr_names_no_partner_sync=True)
            .sudo()
            .search([])
        )
        employees._restore_partner_names()
        partner_fields = self.env["res.partner"]._fields
        use_partner = "middlename" in partner_fields or "lastname2" in partner_fields
        for employee in employees:
            partner = employee.work_contact_id or employee.user_id.partner_id
            parts = {}
            if use_partner and partner and not partner.is_company:
                parts = employee._get_name_parts_from_partner(partner)
            if not (parts.get("firstname") or parts.get("lastname")):
                if employee.firstname or employee.lastname:
                    continue
                parts = employee._get_inverse_name(employee.name)
            if parts.get("firstname") or parts.get("lastname"):
                employee.write(parts)
        _logger.info("Names of %d employees checked.", len(employees))

    def _restore_partner_names(self):
        """Restore contact names overwritten while installing dependencies."""
        self.env.cr.execute("SELECT to_regclass(%s)", (BACKUP_TABLE,))
        if not self.env.cr.fetchone()[0]:
            return
        partners = self.work_contact_id | self.user_id.partner_id
        self.env.cr.execute(
            SQL(
                "SELECT * FROM %s WHERE id IN %s",
                SQL.identifier(BACKUP_TABLE),
                tuple(partners.ids) or (None,),
            )
        )
        restored = 0
        for row in self.env.cr.dictfetchall():
            partner = self.env["res.partner"].browse(row.pop("id"))
            vals = {
                key: value or False
                for key, value in row.items()
                if key in partner._fields
                and (partner[key] or False) != (value or False)
            }
            if vals:
                partner.write(vals)
                restored += 1
        # Keep the copy, but never apply it twice
        self.env.flush_all()
        self.env.cr.execute("SELECT txid_current()")
        self.env.cr.execute(
            SQL(
                "ALTER TABLE %s RENAME TO %s",
                SQL.identifier(BACKUP_TABLE),
                SQL.identifier(f"{BACKUP_TABLE}_{self.env.cr.fetchone()[0]}"),
            )
        )
        _logger.info("Names of %d contacts restored from backup.", restored)
