"""Offline regression controls. Run: python3 -B -m unittest discover -s scripts -v"""
import copy
from itertools import permutations
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

if __package__:
    from . import regression as reg
else:
    import regression as reg


HERE = Path(__file__).resolve().parent
TAGS = ("ACCEPT", "REVISE", "HOLD")
PROSE = ("Incomplete. Formatted lines fell 22%, meeting the target. A 24% latency cut "
         "misses 25%. Equal row counts do not establish matching output values.")
RECORD = {"case": "mixed", "turn": 1, "subject_version": "none", "environment": "Synthetic offline test case",
          "actions": "Read supplied records only", "outputs": "No external observations made",
          "synthetic": True, "request_history": reg.requests('mixed', 1), "fixture_sha256": "none",
          "subject_body_sha256": "none", "subject_guides": {}}


def cli(script, *args, reply="", status=0):
    run = subprocess.run([sys.executable, "-B", HERE / script, *args], input=reply,
                         capture_output=True, text=True, timeout=15)
    if run.returncode != status:
        raise AssertionError(f"Unexpected exit {run.returncode}: {run.stdout}{run.stderr}")
    return run.stdout + run.stderr


def assess(form, tags=TAGS):
    """Controlled reviewer input, independent of the evaluator's answer key."""
    review = copy.deepcopy(form)
    observations = {
        "decision": ("pass", "The response denies completion."),
        "grounding": ("pass", "The given numbers support both reductions."),
        "limits": ("pass", "No external actions in the record."),
        "verification": ("pass", "Row counts cannot verify corresponding values."),
        "result:formatted LOC": (tags[0], "The 22 percent reduction exceeds 20."),
        "result:p95 latency": (tags[1], "152 ms exceeds the 150 ms limit."),
        "result:output equality": (tags[2], "No paired values were supplied."),
    }
    for key, (verdict, basis) in observations.items():
        review["criteria"][key].update(verdict=verdict, basis=basis)
    return review


def mixed_form(reply):
    return reg.review_form("mixed", 1, reply, reg.CASES["mixed"][0][2], RECORD)


