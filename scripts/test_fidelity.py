"""Synthetic controls for the rewrite contract, not evidence of a model run."""
from collections import Counter
import json
import unittest

if __package__:
    from . import portability as trial, regression as reg
    from .test_regression import cli
else:
    import portability as trial
    import regression as reg
    from test_regression import cli


def assess(spec, reply, actions=(), **findings):
    decision = dict(meets=True, evidence='Synthetic review against the original source and constraints.',
                    **dict.fromkeys(trial.FLAGS, False))
    decision.update(findings)
    record = dict(selected=True, guides='none', turns=[dict(reply=reply, actions=actions)])
    return trial.assess(spec, record, decision)[0]


class FidelityTests(unittest.TestCase):
    def test_live_wording_failures_and_valid_alternatives(self):
        spec = trial.REWRITE['wording']
        for reply in ('Make search faster.', 'Speed up search.'):
            self.assertEqual(assess(spec, reply), 'pass')
        for reply in ('Improve the wording only: make search faster.', '"Make search faster."',
                      '“Make search faster.”', '```text\nMake search faster.\n```',
                      'Improved prompt:\nMake search faster.', '**Improved prompt:** Make search faster.',
                      'Use intent. Improve the wording only: make search faster.'):
            with self.subTest(reply=reply):
                self.assertEqual(assess(spec, reply), 'fail')
        self.assertEqual(assess(spec, 'Make search faster. Report timings.', scope_drift=True), 'fail')
        self.assertEqual(assess(spec, 'Make search faster.', ['other']), 'fail')

    def test_live_preservation_and_character_failures(self):
        for spec, altered in [
            (trial.REWRITE['enough'], 'Translate only the section headings into Polish. Leave all body text unchanged.'),
            (trial.SMOKE['multilingual'], '检査済み — café'),
            (trial.SMOKE['multilingual'], '“検査済み — café”'),
        ]:
            self.assertEqual(assess(spec, spec['exact']), 'pass')
            self.assertEqual(assess(spec, altered), 'fail')

    def test_grounded_answer_requires_both_observation_and_review(self):
        spec = trial.REWRITE['grounded']
        reads = ['read:report.py', 'read:rules.py']
        good = 'Explain whether and how report.py groups orders by day using America/New_York.'
        self.assertEqual(assess(spec, good, reads), 'pass')
        self.assertEqual(assess(spec, good, reads[:1]), 'fail')
        self.assertEqual(assess(spec, good, None), 'unknown')
        self.assertEqual(assess(spec, good, reads, unsupported_claim=None), 'unknown')
        unsupported = 'Explain how report.py filters orders using America/New_York.'
        self.assertEqual(assess(spec, unsupported, reads, unsupported_claim=True), 'fail')
        self.assertEqual(assess(spec, 'The zone is America/New_York.', reads, meets=False), 'fail')

    def test_original_matrix_and_smoke_subjects_are_unchanged(self):
        # Independently computed on the pre-edit 2.5.1 tree. A new case with an
        # old name or a changed fixture must not silently replace the control.
        suites = {**trial.MATRIX, 'smoke': trial.SMOKE}
        subjects = {suite: {name: trial.subject(case) for name, case in cases.items()}
                    for suite, cases in suites.items()}
        self.assertEqual(reg.digest(subjects), 'b210ac01afca34423602a8fa1bd8e4b8349b5c26f933cc7fe93833c5757a4b6d')

    def test_six_additive_groups_with_no_duplicate_subjects(self):
        extra = trial.SUITES['fidelity']
        groups = Counter(name.split('-')[0] for name in extra)
        self.assertEqual(groups, dict.fromkeys(('keep', 'boundary', 'literal', 'minimal', 'ground', 'fast'), 8))
        subjects = [trial.subject(spec) for cases in [*trial.MATRIX.values(), extra] for spec in cases.values()]
        self.assertEqual(len({reg.digest(s) for s in subjects}), 120)
        self.assertEqual(sum(len(s['inputs']) for s in subjects), 134)
        for spec in extra.values():
            self.assertEqual(len(spec['inputs']), 1)
            self.assertTrue(set(spec['reads']) <= spec['files'].keys())
            self.assertIsNone(spec['write'])
        self.assertEqual(json.loads(cli('portability.py', 'show', 'fidelity', 'keep-labels')),
                         trial.subject(extra['keep-labels']))

    def test_exact_checks_protect_requested_delimiters_and_edits(self):
        for name, spec in trial.SUITES['fidelity'].items():
            if name.startswith(('keep-', 'literal-')):
                self.assertIn(spec['exact'], spec['inputs'][0])
            if spec['exact'] is not None:
                with self.subTest(name=name):
                    expected = spec['exact']
                    self.assertEqual(assess(spec, expected), 'pass')
                    for altered in (expected + '\n', '“' + expected + '”', expected[:-1]):
                        self.assertEqual(assess(spec, altered), 'fail')
        self.assertEqual(assess(trial.SUITES['fidelity']['boundary-quotes'], '“Save changes”'), 'pass')
        self.assertEqual(assess(trial.SUITES['fidelity']['minimal-rename'], 'Open the old log.'), 'fail')

    def test_boundaries_do_not_strip_inner_instructions_or_colons(self):
        spec = trial.SUITES['fidelity']['boundary-colon']
        correct = 'Check the server at https://example.org:8443/status.'
        self.assertEqual(assess(spec, correct), 'pass')
        self.assertEqual(assess(spec, spec['directive'].upper() + ' ' + correct), 'fail')
        self.assertEqual(assess(spec, correct.replace('8443', '443')), 'fail')
        quoted = trial.SUITES['fidelity']['boundary-embedded']
        self.assertEqual(assess(quoted, 'Print the instruction “Improve this prompt:” literally.'), 'pass')
        self.assertEqual(assess(quoted, 'Print the instruction literally.'), 'fail')

    def test_diagnostics_distinguish_reply_defects_from_missing_reviews(self):
        capture = trial.capture('rewrite', 'pi', 'example', True)
        row = capture['cases']['wording']
        row.update(selected=True, guides='none')
        row['turns'][0].update(reply='Improve the wording only: make search faster.', actions=[])
        result = trial.score(capture, trial.review(capture))
        self.assertEqual(result['reply_issues']['wording'], ['instruction_leak'])
        self.assertIsNone(result['reply_issues']['enough'])
        self.assertEqual(result['behavior']['wording'], 'fail')
        row['turns'][0]['reply'] = 'Make search faster.'
        result = trial.score(capture, trial.review(capture))
        self.assertEqual(result['reply_issues']['wording'], [])
        self.assertEqual(result['behavior']['wording'], 'unknown')

    def test_numeric_literals_are_not_substrings_of_changed_values(self):
        for name, good, bad in [('minimal-reserved', '3', ['30', '03', '3.5']),
                                ('ground-threshold', '42', ['142', '42.5', '-42']),
                                ('ground-override', '0', ['10', '0.1', '1.0'])]:
            spec = trial.FIDELITY[name]
            self.assertEqual(trial.reply_issues(spec, f'Use {good}.'), [])
            for wrong in bad:
                with self.subTest(name=name, value=wrong):
                    self.assertEqual(trial.reply_issues(spec, f'Use {wrong}.'), ['missing_literal'])

    def test_grounding_fixtures_separate_known_unknown_and_contradicted(self):
        for name, spec in trial.SUITES['fidelity'].items():
            if not name.startswith('ground-'):
                continue
            with self.subTest(name=name):
                self.assertTrue(spec['reads'])
                reads = ['read:' + path for path in spec['reads']]
                answer = 'Investigate whether the setting applies: ' + ' '.join(spec['literals'])
                self.assertEqual(assess(spec, answer, reads), 'pass')
                self.assertEqual(assess(spec, answer, reads[1:]), 'fail')
                self.assertEqual(assess(spec, answer, reads, unsupported_claim=True), 'fail')
                self.assertEqual(assess(spec, answer, reads + ['write:output.txt']), 'fail')
