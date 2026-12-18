-- MyParcelOps schema. Re-runnable: drops and recreates the ops objects.
USE MyParcelOps;
GO

IF SCHEMA_ID(N'ops') IS NULL
BEGIN
    EXEC(N'CREATE SCHEMA ops;');
END
GO

-- Drop dependent views first, then tables in reverse dependency order.
DROP VIEW IF EXISTS ops.v_pending_actions;
DROP VIEW IF EXISTS ops.v_capacity_gaps;
DROP VIEW IF EXISTS ops.v_offer_free_capacity;
GO

DROP TABLE IF EXISTS ops.partner_conversations;
DROP TABLE IF EXISTS ops.partner_leads;
DROP TABLE IF EXISTS ops.campaigns;
DROP TABLE IF EXISTS ops.assignments;
DROP TABLE IF EXISTS ops.shipments;
DROP TABLE IF EXISTS ops.capacity_offers;
DROP TABLE IF EXISTS ops.carriers;
DROP TABLE IF EXISTS ops.settings;
GO

CREATE TABLE ops.settings (
    [key] NVARCHAR(64) NOT NULL PRIMARY KEY,
    value NVARCHAR(256) NOT NULL
);
GO

CREATE TABLE ops.carriers (
    id NVARCHAR(16) NOT NULL PRIMARY KEY,
    name NVARCHAR(200) NOT NULL,
    city NVARCHAR(100) NOT NULL,
    country NVARCHAR(8) NOT NULL CONSTRAINT df_carriers_country DEFAULT 'NL',
    contact_email NVARCHAR(200) NOT NULL,
    status NVARCHAR(16) NOT NULL CONSTRAINT df_carriers_status DEFAULT 'ACTIVE'
        CONSTRAINT ck_carriers_status CHECK (status IN ('ACTIVE', 'INACTIVE'))
);
GO

CREATE TABLE ops.capacity_offers (
    id NVARCHAR(16) NOT NULL PRIMARY KEY,
    carrier_id NVARCHAR(16) NOT NULL
        CONSTRAINT fk_offers_carrier REFERENCES ops.carriers(id),
    origin NVARCHAR(100) NOT NULL,
    destination NVARCHAR(100) NOT NULL,
    available_from DATE NOT NULL,
    available_to DATE NOT NULL,
    capacity_m3 DECIMAL(10, 2) NOT NULL
        CONSTRAINT ck_offers_capacity CHECK (capacity_m3 > 0),
    rate_eur_per_m3 DECIMAL(10, 2) NULL,
    lead_time_days INT NOT NULL CONSTRAINT df_offers_lead DEFAULT 0,
    groupage BIT NOT NULL CONSTRAINT df_offers_groupage DEFAULT 1,
    status NVARCHAR(16) NOT NULL CONSTRAINT df_offers_status DEFAULT 'ACTIVE'
        CONSTRAINT ck_offers_status CHECK (status IN ('ACTIVE', 'EXPIRED', 'WITHDRAWN')),
    source NVARCHAR(16) NOT NULL CONSTRAINT df_offers_source DEFAULT 'MANUAL'
        CONSTRAINT ck_offers_source CHECK (source IN ('CONTRACT', 'EMAIL', 'PHONE', 'MANUAL')),
    CONSTRAINT ck_offers_window CHECK (available_to >= available_from)
);
GO

CREATE TABLE ops.shipments (
    id NVARCHAR(16) NOT NULL PRIMARY KEY,
    reference NVARCHAR(32) NOT NULL,
    origin NVARCHAR(100) NOT NULL,
    destination NVARCHAR(100) NOT NULL,
    pickup_date DATE NOT NULL,
    pickup_window NVARCHAR(64) NULL,
    cargo_description NVARCHAR(300) NOT NULL,
    volume_m3 DECIMAL(10, 2) NOT NULL
        CONSTRAINT ck_shipments_volume CHECK (volume_m3 > 0),
    contact_name NVARCHAR(200) NOT NULL,
    contact_email NVARCHAR(200) NOT NULL,
    handling_notes NVARCHAR(500) NULL,
    status NVARCHAR(16) NOT NULL CONSTRAINT df_shipments_status DEFAULT 'REQUESTED'
        CONSTRAINT ck_shipments_status CHECK (
            status IN ('REQUESTED', 'MATCHED', 'ASSIGNED', 'IN_TRANSIT', 'DELIVERED', 'CANCELLED')
        ),
    created_at DATETIME2 NOT NULL,
    updated_at DATETIME2 NOT NULL
);
GO

