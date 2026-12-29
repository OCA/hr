When installed, employees take their name parts from their contact.

If `partner_firstname` is installed and `hr_employee_firstname` or
`hr_employee_second_lastname` are not installed yet, their installation splits
the employee names again and writes the result on the contacts. This module
cannot prevent it, because it is loaded afterwards. Before installing:

1. Back up the database.
2. Copy the contact names. The module restores them for employee contacts:

```sql
CREATE TABLE hr_employee_names_partner_backup AS
SELECT id, firstname, middlename, lastname, lastname2 FROM res_partner;
```

Remove from the query the columns that do not exist in your database.

`hr_employee_second_lastname` needs `partner_second_lastname` to be installed
when `partner_firstname` is.
