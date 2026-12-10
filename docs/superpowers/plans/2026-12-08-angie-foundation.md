# os-angie Stage 1 "Foundation" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the single-rule MVP with a site-centric model (sites, backends, routes, headers, modules, global http settings), generated into one Angie config through the existing transactional Apply, with preview, diff, validate and port-conflict warnings.

**Architecture:** Model, forms and cross-field validation in PHP (OPNsense MVC). A pure-Python library `angie_lib` (loader, serializers, guard, renderer, modules, preflight) is used by the existing `reconfigure.py` transaction. The extra-directive rules live in one JSON file read by both a standalone PHP `Guard` and the Python guard; shared vectors prove parity in CI.

**Tech Stack:** PHP 8.5 (OPNsense MVC), Python 3.13 (stdlib only), Angie 1.12.6, GitHub Actions (FreeBSD 15 VM, php83).

**Spec:** `docs/superpowers/specs/2026-12-08-angie-foundation-design.md`

## Global Constraints

- Target: OPNsense 26.7.10, FreeBSD 15, amd64; Angie 1.12.6; plugin package `os-angie`, model version `1.1.0`, mount `//OPNsense/Angie`, `internalModelName` `angie`.
- Python: stdlib only. Scripts run as root under configd; the package keeps file modes (executable bits for entry scripts: `reconfigure.py`, `status.py`, `os_angie`).
- Generated config is one file `/usr/local/etc/angie/os-angie.conf`; candidate `…/os-angie.conf.candidate`; never touch foreign processes or files; disabling never depends on the candidate check.
- User text never becomes an identifier: upstream names derive from site UUID (`s_<uuid with - replaced by _>`).
- Serializers fail closed (raise `UnsafeValue`), never "fix" input.
- `load_module` is emitted only from the `module` table; denied in free-form extras.
- Repo is SHA-256 format: CI cannot use `actions/checkout`; sources come via the API tarball (already done in `build-plugin.yml`).
- Out of scope: TLS, access control, WAF, stream, status dashboard, `server.ts` simulator (stays on MVP).
- UI language: English labels via `lang._()` like the rest of OPNsense.

## Review Focus

1. Free-form extras that try to leave their block (`}`, unbalanced braces or quotes, `;` tricks) must be rejected before they reach the config. Test: Task 2 `test_breakout_rejected`.
2. Two enabled sites with the same hostname on the same listen entry must be reported at Save, not silently ignored by Angie. Test: Task 8 `site_rules_test.php`.
3. Enabled config with zero sites, a disabled site, or a proxy route whose site has no usable backend must still produce a valid config or a clear error. Test: Task 5 goldens `empty`, `disabled_site`, `no_backend`.
4. IPv6 listens/backends, wildcard hostnames, and regex route paths containing quotes, `;`, `$` must be escaped or rejected, never emitted raw. Test: Task 1 vectors, Task 5 golden `special_chars`.
5. A needed port already held by the WebGUI or os-nginx (e.g. 443) must be reported with the process name before Apply. Test: Task 6 `test_webgui_on_443_reported`.

---

## File Structure

`opnsense-plugin/src/opnsense/scripts/OPNsense/Angie/` (new `angie_lib/` package, one responsibility per file):
`serialize.py` (value → config token), `guard.py` + `guard_rules.json` (free-form directive checks), `loader.py` (config.xml → dict), `render.py` (dict → config text), `modules.py` (module discovery and `load_module`), `preflight.py` (port conflicts). Existing `reconfigure.py` keeps the transaction; `status.py` keeps status.
`opnsense-plugin/src/opnsense/mvc/app/models/OPNsense/Angie/`: `Angie.xml`, `Angie.php`, `Guard.php`, `SiteRules.php`, `LegacyConverter.php`, `Migrations/M1_1_0.php`.
Controllers `Api/{Site,Backend,Route,Header,Module,Settings,Validate,Service}Controller.php`, forms `forms/dialog{Site,Backend,Route,Header,Module}.xml` and `forms/settings.xml`, `views/OPNsense/Angie/index.volt`.
Tests: `opnsense-plugin/tests/` (`test_*.py`, `vectors/*.json`, `golden/*.json|*.conf`, `php/*.php`).

