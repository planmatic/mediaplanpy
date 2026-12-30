# Changelog

## [v3.0.16] - 2026-12-30

Adds the PostgreSQL `VARCHAR(255)` -> `TEXT` change, needed by tables created before
v3.0.14, to the workspace upgrade. v3.0.14 only documented SQL to run by hand, and that
SQL failed when a view used the table ("cannot alter type of a column used by a view or rule").

### Upgrade notes
- **Only databases created before v3.0.14 are affected.** Until the change is made, a plan
  with a text value over 255 characters is saved to files but not to the database.
  Nothing happens on install or on save: run one of these, once per media plan table.
  Both are harmless on a table that is already migrated.
  - `mediaplanpy workspace upgrade --workspace_id <id>` to preview, then add `--execute`.
    This also backs up and re-saves the workspace's plans, which adds plans to the
    database that did not fit before.
  - Database change only: run the packaged SQL file as the table owner or a superuser.

    ```bash
    python -c "from mediaplanpy.storage.database import VARCHAR_TO_TEXT_SQL_PATH as p; print(p)"
    psql -d <database> -v schema=public -v table=media_plans -f <path printed above>
    ```

    `media_plans_varchar_check.sql` in the same folder is a read-only check to run before
    and after, with the same options.
- The change takes a brief exclusive lock on the table. It gives up after waiting 10
  seconds for the lock, and either completes fully or changes nothing.

### Added
- `workspace upgrade` changes the remaining `VARCHAR` columns to `TEXT`, also on tables that
  already have the v3.0 columns. Views that use the table, directly or through other
  views, are recreated with the same definition, owner, grants, options, comments and
  indexes. `workspace_id` and `workspace_name` stay `VARCHAR(255)`, as in new tables.
- `storage/sql/media_plans_varchar_to_text.sql` ships with the package. The upgrade runs the same file.
  `storage/sql/media_plans_varchar_check.sql` shows column types and dependent views (read-only).
- `PostgreSQLBackend.get_varchar_columns()` and `migrate_varchar_to_text()`.
- Upgrade results include `database_columns_needed`, `database_text_columns_needed` and
  `database_result["text_columns_changed"]`.

### Changed
- `workspace upgrade --execute` prints database errors and exits with code 1 when the
  database step fails. Before, it printed "Upgrade Complete" and exited with 0.

## [v3.0.15] - 2026-12-30

Combines two lines of development: the Excel round-trip and QA fixes described under
v3.0.13 and v3.0.14 below, and the location type amendment listed here. The amendment
was briefly on `main` as v3.0.13 (2026-12-30) before the two were combined, so an
install from `main` that reports 3.0.13 has the amendment but **not** the v3.0.13 and
v3.0.14 fixes below. Neither 3.0.13 nor 3.0.14 was published to PyPI: if you are
upgrading from 3.0.12 or earlier, read the v3.0.14 upgrade notes too.

### Changed
- **Schema v3.0 amendment: line item `location_type` accepts more location types.**
  The allowed values are now `Country`, `State`, `DMA`, `County`, `Postcode`, `Radius`
  and `POI`, matching campaign `target_locations[].location_type`. Previously only
  `Country` and `State` passed schema validation, although the SDK already created,
  saved, imported and exported line items with other values.

  The bundled definition follows the same amendment in `mediaplanschema`. The schema
  version stays 3.0, so no workspace upgrade or data migration is needed. Earlier
  published SDK versions still report the additional values as schema validation errors.

  `location_name` is unchanged: a line item still holds a single location name.
- Excel export: the Documentation sheet lists the new values for line item Location Type.

## [v3.0.14] - 2026-10-10

Fixes from the SDK QA report run against 3.0.11 (`QASDK-20260904-233142`): 30 of its
46 findings. Findings left open are listed at the end with the reason.
SDK-31 (location lists dropped on Excel import) was fixed in v3.0.13.

### Upgrade notes - read before deploying
- **PostgreSQL: existing tables need a one-time migration (SDK-24).** New tables
  now use `TEXT` for string columns. Tables created by earlier versions keep
  `VARCHAR(255)`, so a plan with a longer string value still fails to insert
  until the table is migrated. **Use the upgrade in v3.0.16** (see above). The SQL
  originally printed here failed when a view used the table, so it was removed.
- **`SQLQueryError` now derives from `MediaPlanError`** (was `Exception`) (SDK-08).
  An `except MediaPlanError` placed *before* an `except SQLQueryError` now
  catches SQL errors first. Check the order of exception handlers in API layers.
- **`schema.get_schema_bundle()` raises `FileNotFoundError` for an unsupported
  version** instead of returning `{}` (SDK-41). This is the same exception
  `get_schema()` already raised for that case.
- **v2.0 plans are now really migrated by `MediaPlan.load()`** (SDK-22): you get
  `target_audiences`/`target_locations` arrays instead of a plan stamped v3.0
  that still had v2.0 flat fields.

### Fixed - P1
- **SDK-01** CLI `list campaigns` / `list mediaplans` table output read
  unprefixed column names that the query layer does not return. Every row
  showed `$0`, `N/A` and zero counts. The `--format json` output was always correct.
- **SDK-02** `workspace create --database true` wrote `table`/`user`/`password`,
  but the backend reads `table_name`/`username`/`password_env_var`, and it wrote
  the password inline. It now enables the template's database block, which has
  the right keys and passes the password through an environment variable. The
  CLI `settings`/`validate` output reads the right keys too.
- **SDK-22** `MediaPlan.load()` bumped a v2.0 plan's `schema_version` before
  `from_dict()` ran, so the v2 -> v3 migration was skipped. It no longer does.
- **SDK-23** `set_metric_value(recalculate_dependents=True)` back-solved
  coefficients for direct dependents only, so metrics two or more steps
  downstream recalculated to 0. It now covers every metric downstream.
