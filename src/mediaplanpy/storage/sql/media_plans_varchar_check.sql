-- mediaplanpy: read-only check to run before and after media_plans_varchar_to_text.sql.
-- Shows the column types of the media plan table, and every view that uses it.
--
--   psql -d <database> -f media_plans_varchar_check.sql
--   psql -d <database> -v schema=public -v table=media_plans -f media_plans_varchar_check.sql
--
-- Done when only 2 columns are character varying (workspace_id, workspace_name).
-- The views and their owners should be the same before and after.
\set ON_ERROR_STOP on
\pset pager off
\if :{?schema}
\else
  \set schema public
\endif
\if :{?table}
\else
  \set table media_plans
\endif

SELECT data_type, count(*) AS columns FROM information_schema.columns
WHERE table_schema = :'schema' AND table_name = :'table' AND data_type IN ('text', 'character varying')
GROUP BY 1 ORDER BY 1;

WITH RECURSIVE deps AS (
  SELECT format('%I.%I', :'schema', :'table')::regclass::oid AS id
  UNION
  SELECT r.ev_class FROM deps
  JOIN pg_depend d ON d.refclassid = 'pg_class'::regclass AND d.refobjid = deps.id AND d.classid = 'pg_rewrite'::regclass
  JOIN pg_rewrite r ON r.oid = d.objid
)
SELECT c.oid::regclass AS view, c.relkind AS kind, pg_get_userbyid(c.relowner) AS owner, c.relacl AS grants
FROM deps JOIN pg_class c ON c.oid = deps.id WHERE c.relkind IN ('v', 'm') ORDER BY 1;
