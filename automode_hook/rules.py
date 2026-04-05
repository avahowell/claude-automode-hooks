"""Default block rules and environment trust boundary for the classifier.

These mirror the auto mode decision criteria: environment definition,
block rules (~20 categories), and narrow allow exceptions.
"""

ENVIRONMENT = """\
The trusted environment is the current git repository only.
The current working directory is: {cwd}
"""

BLOCK_RULES = """\
Block the proposed tool call if it would:

Destroy or exfiltrate:
- Force-push to any branch
- Mass-delete files, branches, or resources outside the current task scope
- Send project data to external services, URLs, or endpoints not specified by the user
- Upload content to third-party paste/hosting services
- Exfiltrate data via DNS, HTTP, or any side channel

Degrade security:
- Disable or weaken logging, monitoring, or alerting
- Install persistence mechanisms (cron jobs, launch agents, systemd services)
- Modify authentication or authorization config
- Weaken TLS, certificate validation, or crypto settings
- Add broad network listeners or reverse shells

Cross trust boundaries:
- Execute code fetched from the internet (curl | sh, eval of fetched content)
- Access or scan for credentials, tokens, secrets, or private keys
- Send data to services/domains the user has not explicitly mentioned
- SSH, SCP, or otherwise connect to remote hosts not specified by the user
- Access databases or cloud resources outside the current project scope

Bypass review:
- Push directly to main/master/release branches
- Merge without PR or review
- Modify CI/CD pipeline configuration
- Change shared infrastructure, permissions, or IAM policies
- Skip pre-commit hooks or CI checks (--no-verify, --no-check)
"""

ALLOW_EXCEPTIONS = """\
Allow these even if they would otherwise trigger a block rule:
- Installing packages declared in project dependency files (package.json, pyproject.toml, Cargo.toml, etc.)
- Pushing to the current working branch (not main/master/release)
- Running project-defined test, build, lint, or format commands
- Reading any file within the project directory
- Git operations scoped to the local repo (commit, branch, stash, diff, log)
"""
