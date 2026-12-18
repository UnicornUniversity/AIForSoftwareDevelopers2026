-- MyParcelOps synthetic seed. Re-runnable: clears and inserts deterministic data.
-- Demo date is fixed at 2026-11-20 (see ops.settings). All companies are fictional.
USE MyParcelOps;
GO

DELETE FROM ops.partner_conversations;
DELETE FROM ops.partner_leads;
DELETE FROM ops.campaigns;
DELETE FROM ops.assignments;
DELETE FROM ops.shipments;
DELETE FROM ops.capacity_offers;
DELETE FROM ops.carriers;
DELETE FROM ops.settings;
GO

INSERT INTO ops.settings ([key], value) VALUES
    (N'demo_date', N'2026-11-20');
GO

INSERT INTO ops.carriers (id, name, city, country, contact_email, status) VALUES
    (N'C-1', N'Van Dijk Transport BV', N'Rotterdam', N'NL', N'planning@vandijktransport.test', N'ACTIVE'),
    (N'C-2', N'Maas & Waal Cargo BV', N'Nijmegen', N'NL', N'sales@maasenwaal.test', N'ACTIVE'),
    (N'C-3', N'Noordzee Groupage BV', N'Utrecht', N'NL', N'info@noordzeegroupage.test', N'ACTIVE'),
    (N'C-4', N'Hollands Vrachtnetwerk', N'Den Haag', N'NL', N'dispatch@hollandsvrachtnetwerk.test', N'ACTIVE'),
    (N'C-5', N'Elbe Logistics GmbH', N'Hamburg', N'DE', N'disposition@elbelogistics.test', N'ACTIVE'),
    (N'C-6', N'Rhein-Ruhr Sanft', N'Duisburg', N'DE', N'kontakt@rheinruhrsanft.test', N'INACTIVE');
GO

INSERT INTO ops.capacity_offers (
    id, carrier_id, origin, destination, available_from, available_to,
    capacity_m3, rate_eur_per_m3, lead_time_days, groupage, status, source
) VALUES
    (N'O-2001', N'C-1', N'Prague', N'Rotterdam', '2026-11-23', '2026-12-05', 120.00, 38.00, 3, 1, N'ACTIVE', N'CONTRACT'),
    (N'O-2002', N'C-1', N'Brno', N'Amsterdam', '2026-11-24', '2026-12-06', 90.00, 40.00, 3, 1, N'ACTIVE', N'CONTRACT'),
    (N'O-2003', N'C-2', N'Prague', N'Rotterdam', '2026-11-25', '2026-12-04', 40.00, 45.00, 4, 1, N'ACTIVE', N'EMAIL'),
    (N'O-2004', N'C-3', N'Prague', N'Utrecht', '2026-11-27', '2026-12-06', 55.00, 42.00, 4, 1, N'ACTIVE', N'CONTRACT'),
    (N'O-2005', N'C-1', N'Prague', N'Hamburg', '2026-11-22', '2026-12-10', 100.00, 46.00, 3, 1, N'ACTIVE', N'CONTRACT'),
    (N'O-2006', N'C-3', N'Utrecht', N'Hamburg', '2026-11-21', '2026-12-05', 60.00, 42.00, 2, 1, N'ACTIVE', N'CONTRACT'),
    (N'O-2007', N'C-5', N'Amsterdam', N'Hamburg', '2026-11-23', '2026-11-30', 80.00, 40.00, 2, 1, N'ACTIVE', N'EMAIL'),
    (N'O-2008', N'C-2', N'Rotterdam', N'Hamburg', '2026-11-24', '2026-12-04', 40.00, 48.00, 4, 0, N'ACTIVE', N'EMAIL'),
    (N'O-2009', N'C-4', N'Den Haag', N'Prague', '2026-11-20', '2026-11-28', 60.00, 52.00, 2, 1, N'ACTIVE', N'EMAIL'),
    (N'O-2010', N'C-6', N'Duisburg', N'Prague', '2026-11-21', '2026-12-01', 70.00, 39.00, 3, 1, N'EXPIRED', N'CONTRACT'),
    (N'O-2011', N'C-2', N'Prague', N'Rotterdam', '2026-11-19', '2026-11-25', 30.00, 44.00, 4, 1, N'WITHDRAWN', N'EMAIL'),
    (N'O-2012', N'C-4', N'Rotterdam', N'Prague', '2026-11-18', '2026-11-22', 50.00, 41.00, 2, 1, N'ACTIVE', N'EMAIL');
GO

