CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE app_user (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email TEXT NOT NULL UNIQUE,
  time_zone TEXT NOT NULL DEFAULT 'UTC',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE medication (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES app_user(id),
  name TEXT NOT NULL,
  strength TEXT,
  form TEXT,
  instructions TEXT,
  status TEXT NOT NULL DEFAULT 'active'
    CHECK (status IN ('active', 'discontinued')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE dose_event (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  medication_id UUID NOT NULL REFERENCES medication(id),
  scheduled_for TIMESTAMPTZ NOT NULL,
  status TEXT NOT NULL
    CHECK (status IN ('taken', 'skipped', 'not_recorded')),
  recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  note TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX medication_user_status_idx
  ON medication(user_id, status);

CREATE INDEX dose_event_medication_time_idx
  ON dose_event(medication_id, scheduled_for DESC);

INSERT INTO app_user (id, email, time_zone)
VALUES (
  '00000000-0000-4000-8000-000000000001',
  'local-demo@example.invalid',
  'UTC'
);
