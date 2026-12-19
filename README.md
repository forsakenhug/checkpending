# CheckPending

Explain why a required GitHub Actions check is still “Expected” when a pull request does not start its workflow. CheckPending compares **local evidence** for one pull request and one required check. It reads a JSON file, makes no network requests and never modifies workflows, branch protection or status checks.

```sh
python checkpending.py example.json
```

The example reports `path-filter`: the workflow looks for `src/**`, but the PR only changed documentation. Exit codes: **1** when a supplied filter explains the absence, **0** when the check or workflow was observed, or the cause is inconclusive, **2** for invalid input. Read the `diagnosis` field rather than treating exit 0 as a passing required check.

## Build an evidence file

Start with [example.json](example.json). Use GitHub's PR merge box to identify the commit being evaluated; the head and test merge SHA can differ. Fill in:

- `check` and `workflow`: the required context and the exact workflow responsible for it. Do not infer that relationship from similar names.
- `sha`, `event`, `base_branch`: the full evaluated SHA, `pull_request`, and the PR's **target** branch.
- `reported_contexts`: all check-run names and commit-status contexts observed for that SHA. Use GitHub's commit check-runs and statuses endpoints (paginate when needed); do not treat a failed or forbidden lookup as an empty list.
- `workflow_run_observed`: whether the selected workflow has a run for this PR event/current change. The Actions run may be listed under the PR head while the merge box evaluates the test merge commit; confirm the association rather than assuming the SHAs are interchangeable.
- `changed_files`: complete list of repository-relative paths in the PR diff, using forward slashes; do not use the diff of just the latest commit. For renamed files, compare against the workflow's actual paths or leave the evidence incomplete if you cannot verify them.
- `filters`: copy `branches`, `branches-ignore`, `paths`, and `paths-ignore` from the applicable workflow revision's `on.pull_request` entry. Use an empty object when none are present.
- `evidence_complete`: set to true only after verifying all the inputs against that same PR revision. This is your assertion, not an independently verified result.

Supported patterns: literals, `*` within a path segment, `**` across segments, and ordered `!` rules on include lists. Unsupported syntax is rejected. Path-filter decisions are inconclusive at 300 changed files or more, where GitHub's diff cap can matter. No push/merge-queue events, YAML parsing, event activity types, commit skip directives, app verification, job-expression evaluation, or server-policy checks. A diagnosis explains a matching filter, not whether a PR can merge or if GitHub hid a run for another reason.

If a required workflow might be skipped, review its trigger design with a maintainer and keep the required gate meaningful. Do not post a synthetic success or weaken protection.

[GitHub: troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) · [GitHub: workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
