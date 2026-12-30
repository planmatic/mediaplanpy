-- mediaplanpy: change the VARCHAR columns of the media plan table to TEXT.
--
-- For tables created by mediaplanpy before v3.0.14. workspace_id and workspace_name stay VARCHAR(255).
-- Saves and restores the views that use the table. One transaction: it completes fully or changes nothing.
-- Safe to run again. Run it as the owner of the table and its views, or as a superuser:
--
--   psql -d <database> -f media_plans_varchar_to_text.sql
--   psql -d <database> -v schema=public -v table=media_plans -f media_plans_varchar_to_text.sql
--
-- `mediaplanpy workspace upgrade --execute` runs the DO block below, so there is one copy of this logic.
-- In a client other than psql, run only the DO block; it defaults to public.media_plans.
\set ON_ERROR_STOP on
\if :{?schema}
\else
  \set schema public
\endif
\if :{?table}
\else
  \set table media_plans
\endif
SELECT set_config('mediaplanpy.schema', :'schema', false) AS schema,
       set_config('mediaplanpy.table', :'table', false) AS "table";

DO $$
DECLARE
  v record; g record; s text; n int; fixed int;
  sch text := coalesce(nullif(current_setting('mediaplanpy.schema', true), ''), 'public');
  tbl text := coalesce(nullif(current_setting('mediaplanpy.table', true), ''), 'media_plans');
  target text := format('%I.%I', sch, tbl);
