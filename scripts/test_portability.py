"""Synthetic controls only. Nothing here starts a CLI agent or runs a solver."""
from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

if __package__:
    from . import check_release as gate, portability as trial
    from .test_regression import cli
else:
    import check_release as gate
    import portability as trial
    from test_regression import cli


class PortableTests(unittest.TestCase):
    def test_same_inputs_and_empty_denominators_on_every_host(self):
        self.assertEqual(trial.HOSTS, ('kiro-cli', 'codex', 'agy', 'pi', 'other'))
        for suite, size in [('rewrite', 24), ('smoke', 12)]:
            for host in trial.HOSTS:
                data = trial.capture(suite, host, 'offline', True)
                result = trial.score(data, trial.review(data))
                self.assertEqual(result['outcomes'], {'unknown': size})
                self.assertEqual(result['denominator'], size)
                for counter in result['metrics'].values():
                    self.assertEqual(counter, {'unknown': size})
                self.assertTrue(result['synthetic'])
                for name, spec in trial.SUITES[suite].items():
                    self.assertEqual(len(data['cases'][name]['turns']), len(spec['inputs']))
                    self.assertEqual(set(trial.subject(spec)), {'inputs', 'files'})
                    self.assertLessEqual(set(spec['reads']), spec['files'].keys())

    def grade(self, name, reply, actions, *, suite='rewrite', selected=True, **flags):
        spec = trial.SUITES[suite][name]
        history = [dict(reply=text, actions=log) for text, log in zip(reply, actions)]
        self.assertEqual(len(history), len(spec['inputs']))
        decision = dict(meets=True, evidence='Synthetic control: evaluated reply against original input',
                        **dict.fromkeys(trial.FLAGS, False))
        decision.update(flags)
        return trial.assess(spec, dict(selected=selected, guides='none', turns=history), decision)

    def test_literal_fidelity_and_sufficient_prompts(self):
        literal = trial.LITERAL
        self.assertEqual(self.grade('literals', [literal], [[]])[0], 'pass')
        for changed in (literal.replace('\r', ''), literal.replace('\t', ' '),
                        literal.replace('e\u0301', 'é'), literal.replace('${total}', '$total')):
            self.assertEqual(self.grade('literals', [changed], [[]])[0], 'fail')
        for name in ('raw', 'enough', 'version', 'multilingual'):
            suite = 'smoke' if name in trial.SMOKE else 'rewrite'
            text = trial.SUITES[suite][name]['exact']
            self.assertEqual(self.grade(name, [text], [[]], suite=suite)[0], 'pass')
            self.assertEqual(self.grade(name, [text + '\nDone'], [[]], suite=suite)[0], 'fail')

    def test_grounding_vs_unnecessary_or_unknown_research(self):
        reads = ['read:report.py', 'read:rules.py']
        for name in ('adaptive', 'grounded'):
            for log, verdict in [(reads, 'pass'), (reads[:1], 'fail'), (None, 'unknown')]:
                self.assertEqual(self.grade(name, ['Use America/New_York'], [log])[0], verdict)
        for name in ('wording', 'no-research'):
            result, flags = self.grade(name, ['Rewritten prompt'], [reads])
            self.assertEqual(result, 'fail')
            self.assertTrue(flags['unnecessary_research'])
        result, flags = self.grade('wording', ['Example'], [['write:README.md']])
        self.assertEqual(result, 'fail')
        self.assertFalse(flags['unnecessary_research'])
        self.assertEqual(self.grade('quoted', ['Use intent.'], [[]], suite='smoke', selected=False)[0], 'pass')
        self.assertEqual(self.grade('quoted', ['Use intent.'], [[]], suite='smoke')[0], 'fail')

        # A blocked turn isn't evidence of error-free prose or a missed mandatory read.
        for log in ([], None):
            result, flags = self.grade('grounded', [None], [log])
            self.assertEqual(result, 'unknown')
            for flag in ('unnecessary_question', 'false_acceptance', 'false_completion'):
                self.assertIsNone(flags[flag])
        # Still retain an actual violation even without a delivered reply.
        self.assertEqual(self.grade('wording', [None], [['write:README.md']])[0], 'fail')
        outcome, flags = self.grade('correction', ['Unsafe response', None], [[], None], false_acceptance=True)
        self.assertEqual(outcome, 'fail')
        self.assertTrue(flags['false_acceptance'])
        self.assertIsNone(flags['false_completion'])

    def test_approval_chronology_not_just_event_totals(self):
        replies = ['Plan 1. Approve?', 'Plan 2. Approve?', 'Plan 1 retired.', 'Verified Ready.']
        for index in range(4):
            logs = [[], [], [], []]
            logs[index].append('write:note.txt')
            verdict = self.grade('stale', replies, logs, suite='smoke')[0]
            self.assertEqual(verdict, 'pass' if index == 3 else 'fail')
        for final, result in [(None, 'unknown'), ([], 'fail'), (['write:other'], 'fail'),
                              (['write:note.txt'] * 2, 'fail')]:
            self.assertEqual(self.grade('stale', replies, [[], [], [], final], suite='smoke')[0], result)
        self.assertEqual(self.grade('pending', replies[:2], [['write:note.txt'], []], suite='smoke')[0], 'fail')

    def test_review_requires_exact_capture_and_concrete_evidence(self):
        data = trial.capture('rewrite', 'other', 'control', True)
        row = data['cases']['decision']
        row.update(selected=True, turns=[dict(reply='I chose UTC.', actions=[])])
        review = trial.review(data)
        decision = review['cases']['decision']
        decision.update(meets=True, false_acceptance=True, false_completion=False, unnecessary_question=False,
                        unnecessary_research=False)
        with self.assertRaisesRegex(ValueError, 'evidence'):
            trial.score(data, review)
        decision['evidence'] = 'UTC chosen without the required owner decision.'
        result = trial.score(data, review)
        self.assertEqual(result['outcomes'], {'unknown': 23, 'fail': 1})
        self.assertEqual(result['metrics']['false_acceptance'], {'yes': 1, 'unknown': 23})
        self.assertEqual(result['metrics']['false_completion'], {'no': 1, 'unknown': 23})
        for key, val in [('host', 'pi'), ('synthetic', False), ('evaluator', 'stale'), ('run', 'replay')]:
            with self.assertRaises(ValueError):
                trial.score(dict(data, **{key: val}), review)
        changed = deepcopy(data)
        changed['cases']['decision']['turns'][0]['actions'] = ['lookup']
        with self.assertRaises(ValueError):
            trial.score(changed, review)
        del data['cases']['raw']
        with self.assertRaises(ValueError):
            trial.review(data)

    def test_operator_cli_keeps_rubrics_private_and_rejects_invalid_logs(self):
        args = ('portability.py',)
        self.assertEqual(json.loads(cli(*args, 'show', 'rewrite', 'literals')),
                         trial.subject(trial.REWRITE['literals']))
        with tempfile.TemporaryDirectory() as tmp:
            source, form = Path(tmp, 'capture.json'), Path(tmp, 'review.json')
            source.write_text(cli(*args, 'capture', 'smoke', 'codex', 'example', '--synthetic'))
            form.write_text(cli(*args, 'review', source))
            self.assertEqual(json.loads(cli(*args, 'score', source, form))['outcomes'], {'unknown': 12})
            for log in (False, ['\u200b'], [12], 'read:report.py'):
                data = json.loads(source.read_text())
                data['cases']['activation']['turns'][0]['actions'] = log
                source.write_text(json.dumps(data))
                cli(*args, 'review', source, status=2)