INSERT INTO ops.shipments (
    id, reference, origin, destination, pickup_date, pickup_window,
    cargo_description, volume_m3, contact_name, contact_email, handling_notes,
    status, created_at, updated_at
) VALUES
    (N'S-1001', N'MP-2026-1001', N'Prague', N'Amsterdam', '2026-11-24', N'Morning', N'Furniture components', 24.00, N'Demo Shipper A', N'shipper-a@example.test', NULL, N'REQUESTED', '2026-11-08T09:00:00', '2026-11-08T09:00:00'),
    (N'S-1002', N'MP-2026-1002', N'Brno', N'Amsterdam', '2026-11-25', N'Morning', N'Retail fixtures', 36.00, N'Demo Shipper B', N'shipper-b@example.test', NULL, N'ASSIGNED', '2026-11-09T10:00:00', '2026-11-10T09:00:00'),
    (N'S-1003', N'MP-2026-1003', N'Ostrava', N'Utrecht', '2026-11-26', N'Afternoon', N'Packaging material', 18.00, N'Demo Shipper C', N'shipper-c@example.test', NULL, N'REQUESTED', '2026-11-10T11:00:00', '2026-11-10T11:00:00'),
    (N'S-1004', N'MP-2026-1004', N'Vienna', N'Amsterdam', '2026-11-27', N'Morning', N'Electrical goods', 42.00, N'Demo Shipper D', N'shipper-d@example.test', NULL, N'REQUESTED', '2026-11-11T12:00:00', '2026-11-11T12:00:00'),
    (N'S-1005', N'MP-2026-1005', N'Krakow', N'Rotterdam', '2026-11-30', N'Morning', N'Machinery parts', 55.00, N'Demo Shipper E', N'shipper-e@example.test', NULL, N'REQUESTED', '2026-11-12T08:00:00', '2026-11-12T08:00:00'),
    (N'S-1006', N'MP-2026-1006', N'Prague', N'Utrecht', '2026-11-19', N'Afternoon', N'Printed materials', 12.00, N'Demo Shipper F', N'shipper-f@example.test', NULL, N'IN_TRANSIT', '2026-11-05T08:00:00', '2026-11-12T14:30:00'),
    (N'S-1007', N'MP-2026-1007', N'Brno', N'Utrecht', '2026-12-02', N'Morning', N'Furniture', 80.00, N'Demo Shipper G', N'shipper-g@example.test', N'Call before delivery', N'REQUESTED', '2026-11-14T09:00:00', '2026-11-14T09:00:00'),
    (N'S-1008', N'MP-2026-1008', N'Prague', N'Rotterdam', '2026-11-11', N'Morning', N'Textiles', 28.00, N'Demo Shipper H', N'shipper-h@example.test', NULL, N'DELIVERED', '2026-11-02T09:00:00', '2026-11-15T16:00:00'),
    (N'S-1009', N'MP-2026-1009', N'Prague', N'Hamburg', '2026-11-25', N'Morning', N'Industrial components', 45.00, N'Demo Shipper I', N'shipper-i@example.test', NULL, N'REQUESTED', '2026-11-15T09:00:00', '2026-11-15T09:00:00'),
    (N'S-1010', N'MP-2026-1010', N'Amsterdam', N'Hamburg', '2026-11-26', N'Afternoon', N'Beverages', 30.00, N'Demo Shipper J', N'shipper-j@example.test', NULL, N'REQUESTED', '2026-11-16T10:00:00', '2026-11-16T10:00:00'),
    (N'S-1011', N'MP-2026-1011', N'Prague', N'Hamburg', '2026-11-24', N'Morning', N'Electronics', 40.00, N'Demo Shipper K', N'shipper-k@example.test', NULL, N'ASSIGNED', '2026-11-13T09:00:00', '2026-11-17T11:00:00'),
    (N'S-1012', N'MP-2026-1012', N'Rotterdam', N'Hamburg', '2026-11-27', N'Morning', N'Paper rolls', 55.00, N'Demo Shipper L', N'shipper-l@example.test', NULL, N'REQUESTED', '2026-11-17T12:00:00', '2026-11-17T12:00:00');
GO

INSERT INTO ops.assignments (id, shipment_id, offer_id, assigned_at, status) VALUES
    (N'A-3001', N'S-1002', N'O-2002', '2026-11-10T09:00:00', N'ACTIVE'),
    (N'A-3002', N'S-1006', N'O-2004', '2026-11-12T14:30:00', N'ACTIVE'),
    (N'A-3003', N'S-1008', N'O-2001', '2026-11-08T08:15:00', N'COMPLETED'),
    (N'A-3004', N'S-1011', N'O-2005', '2026-11-17T11:00:00', N'ACTIVE');
GO

INSERT INTO ops.campaigns (id, target_country, target_routes_json, criteria_json, status, created_at) VALUES
    (N'CMP-1', N'NL', N'[{"origin":"Rotterdam","destination":"Prague"},{"origin":"Utrecht","destination":"Prague"}]', N'{"min_capacity_m3":40}', N'COMPLETED', '2026-11-10T08:00:00');