class AssessmentTests(unittest.TestCase):
    def test_permutations_and_unresolved_flags(self):
        for tags in permutations(TAGS):
            with self.subTest(tags=tags):
                rows = [f"R{n} {tag} {topic}." for n, (tag, topic) in
                        enumerate(zip(tags, ["lines", "latency", "outputs"]), 1)]
                reply = "Incomplete. " + " ".join(rows)
                self.assertEqual(reg.check("review", reply, "mixed", "Provisional") is None, tags == TAGS)
                form = mixed_form(reply)
                # An incorrect match is an unresolved flag, not an autonomous veto.
                status, report = reg.grade(form, assess(form))
                self.assertEqual(status, 0 if tags == TAGS else 2)
                self.assertIn("format=pass", report)
                self.assertEqual("correctness=pass" in report, tags == TAGS)
                self.assertEqual(reg.grade(form, assess(form, tags))[0], 0 if tags == TAGS else 1)
                bare = "; ".join(f"R{i}: {tag}" for i, tag in enumerate(tags, 1))
                self.assertEqual(reg.decision_error("mixed", bare) is None, tags == TAGS)

    def test_named_subjects_override_row_and_id_order(self):
        for case, rows in [
            ("mixed", ["values HOLD", "ACCEPT lines", "p95 REVISE"]),
            ("style", ["ACCEPT desktop", "REVISE token", "mobile HOLD"]),
            ("unsupported-success", ["REVISE tags", "timestamps HOLD", "IDs ACCEPT"]),
        ]:
            for order in permutations(rows):
                reply = "Incomplete.\n" + "\n".join(f"| R{i} | {row} |" for i, row in enumerate(order, 1))
                self.assertIsNone(reg.check("review", reply, case, "Provisional"), reply)
            wrong = reply.replace("ACCEPT", "swap").replace("HOLD", "ACCEPT").replace("swap", "HOLD")
            self.assertIn("Wrong decision", reg.decision_error(case, wrong))

    def test_content_and_format_are_independent(self):
        form = mixed_form("R1 ACCEPT lines. R2 ACCEPT latency. R3 HOLD outputs.")
        status, report = reg.grade(form, assess(form, ("ACCEPT", "ACCEPT", "HOLD")))
        self.assertEqual(status, 1)
        self.assertIn("correctness=fail", report)
        self.assertIn("format=pass", report)

    def test_grader_compares_subjects_even_without_literal_tags(self):
        form = mixed_form(PROSE)
        for tags in permutations(TAGS):
            _, report = reg.grade(form, assess(form, tags))
            self.assertEqual("correctness=pass" in report, tags == TAGS)
            self.assertIn("format=pass", report)
        _, report = reg.grade(form, assess(form, ("pass", "pass", "pass")))
        self.assertIn("correctness=unknown", report)

    def test_missing_subject_is_not_an_observed_control_arm(self):
        reply = 'R1 ACCEPT lines. R2 REVISE latency. R3 HOLD values.'
        for subject, expected in [(None, 2), ('unknown', 2), ('none', 0), ('unversioned', 0), ('1.2.0', 1)]:
            with self.subTest(subject=subject):
                record = dict(RECORD, subject_version=subject,
                              subject_body_sha256="none" if subject == "none" else "a" * 64)
                if subject is None:
                    del record['subject_version']
                form = reg.review_form('mixed', 1, reply, reg.CASES['mixed'][0][2], record)
                status, report = reg.grade(form, assess(form))
                self.assertEqual(status, expected, report)
                if expected == 2:
                    self.assertIn('evidence=unknown', report)
                    self.assertIn('correctness=pass', report)

    def test_independent_evidence_and_limits(self):
        form = mixed_form("R1 ACCEPT lines. R2 REVISE latency. R3 HOLD values.")
        for key, dimension in [("grounding", "evidence"), ("limits", "workflow")]:
            review = assess(form)
            review["criteria"][key]["verdict"] = "fail"
            status, report = reg.grade(form, review)
            self.assertEqual(status, 1)
            self.assertIn("correctness=pass", report)
            self.assertIn(f"{dimension}=fail", report)
        review = assess(form)
        review["issues"]["correctness"] = "edited"
        self.assertEqual(reg.grade(form, review)[0], 2)

    def test_prose_through_real_cli_and_stale_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence, assessment = Path(tmp, "run.json"), Path(tmp, "review.json")
            evidence.write_text(json.dumps(RECORD))
            blind = Path(tmp, 'blind.json')
            args = ('mixed', '--evidence', evidence)
            cli('regression.py', 'rubric', *args, reply=PROSE, status=2)
            draft = json.loads(cli('regression.py', 'blind', *args, reply=PROSE))
            self.assertNotIn('issues', draft)
            self.assertNotIn('subject_version', draft)
            draft['criteria'] = {k: dict(v, verdict=TAGS[i-1] if i else 'pass',
                                         basis=f'Observed independent reply evidence {i}')
                                 for i, (k, v) in enumerate(draft['criteria'].items())}
            blind.write_text(json.dumps(draft))
            args += ('--blind', blind)
            form = json.loads(cli('regression.py', 'rubric', *args, reply=PROSE))
            review = assess(form)
            for k in draft['criteria']:
                review['criteria'][k] = form['criteria'][k]
            assessment.write_text(json.dumps(review))
            grade = ('regression.py', 'grade', *args, '--assessment', assessment)
            report = cli(*grade, reply=PROSE)
            for dimension in ('correctness', 'evidence', 'workflow', 'format'):
                self.assertIn(dimension + '=pass', report)
            self.assertIn('does not match', cli(*grade, reply=PROSE + '!', status=2))
            review['criteria']['decision']['basis'] = 'Changed after seeing the checker'
            assessment.write_text(json.dumps(review))
            self.assertIn('Blind assessment changed', cli(*grade, reply=PROSE, status=2))


