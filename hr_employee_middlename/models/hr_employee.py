# Copyright 2026 ARCME
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, api, models
from odoo.exceptions import ValidationError

from odoo.addons.hr_employee_firstname.models.hr_employee import UPDATE_PARTNER_FIELDS

if "middlename" not in UPDATE_PARTNER_FIELDS:
    UPDATE_PARTNER_FIELDS.append("middlename")


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    # Extension points. Modules adding more name parts only need to override
    # these three methods.

    @api.model
    def _get_employee_name_fields(self):
        return ["firstname", "middlename", "lastname"]

    @api.model
    def _get_name_from_parts(self, parts):
        """Compose ``name`` from a dictionary of name parts."""
        first = [parts.get("firstname"), parts.get("middlename")]
        first = " ".join(p for p in first if p)
        last = parts.get("lastname") or ""
        order = self._get_names_order()
        if order == "first_last":
            return " ".join(p for p in (first, last) if p)
        separator = ", " if order == "last_first_comma" else " "
        return separator.join(p for p in (last, first) if p)

    @api.model
    def _get_inverse_name(self, name):
        """Split ``name`` into name parts."""
        if "lastname2" in self._fields:
            # hr_employee_second_lastname splits the last names, and
            # hr_employee_middlename_second_lastname replaces the whole method
            return super()._get_inverse_name(name)
        result = dict.fromkeys(self._get_employee_name_fields(), False)
        order = self._get_names_order()
        name = self._get_whitespace_cleaned_name(
            name, comma=(order == "last_first_comma")
        )
        if not name:
            return result
        if order == "last_first_comma":
            last, _sep, first = name.partition(",")
            first = first.split(" ", 1) if first else []
            result["lastname"] = last or False
        else:
            words = name.split(" ")
            if len(words) == 1:
                result["lastname"] = name
                return result
            if order == "first_last":
                first = words[:2] if len(words) > 2 else words[:1]
                result["lastname"] = " ".join(words[len(first) :])
            else:
                result["lastname"] = words[0]
                first = [words[1], " ".join(words[2:])]
        first += [False, False]
        result["firstname"] = first[0] or False
        result["middlename"] = first[1] or False
        return result

    # Generic implementation, based on the methods above

    def _prepare_name_vals_on_create(self, vals):
        name_fields = self._get_employee_name_fields()
        if not any(vals.get(f) for f in name_fields):
            vals.update(self._get_name_parts_from_contact(vals))
        if any(vals.get(f) for f in name_fields):
            vals["name"] = self._get_name_from_parts(vals)
        elif vals.get("name"):
            vals.update(self._get_inverse_name(vals["name"]))
        else:
            raise ValidationError(_("No name set."))

    def _get_name_parts_from_contact(self, vals):
        """Name parts of the contact the new employee is linked to.

        They are used instead of guessing them from ``name``, which could later
        overwrite the right values on the contact.
        """
        partner = self.env["res.partner"].browse(vals.get("work_contact_id"))
        if not partner and vals.get("user_id"):
            partner = self.env["res.users"].browse(vals["user_id"]).partner_id
        if not partner or "firstname" not in partner._fields or partner.is_company:
            return {}
        clean = self._get_whitespace_cleaned_name
        if vals.get("name") and clean(vals["name"]) != clean(partner.name or ""):
            return {}
        parts = self._get_name_parts_from_partner(partner)
        return parts if any(parts.values()) else {}

    def _get_name_parts_from_partner(self, partner):
        return {
            f: partner[f] if f in partner._fields else False
            for f in self._get_employee_name_fields()
        }

    def _prepare_name_vals_on_write(self, vals):
        name_fields = self._get_employee_name_fields()
        if any(f in vals for f in name_fields):
            vals["name"] = self._get_name_from_parts(
                {f: vals[f] if f in vals else self[f] for f in name_fields}
            )
        elif vals.get("name"):
            clean = self._get_whitespace_cleaned_name
            # Writing the current name again (e.g. synchronisation from the
            # user) must not split it again and lose the right parts
            unchanged = (
                len(self) == 1
                and clean(vals["name"]) == clean(self.name or "")
                and any(self[f] for f in name_fields)
            )
            if not unchanged:
                vals.update(self._get_inverse_name(vals["name"]))

    def _prepare_partner_name_vals(self):
        """Values to write on the contacts of the employee.

        If the contact has no field for a part, the part is merged with the
        previous one so no word is lost.
        """
        self.ensure_one()
        partner_fields = self.env["res.partner"]._fields
        vals = {}
        previous = None
        for field_name in self._get_employee_name_fields():
            if field_name in partner_fields:
                vals[field_name] = self[field_name]
                previous = field_name
            elif self[field_name] and previous:
                vals[previous] = " ".join(
                    p for p in (vals[previous], self[field_name]) if p
                )
        return vals

    def _sync_name_to_partner(self):
        if self.env.context.get("hr_names_no_partner_sync"):
            return
        for employee in self:
            vals = employee._prepare_partner_name_vals()
            if not any(vals.values()):
                continue
            partners = employee.user_id.partner_id | employee.work_contact_id
            for partner in partners.filtered(lambda p: not p.is_company):
                changed = {
                    key: value
                    for key, value in vals.items()
                    if (partner[key] or False) != (value or False)
                }
                if changed:
                    partner.write(changed)

    def _split_name_into_fields(self):
        for record in self:
            record.write(record._get_inverse_name(record.name))

    def _set_name_from_parts_onchange(self):
        parts = {f: self[f] for f in self._get_employee_name_fields()}
        if any(parts.values()):
            self.name = self._get_name_from_parts(parts)

    # Overrides of hr_employee_firstname

    def write(self, vals):
        name_keys = set(self._get_employee_name_fields()) | {"name"}
        if len(self) > 1 and name_keys.intersection(vals):
            # Each record keeps the parts that are not being written
            for record in self:
                record.write(dict(vals))
            return True
        return super().write(vals)

    def _prepare_vals_on_create_firstname_lastname(self, vals):
        self._prepare_name_vals_on_create(vals)

    def _prepare_vals_on_write_firstname_lastname(self, vals):
        self._prepare_name_vals_on_write(vals)

    def _update_partner_firstname(self):
        self._sync_name_to_partner()

    def _inverse_name(self):
        self._split_name_into_fields()

    @api.onchange("firstname", "middlename", "lastname")
    def _onchange_firstname_lastname(self):
        self._set_name_from_parts_onchange()
