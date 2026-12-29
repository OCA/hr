This module builds the employee name from first name, middle name, last name and
second last name.

`hr_employee_middlename` and `hr_employee_second_lastname` each rebuild the name
with the parts they know, so this module is installed automatically when both
are present.

It follows the name order set for employees (`employee_names_order`).
