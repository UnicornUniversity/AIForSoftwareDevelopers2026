# Meeting 01 — Initial discovery

> SYNTHETIC TRAINING DATA — NOT A REAL COMPANY. Fictional transcript for classroom use.

- **Date:** 2026-10-06, 10:05–10:52
- **Place:** MyParcel office, Prague (fictional)
- **Present:** Marek Novák (founder), Petra K. (product consultant, note-taker)
- **Purpose:** Understand the business idea and constraints before any build.

---

**Petra:** Start from the beginning. What is MyParcel?

**Marek:** We broker space in trucks. We don't own any trucks. A customer comes to us
with a shipment, we find a carrier that is already driving that corridor with empty
space, and we put the shipment on it. That's it. One shipment, one truck.

**Petra:** So you're a freight forwarder.

**Marek:** Not exactly. A forwarder may consolidate. We start with one shipment per
truck. If the customer has 24 cubic metres, we look for a truck with at least 24 cubic
metres free. If they have 60, we look for 60. Volume is always in m³. Weight matters but
it is secondary for the first version.

**Petra:** Who are your customers?

**Marek:** Small and mid-sized manufacturers, mostly Czech and Austrian. They ship
pallets, machine parts, furniture. They call us because they don't want to negotiate with
ten carriers. We do that.

**Petra:** And the carriers?

**Marek:** Independent Dutch and Czech hauliers. Small fleets, five to twenty trucks.
They tell us where they have space. We match. We take a margin.

**Petra:** What does a shipment request contain?

**Marek:** Origin, destination, a preferred pickup date or window, cargo description,
volume, optionally weight, contact details, and handling notes. Nothing exotic.

**Petra:** How do you want customers to reach you?

**Marek:** A normal website with a form. I don't want a chatbot on the landing page just
because AI is fashionable. Customers should fill in the form and get a reference number.
They should be able to check the status later without calling me.

**Petra:** What about your own operations?

**Marek:** I'm on the road a lot. I need to see new requests and assign a carrier from my
phone. A real app, not a website that pretends to be an app. Android. I have an Android
phone.

**Petra:** What statuses does a shipment have?

**Marek:** Requested, matched, assigned, in transit, delivered. Maybe cancelled. I don't
know yet. I want to keep it simple. We can argue about the exact words later.

**Petra:** How do you track carrier capacity today?

**Marek:** Spreadsheets and WhatsApp. It is a mess. Carriers send offers by email with
routes and dates. I retype them. I want the system to hold them.

**Petra:** What is the initial geography?

**Marek:** Central Europe. Prague, Brno, Ostrava, Vienna, Kraków to Amsterdam, Rotterdam,
Utrecht. Mostly outbound from Czechia, but return loads matter too.

**Petra:** What is out of scope?

**Marek:** Payments. Real bookings. Real customer data. Route optimisation. Live GPS. I
am not building Uber for trucks. And no microservices. I have one laptop and one
consultant.

**Petra:** What about AI?

**Marek:** I have two ideas. First, I have a pile of contracts, an Excel ledger and old
email threads. I want to ask questions about them without uploading anything to a cloud
service. My contracts are confidential. Second, I want help finding new Dutch carriers.
But I do not want to spam real companies. This is a teaching demo, so the carriers
and the emails must be fake.

**Petra:** So the AI parts are local and simulated.

**Marek:** Yes. The assistant runs on my laptop against local files. The scout uses fake
carrier websites and a fake mailbox. No real outreach. And the numbers in the ledger must
be calculated by code, not guessed by a language model. If the model tells me a total
that is wrong, I'm finished.

**Petra:** One more thing. How do you know a match is good?

**Marek:** Route first. Then date, then capacity. Then price. I also care whether the
carrier does groupage, how often they drive the route and how complete their offer is.
But I want to see why the system recommends something. No black box.

**Petra:** Open questions for next time: exact status transitions, how carrier offers are
captured, and what "private" means in practice for backups and logs.

**Marek:** Also: I contradict myself sometimes. I said one truck per shipment, but last
week I told a customer we could split a large load. For the first version, keep one truck.
Write that down so I don't change it accidentally.

**Petra:** Noted.