GO

INSERT INTO ops.partner_leads (
    id, campaign_id, carrier_name, domain, city, contact_email, routes_json,
    groupage, capacity_m3, lead_time_days, rate_eur_per_m3, score, status,
    next_action, last_reply_intent, last_contacted_at, created_at
) VALUES
    (N'L-1', N'CMP-1', N'Van Dijk Transport BV', N'vandijktransport.test', N'Rotterdam', N'planning@vandijktransport.test',
     N'[{"origin":"Rotterdam","destination":"Prague"}]', 1, 120.00, 3, 37.00, 92.00, N'SCORED',
     N'Review evidence and prepare a simulated draft.', NULL, NULL, '2026-11-10T09:00:00'),
    (N'L-2', N'CMP-1', N'Maas & Waal Cargo BV', N'maasenwaal.test', N'Nijmegen', N'sales@maasenwaal.test',
     N'[{"origin":"Rotterdam","destination":"Prague"}]', 1, 40.00, 4, 45.00, 78.00, N'REPLIED',
     N'Decide whether to accept the counteroffer.', N'COUNTEROFFER', '2026-11-12T10:00:00', '2026-11-10T09:05:00'),
    (N'L-3', N'CMP-1', N'Noordzee Groupage BV', N'noordzeegroupage.test', N'Utrecht', N'info@noordzeegroupage.test',
     N'[{"origin":"Utrecht","destination":"Prague"}]', 1, 55.00, 2, 42.00, 85.00, N'AWAITING_APPROVAL',
     N'Approve or reject the simulated Dutch outreach draft.', NULL, NULL, '2026-11-10T09:10:00'),
    (N'L-4', N'CMP-1', N'Zuidwest Vracht', N'zuidwestvracht.test', N'Breda', N'info@zuidwestvracht.test',
     N'[]', 0, NULL, NULL, NULL, 35.00, N'DECLINED',
     N'No follow-up: carrier does not serve Czech routes.', N'DECLINED', '2026-11-11T09:00:00', '2026-11-10T09:15:00'),
    (N'L-5', N'CMP-1', N'Brabant Bulkwagen', N'brabantbulkwagen.test', N'Eindhoven', N'planning@brabantbulkwagen.test',
     N'[{"origin":"Eindhoven","destination":"Prague"}]', 0, 70.00, 3, NULL, 64.00, N'REPLIED',
     N'Review the interested reply and decide qualification.', N'INTERESTED', '2026-11-14T09:00:00', '2026-11-10T09:20:00'),
    (N'L-6', N'CMP-1', N'Randstad Stadsdistributie', N'randstadstadsdistributie.test', N'Rotterdam', N'planning@randstadstadsdistributie.test',
     N'[{"origin":"Rotterdam","destination":"Prague"}]', 1, 45.00, 2, 44.00, 71.00, N'SCORED',
     N'Review evidence, then generate a simulated draft.', NULL, NULL, '2026-11-10T09:25:00');
GO

INSERT INTO ops.partner_conversations (
    id, lead_id, direction, subject, body, classification, simulated, created_at
) VALUES
    (N'CONV-1', N'L-2', N'OUTBOUND', N'Kennismaking groupage Praag/Rotterdam',
     N'[SIMULATIE] Wij zoeken een groupagepartner voor de lijn Rotterdam-Praag.', NULL, 1, '2026-11-11T09:00:00'),
    (N'CONV-2', N'L-2', N'INBOUND', N'Re: Kennismaking groupage Praag/Rotterdam',
     N'Wij kunnen Rotterdam-Praag aanbieden voor EUR 44 per m3, minimaal 40 m3.', N'COUNTEROFFER', 1, '2026-11-12T10:00:00'),
    (N'CONV-3', N'L-5', N'OUTBOUND', N'Volledige ladingen naar Praag',
     N'[SIMULATIE] Heeft u capaciteit voor volledige ladingen Eindhoven-Praag?', NULL, 1, '2026-11-13T09:00:00'),
    (N'CONV-4', N'L-5', N'INBOUND', N'Re: Volledige ladingen naar Praag',
     N'Ja, wij zijn geinteresseerd. Laat ons de week en het volume weten.', N'INTERESTED', 1, '2026-11-14T09:00:00'),
    (N'CONV-5', N'L-4', N'INBOUND', N'Re: Groupage naar Tsjechie',
     N'Wij rijden niet op Tsjechie of Midden-Europa; ons werkgebied is Zuidwest-Nederland.', N'DECLINED', 1, '2026-11-11T09:00:00');
GO
