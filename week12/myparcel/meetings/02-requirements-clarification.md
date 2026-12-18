# Meeting 02 — Requirements clarification

> SYNTHETIC TRAINING DATA — NOT A REAL COMPANY. Fictional transcript for classroom use.

- **Date:** 2026-10-13, 14:00–15:18
- **Present:** Marek Novák (founder), Petra K. (consultant), Jakub S. (part-time ops)
- **Purpose:** Pin down shipment fields, statuses, capacity and the owner workflow.

---

**Petra:** Let's go screen by screen. Customer form first.

**Marek:** Origin city, destination city, pickup date or window, cargo description,
volume in m³. Weight optional. Contact name and email. Handling notes optional. That's
the minimum.

**Jakub:** We also need dimensions sometimes, because a truck can have volume but the
cargo doesn't fit through the door.

**Marek:** Fine, dimensions optional. But don't make the form a tax return. Six or seven
fields.

**Petra:** Validation?

**Marek:** Volume must be positive. Date cannot be in the past relative to the demo date.
Origin and destination must differ. Email must look like an email.

**Petra:** The demo date is fixed. Good. Reference number?

**Marek:** Something the customer can read on the phone. Not a sequential integer that
reveals how few shipments we have. An opaque token.

**Jakub:** And the tracking page should not expose the customer's email or the carrier's
internal notes.

**Marek:** Right. Public tracking shows status, route, date, volume, reference. Nothing
personal.

**Petra:** Owner workflow.

**Marek:** I log in, see pending requests, open one, see compatible offers, assign one.
Then I can move the shipment to in transit and later delivered.

**Jakub:** Who can assign?

**Marek:** Only me. Or an owner account. Customers cannot assign. Carriers do not log in
at all in this version.

**Petra:** Status transitions. Let's be strict.

**Marek:** Requested can become matched or assigned or cancelled. Matched can become
assigned or cancelled. Assigned can become in transit or cancelled. In transit can become
delivered. Delivered is final. Cancelled is final.

**Jakub:** What does "matched" mean if assignment is a separate step?

**Marek:** Matched means we found at least one compatible offer but haven't chosen.
Assigned means a carrier offer is committed. In transit means the truck is moving.
Delivered means it arrived. The app should refuse illegal jumps.

**Petra:** Carrier offers.

**Jakub:** Each offer has a carrier, origin, destination, available date range, capacity
in m³, price per m³, lead time, whether groupage is allowed, and a status.

**Marek:** And where it came from. Email, contract, phone call. Evidence matters.

**Petra:** Matching.

**Marek:** Same origin and destination city. Offer window overlaps the requested pickup
date. Capacity is at least the shipment volume. Offer is active. Then rank by price,
lead time, maybe completeness.

**Jakub:** What if the offer is for Rotterdam but the customer says Amsterdam?

**Marek:** No automatic match. Cities must match exactly for the demo. We can be smarter
later, but I don't want the demo to invent a route.

**Petra:** Dashboard.

**Marek:** Pending requests, in-progress shipments, completed, partner leads. Big numbers.
Tappable.

**Petra:** Android specifics.

**Jakub:** It has to work on Marek's phone over the office Wi-Fi. The phone cannot reach
"localhost" on the laptop. We need a configurable API address.

**Marek:** And if the phone cannot reach the backend, say so clearly. Don't show an empty
list and pretend there are no shipments.

**Petra:** Contradiction check. You said one truck per shipment. Jakub, you mentioned
splitting.

**Jakub:** For very large loads we might use two trucks. But that is not this version.

**Marek:** One shipment, one truck. Record it. If volume exceeds the largest available
truck, the system should say no match, not split it.

**Petra:** Notifications?

**Marek:** None for now. No email sending. The demo must not send real email.

**Petra:** Data retention and privacy?

**Marek:** Customer contact data is minimal. The assistant's documents are separate and
never go to the cloud. The portal should not log full request bodies.

**Petra:** Open questions: exact ranking weights, whether cancelled shipments appear in
history, and how demo login works. We'll take those to the technical meeting.
