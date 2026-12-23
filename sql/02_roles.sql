-- Group roles (no passwords here). Login users are created by scripts/create_users.py.
DO $$ DECLARE r text; BEGIN
  FOREACH r IN ARRAY ARRAY['pm_analyst','pm_reviewer','pm_importer'] LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('CREATE ROLE %I NOLOGIN', r);
    END IF;
  END LOOP;
END $$;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON FUNCTION refresh_summaries(), audit_resolution() FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO pm_analyst, pm_reviewer, pm_importer;

GRANT SELECT ON market, commodity, price_observation, v_price, monthly_series_summary,
                review_case, case_audit TO pm_analyst, pm_reviewer;

GRANT INSERT (obs_id, reason, priority) ON review_case TO pm_reviewer;
GRANT UPDATE (status, decision, decision_reason) ON review_case TO pm_reviewer;

GRANT SELECT, INSERT ON market, commodity, price_observation, import_rejection TO pm_importer;
GRANT SELECT, INSERT, UPDATE ON import_run TO pm_importer;
GRANT EXECUTE ON FUNCTION refresh_summaries() TO pm_importer;
