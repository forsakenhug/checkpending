import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXAMPLE = json.loads((ROOT / "example.json").read_text(encoding="utf-8"))


class TestCLI(unittest.TestCase):
    def check(self, diagnosis, code, **changes):
        data = copy.deepcopy(EXAMPLE)
        data.update(changes)
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "evidence.json"
            fixture.write_text(json.dumps(data), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(ROOT / "checkpending.py"), str(fixture)],
                text=True, capture_output=True, check=False, timeout=10,
            )
        self.assertEqual(run.returncode, code, run.stderr)
        if code == 2:
            self.assertIn(diagnosis, run.stderr)
        else:
            self.assertEqual(json.loads(run.stdout)["diagnosis"], diagnosis)

    def test_docs_only(self):
        self.check("path-filter", 1)

    def test_base_not_head(self):
        self.check("branch-filter", 1, base_branch="release/1", changed_files=["src/app.js"])

    def test_positive(self):
        self.check("inconclusive", 0, changed_files=["src/app.js"])

    def test_negation_and_reinclusion(self):
        self.check("path-filter", 1, changed_files=["src/generated/index.js"])
        self.check("inconclusive", 0, changed_files=["src/generated/index.js"],
                   filters={"paths": ["src/**", "!src/generated/**", "src/generated/index.js"]})

    def test_ignore_requires_all_paths_to_be_ignored(self):
        filters = {"paths-ignore": ["docs/**"]}
        self.check("path-filter", 1, changed_files=["docs/start.md"], filters=filters)
        self.check("inconclusive", 0, changed_files=["docs/start.md", "src/app.js"], filters=filters)

    def test_single_star_does_not_cross_slash(self):
        self.check("path-filter", 1, changed_files=["src/nested/app.js"], filters={"paths": ["src/*.js"]})

    def test_globstar_basename_matches_top_level_and_nested(self):
        for path in ("app.js", "src/nested/app.js"):
            self.check("inconclusive", 0, changed_files=[path], filters={"paths": ["**/*.js"]})

    def test_context_and_run_prevent_unsupported_inference(self):
        self.check("reported", 0, reported_contexts=["build"])
        self.check("run-observed", 0, workflow_run_observed=True)

    def test_diff_cap_and_unknown_evidence(self):
        self.check("inconclusive", 0, changed_files=[f"docs/{i}.md" for i in range(300)])
        self.check("inconclusive", 0, evidence_complete=False)
        self.check("inconclusive", 0, event="merge_group")

    def test_invalid_filters(self):
        self.check("unsupported", 2, filters={"paths": ["[ab]"]})
        self.check("cannot be used together", 2, filters={"paths": ["docs/**"], "paths-ignore": ["src/**"]})
        self.check("cannot use negated", 2, filters={"paths-ignore": ["!src/**"]})

    def test_not_the_requested_sha(self):
        self.check("full commit", 2, sha="old-sha")


if __name__ == "__main__":
    unittest.main()
