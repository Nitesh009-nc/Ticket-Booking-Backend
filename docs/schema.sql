-- EventFlow database schema (PostgreSQL 16)
--
-- Reference only. The running application creates these objects automatically
-- on startup from the SQLAlchemy models via `Base.metadata.create_all`.
-- Keep this file in sync when models change, or regenerate it from the metadata.

CREATE TABLE users (
    id UUID NOT NULL,
    email VARCHAR(320) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL,
    is_active BOOLEAN NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_users PRIMARY KEY (id),
    CONSTRAINT ck_users_user_role CHECK (role IN ('user', 'admin'))
);

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE TABLE events (
    id UUID NOT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT,
    venue VARCHAR(255) NOT NULL,
    starts_at TIMESTAMP WITH TIME ZONE NOT NULL,
    status VARCHAR(20) NOT NULL,
    created_by UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_events PRIMARY KEY (id),
    CONSTRAINT ck_events_event_status CHECK (status IN ('draft', 'published', 'cancelled', 'completed')),
    CONSTRAINT fk_events_created_by_users FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE RESTRICT
);

CREATE INDEX ix_events_starts_at ON events (starts_at);

CREATE INDEX ix_events_status ON events (status);

CREATE TABLE idempotency_keys (
    id UUID NOT NULL,
    user_id UUID NOT NULL,
    endpoint VARCHAR(100) NOT NULL,
    key VARCHAR(255) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    response_status INTEGER,
    response_body JSON,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_idempotency_keys PRIMARY KEY (id),
    CONSTRAINT uq_idempotency_keys_user_id_endpoint_key UNIQUE (user_id, endpoint, key),
    CONSTRAINT fk_idempotency_keys_user_id_users FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_idempotency_keys_created_at ON idempotency_keys (created_at);

CREATE TABLE ticket_tiers (
    id UUID NOT NULL,
    event_id UUID NOT NULL,
    name VARCHAR(100) NOT NULL,
    price_cents INTEGER NOT NULL,
    total_quantity INTEGER NOT NULL,
    available_quantity INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_ticket_tiers PRIMARY KEY (id),
    CONSTRAINT uq_ticket_tiers_event_id_name UNIQUE (event_id, name),
    CONSTRAINT ck_ticket_tiers_price_cents_nonnegative CHECK (price_cents >= 0),
    CONSTRAINT ck_ticket_tiers_total_quantity_positive CHECK (total_quantity > 0),
    CONSTRAINT ck_ticket_tiers_available_quantity_range CHECK (available_quantity >= 0 AND available_quantity <= total_quantity),
    CONSTRAINT fk_ticket_tiers_event_id_events FOREIGN KEY (event_id) REFERENCES events (id) ON DELETE CASCADE
);

CREATE INDEX ix_ticket_tiers_event_id ON ticket_tiers (event_id);

CREATE TABLE reservations (
    id UUID NOT NULL,
    user_id UUID NOT NULL,
    tier_id UUID NOT NULL,
    quantity INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    confirmed_at TIMESTAMP WITH TIME ZONE,
    cancelled_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_reservations PRIMARY KEY (id),
    CONSTRAINT ck_reservations_quantity_positive CHECK (quantity > 0),
    CONSTRAINT fk_reservations_user_id_users FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_reservations_tier_id_ticket_tiers FOREIGN KEY (tier_id) REFERENCES ticket_tiers (id) ON DELETE RESTRICT,
    CONSTRAINT ck_reservations_reservation_status CHECK (status IN ('held', 'confirmed', 'cancelled', 'expired'))
);

CREATE INDEX ix_reservations_status_expires_at ON reservations (status, expires_at);

CREATE INDEX ix_reservations_tier_id ON reservations (tier_id);

CREATE INDEX ix_reservations_user_id ON reservations (user_id);

CREATE TABLE payments (
    id UUID NOT NULL,
    reservation_id UUID NOT NULL,
    amount_cents INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL,
    provider_ref VARCHAR(100),
    card_last4 VARCHAR(4),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_payments PRIMARY KEY (id),
    CONSTRAINT ck_payments_amount_cents_nonnegative CHECK (amount_cents >= 0),
    CONSTRAINT fk_payments_reservation_id_reservations FOREIGN KEY (reservation_id) REFERENCES reservations (id) ON DELETE CASCADE,
    CONSTRAINT ck_payments_payment_status CHECK (status IN ('pending', 'succeeded', 'failed'))
);

CREATE INDEX ix_payments_reservation_id ON payments (reservation_id);
