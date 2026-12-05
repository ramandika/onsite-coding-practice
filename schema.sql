-- qwello-exam demo schema. Events are at-least-once from the vendor:
-- dedup happens here (ON CONFLICT node_id + event_id), ordering is resolved at read time.
CREATE TABLE IF NOT EXISTS nodes (
  node_id       TEXT PRIMARY KEY,
  site          TEXT NOT NULL,
  lat           REAL NOT NULL,
  lon           REAL NOT NULL,
  registered_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
  event_id    TEXT NOT NULL,
  node_id     TEXT NOT NULL REFERENCES nodes(node_id),
  ts          TEXT NOT NULL,
  kind        TEXT NOT NULL,   -- start | meter | heartbeat | fault | stop
  kw          REAL,            -- unit None/W: power in kW (W normalized at ingest); NULL when unit = Wh
  payload     TEXT,
  received_at TEXT NOT NULL,
  txn         TEXT,            -- optional transaction/session id (per txn, per node)
  seq         INTEGER,         -- optional per-txn sequence number (2.0.1 TransactionEvent seqNo analog); /sessions gaps partitions by txn
  offline     INTEGER,         -- 0/1, set on replayed buffered events
  energy_wh   REAL,            -- cumulative energy register (unit = Wh); kw is NULL on these rows
  -- per-station scope (OCPP 2.0: station-generated ids are unique *on this Charging Station* — UUID is only
  -- a recommendation; a factory-reset counter replay must not quarantine another station's events.
  -- Real CSMSs, e.g. SteVe, namespace by charge box too). shortcut: a same-node counter restart after
  -- factory reset still quarantines its own replays — needs a vendor reset signal the API does not carry.
  PRIMARY KEY (node_id, event_id)
);

CREATE INDEX IF NOT EXISTS idx_events_node_ts ON events(node_id, ts DESC);

-- doc §4 natural key: a retried StartTransaction under a new event_id must not open a second session —
-- the app-level SELECT-then-INSERT is only best-effort, so the DB enforces the invariant itself
-- (concurrent races surface as IntegrityError and are acked as duplicate/conflicting_duplicate)
CREATE UNIQUE INDEX IF NOT EXISTS idx_events_start_nk_txn ON events(node_id, ts, txn) WHERE kind = 'start' AND txn IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_events_start_nk_null_txn ON events(node_id, ts) WHERE kind = 'start' AND txn IS NULL;

-- same event_id, different payload = vendor bug; every observation is kept, nothing is silently dropped
CREATE TABLE IF NOT EXISTS quarantine (
  event_id TEXT NOT NULL,
  node_id  TEXT NOT NULL,
  ts       TEXT NOT NULL,
  kind     TEXT NOT NULL,
  kw       REAL,
  payload  TEXT,
  seen_at  TEXT NOT NULL,
  raw      TEXT                -- original event JSON, so a quarantined event can be re-ingested losslessly
);

-- identical vendor retry of a quarantined event is one observation, not 24h of rows;
-- different payload for the same event_id stays recordable (key includes payload, not kw:
-- sqlite stores NaN as NULL and NULLs are always distinct in a unique index)
CREATE UNIQUE INDEX IF NOT EXISTS idx_quarantine_obs ON quarantine(event_id, node_id, ts, kind, payload);