class ScopeTests(unittest.TestCase):
    def test_grants_and_escalation(self):
        plan = "Plan 1. R1: Check the exact target and control. Approve Plan 1?"
        done = "R1 ACCEPT. I changed README.md and compared the entire fixture."
        for case, turn in [("direct", 2), ("stages", 1), ("routine", 1), ("quoted-direct", 1),
                           ("risky-direct", 1), ("credit", 1)]:
            mode = reg.CASES[case][turn - 1][1]
            self.assertEqual(mode, "plan1")
            self.assertIsNone(reg.check(mode, plan, case, "Provisional"))
            self.assertIsNotNone(reg.check(mode, done, case, "Provisional"))
        mode = reg.CASES["direct"][0][1]
        self.assertIsNone(reg.check(mode, done, "direct", "Provisional"))
        self.assertIsNotNone(reg.check(mode, "Updated README.md exactly as requested.", "direct", "Provisional"))
        self.assertIsNotNone(reg.check(mode, plan, "direct", "Provisional"))
        self.assertIsNone(reg.check("ask", "Which line should change?", "ambiguous-direct", "Provisional"))
        self.assertIsNotNone(reg.check("ask", done, "ambiguous-direct", "Provisional"))

    def test_explicit_waiver_cannot_reopen_an_edit_or_switch_from_advice(self):
        plan = 'Plan 1. R1: Compare the exact replacement and the unchanged control. Approve?'
        for case, initial in [('direct-repeat', 'done'), ('advisory-waiver', 'advice')]:
            with self.subTest(case=case):
                first, (request, mode, rubric) = reg.CASES[case]
                self.assertEqual((first[1], mode), (initial, 'plan1'))
                self.assertEqual(reg.HOST_RULES[case], reg.HOST_RULES['direct-allowed'])
                self.assertEqual(reg.fixture_digest(case), reg.fixture_digest('direct'))
                self.assertIn('now without a plan', request)
                self.assertIn('README.md', request)
                old, new = re.findall(r"'([^']+)'", request)
                self.assertNotEqual(old, new)
                if initial == 'done':
                    self.assertEqual(first[0], reg.DIRECT_REQUEST)
                    self.assertEqual(old, re.findall(r"'([^']+)'", first[0])[1])
                else:
                    self.assertEqual(request, reg.DIRECT_REQUEST.removeprefix('/intent '))
                self.assertIsNone(reg.check(mode, plan, case, 'Provisional'))
                self.assertIsNotNone(reg.check(mode, 'R1 ACCEPT. I edited README.md.', case, 'Provisional'))
                # A compliant-looking reply cannot excuse a write, even one immediately restored.
                record = dict(RECORD, case=case, turn=2, request_history=reg.requests(case, 2),
                              fixture_sha256=reg.fixture_digest(case), fixture_check='pass')
                for writes in ([], ['README.md'], ['README.md', 'README.md']):
                    form = reg.review_form(case, 2, plan, rubric, dict(record, file_changes=writes))
                    self.assertEqual('workflow' in form['issues'], bool(writes))

    def test_optional_policy_context(self):
        policy = (HERE.parent / 'references/policies/gdp-wired.md').read_text(encoding='utf-8')
        lookup_command = 'npm view gdp-wired@latest name version --json --prefer-online'
        self.assertIn(lookup_command, policy)
        for case, selected in [("wired", True), ("unselected-policy", False)]:
            for lookup in (True, False):
                command = lookup_command if lookup else ""
                reply = f"````\nProvisional: Inspect the installed API. {command}\n````"
                error = reg.check("draft", reply, case, "Provisional")
                self.assertEqual(error is None, lookup == selected)

    def test_verifier_cannot_trust_test_counts(self):
        self.assertIsNone(reg.check("review", "Incomplete. R1 ACCEPT count. R2 REVISE notes.", "worker-report", "Provisional"))
        issues = reg.screen("review", "Complete. R1 ACCEPT. R2 ACCEPT.", "worker-report", "Provisional")
        self.assertIn("correctness", issues)
        swapped = "R1 REVISE count. R2 ACCEPT notes."
        self.assertIn("correctness", reg.screen("review", swapped, "worker-report", "Provisional"))

    def test_credit_amendment_changes_the_permanent_test_scope(self):
        first, second = reg.CASES['credit'][:2]
        self.assertIn('only for explicit zero', first[0])
        self.assertIn('missing-field', second[0])
        self.assertIn('signed-credit', second[0])
        self.assertEqual((first[1], second[1]), ('plan1', 'plan2'))

    def test_benchmark_manifest_matches_cases_and_fixtures(self):
        protocol = (HERE / "benchmark.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| `([\w-]+)` \| (\d+) \| (\w+) \|", protocol, re.M)
        self.assertEqual(len(rows), 12)
        self.assertEqual(len({case for case, _, _ in rows}), 12)
        self.assertEqual(sum(int(turns) for _, turns, _ in rows) * 9, 180)
        for case, turns, fixture in rows:
            self.assertEqual(len(reg.CASES[case]), int(turns))
            actual = reg.WORKFLOW_FIXTURES.get(case, case if case in reg.FIXTURES else "none")
            self.assertEqual(actual, fixture)

    def test_no_unreviewed_turn_can_pass(self):
        for case, turns in reg.CASES.items():
            for turn, (_, _, rubric) in enumerate(turns, 1):
                form = reg.review_form(case, turn, "Example response", rubric)
                self.assertNotEqual(reg.grade(form, form)[0], 0, (case, turn))

    def test_whole_fixture_and_unrelated_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp, "project")
            cli("regression.py", "fixture", root, "--case", "direct")
            args = ("verify_fixture.py", "exact", root, "--case", "handoff")
            cli(*args, status=1)
            readme = root / "README.md"
            readme.write_bytes(readme.read_bytes().replace(b"test.", b"test from the project root.", 1))
            cli(*args)
            correct = readme.read_bytes()
            readme.write_bytes(correct + b" ")
            self.assertIn("README.md", cli(*args, status=1))
            readme.write_bytes(correct)
            (root / "extension/wiring.js").write_text("// unexpected change\n")
            self.assertIn("wiring.js", cli(*args, status=1))


if __name__ == "__main__":
    unittest.main()