- **SDK-24** String database columns are now `TEXT` (see upgrade notes).
- **SDK-25** `campaign.budget_currency` and `lineitems[].cost_currency` carry
  `"pattern": "^[A-Za-z]{3}$"` in the bundled schema, matching what the models
  enforce. A document `schema.validate()` accepts no longer fails on import.

### Fixed - P2/P3
- **SDK-05** `Campaign.validate_model()` no longer crashes when `objective` is unset.
- **SDK-07** `MediaPlanNotFoundError`, `SQLQueryError`, `UnsupportedVersionError`
  and `VersionCompatibilityError` are exported from the package root.
- **SDK-12** `MediaPlan.delete()` results include `success` (always a bool).
- **SDK-16** `delete_lineitem()` docstring corrected. `validate` defaults to
  False and has no effect. The placeholder that could only crash was removed.
- **SDK-17** `workspace validate` exits 3 on a missing workspace, like every
  other command.
- **SDK-19** The extras `database`, `s3`, `gdrive`, `excel` and `parquet` now
  exist, so the documented `pip install "mediaplanpy[database]"` works. The
  mandatory dependencies are unchanged.
- **SDK-20** `SDK_REFERENCE.md` documents the full exception hierarchy and
  `archive(allow_current=...)`.
- **SDK-26** `workspace/loader.py` raises the exported `WorkspaceInactiveError`
  / `FeatureDisabledError` instead of its own same-named copies. They can still
  be imported from the loader module.
- **SDK-27** `select_metric_formula()` on a new custom metric stores a
  `CustomMetricConfig` rather than a bare dict, which had broken every
  Dictionary reader.
- **SDK-32** On Excel import, a `constant` formula no longer inherits the
  previous metric's `parameter1`/`parameter2`.
- **SDK-33** `SchemaManager.get_schema()` / `get_all_schemas()` /
  `validate_against_schema()` default to the current schema version (were "2.0").
- **SDK-34** `SchemaManager.validate_against_schema(..., "mediaplan")` resolves
  cross-file references and returns a bool. Before, it raised an unresolvable-reference error.
- **SDK-35** `get_format_handler_instance("plan.txt")` raised `NameError`;
  it now raises the documented `ValueError`.
- **SDK-36** CLI `workspace statistics` / `workspace version` count plans under
  `mediaplans/` as well as the base folder. Before, `version` reported "fully
  upgraded" without opening a single plan.
- **SDK-37** `WorkspaceManager.load(workspace_path=...)` raises
  `WorkspaceValidationError` unwrapped. It subclasses `WorkspaceError`, so
  existing handlers still catch it.
- **SDK-38** The workspace upgrade skips the database when `database.enabled` is
  false, instead of reporting errors on successful upgrades.
- **SDK-39** `Dictionary.is_field_enabled()` always returns a bool.
- **SDK-40** `list_campaigns()` no longer returns the SQL helper column
  `meta_is_current_sort`.
- **SDK-42** `load_schema("dictionary.schema.json")` works. Before, it failed
  on a filename `load_all_schemas()` itself returns.
- **SDK-44** Schema not-found messages name `<version>/<file>` instead of the
  absolute install path, since they can reach API clients.
- **SDK-45** `workspace create --path` help text now states the real default
  location, and an explicit `--path ./workspace.json` is honoured. Before,
  it was the one value the CLI ignored.
- **SDK-46** `migrate_media_plan()` defaults to the current schema version.
  Before, it read a setting that `load()` deletes.

### Fixed - found in QA of this release
- **SDK-47** (P2, regression from the SDK-36 fix) Once `workspace version`
  could find plan files, it compared their `meta.schema_version` verbatim. Plans
  store `"v3.0"`, so a fully current workspace printed `vv3.0: 4 files`, reported
  "Files need migration" / "partially upgraded" and recommended a pointless
  `workspace upgrade`. Plan, database and workspace versions are now normalised
  to `X.Y` before being compared or printed. In the same handler, the database
  branch read the old `table` key (missed by the SDK-02 fix) and called a query
  method that does not exist, so it always printed "Could not query record
  versions". It now uses `get_version_statistics()`, which reports rows (one per
  line item) by normalised version.

### Left open
- **SDK-21** Mitigated in v3.0.13 by `ExcelFormulaCacheWarning`. A full fix
  (recompute formula columns on import) is still open.
- **SDK-04** The schema allows formula types beyond the built-in ones, so
  raising on an unknown type could break apps that use them.
- **SDK-06** This would change the exception type surfaced on import error paths.
- **SDK-09** CTE support in the SQL safety check affects workspace isolation
  and needs its own design.
- **SDK-10, SDK-11** `load()` write-back and `save()` swallowing Parquet or
  database failures both change behaviour callers depend on. SDK-46 removes the
  practical harm of SDK-10.
- **SDK-13, SDK-14, SDK-15** Each would reject plans that load today.
- **SDK-03, SDK-28, SDK-29, SDK-30** These need a product decision (gdrive), or
  belong in a separate Excel validator/format-handler cleanup.
- **SDK-18** `--workspace_path` is a new CLI feature.
- **SDK-43** The unused exception classes stay importable. They are marked as
  reserved in `SDK_REFERENCE.md`.

## [v3.0.13] - 2026-10-10

Excel round-trip fidelity. A Mediatools -> Planmatic round-trip test (JSON import,
Excel export, edit, Excel re-import) found the Excel cycle lossless only at
line-item level: plan- and campaign-level data (including the identifiers that
tie a plan back to its source system) were lost after one edit cycle. A
full-field round trip of every schema field confirmed the findings below and
found nothing else lost.

### Fixed
- **`meta.custom_properties` and `campaign.custom_properties` dropped on Excel import.**
  The exporter labelled the row `Custom Properties:`; the importer only read
  `Custom Properties (JSON):`. The exporter now writes the `(JSON)` label and the
  importer accepts both.
- **`campaign.target_locations[].location_list` and `exclusion_list` dropped.**
  The exporter wrote headers `Location List` / `Exclusion List` with comma-joined
  values; the importer expected `... (JSON)` headers with JSON arrays, so the columns
  were never read. Comma-joining was also lossy (`"Los Angeles, CA"`). The exporter
  now writes JSON arrays under `(JSON)` headers; the importer accepts both header
  forms, parses JSON first and falls back to comma-splitting for hand-typed cells.