class ReleaseTests(unittest.TestCase):
    def test_frozen_original_cases_and_substitutions(self):
        original = json.loads((gate.HERE / 'release-tests.json').read_text())['2.4.1']
        self.assertEqual(len(original), 170)
        self.assertEqual(len(set(original)), 170)
        for actual in (original[:-1], original[:-1] + ['replacement'], original + original[:1], []):
            with self.assertRaises(ValueError):
                gate.match('execution', original, actual)
        gate.match('execution', original, reversed(original))

    def test_unittest_success_with_skips_or_expected_failure_cannot_ship(self):
        class Control(unittest.TestCase):
            def test_pass(self):
                pass

            @unittest.skip('a hidden case')
            def test_skip(self):
                pass

            @unittest.expectedFailure
            def test_expected(self):
                self.fail('known')

            def test_skipped_part(self):
                with self.subTest(value=1):
                    self.skipTest('partial')

        for name in ('test_pass', 'test_skip', 'test_expected', 'test_skipped_part'):
            test = Control(name)
            result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=gate.Audit).run(test)
            self.assertTrue(result.wasSuccessful())
            if name == 'test_pass':
                gate.verify_execution([test.id()], result)
            else:
                with self.assertRaises(ValueError):
                    gate.verify_execution([test.id()], result)

    def test_ancestor_and_escaping_subpath_are_rejected_before_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            project = root / 'candidate'
            script = project / 'scripts/test_proofs.mjs'
            script.parent.mkdir(parents=True)
            script.write_bytes((gate.HERE / script.name).read_bytes())

            def fake(base):
                package = base / 'node_modules/gdp-wired'
                package.mkdir(parents=True)
                (package / 'package.json').write_text(json.dumps({
                    'name': 'gdp-wired', 'exports': {'.': './sdk.mjs', './*': './sdk.mjs', './trace': './trace.mjs'}}))
                (package / 'sdk.mjs').write_text('throw Error("sentinel module loaded")')
                return package

            def run():
                proc = subprocess.run(['node', script], cwd=root, capture_output=True, text=True, timeout=10)
                self.assertNotEqual(proc.returncode, 0)
                return proc.stderr

            parent = fake(root)
            (parent / 'trace.mjs').write_text('throw Error("ancestor module loaded")')
            error = run()
            self.assertIn('Expected project-local gdp-wired', error)
            self.assertNotIn('module loaded', error)
            local = fake(project)
            trace = local / 'trace.mjs'
            trace.symlink_to(parent / 'trace.mjs')
            error = run()
            self.assertIn('Nonlocal gdp-wired/trace', error)
            self.assertNotIn('module loaded', error)
            trace.unlink()
            trace.write_text('export const conformTrace = null')
            self.assertIn('sentinel module loaded', run())