---

### Task 1: Value serializers and shared vectors

**Files:**
- Create: `…/angie_lib/__init__.py`, `…/angie_lib/serialize.py`
- Create: `opnsense-plugin/tests/vectors/serialize.json`, `opnsense-plugin/tests/test_serialize.py`

**Interfaces:**
- Produces (all raise `UnsafeValue(ValueError)`): `hostname(v: str) -> str` (lowercased; allows `*.example.com`, `example.*`, `_`), `listen(v: str) -> str` (`1.2.3.4:80`, `[::1]:443`, `80`; IPv6 must be bracketed), `port(v) -> int` (1–65535), `token(v: str) -> str` (`[A-Za-z0-9._:/@*-]+`), `size(v: str) -> str` (`^\d+[kKmMgG]?$`), `seconds(v: str) -> str` (`^\d+[smh]?$`), `quoted(v: str) -> str` (double-quoted, escapes `\` `"` `$`, rejects control chars and newlines), `url_host(v: str) -> str` (IPv4, hostname, or IPv6 returned bracketed), `location_path(v: str, match: str) -> str` (match in `prefix|exact|regex|regex_nocase`; regex paths are returned quoted).

- [ ] **Step 1: Write the failing test.** `test_serialize.py::test_vectors` loads `vectors/serialize.json` (list of `{"fn","args","out"}` or `{"fn","args","error":true}`) and asserts each. Vectors must include: `hostname("App.Example.COM")→"app.example.com"`, `hostname("a;b")` error, `hostname("a b")` error, `hostname("*.example.com")` ok, `listen("[::1]:443")` ok, `listen("::1:443")` error, `listen("0.0.0.0:70000")` error, `url_host("fd00::5")→"[fd00::5]"`, `size("10m")` ok, `size("1; x")` error, `location_path('^/a"b;$', "regex")` returns a quoted string with escapes, `location_path('/a b', "prefix")` error.
- [ ] **Step 2: Run** `python3 -m unittest opnsense-plugin.tests.test_serialize` (use `discover -s opnsense-plugin/tests`). Expected: FAIL (module missing).
- [ ] **Step 3: Implement** the functions above in `serialize.py`; one compiled regex per function; no silent normalization except lowercase of hostnames and bracketing in `url_host`.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `git add opnsense-plugin && git commit -m "feat(lib): value serializers and shared vectors"`.

### Task 2: Guard for free-form directives (Python and PHP, one rule file)

**Files:**
- Create: `…/angie_lib/guard.py`, `…/angie_lib/guard_rules.json`, `…/models/OPNsense/Angie/Guard.php`
- Create: `opnsense-plugin/tests/vectors/guard.json`, `opnsense-plugin/tests/test_guard.py`, `opnsense-plugin/tests/php/guard_vectors.php`

**Interfaces:**
- `guard_rules.json`: `{"max_length": 8192, "denied": ["load_module","include","user","pid","daemon","lock_file","working_directory","env","thread_pool","ssl_certificate","ssl_certificate_key"], "log_dir": "/var/log/angie/", "log_directives": ["access_log","error_log"], "contexts": ["main","http","site","route"]}`.
- Produces: `guard.check_extra(text: str, context: str, rules: dict | None = None) -> list[str]` (empty list = accepted); `guard.load_rules(path: str | None = None) -> dict`. PHP: `OPNsense\Angie\Guard::__construct(?string $rulesPath = null)`, `Guard::check(string $text, string $context): array`.
- Behavior: tokenizer skips comments and quoted strings; every statement keyword is compared to `denied`; `access_log`/`error_log` allowed only with a path under `log_dir` or `off`; braces must balance and depth never go below zero; unterminated quote rejected; text over `max_length` rejected.

- [ ] **Step 1: Failing tests.** `vectors/guard.json`: `{"context","text","ok"}` entries including `proxy_set_header X-A "b";` ok, `} server { listen 1;` rejected, `if ($a) { return 403;` rejected (unbalanced), `load_module x.so;` rejected, `access_log /etc/passwd;` rejected, `access_log /var/log/angie/x.log;` ok, `# load_module x;` ok (comment), `set $a "load_module";` ok (inside quotes). `test_guard.py::test_vectors` and `test_breakout_rejected` (the `} server {` case) assert the Python result; `php/guard_vectors.php` loads the same JSON and exits non-zero on any mismatch.
- [ ] **Step 2: Run** `python3 -m unittest discover -s opnsense-plugin/tests` (FAIL) and `php opnsense-plugin/tests/php/guard_vectors.php` (FAIL).
- [ ] **Step 3: Implement** `guard.py` and `Guard.php` as the same small state machine over the same JSON.
- [ ] **Step 4: Run** both commands. Expected: PASS and exit code 0.
- [ ] **Step 5: Commit** `git commit -m "feat(guard): shared rules for free-form directives with PHP/Python parity"`.

### Task 3: Config loader

**Files:**
- Create: `…/angie_lib/loader.py`, `opnsense-plugin/tests/test_loader.py`, `opnsense-plugin/tests/fixtures/config_two_sites.xml`

**Interfaces:**
- Produces: `load_config(xml_path: str) -> dict`:
  `{"enabled": bool, "http": {"worker_processes","worker_connections","keepalive_timeout","client_max_body_size","server_tokens","gzip","extra"}, "sites": [{"uuid","enabled","name","hostnames": [str],"listen": [str],"default_server","algorithm","keepalive","extra","backends": [{"host","port","weight","max_fails","fail_timeout","backup","down"}],"routes": [{"uuid","enabled","match","path","action","target","target_site","websocket","host_header","custom_host","read_timeout","send_timeout","buffering","client_max_body_size","extra"}],"headers": [{"route","direction","name","value"}]}], "modules": [{"file","enabled","order"}]}`; sites sorted by `name`, routes by their XML order, modules by `order`. Missing nodes yield the defaults of Task 8's model (`worker_processes="auto"`, `worker_connections=1024`, `keepalive_timeout=65`, `client_max_body_size="1m"`, `server_tokens=False`).

- [ ] **Step 1: Failing test** `test_two_sites_loaded`: fixture with two sites (one with two backends, one route with `target_site`) asserts the dict above (names, counts, booleans as `bool`, ports as `int`); `test_missing_nodes_use_defaults` asserts defaults for an empty `<Angie/>`.
- [ ] **Step 2: Run** unittest, expect FAIL.
- [ ] **Step 3: Implement** `load_config` with `xml.etree.ElementTree`; relations are UUID strings resolved to names or UUIDs as listed above.
- [ ] **Step 4: Run**, expect PASS. **Step 5: Commit** `feat(lib): config.xml loader`.

### Task 4: Modules discovery

**Files:**
- Create: `…/angie_lib/modules.py`, `opnsense-plugin/tests/test_modules.py`

**Interfaces:**
- Produces: `@dataclass ModuleInfo(file: str, known: bool, description: str, requires: tuple[str, ...])`; `discover(modules_dir: str) -> list[ModuleInfo]` (every `*.so`; known table covers `ndk`, `lua`, `njs`, `brotli`, `geoip2`, `headers_more`, `modsecurity`; `lua` requires `ndk`); `load_directives(selected: list[dict], available: list[ModuleInfo]) -> list[str]` (selected = enabled entries sorted by `order`; raises `UnsafeValue` for names not matching `^[A-Za-z0-9_.-]+\.so$`, for files not in `available`, and when a `requires` module is missing or ordered later).

- [ ] **Step 1: Failing tests** with a temp dir: `test_discover_lists_so_files_only`, `test_unknown_module_marked_unverified`, `test_lua_before_ndk_rejected`, `test_path_traversal_rejected` (`../x.so`), `test_directive_text` (returns `['load_module modules/ngx_http_headers_more_filter_module.so;']`-style lines using the path prefix `modules/`).
- [ ] **Step 2–5:** run FAIL, implement, run PASS, commit `feat(lib): module discovery and load_module generation`.

### Task 5: Renderer with golden files

**Files:**
- Create: `…/angie_lib/render.py`, `opnsense-plugin/tests/test_render.py`
- Create goldens `opnsense-plugin/tests/golden/{single_site,two_sites,empty,disabled_site,no_backend,special_chars,routes,modules}.json` (input cfg) and `.conf` (expected output)

**Interfaces:**
- Consumes: Tasks 1–4.
- Produces: `@dataclass(frozen=True) Paths(pid="/var/run/os-angie.pid", error_log="/var/log/angie/os-angie-error.log", access_log="/var/log/angie/os-angie-access.log", mime_types="/usr/local/etc/angie/mime.types", modules_dir="/usr/local/etc/angie/modules")`; `render(cfg: dict, paths: Paths = Paths(), available_modules: list[ModuleInfo] | None = None) -> str`.
- Behavior: main context (`worker_processes`, `pid`, `error_log`, module lines), `events`, `http` (mime types, `server_tokens`, gzip, `http.extra` after guard); each enabled site → `upstream s_<uuid>` (algorithm, keepalive, servers with `weight`, `max_fails`, `fail_timeout`, `backup`, `down`) and `server` (`listen`, `server_name`, `default_server`, routes, headers, extras after guard); the default route is emitted when the site has no route for `/`; `proxy` routes use `proxy_pass http://s_<uuid>` (or the `target_site` upstream, or `target` URL), websocket adds `Upgrade`/`Connection` headers and HTTP/1.1; `host_header` modes `client` (`$host`), `backend` (`$proxy_host`), `custom`; `redirect` → `return 301 <target>`; `return` → `return <code> <quoted text>`; `static` → `root`. Disabled sites and routes are skipped. A proxy route whose site has no enabled non-`down` backend raises `UnsafeValue("site <name>: no usable backend")`. All extras pass `guard.check_extra`; any error raises `UnsafeValue`.

- [ ] **Step 1: Failing tests.** `test_golden` iterates `golden/*.json`, renders with test paths (`/tmp/...`), compares with the `.conf`, and fails with a unified diff. Add `test_no_user_text_in_identifiers` (a site named `a;b` still yields `upstream s_<uuid>`), `test_disabled_everything_is_valid_minimal_config` (cfg enabled with no sites renders main/events/http with no server), `test_extra_breakout_raises`.
- [ ] **Step 2:** run, FAIL. **Step 3:** implement `render`; goldens are written by hand from the rules above and reviewed once. **Step 4:** run, PASS. **Step 5:** commit `feat(lib): renderer with golden configs`.

### Task 6: Preflight conflicts

**Files:**
- Create: `…/angie_lib/preflight.py`, `opnsense-plugin/tests/test_preflight.py`, `opnsense-plugin/tests/fixtures/sockstat_webgui_nginx.txt`

**Interfaces:**
- Produces: `@dataclass Conflict(listen: str, process: str, pid: int)`; `parse_sockstat(output: str) -> list[dict]` (keys `user,command,pid,proto,local_address,local_port`); `find_conflicts(listens: list[str], sockstat_output: str, own_pids: set[int]) -> list[Conflict]` — a listen entry conflicts with a socket on the same port when addresses are equal or either is a wildcard (`*`, `0.0.0.0`, `::`); sockets of `own_pids` are ignored.

- [ ] **Step 1: Failing tests:** `test_webgui_on_443_reported` (fixture: `lighttpd` on `*:443`, listen `0.0.0.0:443` → one conflict naming `lighttpd`), `test_own_process_ignored`, `test_different_port_no_conflict`, `test_specific_vs_wildcard_conflict`, `test_ipv6_wildcard`.
- [ ] **Step 2–5:** FAIL, implement, PASS, commit `feat(lib): port conflict detection`.

### Task 7: reconfigure.py on the new library, preview/diff/validate, status

**Files:**
- Modify: `…/Angie/reconfigure.py` (replace `read_saved_settings`, `validate_settings`, `render_angie_conf`), `…/Angie/status.py`, `…/service/conf/actions.d/actions_angie.conf`, `opnsense-plugin/tests/test_reconfigure.py`
- Create: `opnsense-plugin/tests/test_preview.py`

**Interfaces:**
- Consumes: `load_config`, `render`, `UnsafeValue`, `discover`, `find_conflicts`.
- Produces: CLI `--action preview|diff|validate|conflicts` (JSON on stdout) — `preview` → `{"status","config"}`; `diff` → `{"status","diff"}` (unified diff of rendered vs `ACTIVE_CONF`, empty when equal); `validate` → `{"status","ok","output"}` (`angie -t -c` on a temp candidate, nothing activated); `conflicts` → `{"status","conflicts":[{"listen","process","pid"}]}`; every render error → `{"status":"error","message"}`. `save_applied_meta` stores `config_sha256` (sha256 of the rendered text); `status.py` reports `unapplied_changes` as `sha256(render(saved)) != applied["config_sha256"]`. configd actions `preview`, `diff`, `validate`, `conflicts`, `modules` (lists `discover()` as JSON).
- Existing behavior kept: transaction, rollback, lock, disable path, error summarizer.

- [ ] **Step 1: Failing tests.** Update `ApplyTest.write_cfg` to write the new XML (one site, one backend); `test_preview_returns_config`, `test_diff_empty_when_active_equals_rendered`, `test_validate_does_not_touch_active_or_rc` (fake `run_cmd` records calls; assert no `onestart/reload`, `ACTIVE_CONF` unchanged), `test_render_error_blocks_apply_but_not_disable` (site with extra `} server {` → Apply error; disabled → ok), `test_unapplied_changes_by_hash`.
- [ ] **Step 2:** run, FAIL. **Step 3:** implement; `handle_reconfigure` replaces field validation with `render()` inside try/except `UnsafeValue`. **Step 4:** full suite PASS. **Step 5:** commit `feat: reconfigure on angie_lib with preview, diff, validate, conflicts`.

### Task 8: PHP model, rules, migration

**Files:**
- Modify: `…/models/OPNsense/Angie/Angie.xml` (version 1.1.0, containers from the spec §6.1 with the field names listed in Task 3), `…/models/OPNsense/Angie/Angie.php`
- Create: `…/models/OPNsense/Angie/SiteRules.php`, `LegacyConverter.php`, `Migrations/M1_1_0.php`
- Create: `opnsense-plugin/tests/php/site_rules_test.php`, `opnsense-plugin/tests/php/legacy_converter_test.php`

**Interfaces:**
- `SiteRules::findConflicts(array $sites): array` — `$sites` is a list of `['name','enabled','hostnames'=>[],'listen'=>[],'default_server']`; returns messages for two enabled sites sharing a hostname on the same listen entry, and for two `default_server` on one listen entry.
- `LegacyConverter::convert(array $general): array` returns `['http'=>[...defaults], 'sites'=>[['name'=>'default','enabled'=>…,'hostnames'=>[server_name],'listen'=>["listen_address:listen_port"],…]], 'backends'=>[['host','port']], 'routes'=>[['path'=>'/','action'=>'proxy']]]` and keeps `enabled`; IPv6 listen addresses are bracketed.
- `M1_1_0::run($model)` reads the raw legacy values from `\OPNsense\Core\Config::getInstance()->object()->OPNsense->Angie->general`, calls `convert`, fills `$model->site`, `backend`, `route`, `http` via `Add()`/`setNodes`.
- `Angie::performValidation($validateFullModel = false)`: unique `site.name`; `SiteRules::findConflicts`; each `extra` via `Guard::check` with context `main|http|site|route`; enabled sites with a `proxy` route and no enabled backend get a message on `backend`; module file names against `^[A-Za-z0-9_.-]+\.so$`. Uses `OPNsense\Firewall\Util` for IPs.

- [ ] **Step 1: Failing PHP tests** (plain scripts, exit non-zero on failure): `site_rules_test.php` asserts a conflict for two sites with `app.example.com` on `0.0.0.0:80`, none when hostnames differ, one for two defaults; `legacy_converter_test.php` asserts the converted structure for `{enabled:"1",listen_address:"127.0.0.1",listen_port:"8080",server_name:"app.opnsense.local",backend_host:"10.0.0.5",backend_port:"3000"}` and bracketing for `::1`.
- [ ] **Step 2:** `php opnsense-plugin/tests/php/site_rules_test.php` FAIL. **Step 3:** implement the classes and model XML/validation. **Step 4:** both PHP tests PASS; `php -l` on every PHP file. **Step 5:** commit `feat(model): site-centric model 1.1.0, rules, legacy migration`.

### Task 9: Controllers, forms, menu

**Files:**
- Create: `…/controllers/OPNsense/Angie/Api/{Site,Backend,Route,Header,Module,Validate}Controller.php`, `forms/dialog{Site,Backend,Route,Header,Module}.xml`, `forms/settings.xml`
- Modify: `…/Api/SettingsController.php` (global `general`/`http` via inherited get/set), `…/Api/ServiceController.php` (unchanged actions), `…/Menu/Menu.xml`, `…/ACL/ACL.xml`, `…/IndexController.php`

**Interfaces:**
- Grid controllers extend `ApiMutableModelControllerBase` with `searchAction/getAction/addAction/setAction/delAction/toggleAction` using `searchBase('<node>', [...])`, `addBase('<node>','<node>')`, `setBase`, `delBase`, `getBase`, `toggleBase`. Backend/route/header searches accept an optional `site` UUID and filter by it. `ModuleController::discoverAction()` returns configd `angie modules`. `ValidateController` exposes `previewAction`, `diffAction`, `validateAction`, `conflictsAction` calling configd `angie preview|diff|validate|conflicts` (POST required, errors as HTTP 422 like `ServiceController::runAction`).
- Form field ids are `<node>.<field>` with the node prefix matching each controller's grid node (`site.name`, `backend.host`, …); `settings.xml` ids `angie.general.enabled` and `angie.http.*`.

- [ ] **Step 1: Failing check:** extend the CI check (Task 11 script `check_forms.py`) so every `<id>` in `forms/*.xml` resolves in `Angie.xml`, every controller's `internalModelName` is `angie`, and every `use OPNsense\…` class exists in opnsense/core; run locally `python3 opnsense-plugin/tests/check_forms.py` — expect FAIL until forms exist.
- [ ] **Step 2–4:** write controllers and forms; run the check and `php -l`; expect PASS.
- [ ] **Step 5:** commit `feat(ui): controllers, dialogs, menu`.

### Task 10: UI page

**Files:** Modify `…/views/OPNsense/Angie/index.volt`

**Interfaces:** Consumes Task 9 endpoints. Tabs Sites, Modules, Settings, Status. Sites tab: sites grid (`/api/angie/site/search`), selecting a row loads backends, routes, headers grids filtered by `site`; top bar with `#conflicts` banner (from `conflicts`), `#unapplied` indicator (from `service/status`), buttons Save-all, Show config, What changes, Validate, Apply; the three read-only actions display output in a modal (`<pre>`); Apply keeps the existing confirm/error display.

- [ ] **Step 1:** add the page markup and handlers (existing `saveFormToEndpoint`, `UIBootgrid` patterns from `www/nginx` views). **Step 2:** `check_forms.py` and a Volt syntax pass (`grep -c "{{ partial" index.volt` equals the number of grids' dialogs) still pass. **Step 3:** manual verification is part of Task 12. **Step 4:** commit `feat(ui): sites page with preview, diff, validate`.

### Task 11: CI

**Files:** Modify `.github/workflows/build-plugin.yml`; create `opnsense-plugin/tests/check_forms.py`; modify `docs/TESTING.md`

- [ ] **Step 1:** in the VM script run: all Python tests; `php guard_vectors.php`, `site_rules_test.php`, `legacy_converter_test.php`; `check_forms.py`; for every `golden/*.conf` run `angie -t -c <file>` (golden `modules` is skipped unless the module exists); keep the existing smoke test but with a rendered two-site config on ports 18080/18081 and a `curl --resolve` check for each hostname against two Python backends started in the VM.
- [ ] **Step 2:** push the branch, run `build-plugin` (workflow_dispatch). Expected: success, report annotation shows `unit tests: OK`, `php vectors: OK`, `golden angie -t: OK`.
- [ ] **Step 3:** add stage-1 acceptance table to `docs/TESTING.md` (spec §6.8 items 1–9).
- [ ] **Step 4:** commit `ci: stage 1 checks (vectors parity, goldens on real Angie, multi-site smoke)`.

### Task 12: Acceptance on OPNsense VM

**Files:** none (results go to `docs/TESTING.md`)

- [ ] **Step 1:** install `angie` and the new `os-angie` from the CI artifacts; confirm migration: the old single setting appears as site `default` with one backend and route `/`; Apply works unchanged.
- [ ] **Step 2:** run spec §6.8 items 1–9 on the VM; record "ok/not ok" and fixes in `docs/TESTING.md`.
- [ ] **Step 3:** fix defects with a test first each time, rebuild, repeat. Commit results.

---

### Task 13: UI restructure (post first install)

**Files:** Modify `…/Menu/Menu.xml`, `IndexController.php`, `views/OPNsense/Angie/index.volt`; create `SitesController.php` (`indexAction`, `editAction($uuid)`), `ModulesController.php`, `SettingsController.php` (UI, namespace `OPNsense\Angie`), views `applybar.volt` (shared strip), `sites.volt`, `sites_edit.volt`, `modules.volt`, `settings.volt`, forms `formSiteGeneral.xml`, `formSiteAdvanced.xml`; modify `tests/test_volt.py`; create `tests/test_menu.py`.

**Interfaces:** every page includes `partial('OPNsense/Angie/applybar')`; the site page uses `/api/angie/site/get|set/<uuid>` for its two forms and `/api/angie/{backend,route,header}/search/?site=<uuid>` for its grids; `editAction` accepts only a 36-character UUID (hex and dashes) and redirects to `/ui/angie/sites` otherwise.

- [ ] **Step 1:** generalise `test_volt.py` to every view (API URLs and grid actions exist, forms come from the page's controller, dialogs match grids, no `.html(`, every `partial(...)` target file exists) and add `test_menu.py` (every menu URL maps to a UI controller action; the hidden edit entry exists). Run: FAIL.
- [ ] **Step 2:** implement controllers, views, forms and menu. Run the suite and `check_forms.py`: PASS.
- [ ] **Step 3:** bump `PLUGIN_VERSION` to 0.2.1, run `build-plugin`, commit.

## Self-review (done while writing)

- Spec coverage: §6.0 model/preview → Tasks 5, 7, 9, 10; §6.1 → Tasks 3, 8; §6.2 → Tasks 9, 10; §6.3 → Task 5; §6.4 → Tasks 1, 2, 11; §6.5 → Tasks 6, 7; §6.6 → Task 8; §6.7 unchanged; §6.8 → Tasks 11, 12. Modules mechanism (§6.1 `module`, §5) → Tasks 4, 5, 9.
- Types consistent: `UnsafeValue`, `ModuleInfo`, `Paths`, `Conflict`, config dict keys identical in Tasks 3, 5, 7.
- Proportion: the plan describes interfaces and tests; bodies are left to the implementer except where the spec pins exact values.