- **`lineitems[].cost_currency` dropped.** Every line-item field starting with
  `cost_`/`metric_` was coerced with `float()`, and `float("USD")` failed silently.
  `cost_currency` is now read as a string.
- **`metric_formulas` entries and keys dropped.** The importer rebuilt
  `metric_formulas` from sheet values and discarded the `Metric Formulas (JSON)`
  column, losing formulas on metrics the rebuild does not cover
  (`metric_audience_size`, `metric_max_daily_spend`, `metric_max_daily_impressions`),
  formulas whose coefficient could not be recomputed, and keys with no sheet column
  (`comments`, `parameter3`). Rebuilt coefficients/parameters are now merged over
  the JSON column: the sheet still wins for what it carries (that is where users
  edit), and everything else is kept.
- **Fields absent on a line item came back as `0.0`.** When any line item has a
  cost or metric field, every row gets that column, and its formula evaluated to 0
  on rows that never had the field, making "absent" and "zero" indistinguishable.
  For absent fields the exporter now leaves the `%` / coefficient cell blank, and
  the formulas are wrapped as `=IF(x="","",...)` so they evaluate to blank; the
  importer treats a blank result as absent. Filling in the blank cell in Excel
  still drives the formula as before.
- **Unconfigured dictionary slots added on import.** The Dictionary sheet lists
  every custom slot, writing unconfigured ones as `disabled` with no caption; the
  importer turned each into a `{"status": "disabled", "caption": ""}` entry. Such
  rows are now skipped (they mean the same as absent).

### Added
- **`ExcelFormulaCacheWarning`** (exported from `mediaplanpy.excel`). The importer
  reads cached formula results, because openpyxl cannot evaluate formulas. A workbook
  exported by this SDK, or edited and saved by a script (openpyxl drops every cached
  value on save), has none until a spreadsheet engine opens and saves it, and every
  formula-driven column then imports as blank. The importer now emits this warning
  (via `warnings.warn` and the logger) when a workbook has formula cells and none
  of them has a cached value. Callers can escalate it with
  `warnings.simplefilter("error", ExcelFormulaCacheWarning)`.

### Changed
- Schema description clarifications in the bundled v3.0 definitions (to be mirrored
  upstream in mediaplanschema):
  - `campaign.budget_total` is the campaign's budget envelope, independent of the
    line items; `sum(lineitems[].cost_total)` may be lower or higher, and neither is
    derived from the other.
  - `metric_formulas.*.coefficient`: for `cost_per_unit` the coefficient is the cost
    of ONE unit - for `metric_impressions`, cost per single impression (CPM / 1000),
    not the CPM. The Excel export's "Cost per 1000 Impressions" column multiplies by
    1000 for display only. Storing a CPM directly produces a 1000x error in impressions.

### Known behaviour (documented, unchanged)
- `meta.schema_version`: models and JSON write `"v3.0"`; Parquet, database rows and
  the Excel import write `"3.0"`. Every SDK reader accepts both, so consumers
  comparing the string should normalise it (e.g. strip a leading `v`).
- An Excel import adds an explicit `metric_formulas` entry for each metric with a
  value. This is needed: a coefficient edited in the sheet can only be stored on the line item.

## [v3.0.12] - 2026-09-09

### Changed
- **Performance: `get_storage_backend()` now caches and reuses backend instances**
  instead of constructing a new one on every call.

  `LocalStorageBackend.__init__()` is essentially free (path resolution only), but
  `S3StorageBackend.__init__()` builds a boto3 client and performs a live
  `head_bucket()` connectivity check against the configured bucket - a real network
  round-trip. Several downstream packages call `get_storage_backend()` many times
  per logical operation (once per settings read, write, or existence check, and
  again on every entity reload within a multi-step workflow), so each one was
  paying for the same connectivity check repeatedly within a single request or
  automation run. Observed in practice via `planmatic_datamart`: a single
  extract-transform-load pass over one file against an S3-backed workspace
  triggered roughly 30 backend constructions, each with its own `head_bucket()`
  round-trip.

  The cache is keyed by content - `(workspace_id, mode, json.dumps(the
  mode-specific storage config, sort_keys=True))` - not by `workspace_config`'s
  object identity and not by `workspace_id` alone. Every known caller constructs a
  fresh `WorkspaceManager` and a fresh resolved-config dict per call, so an
  identity-keyed cache would never hit in practice; and `S3StorageBackend` defaults
  its `prefix` to `workspace_id` when `storage.s3.prefix` is unset, so two
  workspaces with identical `storage.s3` blocks but different ids must not be
  allowed to share a backend (or one workspace's writes could land in another's S3
  prefix). This is the property the new unit tests in
  `tests/unit/test_storage_backend_cache.py` check directly.

  The cache is bounded and LRU (`_BACKEND_CACHE_MAXSIZE`, default 64 distinct
  configurations) so a long-running, multi-tenant process cannot grow it without
  limit, and a failed backend construction is never cached - the next call for
  that configuration retries from scratch rather than replaying the failure.

  One deliberate, documented behavior change: `S3StorageBackend`'s connectivity
  check previously ran on every call to `get_storage_backend()`, so a bucket
  becoming unreachable mid-process would surface immediately at the next call. It
  now only runs when a configuration is first constructed (a cache miss); after
  that, a connectivity problem surfaces at the next actual `read_file`/`write_file`
  call instead of at `get_storage_backend()` itself. New `clear_storage_backend_cache()`
  forces fresh backends process-wide when needed - most notably after rotating
  credentials that a cached backend has no way to notice on its own (static
  `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` env vars are read once at client
  construction and not re-read afterward; profile- and IAM-role-based credentials
  refresh themselves via boto3 and do not need this).

  Purely additive/non-breaking: no consumer inspected holds a backend across calls
  or relies on `get_storage_backend()` returning a distinct instance each time, and
  bad configuration still raises `StorageError` synchronously on first use.

