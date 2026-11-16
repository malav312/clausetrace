CREATE TABLE IF NOT EXISTS bundles (
 id text PRIMARY KEY, title text NOT NULL, description text NOT NULL DEFAULT '', sample boolean NOT NULL DEFAULT false,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS documents (
 id text PRIMARY KEY, bundle_id text NOT NULL REFERENCES bundles(id), filename text NOT NULL,
 role text NOT NULL DEFAULT 'agreement', status text NOT NULL DEFAULT 'queued', error text,
 sha256 text NOT NULL, storage_path text NOT NULL, blocks jsonb NOT NULL DEFAULT '[]',
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(bundle_id,sha256)
);
CREATE TABLE IF NOT EXISTS jobs (
 id text PRIMARY KEY, bundle_id text NOT NULL REFERENCES bundles(id), document_id text REFERENCES documents(id),
 kind text NOT NULL, mode text NOT NULL DEFAULT 'extractive', state text NOT NULL DEFAULT 'queued',
 attempts integer NOT NULL DEFAULT 0, lease_token text, lease_until timestamptz, available_at timestamptz NOT NULL DEFAULT now(),
 error text, created_at timestamptz NOT NULL DEFAULT now(), completed_at timestamptz
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_review ON jobs(bundle_id) WHERE kind='review' AND state IN ('queued','running');
CREATE TABLE IF NOT EXISTS reviews (
 id text PRIMARY KEY, bundle_id text NOT NULL REFERENCES bundles(id), job_id text UNIQUE REFERENCES jobs(id),
 mode text NOT NULL, findings jsonb NOT NULL, elapsed_ms integer NOT NULL DEFAULT 0,
 metadata jsonb NOT NULL DEFAULT '{}', created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS review_events (
 id text PRIMARY KEY, bundle_id text NOT NULL REFERENCES bundles(id), review_id text NOT NULL REFERENCES reviews(id),
 finding_id text NOT NULL, action text NOT NULL CHECK (action IN ('accepted','flagged','corrected')),
 note text NOT NULL DEFAULT '', actor text NOT NULL DEFAULT 'Local reviewer', created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS documents_bundle ON documents(bundle_id);
CREATE INDEX IF NOT EXISTS reviews_bundle ON reviews(bundle_id,created_at DESC);
CREATE INDEX IF NOT EXISTS jobs_available ON jobs(state,available_at);

ALTER TABLE jobs ADD COLUMN IF NOT EXISTS request_metadata jsonb NOT NULL DEFAULT '{}';
CREATE TABLE IF NOT EXISTS ai_attempts (
 job_id text PRIMARY KEY REFERENCES jobs(id),
 bundle_id text NOT NULL REFERENCES bundles(id),
 state text NOT NULL DEFAULT 'started',
 metadata jsonb NOT NULL DEFAULT '{}',
 error text,
 created_at timestamptz NOT NULL DEFAULT now(),
 completed_at timestamptz
);
