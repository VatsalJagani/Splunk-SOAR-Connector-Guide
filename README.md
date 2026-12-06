# Splunk SOAR Connector Development Guide

End-to-end reference for building, packaging, validating, and publishing SOAR connectors to Splunkbase.

> Note: JSON does not support comments. The `// ...` annotations in JSON examples throughout this doc are for documentation purposes only — remove them from your actual files.

---

## Table of Contents

1. [Getting Started](#1-getting-started)
2. [Connector Code — What to Add Beyond the Template](#2-connector-code--what-to-add-beyond-the-template)
3. [app.json — What to Customize](#3-appjson--what-to-customize)
4. [Local Validation](#4-local-validation)
5. [Packaging](#5-packaging)
6. [Submission Process](#6-submission-process)
7. [CI/CD Pipeline](#7-cicd-pipeline)
8. [Python 3.13 Compatibility](#8-python-313-compatibility)
9. [Naming and Coding Conventions](#9-naming-and-coding-conventions)
10. [App Support Tiers](#10-app-support-tiers)
11. [References](#references)

---

## 1. Getting Started

There are two ways to build a connector today:

| Style | Tooling | Use when |
|-------|---------|----------|
| **Traditional** (`BaseConnector`) | Official connector template, pre-commit | Updating an existing connector, or Splunk provisions your repo from the template |
| **SDK app** | [`splunk-soar-sdk`](https://pypi.org/project/splunk-soar-sdk/) and its `soarapps` CLI, managed with `uv` | Starting fresh on Python 3.13 and SOAR 7.0+ |

Most of this guide covers the traditional template. The SDK workflow is in [soarapps command reference](#soarapps-command-reference) below.

The correct order is: **request the repo from Splunk first, then develop**. The final connector lives under the `splunk-soar-connectors` GitHub org — Splunk owns and provisions the repo, not you. Your fork is your development workspace.

```
1. Request repo → Splunk provisions splunk-soar-connectors/<appname>
2. Fork their repo → your-account/<appname>
3. Develop on your fork
4. PR → splunk-soar-connectors/<appname>
5. Splunk merges → auto-publishes to Splunkbase
```

### Step 1 — Request a repo from Splunk

Open an issue at: https://github.com/splunk-soar-connectors/.github/issues/new?template=new_repo_request.md

Include:
- App name — lowercase, no separators (e.g. `blockshield`) — see [Section 9](#9-naming-and-coding-conventions)
- Technology being integrated
- Description of what the app does

Wait for Splunk to confirm and provision the repo before proceeding. The provisioned repo is already set up from the official connector template.

> **While waiting for Splunk to provision the repo:** You can use the template (https://github.com/splunk-soar-connectors/connector-template) to start development locally. Create a temporary repo from it, build and test your connector, then move the code to your fork once Splunk provisions the actual repo.

### Step 2 — Fork and clone the provisioned repo

Once Splunk provisions `splunk-soar-connectors/<appname>`

Fork splunk-soar-connectors/<appname> on GitHub

```bash
git clone https://github.com/<your-username>/<appname>.git
cd <appname>
git remote add upstream https://github.com/splunk-soar-connectors/<appname>.git

pre-commit install
git checkout -b feat/initial-release
```

### Step 3 — What the provisioned repo gives you

Splunk provisions the repo from the official template at https://github.com/splunk-soar-connectors/connector-template. The `setup-from-template.yml` workflow runs *automatically* on the first push and:

- Renames all `template_*` files to `<appname>_*` (e.g. `template_connector.py` → `blockshield_connector.py`)
- Replaces all internal `template` references in `.py` and `.json` files with your repo name
- Renames `CONNECTOR_README.md` to `README.md`
- Pins the `.pre-commit-config.yaml` hooks to the latest stable `dev-cicd-tools` version
- Deletes itself (so it never runs again)

Your repo then contains:

| File | Purpose |
|------|---------|
| `<appname>_connector.py` | Connector class with `initialize`, `handle_action`, `_make_rest_call`, `_handle_test_connectivity` |
| `<appname>_consts.py` | Constants for endpoints and messages |
| `<appname>.json` | App definition with all required top-level fields pre-filled |
| `logo.svg` | Light theme logo (replace with your own) |
| `logo_dark.svg` | Dark theme logo (replace with your own, must differ from `logo.svg`) |
| `README.md` | Documentation template |
| `release_notes/unreleased.md` | Placeholder for next release notes |
| `.pre-commit-config.yaml` | Full pre-commit hook config (ruff, semgrep, SOAR App Linter, detect-secrets, conventional commits) |
| `.gitignore` | Standard Python gitignore |
| `pyproject.toml` | Python project config |

### Step 4 — Customize

Edit these fields in `<appname>.json` to describe your app:

| Field | What to change |
|-------|---------------|
| `appid` | Generate a new UUID: `python3 -c "import uuid; print(uuid.uuid4())"` |
| `name` | Human-readable app name |
| `description` | What the app does |
| `type` | App category — see [app category type values](#top-level-type-field-app-category) |
| `product_vendor` | Vendor name |
| `product_name` | Product name |
| `publisher` | Your org name |
| `license` | Your copyright line |
| `min_phantom_version` | Minimum SOAR version your app supports |
| `configuration` | Add your asset config fields |
| `actions` | Define your actions beyond test connectivity |

Then implement your action handlers in `<appname>_connector.py` and update `<appname>_consts.py` with your API endpoints and message strings.

---

## 2. Connector Code — What to Add Beyond the Template

The template's `template_connector.py` provides the skeleton. Below are patterns and additions you need when building a real connector.

### Key patterns in the template to follow

**Use `dict(param)` in ActionResult constructor:**
```python
action_result = self.add_action_result(ActionResult(dict(param)))
```

**Use `phantom.is_fail()` to check return values:**
```python
ret_val, response = self._make_rest_call(endpoint, action_result, headers=headers)
if phantom.is_fail(ret_val):
    return action_result.get_status()
```

**Use `self.debug_print()` for debug output, never `print()`:**
```python
self.debug_print(f"Making REST call to: {url}")
```

**Use `add_debug_data()` to attach raw response info for troubleshooting:**
```python
action_result.add_debug_data({"r_status_code": response.status_code})
action_result.add_debug_data({"r_text": response.text})
```

### Add `finalize()` when using a persistent session

The template does not use a `requests.Session`, so it has no `finalize()`. If your connector creates a session in `initialize()`, you must close it:

```python
def finalize(self):
    if self._session:
        self._session.close()
    return phantom.APP_SUCCESS
```

### Handling timeout correctly

`requests.Session` has no `timeout` attribute — setting it there is silently ignored. Store timeout from config and pass it per-request:

```python
# In __init__
self._timeout = 30

# In initialize()
self._timeout = config.get("timeout", 30)

# In _make_rest_call()
response = requests.get(url, timeout=self._timeout)
```

### Handling bulk / list parameters

SOAR always passes parameter values as **strings**, even when `"allow_list": true` is set in `app.json`. A list parameter arrives as a comma-separated string — split it in your connector:

```python
domains = [d.strip() for d in param.get("domains", "").split(",") if d.strip()]
```

### ActionResult — add data and summary

```python
def _handle_my_action(self, param):
    action_result = self.add_action_result(ActionResult(dict(param)))

    ret_val, response = self._make_rest_call("/v1/endpoint", action_result)
    if phantom.is_fail(ret_val):
        return action_result.get_status()

    action_result.add_data(response)
    action_result.update_summary({"total": len(response)})  # keys must match output paths in app.json

    return action_result.set_status(phantom.APP_SUCCESS, "Action completed successfully")
```

### Unknown action — always attach an ActionResult

Every code path through `handle_action` must have an attached `ActionResult` — phval enforces this:

```python
def handle_action(self, param):
    action = self.get_action_identifier()
    action_mapping = {
        "test_connectivity": self._handle_test_connectivity,
    }
    if action in action_mapping:
        return action_mapping[action](param)

    action_result = self.add_action_result(ActionResult(dict(param)))
    return action_result.set_status(phantom.APP_ERROR, f"Unknown action: {action}")
```

### Common mistakes that break validation

| Bug | Problem | Fix |
|-----|---------|-----|
| `set_status(APP_ERROR, "msg", response_dict)` | 3rd arg is `%s` substitution into message, not structured data | Pass only status + message string; add data separately via `add_data()` |
| Bulk params treated as lists | Playbook params always arrive as strings | Split comma-separated strings (see above) |
| `print()` in connector | phval blocker | Use `self.save_progress()` or `self.debug_print()` |
| `sys.exit()` inside connector class | phval blocker | Never call `sys.exit()` in connector code |
| No `finalize()` with a session | Session never closed, connection leaks | Implement `finalize()` when using `requests.Session` |



---

## 3. app.json — What to Customize

The template's `<appname>.json` already has all required top-level fields. This section covers what to change and what each field means.

### Fields to update after template setup

```json
{
    "appid": "ffffffff-ffff-4fff-afff-ffffffffffff",  // replace with a fresh UUID
    "name": "Example App Name",                        // your app's display name
    "description": "Brief description of the app",
    "type": "information",                             // app category — see type table below
    "product_vendor": "Vendor Name",
    "product_name": "Product Name",
    "publisher": "Splunk",                             // your org name
    "license": "Copyright (c) 2025 Splunk Inc.",       // your copyright
    "min_phantom_version": "6.3.0",                   // minimum SOAR version you support
    "latest_tested_versions": [
        "Version X.Y.Z, Month Year"                   // fill with the API/product version you tested against
    ],
    "contributors": [                                  // add your name before submitting PR
        {"name": "Your Name"}
    ]
}
```

Fields managed automatically — do not edit manually:

| Field | Managed by |
|-------|-----------|
| `app_version` | semantic-release on publish |
| `utctime_updated` | publish bot on merge |
| `logo`, `logo_dark` | already set to `logo.svg` / `logo_dark.svg` by template |
| `package_name`, `main_module` | renamed by setup workflow |

### Fields to REMOVE before submitting PR

These are artifacts from older app creation tools. Leave any of them in and the CI check will reject the PR:

```
custom_made
copied_from_id
copied_from_version
directory
version          (top-level, not app_version)
appname
executable
disabled
```

### python_version

The template sets this to `"3.9, 3.13"` (comma-separated), which declares support for both versions. The org's CI requires 3.13 to be listed. For a new app, use `"3.13"` only: Python 3.9 is deprecated on SOAR and will be removed (see [Section 8](#8-python-313-compatibility)).

| Format | Meaning |
|--------|---------|
| `"3.9, 3.13"` | Supports both Python 3.9 (SOAR 6.x, deprecated) and 3.13 (SOAR 7.0+) |
| `"3.13"` | Targets SOAR 7.0+ only |
| `"3"` | Legacy format for older connectors |

### fips_compliant

The template includes `"fips_compliant": true`. Keep this only if your connector and all its dependencies are FIPS-compliant (no MD5, no SHA1 in crypto operations). If unsure, set to `false`.

### Top-level `type` field (app category)

Describes what category of product the app integrates with. Shown on the Splunkbase listing.

| Value | Example products |
|-------|-----------------|
| `"reputation"` | Threat intel, IOC enrichment (e.g. VirusTotal, BlockShield) |
| `"ticketing"` | ServiceNow, Jira, PagerDuty |
| `"endpoint"` | CrowdStrike, Carbon Black, SentinelOne |
| `"network security"` | Firewalls, IDS/IPS, proxies |
| `"siem"` | Splunk, QRadar, Microsoft Sentinel |
| `"email"` | Email security gateways, O365, Gmail |
| `"vulnerability scanner"` | Tenable, Qualys, Rapid7 |
| `"identity management"` | Okta, Active Directory, Azure AD |
| `"firewall"` | Palo Alto, Fortinet, Check Point |
| `"devops"` | GitHub, Jenkins, AWS |
| `"information"` | General data lookups, enrichment utilities |
| `"forensics"` | Digital forensics, disk/memory analysis |

### Actions array

Each entry defines one action. The `"identifier"` must exactly match the key in `handle_action()`'s routing map.

```json
"actions": [
    {
        "action": "get ip info",        // display name shown in SOAR UI
        "identifier": "ipinfo",         // must match handle_action() routing key in Python
        "description": "Retrieve information about an IP address",
        "type": "investigate",          // per-action type — see type values table below
        "read_only": true,              // true = no state change; false = modifies external system
        "parameters": { ... },          // see Action parameters block below
        "output": [ ... ],              // see Action output block below
        "versions": "EQ(*)"            // always "EQ(*)" unless targeting a specific SOAR version
    }
]
```

### Action `type` field values (per-action)

Controls how SOAR categorizes and presents the action in playbooks. Set per-action inside the `"actions"` array — not at the top level.

| Value | Use for |
|-------|---------|
| `"test"` | Test connectivity action |
| `"investigate"` | Read-only lookups, enrichment |
| `"contain"` | Adding IOCs to blocklists, blocking |
| `"generic"` | Everything else |

### Configuration block

Every config field read by `initialize()` via `self.get_config()` must be declared here — otherwise it will not appear in the asset configuration UI in SOAR and will always return `None`.

```json
"configuration": {
    "base_url": {
        "description": "Base URL of the API (e.g. https://api.example.com)",
        "data_type": "string",
        "required": true,
        "order": 0
    },
    "api_key": {
        "description": "API key",
        "data_type": "password",
        "required": true,
        "order": 1
    },
    "verify_ssl": {
        "description": "Verify SSL certificates",
        "data_type": "boolean",
        "required": false,
        "default": true,
        "order": 2
    },
    "timeout": {
        "description": "Request timeout in seconds",
        "data_type": "numeric",
        "required": false,
        "default": 30,
        "order": 3
    }
}
```

Do not set `"default"` to a localhost URL — reviewers flag this.

### Action parameters block

Action parameters define the inputs a user or playbook provides when running an action.

```json
"parameters": {
    "ip": {
        "description": "IP address to look up",
        "data_type": "string",
        "required": true,
        "primary": true,       // marks as main input; enables artifact chaining in playbooks
        "contains": ["ip"],    // links to SOAR artifact types for auto-suggestion
        "order": 0
    },
    "source": {
        "description": "Source label for the submission",
        "data_type": "string",
        "required": true,
        "order": 1
    },
    "domains": {
        "description": "Comma-separated list of domains",
        "data_type": "string",
        "required": true,
        "allow_list": true,    // tells SOAR this param accepts a list
        "contains": ["domain"],
        "order": 2
    }
}
```

Note: even with `"allow_list": true`, SOAR passes the value as a comma-separated string. Always split it in the connector (see [Section 2](#2-connector-code--what-to-add-beyond-the-template)).

### Action output block

Every action with output must declare these paths — phval enforces this:

| Path | Required | Purpose |
|------|----------|---------|
| `action_result.status` | Yes | Pass/fail status |
| `action_result.message` | Yes | Human-readable status message |
| `action_result.summary.*` | Yes, for each key in `update_summary()` | Summary panel in SOAR UI |
| `action_result.data.*` | For each `add_data()` key | Structured result data |

`example_values` must be an **array** `[]`, not an object `{}`.

```json
"output": [
    {
        "data_path": "action_result.status",
        "data_type": "string",
        "example_values": ["success", "failed"]
    },
    {
        "data_path": "action_result.message",
        "data_type": "string",
        "example_values": ["Successfully retrieved info for IP 8.8.8.8"]
    },
    {
        "data_path": "action_result.summary.total",
        "data_type": "numeric",
        "example_values": [5]
    },
    {
        "data_path": "action_result.data.*.ip",
        "data_type": "string",
        "contains": ["ip"],
        "column_name": "IP Address",
        "column_order": 0,
        "example_values": ["8.8.8.8"]
    }
]
```

### contains — playbook chaining

Set `"contains"` on any output path or input parameter that carries a typed artifact. This enables SOAR to auto-suggest the action in playbooks and wire up artifacts between actions.

```json
"contains": ["ip"]    // other values: "domain", "url", "file name", "hash", "email", "port"
```

### render block

Recommended on actions that return tabular data. Without it, SOAR has no instruction on how to display the results table.

```json
"render": {
    "type": "table",
    "title": "IP Information"
}
```

### Document outbound ports in README

The CI check `document_commonly_used_service_ports` will fail if your `README.md` does not list the outbound ports and protocols the connector uses. Add a section like:

```
## Ports

| Transport | Port | Service |
|-----------|------|---------|
| HTTPS | 443 | API calls to <product> |
```

---

## 4. Local Validation

### phval — Phantom Validator

```bash
phval --app ./myapp/
phval --app ./myapp/ --report report.html   # HTML report
```

> `pip install splunk-soar-sdk` does **not** install `phval` or `phmanage`; the package only ships the `soarapps` command (checked on version 9.0.1, December 2026). There is no `phval` package on PyPI either, so use the `phval` from your existing SOAR development setup.

Key checks:
- All action identifiers in `app.json` have a matching handler in the connector
- `app.json` schema is valid (correct `example_values` types, valid `python_version`, etc.)
- No `print()` — use `self.save_progress()` or `self.debug_print()`
- No `sys.exit()` inside connector class
- All `ActionResult` paths attached before returning

Pass phval completely (zero warnings, zero errors) before packaging.

### pre-commit

The template includes a `.pre-commit-config.yaml` that is already configured with all required hooks. Install and run it:

```bash
pip install pre-commit
pre-commit install          # registers hooks to run on every git commit
pre-commit run --all-files  # run manually against all files now
```

**What runs locally (pre-commit):**
- **ruff** — Python linting and auto-formatting (PEP 8)
- **Conventional Commits** — validates commit message format
- **JSON/YAML validation**, trailing whitespace, file endings, merge conflict markers
- **Semgrep** — static security analysis
- **detect-secrets** — scans for accidentally committed credentials
- **SOAR App Linter** — verifies `python_version`, deprecated syntax, removed modules, dependency compatibility
- **djlint** — Django template linting (for `readme.html`)

**What runs only in CI (push.yml on PR):**
- Compile against multiple Phantom versions
- Sanity tests across 6 SOAR environment versions
- Integration tests (if present)
- Security scans via AWS CodeBuild

---

## 5. Packaging

### Traditional app

```bash
# Run from the parent directory of the app folder, in your SOAR development environment
phmanage compile_app --app ./myapp/
```

To exclude files from the tarball, create `.compile_app.ignore` in the app directory — same syntax as `.gitignore`.

### SDK app

SDK apps use the `uv` package manager and the `soarapps` CLI. CI detects them by the `uv.lock` file:

```bash
cd myapp/
uv run soarapps package build . --output-file /tmp/myapp.tgz
uv run soarapps package install /tmp/myapp.tgz   # optional: install on a test SOAR instance
```

### soarapps command reference

[`splunk-soar-sdk`](https://pypi.org/project/splunk-soar-sdk/) needs Python 3.13 (it does not support 3.14 yet). Its `soarapps` command covers the whole loop:

| Command | What it does |
|---------|--------------|
| `soarapps init` | Start a new app (`src/app.py`, `tests/`, `pyproject.toml`, logos) |
| `soarapps convert ./myapp` | Convert a `BaseConnector` app. Asset config, actions, inputs and outputs carry over; action code, custom views and webhooks must be rewritten |
| `soarapps test` | Run unit and integration tests |
| `soarapps manifests ...` | Work with the app manifest |
| `soarapps package build` | Build the `.tgz` |
| `soarapps package install` | Install the `.tgz` on a SOAR instance |

```bash
uv tool install splunk-soar-sdk
soarapps init
```

### What the tarball must NOT contain

- Dev-only fields in `app.json` (see [Fields to REMOVE](#fields-to-remove-before-submitting-pr))
- `.git/`, `__pycache__/`, `*.pyc`, test scripts, developer notebooks

---

## 6. Submission Process

### SOAR apps are NOT submitted via Splunkbase upload

Attempting to upload via the standard Splunkbase form will fail with:
> `No app.conf file was not found in the default directory`

SOAR connectors are submitted via **GitHub Pull Request** to the `splunk-soar-connectors` org. Repo setup is covered in [Section 1](#1-getting-started) — complete that first before submitting.

### Step 1 — Pre-submission checklist

Before opening a PR:

1. Remove all dev-only fields from `app.json` (see [Fields to REMOVE](#fields-to-remove-before-submitting-pr))
2. Add your name to `contributors` in `app.json`
3. Add release notes to `release_notes/unreleased.md` as bullet points
4. Ensure `README.md` documents all outbound ports used
5. Pass `phval` and `pre-commit run --all-files` locally with zero errors

### Step 2 — Open a Pull Request

- Target: `main` branch of `splunk-soar-connectors/<appname>`
- **Check "Allow edits and access to secrets by maintainers"** — required
- Follow the PR template (Features / Bug Fixes / Manual Documentation)
- One issue per PR — no multi-app or multi-issue PRs accepted

### Step 3 — Post-merge publishing

After Splunk merges the PR to `main`:
- A bot runs semantic-release, bumps the version based on commit messages, and publishes to Splunkbase
- Monitor the "App Release" commit status check for confirmation
- Expect a delay of several weeks between merge and live Splunkbase listing (known backlog)

---

## 7. CI/CD Pipeline

All CI runs on the `splunk-soar-connectors` GitHub org infrastructure via AWS CodeBuild runners. Every PR triggers:

### Automated checks (push.yml)

| Check | What it does |
|-------|-------------|
| `pre-commit` | Ruff, JSON/YAML validation, semgrep, SOAR App Linter, detect-secrets |
| `security-scans` | Dependency vulnerability scanning |
| `compile` | Builds the app against current, next, and previous Phantom versions |
| `build` | Produces the final `.tgz` tarball |
| `sanity-test` | Matrix test across 6 SOAR environment versions |
| `integration-test` | Full test suite (if tests exist) |
| `test-coverage` | Code coverage (Splunk-published apps only) |

### Checks that will fail for new apps

These are expected and resolved by Splunk staff — not by the contributor:

| Check | Why it fails | Resolution |
|-------|-------------|------------|
| `repo_name_has_expected_app_id` | New appid not yet in Splunk's internal registry | Splunk team resolves after repo provisioning |
| `prodsec-scans` | `AccessDeniedException` on Splunk's AWS infra | Splunk team resolves on their side |

License check failures on bundled packages (even legitimately Apache-licensed ones) are also common and require Splunk team intervention.

### Publish workflow (publish.yml)

Triggered on merge to `main`:
1. `semantic-version` — bumps version based on Conventional Commit messages
2. `build` — creates tarball (traditional or SDKfied)
3. `publish` — uploads to Splunkbase via Splunk's internal release queue
4. `metrics` — records publish outcome

---

## 8. Python 3.13 Compatibility

Python 3.13 has been the default for apps since **SOAR 7.0**. Python 3.9 reached end of life in October 2025 and is **deprecated** on SOAR. Splunk had planned to drop it in the April 2026 release, then extended support (SOAR On-premises 8.5.0 release notes: "Support for Python 3.9 will be removed in a future release"). Treat 3.9 as going away at any release.

During a SOAR upgrade, apps that pass Python 3.13 validation (pylint) move to 3.13; apps that fail stay on 3.9 until 3.9 is removed. The Apps page shows which Python each app runs on.

The template sets `"python_version": "3.9, 3.13"`. New apps should target `"3.13"` only. What you need to ensure:

1. All code is compatible with Python 3.13 — no removed modules, no deprecated syntax
2. All dependencies in `requirements.txt` have Python 3.13 wheels available on PyPI
3. Test against a Python 3.13 SOAR environment (7.0.0+) before submitting

The SOAR App Linter (run via pre-commit) will flag incompatibilities automatically.

---

## 9. Naming and Coding Conventions

### Repository / package naming

Lowercase, no separators, matching the technology name:

| Technology | Repo name |
|------------|-----------|
| AWS Lambda | `awslambda` |
| Cisco SMA | `ciscosma` |
| BlockShield | `blockshield` |

The setup workflow uses this name to rename all template files automatically.

### Code style

- Follow **PEP 8** (enforced by `ruff`)
- No `print()` — use `self.save_progress()` (user-visible) or `self.debug_print()` (debug only)
- No `sys.exit()` inside connector class
- Constants go in `<appname>_consts.py`, not inline

### Commit messages

Must follow [Conventional Commits](https://www.conventionalcommits.org/) — enforced by pre-commit and used by semantic-release to determine version bumps:

```
<type>[optional scope]: <description>
```

Types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`

| Commit type | Version bump |
|-------------|-------------|
| `feat:` | Minor (1.x.0) |
| `fix:` | Patch (1.0.x) |
| `BREAKING CHANGE:` in footer | Major (x.0.0) |
| `docs:`, `chore:`, etc. | No bump |

---

## 10. App Support Tiers

| Tier | Tests required | Who tests |
|------|---------------|-----------|
| **Community** | Static, compile, security, linting, code review | Splunk org CI + reviewer |
| **Developer** | All above + full functionality, regression | Vendor/developer |
| **Splunk** | All above + QA tests every action against live product | Splunk QA team |

All three tiers go through the same GitHub PR submission process. The `publisher` field in `app.json` determines which tier applies and which additional CI jobs run.

---

## References

### Connector template

| Resource | URL |
|----------|-----|
| Official connector template | https://github.com/splunk-soar-connectors/connector-template |

### Official splunk-soar-connectors/.github docs

| Document | URL |
|----------|-----|
| Org `.github` repo (primary source) | https://github.com/splunk-soar-connectors/.github |
| CONTRIBUTING.md | https://github.com/splunk-soar-connectors/.github/blob/main/.github/CONTRIBUTING.md |
| CONVENTIONS.md | https://github.com/splunk-soar-connectors/.github/blob/main/.github/CONVENTIONS.md |
| DEV_WORKFLOW.md | https://github.com/splunk-soar-connectors/.github/blob/main/.github/DEV_WORKFLOW.md |
| TESTING.md | https://github.com/splunk-soar-connectors/.github/blob/main/.github/TESTING.md |
| TYPES_OF_SUPPORT.md | https://github.com/splunk-soar-connectors/.github/blob/main/.github/TYPES_OF_SUPPORT.md |
| GUIDE.md (step-by-step Git workflow) | https://github.com/splunk-soar-connectors/.github/blob/main/.github/GUIDE.md |
| PARTNERS.md | https://github.com/splunk-soar-connectors/.github/blob/main/.github/PARTNERS.md |
| PR template | https://github.com/splunk-soar-connectors/.github/blob/main/.github/pull_request_template.md |
| push.yml (CI pipeline) | https://github.com/splunk-soar-connectors/.github/blob/main/.github/workflows/push.yml |
| publish.yml (publish pipeline) | https://github.com/splunk-soar-connectors/.github/blob/main/.github/workflows/publish.yml |
| New repo request issue template | https://github.com/splunk-soar-connectors/.github/issues/new?template=new_repo_request.md |

### Splunk official docs

| Resource | URL |
|----------|-----|
| SOAR product page | https://www.splunk.com/en_us/products/splunk-security-orchestration-and-automation.html |
| SOAR documentation | https://help.splunk.com/en/splunk-soar |
| How SOAR (On-premises) uses Python | https://help.splunk.com/en/splunk-soar/soar-on-premises/administer-soar-on-premises/8.4.0/introduction-to-splunk-soar-on-premises/how-soar-on-premises-uses-python |
| How SOAR (Cloud) uses Python | https://help.splunk.com/en/splunk-soar/soar-cloud/administer-soar-cloud/introduction-to-splunk-soar-cloud/how-soar-cloud-uses-python |
| Update your SOAR apps for Python 3.13 (Splunk Community) | https://community.splunk.com/t5/Product-News-Announcements/Update-Your-SOAR-Apps-for-Python-3-13-What-Community-Developers/ba-p/754955 |

### Tools

| Tool | URL |
|------|-----|
| splunk-soar-sdk (PyPI) | https://pypi.org/project/splunk-soar-sdk/ |
| pre-commit | https://pre-commit.com/ |
| ruff linter | https://docs.astral.sh/ruff/ |
| Conventional Commits spec | https://www.conventionalcommits.org/ |
