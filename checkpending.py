#!/usr/bin/env python3
"""Explain a missing GitHub Actions check using a local evidence file."""
import argparse
import json
import re
import sys
from pathlib import Path


def string(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string")
    return value


def strings(value, label):
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list")
    return [string(item, label) for item in value]


def compile_rule(rule):
    negated = rule.startswith("!")
    rule = rule[1:] if negated else rule
    # shortcut: only GitHub's common literal, *, and ** patterns are supported.
    if not rule or re.search(r"[?+\[\]\\!{}]", rule):
        raise ValueError(f"unsupported GitHub filter pattern: {rule!r}")
    pieces = re.split(r"(\*\*/|\*\*|\*)", rule)
    if len(rule) > 1024 or len(pieces) > 65:
        raise ValueError("filter pattern is too long or has too many wildcards")
    return negated, [part for part in pieces if part]


def matches(value, pieces):
    # Advance possible offsets instead of backtracking over wildcard runs.
    offsets = {0}
    for part in pieces:
        if part in {"*", "**", "**/"}:
            new = set(offsets)
            active = False
            for i, ch in enumerate(value):
                active = active or i in offsets
                if part == "**/":
                    if active and ch == "/":
                        new.add(i + 1)
                elif active and (part == "**" or ch != "/"):
                    new.add(i + 1)
                else:
                    active = False
            offsets = new
        else:
            offsets = {i + len(part) for i in offsets if value.startswith(part, i)}
        if not offsets:
            return False
    return len(value) in offsets


def apply_rules(value, patterns, ignore=False):
    selected = ignore
    for pattern in patterns:
        negated, matcher = compile_rule(pattern)
        if ignore and negated:
            raise ValueError("negation is not supported in *-ignore filters")
        if matches(value, matcher):
            selected = negated if ignore else not negated
    return selected


def evaluate(values, filters, include, exclude):
    if include in filters and exclude in filters:
        raise ValueError(f"{include} and {exclude} cannot be used together")
    if not ({include, exclude} & filters.keys()):
        return True
    ignore = exclude in filters
    key = exclude if ignore else include
    patterns = strings(filters[key], key)
    if not patterns or (not ignore and not any(not p.startswith("!") for p in patterns)):
        raise ValueError(f"{key} needs at least one positive pattern")
    for p in patterns:
        negated, _ = compile_rule(p)
        if ignore and negated:
            raise ValueError(f"{key} cannot use negated patterns")
    return any(apply_rules(value, patterns, ignore) for value in values)


def diagnose(data):
    if not isinstance(data, dict):
        raise ValueError("evidence must be an object")
    check = string(data.get("check"), "check")
    workflow = string(data.get("workflow"), "workflow")
    sha = string(data.get("sha"), "sha")
    if not re.fullmatch(r"[a-fA-F0-9]{40}", sha):
        raise ValueError("sha must be the full commit shown by the merge box")
    result = dict(check=check, workflow=workflow, sha=sha)

    def finish(code, details, **extra):
        return dict(result, diagnosis=code, details=details, **extra)

    if data.get("event") != "pull_request":
        return finish("inconclusive", "Only GitHub Actions pull_request events are supported.")
    contexts = strings(data.get("reported_contexts"), "reported_contexts")
    observed = data.get("workflow_run_observed")
    if not isinstance(observed, bool):
        raise ValueError("workflow_run_observed must be a boolean")
    if check in contexts:
        return finish("reported", "A same-name context is present on this SHA. Its outcome and expected app still need checking.")
    if observed:
        return finish("run-observed", "The workflow ran on this SHA. Inspect job names, job conditions, and the expected app.")
    if data.get("evidence_complete") is not True:
        return finish("inconclusive", "Confirm the recorded contexts, workflow runs and filters before diagnosing an omitted workflow.")
    branch = string(data.get("base_branch"), "base_branch")
    files = strings(data.get("changed_files"), "changed_files")
    if len(files) != len(set(files)) or any(
        "\\" in file or any(part in ("", ".", "..") for part in file.split("/")) for file in files
    ):
        raise ValueError("changed_files must contain unique repository-relative POSIX paths")
    filters = data.get("filters")
    if not isinstance(filters, dict) or set(filters) - {"branches", "branches-ignore", "paths", "paths-ignore"}:
        raise ValueError("filters must contain only supported branch/path filters")
    if not evaluate([branch], filters, "branches", "branches-ignore"):
        return finish("branch-filter", "The PR base branch is excluded by the supplied workflow filter.", base_branch=branch)
    if {"paths", "paths-ignore"} & filters.keys():
        if len(files) >= 300:
            return finish("inconclusive", "GitHub's 300-file diff limit can affect path filtering; these paths are not conclusive.")
        if not evaluate(files, filters, "paths", "paths-ignore"):
            return finish("path-filter", "No changed file selected this workflow under the supplied PR filters.", changed_files=files)
    return finish("inconclusive", "The supplied path and branch filters do not explain the missing check.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path, help="local JSON evidence (maximum 1 MiB)")
    args = parser.parse_args(argv)
    try:
        with args.evidence.open("rb") as stream:
            content = stream.read(1024 * 1024 + 1)
        if len(content) > 1024 * 1024:
            raise ValueError("evidence file exceeds 1 MiB")
        result = diagnose(json.loads(content.decode("utf-8-sig")))
    except (OSError, ValueError, RecursionError) as error:
        print(f"invalid evidence: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 1 if result["diagnosis"] in {"branch-filter", "path-filter"} else 0


if __name__ == "__main__":
    sys.exit(main())