## [v3.0.11] - 2026-09-04

### Added
- Campaign lifecycle methods on `WorkspaceManager`: `archive_campaign()`,
  `restore_campaign()` and `delete_campaign()`.

  Campaigns have no independent existence in this data model. There is no campaign
  file and no campaign record: `list_campaigns()` derives its rows entirely from
  media plan files, keeping one row per `campaign_id` after archived *plans* have
  been filtered out at the SQL level. A campaign is therefore "archived" exactly
  when every one of its plans is, and it ceases to exist when its last plan is
  deleted. Every one of these methods is consequently a cascade over the campaign's
  media plans rather than a state transition on a campaign - not an implementation
  shortcut, but the only semantics the storage model can express.

  `archive_campaign()` archives all plans including the current one, via
  `MediaPlan.archive(allow_current=True)` - the parameter added in 3.0.5 for exactly
  this case, which preserves `is_current` rather than clearing it, so a later restore
  reinstates the same current plan with no re-election step.

  All three are non-atomic and continue-on-error: there is no transaction spanning
  file storage, Parquet and PostgreSQL, so one plan failing does not abandon the
  rest. Each returns `plans_changed` / `plans_skipped` / `plans_failed` and sets
  `success=False` if anything failed, rather than hiding a partial cascade. Re-running
  after a partial failure is safe - an already-archived plan is skipped, not errored.

  `delete_campaign()`'s outcome fields differ by mode, so that no field name
  claims something happened when it did not. A dry run reports `plans_to_delete`
  (the intent) and `files_to_delete`, and omits `plans_changed`/`deleted_files`
  entirely; a real delete reports `plans_changed` and `deleted_files` and omits
  `files_to_delete`. This matters because `plans_changed` means "ids actually
  transitioned" in `archive_campaign()`/`restore_campaign()` -- sharing it with a
  preview would have let a caller reading it consistently conclude that a dry run
  had already deleted the campaign. On a dry run, "previewed cleanly" is
  `plans_to_delete` minus `plans_failed`.

  Two deliberate asymmetries with the plan-level methods, both documented in the
  docstrings so neither reads as an oversight:
  - `delete_campaign()` defaults `dry_run=True`, where `MediaPlan.delete()` defaults
    it to `False`. The cascade is N times more destructive and this is new API with
    no backwards-compatibility obligation to the riskier default.
  - `delete_campaign()` has no `allow_current_plan_deletion` parameter. Deleting a
    campaign means deleting its current plan too; a guard against that would make the
    method impossible to complete.

  `restore_campaign()` un-archives **every** archived plan in the campaign, not only
  those a previous `archive_campaign()` archived. Nothing in the data model records
  why a plan was archived, so a plan archived individually beforehand is restored too.
  This is an accepted tradeoff taken over adding a provenance field to the schema;
  callers needing a precise inverse should persist `archive_campaign()`'s
  `plans_changed` list and restore those plans individually via `MediaPlan.restore()`.

