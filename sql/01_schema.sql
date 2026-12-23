-- Ethiopian Market Price Monitor: schema. Run on an EMPTY database.
CREATE TABLE market (                 -- one row = one WFP market
  market_id   integer PRIMARY KEY,
  name        text NOT NULL,
  countryiso3 char(3) NOT NULL,
  admin1      text,
  admin2      text,
  latitude    numeric CHECK (latitude BETWEEN -90 AND 90),
  longitude   numeric CHECK (longitude BETWEEN -180 AND 180)
);

CREATE TABLE commodity (              -- one row = one WFP commodity
  commodity_id integer PRIMARY KEY,
  name         text NOT NULL,
  category     text NOT NULL
);

CREATE TABLE import_run (             -- one row = one execution of the import
  import_id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  run_at          timestamptz NOT NULL DEFAULT now(),
  run_by          text NOT NULL DEFAULT session_user,
  price_sha256    text NOT NULL,
  market_sha256   text NOT NULL,
  loaded          integer NOT NULL DEFAULT 0 CHECK (loaded >= 0),
  already_present integer NOT NULL DEFAULT 0 CHECK (already_present >= 0),
  rejected        integer NOT NULL DEFAULT 0 CHECK (rejected >= 0)
);

CREATE TABLE import_rejection (       -- one row = one rejected CSV line in one run
  import_id   bigint  NOT NULL REFERENCES import_run,
  source_file text    NOT NULL,
  line_no     integer NOT NULL,
  reason      text    NOT NULL,
  raw         jsonb   NOT NULL,
  PRIMARY KEY (import_id, source_file, line_no)
);

CREATE TABLE price_observation (      -- one row = one price of one series at one market in one month
  obs_id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  market_id    integer NOT NULL REFERENCES market,
  commodity_id integer NOT NULL REFERENCES commodity,
  obs_date     date    NOT NULL,
  obs_month    date    NOT NULL GENERATED ALWAYS AS
               (make_date(EXTRACT(YEAR FROM obs_date)::int, EXTRACT(MONTH FROM obs_date)::int, 1)) STORED,
  unit         text    NOT NULL,
  pricetype    text    NOT NULL,
  currency     text    NOT NULL,
  priceflag    text    NOT NULL CHECK (priceflag IN ('actual','aggregate','actual,aggregate')),
  price        numeric NOT NULL CHECK (price > 0),
  usdprice     numeric CHECK (usdprice >= 0),
  is_test      boolean NOT NULL DEFAULT false,
  import_id    bigint  REFERENCES import_run,
  CONSTRAINT one_price_per_series_month
    UNIQUE (market_id, commodity_id, obs_month, unit, pricetype, currency),
  CONSTRAINT source_rows_have_import CHECK (is_test OR import_id IS NOT NULL)
);

CREATE TABLE review_case (            -- one row = one review of one observation
  case_id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  obs_id          bigint NOT NULL REFERENCES price_observation,
  reason          text NOT NULL CHECK (btrim(reason) <> ''),
  priority        text NOT NULL DEFAULT 'normal' CHECK (priority IN ('normal','high')),
  status          text NOT NULL DEFAULT 'open' CHECK (status IN ('open','resolved')),
  opened_by       text NOT NULL DEFAULT session_user,
  opened_at       timestamptz NOT NULL DEFAULT clock_timestamp(),
  decision        text CHECK (decision IN ('Keep','Follow up','Insufficient evidence')),
  decision_reason text CHECK (btrim(decision_reason) <> ''),
  resolved_at     timestamptz,
  CONSTRAINT open_or_fully_resolved CHECK (
    (status = 'open' AND decision IS NULL AND decision_reason IS NULL AND resolved_at IS NULL) OR
    (status = 'resolved' AND decision IS NOT NULL AND decision_reason IS NOT NULL AND resolved_at IS NOT NULL))
);
CREATE UNIQUE INDEX one_open_case_per_observation ON review_case (obs_id) WHERE status = 'open';

CREATE TABLE case_audit (             -- one row = the audit record of one resolution
  audit_id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  case_id     bigint NOT NULL UNIQUE REFERENCES review_case,
  reviewer    text NOT NULL,
  resolved_at timestamptz NOT NULL,
  decision    text NOT NULL,
  reason      text NOT NULL
);

-- Cases start open, resolved cases are frozen, and the database sets the resolution time.
CREATE FUNCTION guard_case() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'review cases are never deleted'; END IF;
  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'open' THEN RAISE EXCEPTION 'a new case must be open'; END IF;
    RETURN NEW;
  END IF;
  IF OLD.status = 'resolved' THEN RAISE EXCEPTION 'case % is already resolved', OLD.case_id; END IF;
  IF NEW.obs_id <> OLD.obs_id THEN RAISE EXCEPTION 'a case cannot move to another observation'; END IF;
  IF NEW.status = 'resolved' THEN NEW.resolved_at := clock_timestamp(); END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER case_guard BEFORE INSERT OR UPDATE OR DELETE ON review_case
  FOR EACH ROW EXECUTE FUNCTION guard_case();

-- The audit row is written by the database, so manual SQL is audited too.
CREATE FUNCTION audit_resolution() RETURNS trigger LANGUAGE plpgsql
SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  INSERT INTO case_audit (case_id, reviewer, resolved_at, decision, reason)
  VALUES (NEW.case_id, session_user, NEW.resolved_at, NEW.decision, NEW.decision_reason);
  RETURN NULL;
END $$;
CREATE TRIGGER case_audit_on_resolve AFTER UPDATE ON review_case FOR EACH ROW
  WHEN (OLD.status = 'open' AND NEW.status = 'resolved') EXECUTE FUNCTION audit_resolution();

CREATE VIEW v_price AS
  SELECT o.obs_id, o.market_id, m.name AS market, m.admin1, m.admin2,
         o.commodity_id, c.name AS commodity, o.obs_date, o.obs_month,
         o.unit, o.pricetype, o.currency, o.priceflag, o.price
  FROM price_observation o
  JOIN market m USING (market_id)
  JOIN commodity c USING (commodity_id)
  WHERE NOT o.is_test;

CREATE MATERIALIZED VIEW monthly_series_summary AS
  SELECT commodity_id, unit, pricetype, currency, obs_month, priceflag,
         count(*) AS markets, round(avg(price),2) AS avg_price,
         min(price) AS min_price, max(price) AS max_price
  FROM price_observation WHERE NOT is_test
  GROUP BY commodity_id, unit, pricetype, currency, obs_month, priceflag;
CREATE UNIQUE INDEX ON monthly_series_summary (commodity_id, unit, pricetype, currency, obs_month, priceflag);

CREATE FUNCTION refresh_summaries() RETURNS void LANGUAGE plpgsql
SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN REFRESH MATERIALIZED VIEW monthly_series_summary; END $$;
