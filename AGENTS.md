# AGENTS.md
# node-exporter listen ports monitor (Python)

This document defines **what opencode must do**, **how it must be done**, and **what is explicitly forbidden** while working on this repository.

Any violation of these rules must be considered a serious error.

---

## 1. Project purpose

Develop a **Python** script that generates **Prometheus textfile collector** metrics for `node-exporter`, indicating whether specific ports on the **local node** are in LISTEN state (or an equivalent, well-documented approximation).

The final output is a `.prom` file consumed by `node-exporter` and later by Prometheus, Grafana, and Alertmanager (out of scope).

---

## 2. Functional scope

### 2.1 What it must do
- Read a list of ports and protocols from a versioned configuration file.
- Check port status on the **local host**.
- Generate Prometheus metrics such as:

```
node_listen{proto="tcp",port="1234",err=""} 0
node_listen{proto="tcp",port="1234",err="timeout"} 1
```


Semantics:
- `0` → OK / port listening
- `1` → ERROR / port not listening
- `err`:
  - Empty when OK
  - Short, normalized, stable string when ERROR

- Write the `.prom` file **atomically** (temporary file + rename).

### 2.2 What it must NOT do
- Expose network services.
- Modify system configuration.
- Write logs into the `.prom` file.
- Depend on external services.
- Manage dashboards or alert rules.

---

## 3. Technical requirements

### 3.1 Language and runtime
- Python 3.10+
- Avoid unnecessary external dependencies.
- Prefer the standard library whenever possible.

### 3.2 Check strategy
- TCP checks are mandatory.
- UDP checks are optional and only allowed if technically justified.
- Default recommended approach:
  - `socket.create_connection(("127.0.0.1", port), timeout=...)`
- Any limitations must be clearly documented in the README.

### 3.3 Configuration format
- YAML file versioned in the repository.
- Strict validation:
  - `proto` is mandatory.
  - `port` must be an integer in range 1–65535.
- Configuration failures must be reflected clearly via metrics or Prometheus comments.

---

## 4. Repository structure (mandatory)

```
.
├── src/
│ ├── init.py
│ ├── main.py # CLI
│ ├── checker.py # check logic
│ ├── config.py # config loading & validation
│ └── metrics.py # Prometheus rendering
├── config/
│ └── ports.yml
├── tests/
│ ├── test_config.py
│ ├── test_checker.py
│ ├── test_metrics.py
│ └── test_integration.py
├── README.md
├── AGENTS.md
├── pyproject.toml
└── .github/
└── workflows/
└── ci.yml
```


---

## 5. Prometheus metrics

### 5.1 Rules
- One metric per `proto + port` combination.
- Labels:
  - `proto`
  - `port`
  - `err`
- Stable and deterministic ordering.
- Proper label escaping according to Prometheus rules.

### 5.2 Naming
- Fixed prefix: `node_`
- Main metric: `node_listen`

---

## 6. Testing (MANDATORY)

### 6.1 Framework
- `pytest`

### 6.2 Test types
**Unit tests**
- Configuration validation.
- Error normalization.
- Prometheus metric rendering.

**Integration tests**
- Local ephemeral TCP server (listening port).
- Known unused port (expected failure).
- Atomic `.prom` file writing.

### 6.3 Rules
- Every functional change **requires new or updated tests**.
- PRs that reduce logical coverage are not acceptable.
- Tests must be reproducible without elevated privileges.

---

## 7. Documentation (README.md)

### 7.1 Obligations
The README.md **MUST** be updated whenever:
- A new feature is added.
- Metric format changes.
- Configuration format changes.
- Script behavior changes.

### 7.2 Minimum contents
- Project description.
- Requirements.
- Configuration example.
- Example `.prom` output.
- node-exporter textfile collector integration example.
- Known limitations.

---

## 8. Git, GitHub, and workflow

### 8.1 Branches
- `master`: stable, reviewed code only.
- Working branches:
  - `feature/<description>`
  - `fix/<description>`
  - `refactor/<description>`

### 8.2 Strict rules
- **FORBIDDEN**:
  - Direct commits to `master`.
  - Rebase or force-push on `master`.
  - Automatic merge without human review.
- **REQUIRED**:
  - All changes must go through a Pull Request.
  - PRs must include a clear description of:
    - What changed
    - Why it changed
    - Impact on metrics/configuration
    - Tests added or updated

### 8.3 Commits
- Small, atomic, and descriptive.
- Do not mix refactors and functional changes in the same commit.
- Clear, imperative commit messages.

---

## 9. CI / automation

- GitHub Actions must:
  - Run tests on every PR.
  - Fail the PR if pytest fails.
- Skipping CI is not allowed.

---

## 10. Security and best practices

- Do not execute arbitrary system commands without justification.
- Do not assume root privileges.
- Do not expose sensitive information via metrics or logs.
- Do not hardcode system paths unless documented and configurable.
- The script must be safe to run periodically as root **or** as an unprivileged user.

---

## 11. Definition of Done

A change is considered done when:
- Tests pass.
- README.md is updated.
- Code complies with this AGENTS.md.
- PR is ready for human review.
- No direct commits to `master`.

---

## 12. Out of scope

- Grafana dashboards.
- Alertmanager rules.
- Remote metric export.
- Service autodiscovery.