- `CampaignNotFoundError`, raised when a campaign lifecycle method is given a
  `campaign_id` no media plan carries. Kept distinct from `StorageError` (the same
  reasoning as 3.0.7's `MediaPlanNotFoundError`) so consumers can map it to a 404
  without string-matching a message.

### Notes
- Purely additive. No existing method changes shape or behaviour.
- Deliberately **not** added: `Campaign.archive()`/`.restore()`/`.delete()` instance
  methods (`Campaign` is a nested sub-model of `MediaPlan` with no storage identity
  or `WorkspaceManager` reference - giving it a lifecycle would mean inventing both);
  a campaign `set_as_current` (a campaign has no current-ness - its plans elect one
  among themselves); and CLI commands (there are no `mediaplan archive` CLI commands
  either, so adding campaign ones would make campaign lifecycle more discoverable
  from the CLI than plan lifecycle).

---

## [v3.0.10] - 2026-09-04

### Added
- Public schema access: `schema.get_schema()`, `schema.get_schema_bundle()`,
  `schema.get_example()`
  These schemas ship with this package, so this package now serves them. The
  immediate consumer is `planmatic_ask_api`, which re-serves them over HTTP so
  an LLM agent can author a media plan from scratch rather than copying an
  existing one; SDK users get the same access without an API in the loop.

  `get_schema()` returns a **self-contained** document by default. That matters
  because `mediaplan.schema.json` references its siblings by bare filename
  (`{"$ref": "campaign.schema.json"}`) - a convention of this package's own
  `definitions/` layout that no outside consumer can dereference, and that
  every outside consumer would otherwise have to re-implement and keep in step
  with. Resolution lives in the new `schema/refs.py`.

  External (filename) references are **inlined**; local `#/$defs/...` pointers
  are **hoisted** into the result's own `$defs` and rewritten, not expanded in
  place. Expanding them is available via `inline_local=True` but is not the
  default: `dictionary.schema.json` shares one definition across ~35
  custom-field slots, and inlining it at every site takes the resolved media
  plan schema from ~32 KB to ~92 KB, for a consumer that pays per byte of
  context. Hoisted definitions are namespaced by source document
  (`dictionary__custom_field_config`) so that merging several documents cannot
  let one definition quietly shadow another, and definitions nothing reaches
  are dropped.

  `get_example()` **generates** a minimal valid media plan via
  `MediaPlan.create()` rather than returning a stored fixture, so the example
  cannot drift out of sync with the schema - both come from this library at
  this version.

- `examples/examples_16_schemas.py` - worked demonstration of the above. Steps 1-3
  and 6 run with no workspace at all, since the schemas ship with the SDK.

### Fixed
- JSON import now auto-generates `campaign.id` and line item ids, not just
  `meta.id`
  `MediaPlan.create()`, `create_lineitem()` and the Excel importer all minted
  all three ids when absent; the JSON importer minted only `meta.id`. The same
  plan therefore imported cleanly as Excel and failed as JSON, on ids that the
  schema marks required but that no caller has a reason to invent. The
  asymmetry was an incomplete implementation rather than a design choice - the
  helper's own docstring described it as mirroring the Excel importer, which it
  did for one field of three.

  `_ensure_meta_id()` becomes `_ensure_entity_ids()` (the old name is retained
  as an alias). Ids are filled in **only when absent**, so an export -> edit ->
  re-import round trip preserves every id it was given, exactly as `meta.id`
  always has. A plan with no `campaign` block at all is left untouched, so the
  validator still reports that as the schema violation it is instead of it
  being masked by an invented campaign.

  **Scope worth knowing:** the minting is on the JSON *import* path.
  `MediaPlan.from_dict()` builds a model directly and still requires all three
  ids, and `schema.validate()` still reports them missing, since it validates a
  document literally. Both are defensible - they answer different questions from
  "can this be imported?" - but the asymmetry is easy to trip over when reading
  "ids are optional" unqualified. Documented in `SDK_REFERENCE.md` and
  demonstrated in `examples_16_schemas.py` step 5.

---

## [v3.0.9] - 2026-08-26

### Fixed
- Excel export crash caused by tz-aware `Meta.created_at` (3.0.8 regression)
  3.0.8 made `Meta.created_at` tz-aware (`datetime.now(timezone.utc)`) to fix a
  real UTC-skew bug - the correct instant, but openpyxl rejects tz-aware
  datetimes outright ("Excel does not support timezones in datetimes"), and
  the metadata sheet wrote `meta.created_at` directly into a cell as a native
  datetime object, crashing every `export_to_excel()` call. The exporter now
  strips `tzinfo` before writing the cell - Excel has no timezone concept for
  datetime cells anyway, so nothing the file format could represent is lost;
  the written value is still the correct UTC instant, just without the
  Python-level tz marker. The importer reattaches `timezone.utc` when reading
  a naive datetime back from that cell, so an export/reimport round-trip
  doesn't quietly regress to an ambiguous naive timestamp - the same failure
  mode 3.0.8's fix addressed in the first place.

---

## [v3.0.8] - 2026-08-18

### Fixed
- `Meta.created_at` stamped with UTC instead of naive local time
  Both the Pydantic field default and every save()/create()/Excel-import site
  that stamps `meta.created_at` used naive `datetime.now()` - local server
  wall-clock time with no timezone info. Downstream consumers reading or
  displaying the field as UTC saw a reproducible skew equal to the server's
  UTC offset (e.g. a plan created at 23:33:24 on a UTC-4 server recorded
  19:33:23). All five sites that set `meta.created_at` (the `Meta` model's
  field default, `MediaPlan.create()`, `MediaPlan.save()`'s first-save
  timestamp, and both Excel-import fallbacks) now use
  `datetime.now(timezone.utc)`. Already-persisted (skewed) values are left as
  historical data - a separate product decision, not part of this code fix.
- `{regex}` filter with `|` alternation silently returning 0 rows
  `_build_sql_filter_conditions()`'s regex branch ran the pattern through the
  generic literal-value sanitizer (`_escape_sql_value()`) before converting it
  to a SQL `LIKE` pattern. That sanitizer's whitelist strips anything that
  isn't alphanumeric/space/`-`/`.`/`:`/`@` - so a pattern like
  `"Meridian|PROC|QA"` had its `|` characters silently removed, becoming
  `"MeridianPROCQA"`, wrapped as `LIKE '%MeridianPROCQA%'` and matching
  nothing. A single term like `"Meridian"` has no special characters to
  strip, so it worked by accident - exactly the reported symptom. Fixing the
  escaping alone wouldn't have been enough, since SQL `LIKE` cannot express
  alternation at all: `{regex}` filters now use each engine's real boolean
  regex-match capability instead - PostgreSQL's `~` operator, DuckDB's
  `regexp_matches(col, pattern)` (DuckDB's own `~` operator silently
  misbehaves for strings, so it can't be shared across both engines). Which
  engine a query will use is now determined up front via a new
  `_get_active_sql_engine()` helper, since the WHERE-clause text is built
  once and can run on either engine depending on `sql_query()`'s routing.
  Verified end-to-end against DuckDB with the exact reported scenario; the
  investigation also ruled out the requirements doc's original suspect
  (`_apply_filters()`'s `pandas.Series.str.match()`), confirming it is
  unreachable dead code in the current SDK.

---

## [v3.0.7] - 2026-08-17

### Added
- `MediaPlanNotFoundError`, distinct from generic `StorageError`
  `MediaPlan.load()`'s only failure mode for a missing plan ID used to be a
  generic `StorageError` built from the full resolved local path (leaking the
  server's absolute filesystem layout) and indistinguishable by type from
  permission errors, corrupted reads, or S3 access failures. `read_mediaplan()`
  now checks file existence up front and raises `MediaPlanNotFoundError` (a
  `StorageError` subclass) with just the relative path. Since it subclasses
  `StorageError`, every existing `except StorageError` catch continues to work
  unchanged.
- `meta_is_archived` in `WorkspaceManager.list_campaigns()`'s SQL output
  `list_mediaplans()` already selected `meta_is_archived` in both its `SELECT`
  and `GROUP BY` clauses; `list_campaigns()` never did, so `include_archived=True`
  correctly changed *which* campaigns came back but no returned row said
  whether that campaign *is* archived. Purely additive — no behavior change for
  callers ignoring the new field.
- Auto-generated `meta.id` on JSON import
  `excel/importer.py` already auto-generates `meta.id` (`mediaplan_{8-hex}`)
  when the Media Plan ID cell is blank; `import_from_json()` had no equivalent,
  so a JSON payload with a missing/null `id` failed Pydantic validation
  outright. `import_from_json()` now applies the same convention immediately
  before validation, at the import call site only — `from_dict()`/`load()`/
  `clone()`/migration are unaffected, since a missing `id` there indicates
  corruption of an already-saved plan rather than a new import.
- `ValidationError.errors()` passthrough
  `mediaplanpy.exceptions.ValidationError` now exposes a `.errors()` method
  returning pydantic's structured per-field error list (field, message, input)
  when available, instead of only a flattened string message.

### Fixed
- JSON-import validation failures no longer double-wrapped into `StorageError`
  `import_from_json()` caught its own `ValidationError` (already built from
  pydantic's message, dev URL included) and re-wrapped it a second time into
  `StorageError`, discarding pydantic's structured `.errors()` list and
  collapsing the distinction between "the input data is invalid" and "a real
  storage/IO problem occurred." Genuine data-validation failures now propagate
  as `ValidationError` with `.errors()` intact; the schema-version-mismatch
  case still maps to a friendly `StorageError` as before.
- SQL filter values quoted by column type instead of guessed from value shape
  `_build_sql_filter_conditions()` decided whether to quote a scalar filter
  value based on whether the Python value looked numeric, not the target
  column's actual SQL type — a filter like
  `{"campaign_workflow_status_id": "1"}` (a `varchar` column, string value
  that looks numeric) was emitted unquoted, which Postgres rejected with
  `operator does not exist: character varying = integer`. Exact-match and
  range filters now quote based on the column's declared type from the
  canonical schema (`storage/schema_columns.py`); columns outside that schema
  keep the previous guess-from-value-shape behavior.
- Postgres error misclassified as a workspace-isolation error
  `_sql_query_postgres`'s exception handler classified *any* database error
  mentioning `"workspace_id"` anywhere in its text as a workspace-isolation
  problem. Since `_add_workspace_filter()` injects a `workspace_id` predicate
  into every query, and Postgres embeds the full failing SQL in its error
  text, that substring was present in essentially every SQL error regardless
  of cause — so an unrelated type mismatch (see above) was mislabeled as a
  workspace isolation error. The classifier now inspects psycopg2's structured
  diagnostics (`diag.column_name` / `pgcode`) instead of substring-matching
  the full error text.

---

## [v3.0.6] - 2026-08-14

### Added
- `include_archived` parameter on `WorkspaceManager.list_mediaplans()`
  Previously, `list_mediaplans()` had no archived-filtering concept at all —
  it always returned every media plan, archived or not, with no native way
  to exclude them. The new `include_archived` parameter defaults to `True`
  (preserving current behavior byte-for-byte, unlike `list_campaigns()`'s
  `include_archived` default of `False`, which matches *its* pre-existing
  always-exclude behavior). Setting `include_archived=False` adds a
  `WHERE meta_is_archived = FALSE OR meta_is_archived IS NULL` clause,
  mirroring the NULL-safe pattern already used by `list_campaigns()` — plans
  that have never been explicitly archived or restored (`meta_is_archived`
  is `NULL`) are still included. Purely additive — existing callers are
  unaffected.

---

## [v3.0.5] - 2026-08-12

### Added
- `include_archived` parameter on `WorkspaceManager.list_campaigns()`
  Previously, `list_campaigns()` hardcoded the exclusion of archived campaigns
  (`meta_is_archived = FALSE OR meta_is_archived IS NULL`) with no way to
  override it. The new `include_archived` parameter (default `False`, preserving
  current behavior byte-for-byte) allows callers to opt in to seeing archived
  campaigns. Purely additive — existing callers are unaffected.
- `allow_current` parameter on `MediaPlan.archive()`
  Archiving a campaign has always been implemented client-side as a loop over
  the campaign's plans, but that loop could never complete: `archive()` always
  raised on the campaign's current plan, and every campaign has one. The new
  `allow_current` parameter (default `False`, preserving current behavior and
  error message byte-for-byte) lets callers explicitly archive a current plan
  as part of a campaign-level cascade. When used, `is_current` is preserved
  (not cleared), so `restore()` reinstates the plan as current with no
  re-election step. Intended for campaign-level cascade archival only — see
  the `archive()` docstring for the caveat on using it against a single plan
  of an otherwise-live campaign.
- Relaxed the `is_current`/`is_archived` mutual-exclusion invariant
  Removed the "cannot be both current and archived" checks in
  `Meta.validate_model()` and `SchemaValidator._validate_meta_v2_consistency()`.
  These flags answer different questions (which plan is authoritative vs.
  whether it's active) and are only contradictory for plan-level archival,
  which the default `archive()` guard above continues to prevent. No JSON
  Schema change — the constraint was SDK-side only.
- `MediaPlan.load(campaign_id=...)` now resolves archived campaigns
  Internally passes `include_archived=True` to `list_campaigns()` so that a
  campaign whose current plan has been archived (via `allow_current=True`)
  remains loadable by `campaign_id` — required for the campaign-archive-cascade
  UI flow to view/restore an archived campaign.

---

## [v3.0.4] - 2026-05-12

### Fixed
- Excel export of metric values on aggregate line items (`is_aggregate=True`)
  Aggregate rows store summary values directly rather than deriving them from
  a base metric and coefficient. The exporter previously applied the standard
  `=IF(cpu=0, 0, cost_total/cpu)` formula path to these rows, which evaluated
  to 0 when `cost_total=0` — masking the actual stored metric value (e.g.
  `metric_reach` on a campaign-level rollup). Aggregate rows now write metric
  values verbatim and leave coefficient columns blank.
- Excel export of custom metrics without a Dictionary entry
  When a custom metric (e.g. `metric_custom1`) had no entry in the plan's
  Dictionary, `metric_custom*_cpu` columns were created (defaulted to
  `cost_per_unit`) but never populated with a coefficient, so the metric's
  formula referenced an empty cell and evaluated to 0. The coefficient
  population logic now applies the same `cost_per_unit` default as column
  creation, so the values round-trip correctly.

---

## [v3.0.3] - 2026-03-08

### Added
- **`adbudg` formula type**: New diminishing-returns response curve formula for metrics.
  Formula: `metric_value = coefficient * base^parameter2 / (parameter1 + base^parameter2)`.
  Supports forward calculation, reverse coefficient solving, and full Excel round-trip
  (export/import) with coefficient, parameter1, and parameter2 columns.

---

## [v3.0.2] - 2026-03-03

### Fixed
- `MediaPlan.load(campaign_id=...)`
  Loading a media plan by `campaign_id` now correctly resolves the campaign's current media plan via `workspace.list_campaigns()` and loads it by its `meta_id`. Previously, `load()` incorrectly attempted to open a file named after the campaign ID, which does not exist. The deprecation warning has been removed as this is a valid and common use case.

### Added
- `examples/examples_04_load_mediaplan.py`
  New `load_by_campaign_id()` example demonstrating how to load a media plan using a campaign ID, including how the SDK resolves the campaign to its current media plan behind the scenes.

---

## [v3.0.1] - 2026-02-19

### Fixed
- `MediaPlan.save()`
  No longer resets `meta.created_at` when overwriting an existing media plan. The original creation timestamp is now preserved across saves; `created_at` is only set on the initial save.
- `SchemaMigrator`
  Migration from v2.0 to v3.0 now preserves the original `meta.created_at` value. Migration metadata (source version, target version, migration timestamp) is recorded in `meta.custom_properties.schema_migration`.
- `Workspace.list_campaigns()`
  Fixed invalid SQL generated when user-specified filters were applied. The `_add_sql_filters` helper now correctly appends conditions with `AND` when a `WHERE` clause already exists, rather than producing a duplicate `WHERE` keyword.

### Security
- `Workspace.sql_query()`
  Blocked SQL workspace isolation bypass via `UNION` operators, subqueries, and multi-statement queries. User-supplied SQL is now validated to prevent cross-workspace data access.

### Improved
- `examples/examples_08_list_objects.py`
  Updated to make proper use of the SDK list methods' built-in filter parameters (`list_mediaplans()`, `list_campaigns()`, `list_lineitems()`), replacing manual post-query filtering.

---

## [v3.0.0] - 2026-01-30

### Major Release - Schema v3.0 Support

This is a major release with comprehensive enhancements across schema support, formula systems, Excel integration, CLI capabilities, and developer documentation.

### Added
- **Schema v3.0 Support** (40+ more fields: 155 vs 116 in v2.0)
  - Target audiences and locations now support arrays with 13+ attributes each
  - Metric formulas for calculated metrics (power functions, conversion rates, cost-per-unit, constant)
  - Campaign KPI tracking fields (kpi_name1-5, kpi_value1-5)
  - Custom dimension fields at Meta and Campaign levels (dim_custom1-5)
  - Custom properties objects for extensibility at all levels
  - 11 new standard metrics (view_starts, view_completions, reach, units, impression_share, page_views, likes, shares, comments, conversions)
  - Buy information fields (buy_type, buy_commitment)
  - Multi-currency support (cost_currency_exchange_rate)
  - Budget constraints for optimization (cost_minimum, cost_maximum)
  - Aggregation support (is_aggregate, aggregation_level)

- **3-Tier Formula Hierarchy System**
  - LineItem-level formula overrides for flexible metric calculations
  - Dictionary-level default formulas for workspace-wide consistency
  - System-level defaults for standard behavior
  - New `LineItem.get_metric_formula_definition()` method for hierarchy resolution
  - Enhanced `LineItem.configure_metric_formula()` with formula_type and base_metric override support
  - Support for all formula types: cost_per_unit, conversion_rate, power_function, constant
  - Automatic dependency resolution and topological sorting for formula calculations
  - Formula recalculation engine with support for complex dependency chains

- **Enhanced CLI for Workspace Management**
  - New `mediaplanpy workspace upgrade` command for v2.0 → v3.0 migration
  - Interactive upgrade process with automatic backup creation
  - Workspace validation and version enforcement
  - Improved command structure and help documentation
  - Better error handling and user feedback

- **Revamped Examples Library**
  - Comprehensive examples demonstrating all key SDK functionality
  - Formula system examples (hierarchy, calculation, dependency chains)
  - Excel import/export workflows with formula preservation
  - Database integration patterns
  - Advanced querying and analytics examples
  - Migration and workspace management examples
  - All examples updated for v3.0 schema

### Improved
- **Migration System** (CLI-based)
  - **Use CLI command `mediaplanpy workspace upgrade` for migration** (recommended approach)
  - v2.0 → v3.0 migration with automatic audience/location name generation
  - Systematic name generation rules for target_audiences and target_locations arrays
  - Dictionary field renamed: custom_dimensions → lineitem_custom_dimensions
  - Workspace upgrade requires explicit user action (strict version enforcement)
  - Automatic validation before and after migration
  - Comprehensive backup system before any destructive operations
  - Removed v0.0 and v1.0 support (breaking change)

- **Excel Integration - Formula-Aware Import/Export**
  - **Export**: Smart column generation based on dictionary formula configurations
    - Creates appropriate columns (CPU, CVR, Constant, Coefficient) based on formula_type
    - Excel formulas match actual formula types (not hardcoded to cost_per_unit)
    - Coefficient values exported from metric_formulas when available
    - Reverse-calculated coefficients when formulas don't exist
    - Parameter columns for power_function formulas
    - Separate Target Audiences and Target Locations worksheets
  - **Import**: Automatic coefficient updates from edited values
    - Reads coefficient/parameter columns based on dictionary configuration
    - Updates metric_formulas coefficients when users edit metric values
    - Processes dependencies in topological order (handles chains)
    - Formula-aware: respects formula_type when calculating coefficients
    - Preserves lineitem-level formula overrides through JSON column
  - Full round-trip integrity: export → edit → import → export maintains all formula configurations

- **Database & Storage**
  - Enhanced database schema migration with ALTER TABLE support for v2.0 → v3.0 upgrades
  - New columns for target_audiences, target_locations, metric_formulas (JSONB)
  - Automatic backups created before workspace upgrades
  - Comprehensive validation for new array and formula structures
  - Improved PostgreSQL performance with optimized indexing

- **Workspace Management**
  - Strict version enforcement: v3.0 SDK only loads v3.0 workspaces
  - Enhanced workspace settings validation
  - Improved error messages for version mismatches
  - Better logging and diagnostic information

### Breaking Changes
- **SDK v3.0.x only loads v3.0 workspaces**
  - v2.0 workspaces must be explicitly upgraded using `mediaplanpy workspace upgrade`
  - SDK v2.0.7 must be used to continue working with v2.0 workspaces
  - No backward compatibility - strict version enforcement
- **Schema v0.0 and v1.0 no longer supported** (removed from codebase)
- **Campaign schema restructuring** (handled automatically by migration):
  - Audience fields (audience_name, audience_age_*, audience_gender, audience_interests) → target_audiences array
  - Location fields (location_type, locations) → target_locations array
- **Dictionary schema changes**:
  - custom_dimensions renamed to lineitem_custom_dimensions
  - New groups added: meta_custom_dimensions, campaign_custom_dimensions, standard_metrics
- **Excel format changes**:
  - Separate worksheets for Target Audiences and Target Locations
  - Formula-specific columns (CPU/CVR/Constant/Coefficient) based on dictionary configuration
  - Metric Formulas JSON column for lineitem-level overrides
- **API changes**:
  - Removed deprecated from_v0_* and from_v1_* conversion methods
  - 47 methods updated to support new v3.0 schema structures

### Migration Guide
**For v2.0 Users**: To upgrade existing v2.0 workspaces to v3.0:
```bash
# Upgrade using CLI (recommended)
mediaplanpy workspace upgrade

# Or continue using SDK v2.0.7
pip install mediaplanpy==2.0.7
```

See detailed migration guide: [docs/MIGRATION_V2_TO_V3.md](docs/MIGRATION_V2_TO_V3.md)

### Documentation
- Updated README.md with v3.0 installation instructions and version guidance
- Updated GET_STARTED.md with v3.0 examples and migration paths
- New cloud_storage_configuration.md guide for S3 setup with workspace isolation best practices
- New database_configuration.md guide for PostgreSQL setup
- Revamped SDK_REFERENCE.md with v3.0 API documentation
- Complete examples library demonstrating all v3.0 features
- Migration guide with systematic rules for v2.0 → v3.0 transformation

### Technical Improvements
- Enhanced schema validation with comprehensive v3.0 field validation
- Improved error messages and logging throughout the SDK
- Better performance for formula calculations with optimized dependency resolution
- Memory optimization for large media plans with formulas
- Type hints and documentation improvements across codebase
- Enhanced test coverage for v3.0 features

### Version Compatibility
- **Python**: 3.8, 3.9, 3.10, 3.11, 3.12
- **Schema**: v3.0 (v2.0 migration support via CLI)
- **PyPI Package**: Available as `pip install mediaplanpy`

---

## [v2.0.7] - 2025-10-18

### Fixed
- `Workspace.list_campaigns()`
  Bug fix whereby duplicate entries were being returned in campaign list.


## [v2.0.6] - 2025-10-10

### Fixed
- `MediaPlan.load()`
  Change approach to loading S3 Storage Backend due to circular import issues on Linux.

### Improved
- `Workspace.create()`
  Optimized indexing for PostgreSQL database table and removed unnecessary indexes.
  Note: Existing databases are not automatically upgraded with new indexes.
- `Mediaplan.load()`, `Mediaplan.import_from_excel()`, `Mediaplan.import_from_json()`  
  Removed unnecessary media plan data validation for agency, advertiser, product and workflow_status id / names.


## [v2.0.5] - 2025-09-10

### Improved
- `MediaPlan.set_as_current()`
  Performance optimization for faster execution in large workspaces with cloud-based storage.
- `Workspace.sql_query()`  
  Performance optimization for single plan SQL queries on database enabled workspaces.


## [v2.0.4] - 2025-09-08

### Improved
- `Workspace.sql_query()`  
  Upgraded performance for S3 storage by querying Database (PostgreSQL) instead of Parquet files, when enabled.
- `Workspace.list_campaigns()`  
  Upgraded performance by leveraging native workspace.sql_query() method. 
- `Workspace.list_mediaplans()`  
  Upgraded performance by leveraging native workspace.sql_query() method. 
- `Workspace.list_lineitems()`  
  Upgraded performance by leveraging native workspace.sql_query() method. 


## [v2.0.3] - 2025-08-26

### Added
- S3 Storage Support  
  Cloud storage in S3 now supported across all core SDK functionality. Configure in Workspace Settings JSON. 


## [v2.0.2] - 2025-08-25

### Improved
- `MediaPlan.export_to_excel()`
  Added formulas for cost allocation and metric columns so that they auto-calculate with budget changes.
- `Workspace.create()`
  Upgraded to include database connection settings in default Workspace Settings for ease of configuration.


## [v2.0.1] - 2025-07-31

### Added
- `MediaPlan.archive(workspace_manager)`  
  Archive a media plan by marking it as archived (`is_archived=True`), saving its status and updating storage/database accordingly. 
  Prevents archiving if the plan is currently current (`is_current=True`).
- `MediaPlan.restore(workspace_manager)`  
  Restore an archived media plan by setting `is_archived=False` and updating storage/database accordingly.
- `MediaPlan.set_as_current(workspace_manager)`  
  Promotes the selected media plan to be the current version for its campaign, automatically demoting any other plans marked as current.
- `MediaPlan.save(set_as_current=True)` *(optional argument)*  
  New boolean flag added to the `save()` method to allow setting a plan as current at the time of saving.

### Improved
- `MediaPlan.export_to_excel()`  
  Enhanced layout and formatting of the exported Excel workbook, especially the **Dictionary** and **Documentation** worksheets, for improved readability and compliance with schema documentation standards.

### Fixed
- `MediaPlan.import()`  
  Improved validation to prevent duplicate line item IDs and custom column captions during plan import, ensuring better data integrity.