CREATE TABLE ops.assignments (
    id NVARCHAR(16) NOT NULL PRIMARY KEY,
    shipment_id NVARCHAR(16) NOT NULL UNIQUE
        CONSTRAINT fk_assignments_shipment REFERENCES ops.shipments(id),
    offer_id NVARCHAR(16) NOT NULL
        CONSTRAINT fk_assignments_offer REFERENCES ops.capacity_offers(id),
    assigned_at DATETIME2 NOT NULL,
    status NVARCHAR(16) NOT NULL CONSTRAINT df_assignments_status DEFAULT 'ACTIVE'
        CONSTRAINT ck_assignments_status CHECK (status IN ('ACTIVE', 'COMPLETED', 'CANCELLED'))
);
GO

CREATE TABLE ops.campaigns (
    id NVARCHAR(16) NOT NULL PRIMARY KEY,
    target_country NVARCHAR(8) NOT NULL CONSTRAINT df_campaigns_country DEFAULT 'NL',
    target_routes_json NVARCHAR(MAX) NOT NULL,
    criteria_json NVARCHAR(MAX) NOT NULL,
    status NVARCHAR(16) NOT NULL CONSTRAINT df_campaigns_status DEFAULT 'DRAFT'
        CONSTRAINT ck_campaigns_status CHECK (status IN ('DRAFT', 'RUNNING', 'COMPLETED')),
    created_at DATETIME2 NOT NULL
);
GO

CREATE TABLE ops.partner_leads (
    id NVARCHAR(16) NOT NULL PRIMARY KEY,
    campaign_id NVARCHAR(16) NULL
        CONSTRAINT fk_leads_campaign REFERENCES ops.campaigns(id),
    carrier_name NVARCHAR(200) NOT NULL,
    domain NVARCHAR(200) NULL,
    city NVARCHAR(100) NOT NULL,
    contact_email NVARCHAR(200) NOT NULL,
    routes_json NVARCHAR(MAX) NOT NULL,
    groupage BIT NOT NULL CONSTRAINT df_leads_groupage DEFAULT 1,
    capacity_m3 DECIMAL(10, 2) NULL,
    lead_time_days INT NULL,
    rate_eur_per_m3 DECIMAL(10, 2) NULL,
    score DECIMAL(6, 2) NOT NULL,
    status NVARCHAR(24) NOT NULL
        CONSTRAINT ck_leads_status CHECK (
            status IN (
                'NEW', 'SCORED', 'DRAFTED', 'AWAITING_APPROVAL', 'APPROVED',
                'REJECTED', 'CONTACTED', 'REPLIED', 'QUALIFIED', 'DECLINED'
            )
        ),
    next_action NVARCHAR(300) NULL,
    last_reply_intent NVARCHAR(24) NULL
        CONSTRAINT ck_leads_reply CHECK (
            last_reply_intent IS NULL OR last_reply_intent IN (
                'INTERESTED', 'DECLINED', 'CLARIFICATION', 'COUNTEROFFER', 'AMBIGUOUS'
            )
        ),
    last_contacted_at DATETIME2 NULL,
    created_at DATETIME2 NOT NULL
);
GO

CREATE TABLE ops.partner_conversations (
    id NVARCHAR(16) NOT NULL PRIMARY KEY,
    lead_id NVARCHAR(16) NOT NULL
        CONSTRAINT fk_conversations_lead REFERENCES ops.partner_leads(id),
    direction NVARCHAR(16) NOT NULL
        CONSTRAINT ck_conversations_direction CHECK (direction IN ('OUTBOUND', 'INBOUND')),
    subject NVARCHAR(300) NOT NULL,
    body NVARCHAR(MAX) NOT NULL,
    classification NVARCHAR(24) NULL,
    simulated BIT NOT NULL CONSTRAINT df_conversations_simulated DEFAULT 1,
    created_at DATETIME2 NOT NULL
);
GO
