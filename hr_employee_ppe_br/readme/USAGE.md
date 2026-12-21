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
* If the lot is corrected in stock before the signature, set the same lot on the
  PPE line. The CA is updated, and the request can then be signed.
* Removing the signature of a request clears its date and unlocks its items again.
* Once the request is signed, the lot and the quantity of its done delivery are
  locked too: changing them in stock is refused, so the stock and the signed receipt
  always agree. The PPE can still be returned, even with an expired CA.
* A signed request cannot be cancelled: remove the signature first.
