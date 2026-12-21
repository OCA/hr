This module extends ``hr_employee_ppe`` to record what the Brazilian NR-6
regulation requires when PPE (personal protective equipment) is delivered to an
employee:

* The CA (Certificado de Aprovação) number, its expiration date and the
  certificate file are stored on each lot (``stock.lot``).
* The lot delivered is recorded on the PPE line, taken from the stock moves of
  the delivery. A delivery whose line has more than one lot is refused, so that
  each CA can be recorded.
* The CA number and expiration date are copied to the PPE line at delivery
  (snapshot), and are kept even if the lot is changed later.
* A PPE whose lot has an expired CA cannot be delivered, and the lot selection
  shows a warning.
* The employee signs the equipment request digitally. Once signed, the delivered
  items of the request cannot be changed, added or removed.
* The PPE receipt shows the lot, the CA and its expiration date for each line,
  and the signature of the employee.