BEGIN
  PERFORM set_config('search_path', 'pg_catalog', true);
  PERFORM set_config('lock_timeout', '10s', true);   -- give up rather than block the app
  EXECUTE format('LOCK TABLE %s IN ACCESS EXCLUSIVE MODE', target);

  SELECT count(*) INTO n FROM information_schema.columns
  WHERE table_schema = sch AND table_name = tbl AND data_type = 'character varying'
    AND column_name NOT IN ('workspace_id', 'workspace_name');
  IF n = 0 THEN RAISE NOTICE 'Nothing to do: already migrated'; RETURN; END IF;

  -- 1. Save every view that uses the table, directly or through another view
  CREATE TEMP TABLE saved_views ON COMMIT DROP AS
  WITH RECURSIVE deps AS (
    SELECT target::regclass::oid AS id, 0 AS depth
    UNION
    SELECT r.ev_class, deps.depth + 1 FROM deps
    JOIN pg_depend d ON d.refclassid = 'pg_class'::regclass AND d.refobjid = deps.id AND d.classid = 'pg_rewrite'::regclass
    JOIN pg_rewrite r ON r.oid = d.objid AND r.ev_class <> deps.id
  )
  SELECT c.oid AS id, max(deps.depth) AS depth, format('%I.%I', ns.nspname, c.relname) AS name,
    CASE c.relkind WHEN 'm' THEN 'MATERIALIZED VIEW' ELSE 'VIEW' END AS kind,
    rtrim(pg_get_viewdef(c.oid), '; ') AS def, c.relispopulated AS populated,
    pg_get_userbyid(c.relowner)::text AS owner, coalesce(c.relacl, acldefault('r', c.relowner)) AS acl,
    c.reloptions AS options, obj_description(c.oid, 'pg_class') AS comment,
    ARRAY(SELECT attname::text FROM pg_attribute WHERE attrelid = c.oid AND attnum > 0 ORDER BY attnum) AS cols,
    ARRAY(SELECT format('COMMENT ON COLUMN %I.%I.%I IS %L', ns.nspname, c.relname, a.attname, pd.description)
          FROM pg_attribute a JOIN pg_description pd ON pd.objoid = c.oid AND pd.classoid = 'pg_class'::regclass
          AND pd.objsubid = a.attnum WHERE a.attrelid = c.oid AND a.attnum > 0) AS col_comments,
    ARRAY(SELECT pg_get_indexdef(indexrelid) FROM pg_index WHERE indrelid = c.oid ORDER BY 1) AS indexes
  FROM deps JOIN pg_class c ON c.oid = deps.id JOIN pg_namespace ns ON ns.oid = c.relnamespace
  WHERE c.relkind IN ('v', 'm') GROUP BY c.oid, ns.nspname;

  -- Stop if a view has a feature this script does not restore
  FOR v IN SELECT * FROM pg_temp.saved_views LOOP
    IF EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid = v.id)
      OR EXISTS (SELECT 1 FROM pg_rewrite WHERE ev_class = v.id AND rulename <> '_RETURN')
      OR EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = v.id AND attacl IS NOT NULL)
      OR EXISTS (SELECT 1 FROM pg_attrdef WHERE adrelid = v.id)
      OR EXISTS (SELECT 1 FROM pg_class WHERE oid = v.id AND reltablespace <> 0)
    THEN RAISE EXCEPTION 'View % has triggers, rules, column grants, defaults or a tablespace. Nothing was changed.', v.name;
    END IF;
  END LOOP;

  -- 2. Drop them, last dependent first (no CASCADE, so anything unexpected stops the script)
  FOR v IN SELECT * FROM pg_temp.saved_views ORDER BY depth DESC LOOP
    EXECUTE format('DROP %s %s', v.kind, v.name);
  END LOOP;

  -- 3. Change the columns
  FOR v IN SELECT column_name FROM information_schema.columns
           WHERE table_schema = sch AND table_name = tbl AND data_type = 'character varying'
             AND column_name NOT IN ('workspace_id', 'workspace_name')
  LOOP
    EXECUTE format('ALTER TABLE %s ALTER COLUMN %I TYPE TEXT', target, v.column_name);
  END LOOP;

  -- 4. Recreate the views with the same definition, options, indexes, comments, owner and grants
  FOR v IN SELECT * FROM pg_temp.saved_views ORDER BY depth LOOP
    EXECUTE format('CREATE %s %s AS %s', v.kind, v.name, v.def)
      || CASE WHEN v.populated THEN '' ELSE ' WITH NO DATA' END;
    IF v.options IS NOT NULL THEN
      EXECUTE format('ALTER %s %s SET (%s)', v.kind, v.name, array_to_string(v.options, ', '));
    END IF;
    FOREACH s IN ARRAY v.indexes || v.col_comments LOOP EXECUTE s; END LOOP;
    IF v.comment IS NOT NULL THEN EXECUTE format('COMMENT ON %s %s IS %L', v.kind, v.name, v.comment); END IF;
    EXECUTE format('ALTER %s %s OWNER TO %I', v.kind, v.name, v.owner);
    FOR g IN SELECT DISTINCT a.grantee FROM pg_class c, aclexplode(coalesce(c.relacl, acldefault('r', c.relowner))) a
             WHERE c.oid = v.name::regclass LOOP
      EXECUTE format('REVOKE ALL ON %s FROM %s', v.name,
        CASE g.grantee WHEN 0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(g.grantee)) END);
    END LOOP;
    FOR g IN SELECT * FROM aclexplode(v.acl) LOOP
      EXECUTE format('GRANT %s ON %s TO %s', g.privilege_type, v.name,
        CASE g.grantee WHEN 0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(g.grantee)) END)
        || CASE WHEN g.is_grantable THEN ' WITH GRANT OPTION' ELSE '' END;
    END LOOP;
  END LOOP;

  -- 5. Compare with what was saved; any difference undoes everything
  SELECT count(*) INTO fixed FROM pg_temp.saved_views sv JOIN pg_class c ON c.oid = to_regclass(sv.name)
  WHERE pg_get_userbyid(c.relowner) = sv.owner
    AND coalesce(c.relacl, acldefault('r', c.relowner)) @> sv.acl AND sv.acl @> coalesce(c.relacl, acldefault('r', c.relowner))
    AND c.reloptions IS NOT DISTINCT FROM sv.options
    AND obj_description(c.oid, 'pg_class') IS NOT DISTINCT FROM sv.comment
    AND ARRAY(SELECT attname::text FROM pg_attribute WHERE attrelid = c.oid AND attnum > 0 ORDER BY attnum) = sv.cols
    AND c.relispopulated = sv.populated
    AND (SELECT count(*) FROM pg_index WHERE indrelid = c.oid) = cardinality(sv.indexes);
  IF fixed <> (SELECT count(*) FROM pg_temp.saved_views) THEN
    RAISE EXCEPTION 'A view did not come back identical. Nothing was changed.';
  END IF;
  RAISE NOTICE 'Done: % columns changed to TEXT, % view(s) restored', n, fixed;
END $$;
