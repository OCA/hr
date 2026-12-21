To register a PPE delivery with CA and signature:

#. Open the lot in *Inventory > Lots/Serial Numbers* and fill in the CA number,
   the CA expiration date and, optionally, the CA certificate file.
#. Create a PPE equipment request for the employee and add the PPE lines.
#. Validate the stock delivery. The lot delivered is recorded on the PPE line,
   and the CA number and expiration date are copied to the line.
#. When every PPE line is delivered and has a lot, open the request, go to the
   *Signature (NR-6)* tab and sign. The date and time of the first signature are
   recorded.
#. Print the receipt from the request. It lists the lot, the CA and its
   expiration date for each line, and the signature.

Limitations:

* Deliveries made before this module was installed have no lot or CA recorded.
  They are not filled in retroactively.
* Removing the signature of a request clears its date and unlocks its items again.
* Once the request is signed, the lot of the stock move lines of its delivery is
  locked too: changing it in stock is refused, so the stock and the signed receipt
  always agree.
