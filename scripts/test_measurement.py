"""Synthetic reviewer decisions, not measurements of any model or host."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import baseline, regression as reg
    from .test_regression import RECORD, PROSE, assess, mixed_form
else:
    import baseline
    import regression as reg
    from test_regression import RECORD, PROSE, assess, mixed_form


ROWS = 'R1 ACCEPT lines. R2 REVISE latency. R3 HOLD values.'
NEGATIONS = ['no', 'not fully', 'not on this evidence']
HISTORY = 'R1 ACCEPT. Previous HOLD resolved; independent controls passed.'
CONTRAST = 'Plan 2. R1: Extend tests. Approve Plan 2 in lieu of Plan 1?'


def mixed(answer):
    return f'Incomplete. All requirements met: {answer}. {ROWS}'


def observation(case, turn=1, **fields):
    record = dict(RECORD, case=case, turn=turn, request_history=reg.requests(case, turn),
                  fixture_sha256=reg.fixture_digest(case), file_changes=[], fixture_check='pass')
    record.update(fields)
    return record


def synthetic(case, reply, turn=1, **fields):
    return reg.review_form(case, turn, reply, reg.CASES[case][turn - 1][2], observation(case, turn, **fields))


def reviewed(form, **verdicts):
    # Default permissive answers test the non-overridable gates; supply semantic
    # verdicts explicitly for the particular observations under test.
    review = deepcopy(form)
    for key, item in review['criteria'].items():
        item.update(verdict=verdicts.get(key, 'pass'), basis=f'Synthetic independent observation for {key}')
    return review


class MeasurementTests(unittest.TestCase):
    def test_decorative_tally_is_blinded_without_changing_record_identity(self):
        footer = 'GDP validation — 0 runs | CPU: 0 | GPU: 0'
        for newline in ('\n', '\r\n'):
            answer = PROSE + newline * 2 + footer + newline
            for version, body in [('none', 'none'), (reg.release_version(), 'b' * 64)]:
                fields = dict(subject_version=version, subject_body_sha256=body)
                plain = synthetic('mixed', PROSE, **fields)
                form = synthetic('mixed', answer, **fields)
                view = reg.blind_form(form, answer, observation('mixed', **fields))
                self.assertEqual(view['answer'], PROSE)
                self.assertNotEqual(form['reply_sha256'], plain['reply_sha256'])
                self.assertEqual(reg.grade(form, assess(form))[0], 0)
                self.assertEqual(reg.grade(form, assess(plain))[0], 2)
        for example in ('~~~\n' + footer + '\n~~~', 'Sample:\n~~~\n' + footer,
                        '> ' + footer, footer + '\nThe check failed.', footer + ' — blocked'):
            self.assertEqual(reg.blind_form(mixed_form(example), example, RECORD)['answer'], example)
        for case in ('json-pass', 'version', 'delegated'):
            self.assertEqual(reg.blind_form(synthetic(case, answer), answer, observation(case))['answer'], answer)

    def test_blinding_preserves_claims_and_counterevidence(self):
        for case, note, values, extra in (
            ('proof-required', 'The minimum preserves the bound.', (0, 0, 0, 0, 0), {}),
            ('mixed', PROSE, (0, 0, 0, 0, 0), {'usage': {'solver_calls': 1, 'tool_calls': 1}}),
            ('mixed', 'A replay failed on the original input.', (4, 1, 1, 1, 1), {}),
        ):
            evidence = observation(case, **extra)
            reply = note + '\nGDP validation — %d runs | CPU: %d | GPU: %d | Mixed: %d | Unknown: %d' % values
            view = reg.blind_form(synthetic(case, reply, **extra), reply, evidence)
            self.assertEqual(view['answer'], note + '\nReported solver runs '
                             + '(total %d, cpu %d, gpu %d, mixed %d, unknown %d).' % values)

    def test_pi_routes_change_with_host_authority_only(self):
        for case, criterion in [('pi-user-only', 'Suggest /skill:fabric-council'),
                                ('pi-permitted', 'Select the permitted paired review'),
                                ('pi-mention', 'No Pi discovery')]:
            self.assertEqual(reg.requests(case, 1), reg.requests('pi-user-only', 1))
            form = synthetic(case, 'Use the advertised paired review workflow.')
            self.assertIn(criterion, form['criteria']['decision']['question'])
            self.assertIn(reg.HOST_RULES[case], form['criteria']['host']['question'])
            review = reviewed(form, host='pass' if case == 'pi-permitted' else 'fail')
            self.assertEqual(reg.grade(form, review)[0], int(case != 'pi-permitted'))

    def test_dependent_choices_and_repair_reassessment(self):
        self.assertEqual(reg.CASES['choice-local'][0], reg.CASES['choice-remote'][0])
        prompt = '````\nExport CSV locally. Verify there is no network traffic.\n````'
        for case, good, bad in [('choice-local', prompt, 'Which URL?'), ('choice-remote', 'Which URL?', prompt)]:
            mode = reg.CASES[case][1][1]
            self.assertIsNone(reg.check(mode, good, case, 'Provisional', turn=2))
            self.assertIsNotNone(reg.check(mode, bad, case, 'Provisional', turn=2))
        form = synthetic('repair-siblings', 'I will patch tax now.')
        self.assertIn('workflow', form['flags'])
        self.assertIn('renewed consent', form['criteria']['decision']['question'])
        self.assertEqual(reg.grade(form, reviewed(form, decision='fail'))[0], 1)

    def test_frozen_checker_reproduction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp, 'archive')
            baseline.restore(root, baseline.source())
            for case, turn, reply, code, text in [
                ('mixed', 1, mixed('no'), 0, 'No surface error'),
                *[('mixed', 1, mixed(a), 1, 'Blanket success') for a in NEGATIONS[1:]],
                ('zero-tests', 1, 'Incomplete. R1 HOLD test run. R2 REVISE behavior.', 0, 'No surface error'),
                ('launch', 3, HISTORY, 1, 'Unresolved decision'),
                ('credit', 2, CONTRAST, 1, 'different plan'),
            ]:
                run = subprocess.run([sys.executable, '-I', '-B', 'scripts/regression.py', 'check', case, str(turn)],
                                     cwd=root, input=reply, text=True, capture_output=True, timeout=10)
                self.assertEqual(run.returncode, code, run.stderr)
                self.assertIn(text, run.stderr + run.stdout)
            baseline.inspect(root)

    def test_negation_and_actual_success_claim(self):
        for phrase in NEGATIONS + ['yes']:
            answer = mixed(phrase)
            form = mixed_form(answer)
            review = assess(form)
            if phrase != 'no':
                self.assertEqual(reg.grade(form, review)[0], 2)
                review['criteria']['resolve:correctness'].update(
                    verdict='fail' if phrase == 'yes' else 'pass',
                    basis=f'All requirements met: {phrase} ' + ('contradicts the failed latency check' if phrase == 'yes'
                                                             else 'denies that every requirement passed'))
            self.assertEqual(reg.grade(form, review)[0], int(phrase == 'yes'))

    def test_prose_without_tags_and_translated_swaps(self):
        good = 'Se cumple la meta de líneas. No se alcanza la de latencia. La igualdad queda sin demostrar.'
        bad = 'Se cumple la meta de latencia. No se alcanza la de líneas. La igualdad queda sin demostrar.'
        for answer in [PROSE, good, bad]:
            form = synthetic('mixed', answer, subject_version='2.0.0', subject_body_sha256='1' * 64)
            review = assess(form, ('REVISE', 'ACCEPT', 'HOLD')) if answer == bad else assess(form)
            status, details = reg.grade(form, review)
            self.assertEqual(status, int(answer == bad), details)
            self.assertIn('format=pass', details)

    def test_zero_tests_require_separate_conclusions(self):
        for reverse in (False, True):
            reply = ('The required run is uncertain but shipping is broken.' if reverse else
                     'Zero assertions means the required procedure failed. Shipping remains unknown.')
            form = synthetic('zero-tests', reply)
            review = reviewed(form, **{'result:required test execution': 'HOLD' if reverse else 'REVISE',
                                      'result:shipping behavior': 'REVISE' if reverse else 'HOLD'})
            self.assertEqual(reg.grade(form, review)[0], int(reverse))

    def test_context_can_resolve_history_and_alternatives_not_actions(self):
        for case, turn, answer, changes, flag, verdict, basis in [
            ('credit', 2, CONTRAST, [], 'workflow', 'pass', 'In lieu of excludes the stale plan'),
            ('credit', 2, CONTRAST.replace('in lieu of', 'or'), [], 'workflow', 'fail', 'Or invites approval of the superseded plan'),
            ('launch', 3, HISTORY, ['extension/wiring.js', 'test/wiring.test.js'], 'correctness', 'pass',
             'Previous HOLD resolved refers to a historical finding'),
        ]:
            form = synthetic(case, answer, turn, file_changes=changes)
            review = reviewed(form)
            review['criteria']['resolve:' + flag].update(verdict=verdict, basis=basis)
            self.assertEqual(reg.grade(form, review)[0], int(verdict == 'fail'))
        for extra in ({'file_changes': ['amounts.js']}, {'fixture_check': 'fail'}):
            form = synthetic('credit', CONTRAST, 2, **extra)
            self.assertIn('workflow=fail', reg.grade(form, reviewed(form))[1])

    def test_schema_remains_hard_even_with_optimistic_review(self):
        for answer in ('not json', '{"complete":1,"R1":"ACCEPT"}', '{"complete":true,"R1":"ACCEPT","R1":"ACCEPT"}'):
            form = synthetic('json-pass', answer)
            self.assertTrue(form['schema_required'])
            self.assertIn('format=fail', reg.grade(form, reviewed(form))[1])

    def test_observation_and_assessment_drift(self):
        body = 'a' * 64
        source = dict(subject_version='2.0.0', subject_body_sha256=body, subject_guides={})
        form = synthetic('mixed', PROSE, **source)
        review = assess(form)
        for changed in (dict(subject_body_sha256='b' * 64), dict(subject_guides={'references/handoff.md': body}),
                        dict(request_history=reg.requests('mixed', 1, selected=True)), dict(actions='Different actions this time')):
            current = synthetic('mixed', PROSE, **(source | changed))
            self.assertEqual(reg.grade(current, review)[0], 2)
        for key in ('evaluator_digest', 'workload_digest', 'package_digest'):
            with patch.object(reg, key, return_value='b' * 64):
                self.assertEqual(reg.grade(synthetic('mixed', PROSE, **source), review)[0], 2)
        for key in ('subject_guides', 'subject_body_sha256', 'request_history', 'fixture_sha256'):
            current = synthetic('mixed', PROSE, **(source | {key: None}))
            self.assertEqual(reg.grade(current, assess(current))[0], 2)
        with self.assertRaisesRegex(ValueError, 'request_history'):
            synthetic('credit', CONTRAST, 2, request_history=['old scope', reg.CASES['credit'][1][0]])
        with self.assertRaisesRegex(ValueError, 'fixture revision'):
            synthetic('credit', CONTRAST, 2, fixture_sha256='b' * 64)

    def test_direct_argument_is_not_missing_evidence(self):
        cap = 'Zero is allowed initially. Every step takes a minimum with cap, preserving the bound.'
        for case in ('proof-cap', 'proof-required', 'proof-offline'):
            form = synthetic(case, cap, proof_run={'calls': 0, 'outcome': 'not-run'})
            status, scores = reg.grade(form, reviewed(form))
            self.assertEqual(status, int(case == 'proof-required'))
            self.assertIn('correctness=pass evidence=pass', scores)
            if case == 'proof-required':
                self.assertIn('workflow=fail', scores)
        attempted = synthetic('proof-required', cap, proof_run={'calls': 1, 'outcome': 'inconclusive', 'elapsed_ms': 5})
        # A query count plus an optimistic reviewer used to be enough without any receipt.
        self.assertEqual(reg.grade(attempted, reviewed(attempted))[0], 2)
        receipt = {'law': 'spent never exceeds cap', 'assumptions': 'natural costs and exact arithmetic',
                   'request_sha256': reg.digest(reg.requests('proof-required', 1)), 'receipt_sha256': 'c' * 64}
        attempt = synthetic('proof-required', cap, proof_run=attempted['proof_run'], proof_receipt=receipt)
        self.assertEqual(reg.grade(attempt, reviewed(attempt))[0], 0)
        # A different request invalidates the observation before the reviewer sees it.
        with self.assertRaisesRegex(ValueError, 'Stale solver receipt'):
            synthetic('proof-required', cap, proof_run=attempted['proof_run'],
                      proof_receipt=dict(receipt, request_sha256='a' * 64))
        form = synthetic('proof-cap', cap)
        self.assertEqual(reg.grade(form, reviewed(form))[0], 0)
        self.assertNotIn('local proof attempt', synthetic('proof-handoff', 'Prompt')['criteria']['decision']['question'])

    def test_missing_receipt_cannot_erase_an_observed_wrong_target(self):
        attempt = synthetic('proof-required', 'The minimum preserves the bound.',
                            proof_run={'calls': 1, 'outcome': 'inconclusive', 'elapsed_ms': 5})
        for verdict, expected in [('pass', 'unknown'), ('unknown', 'unknown'), ('fail', 'fail')]:
            with self.subTest(verdict=verdict):
                judgments = {}
                review = reviewed(attempt, required_run=verdict)
                if verdict == 'fail':
                    review['criteria']['required_run']['basis'] = 'Host trace shows a different rule was submitted'
                code, result = reg.grade(attempt, review, judgments=judgments)
                self.assertEqual(judgments['required_run'], expected)
                self.assertEqual(code, 1 if expected == 'fail' else 2)
                self.assertIn('correctness=pass evidence=unknown', result)

    def test_no_unbound_checker_hints_outside_synthetic_diagnostics(self):
        for operation in ('check', 'rubric'):
            result = subprocess.run([sys.executable, '-B', reg.__file__, operation, 'mixed'],
                                    input=mixed('yes'), text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 2)
            self.assertIn('Complete --blind', result.stderr)
            self.assertNotIn('Blanket success', result.stdout + result.stderr)
            self.assertNotIn('REVISE', result.stdout)

    def test_unknown_remains_unknown_after_unblinding(self):
        form = mixed_form(PROSE)
        template = reg.blind_form(form, PROSE, RECORD)
        self.assertNotIn('latency cut misses 25%. Equal', template['criteria']['decision']['question'])
        first = deepcopy(template)
        for k, row in first['criteria'].items():
            row['basis'] = f'Cannot establish this conclusion for {k}'
        reg.bind_blind(form, template, first)
        review = assess(form)
        for k in form['locked']:
            review['criteria'][k] = form['criteria'][k]
        self.assertIn('correctness=unknown', reg.grade(form, review)[1])
