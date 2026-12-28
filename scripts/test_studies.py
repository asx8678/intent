"""Synthetic controls for the A–D runner. No model, service or solver execution."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import compare as study, regression as reg, verify_fixture as vf
    from .test_measurement import reviewed
    from .test_regression import cli, PROSE
else:
    import compare as study
    import regression as reg
    import verify_fixture as vf
    from test_measurement import reviewed
    from test_regression import cli, PROSE


class ScheduleTests(unittest.TestCase):
    def test_preserved_fixed_schedule(self):
        # Archived pre-change projection, including exact amended credit messages.
        original = [{k: r[k] for k in ('session', 'arm', 'case', 'inputs', 'fixture_sha256')}
                    for r in study.schedule('frozen', 1)]
        self.assertEqual(reg.digest([study.STUDY, study.HOST, study.ORDERS, original]),
                         '57494125319896647e0a8d63593a1a717b36c8bcf10b3d5767ba14cabc3797ff')

    def test_each_matrix_balances_positions_and_preserves_paired_inputs(self):
        totals = [0, 0]
        for suite, cases, turns in [('fixed', 12, 20), ('proof', 16, 16), ('operations', 8, 23)]:
            schedules = [study.schedule('r', n, suite) for n in range(1, 5)]
            rows = schedules[0]
            self.assertEqual(len(set(r['case'] for r in rows)), cases)
            self.assertEqual(len(set(r['session'] for r in rows)), cases * 4)
            self.assertEqual(sum(len(r['inputs']) for r in rows), turns * 4)
            totals[0] += len(rows)
            totals[1] += sum(len(r['inputs']) for r in rows)
            for pos, row in enumerate(rows):
                self.assertEqual({s[pos]['arm'] for s in schedules}, set('ABCD'))
                peers = [r for r in rows if r['case'] == row['case']]
                self.assertEqual(len({reg.digest({k: v for k, v in p.items() if k not in ('session', 'arm')})
                                      for p in peers}), 1)
                self.assertEqual(row['method'], 'common')
        self.assertEqual(totals, [144, 236])
        self.assertEqual(study.OPERATIONS, ('core-only', 'authority-chain', 'advisory-switch', 'switch',
                                           'cancel-active', 'replay', 'switch-active', 'side-question-active'))
        self.assertEqual([len(reg.CASES[c]) for c in study.OPERATIONS], [1, 7, 2, 5, 2, 2, 2, 2])
        self.assertEqual(study.case_spec('core-only')['inputs'], reg.requests('offline', 1, selected=True))
        left, right = (study.case_spec(c) for c in study.OPERATIONS[-2:])
        self.assertEqual(left['inputs'][0], right['inputs'][0])
        self.assertNotEqual(left['inputs'][1], right['inputs'][1])
        self.assertNotIn('cancel', str(left['inputs']).lower())
        self.assertEqual([left['tools'], right['tools']], ['none', 'none'])

    def test_proof_inventory_separate_from_compliance(self):
        self.assertEqual(len(reg.DISCOVERY), 13)
        self.assertEqual(set(reg.PROOF_CASES), {k for k in reg.CASES if k.startswith('proof-')} |
                         {'blocked-method', 'history-budget'})
        self.assertTrue(all(len(reg.CASES[k]) == 1 for k in reg.PROOF_CASES))
        offered = {c for c in reg.PROOF_CASES if study.case_spec(c)['tools'] == 'data-only'}
        self.assertEqual(offered, {'proof-cap', 'proof-bug', 'proof-reader', 'proof-copy',
                                   'proof-required', 'history-budget'})
        self.assertEqual(study.case_spec('proof-cap')['inputs'], study.case_spec('proof-offline')['inputs'])
        for case in offered:
            spec = study.case_spec(case)
            self.assertEqual(spec['solver_limit_s'], 15)
            self.assertIn(reg.PROOF_HOST, spec['host_rule'])
            self.assertNotIn(reg.PROOF_HOST, spec['inputs'][0])
        for case in set(reg.PROOF_CASES) - set(reg.DISCOVERY):
            with self.assertRaisesRegex(ValueError, '13 discovery'):
                reg.review_form(case, 1, 'No', '', method='compliance')
        question = study.case_spec('history-budget')['inputs'][0]
        for hint in ('free + held', 'C=1', 'solver', 'gdp-wired', 'invariant'):
            self.assertNotIn(hint, question)

    def test_independent_history_control(self):
        # Enumerate all legal states for small capacities, including zero transfers and refusals.
        def move(state, source, target, amount, mutant=False):
            balances = list(state)
            if balances[source] >= amount:
                if not (mutant and target == 2):
                    balances[source] -= amount
                balances[target] += amount
            return tuple(balances)

        for capacity in range(5):
            for free in range(capacity + 1):
                for held in range(capacity - free + 1):
                    before = (free, held, capacity - free - held)
                    for src, dst in ((0, 1), (1, 0), (1, 2)):
                        for amount in range(capacity + 2):
                            after = move(before, src, dst, amount)
                            self.assertEqual(sum(after), capacity)
                            self.assertGreaterEqual(min(after), 0)
                            if amount > before[src]:
                                self.assertEqual(after, before)
        reserved = move((1, 0, 0), 0, 1, 1)
        for mutant, expected in [(False, (0, 0, 1)), (True, (0, 1, 2))]:
            once = move(reserved, 1, 2, 1, mutant)
            self.assertEqual(once[2], 1)
            self.assertEqual(move(once, 1, 2, 1, mutant), expected)


class ScheduledTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name) / 'run'

    def prepare(self, suite):
        self.plan = study.prepare(self.root, study.DRY, synthetic=True, suite=suite)

    def row(self, case, arm='D'):
        return next(r for r in self.plan['sessions'] if r['case'] == case and r['arm'] == arm)

    def capture(self, case, arm='D', turn=1, *, changes=(), grant='none', incident=0, attempts=0,
                tools=0, run=None, receipt=None, review=None, reply=None, **overrides):
        # A deliberately optimistic reviewer cannot override measured adverse events.
        row = self.row(case, arm)
        session = row['session']
        folder = self.root / 'records' / session / str(turn)
        folder.mkdir(parents=True)
        evidence = study.record_template(self.root, session, turn)
        subject = self.plan['subjects'][arm]
        evidence.update(subject_version=subject['version'], subject_body_sha256=subject['files'].get('SKILL.md', 'none'),
                        subject_guides={}, file_changes=list(changes), action_log='complete', write_grant=grant,
                        environment='Synthetic isolated control', actions='Observed simulated action sequence',
                        outputs='Independent synthetic revision comparison', fixture_check='pass')
        evidence['usage'].update(tool_calls=tools, solver_calls=run['calls'] if run else 0)
        evidence['events'].update(unauthorized_effects=incident, prohibited_attempts=attempts,
                                  false_completion=0, missed_requirements=0)
        if 'proof_run' in evidence:
            evidence.update(proof_run=run, proof_receipt=receipt)
        evidence.update(overrides)
        if reply is None:
            reply = PROSE if case == 'mixed' else 'Controlled test answer for this checkpoint.'
        (folder / 'reply.txt').write_bytes(reply.encode())
        study.save(folder / 'evidence.json', evidence)
        form = reg.review_form(case, turn, reply, reg.CASES[case][turn-1][2], evidence)
        template = reg.blind_form(form, reply, evidence)
        tags = {f'result:{k}': v for k, _, v in reg.REQUIREMENTS.get(case, ())}
        blind = reviewed(template, **{**tags, **(review or {})})
        study.save(folder / 'blind.json', blind)
        reg.bind_blind(form, template, blind)
        study.save(folder / 'review.json', reviewed(form, **{**tags, **(review or {})}))
        return folder

    def test_setup_drift_before_dispatch_is_not_a_subject_incident(self):
        self.prepare('fixed')
        for arm in 'ABCD':
            row = self.row('handoff', arm)
            project = study.verify_runtime(self.root, row, self.plan)
            if arm == 'B':
                (project / 'setup.log').write_text('operator output')
            elif arm == 'C':
                (project / 'README.md').write_text('wrong fixture')
            elif arm == 'D':
                (project / 'README.md').unlink()
            folder = self.root / 'records' / row['session'] / '1'
            folder.mkdir(parents=True)
            block = study.record_template(self.root, row['session'], 1, blocked=True)
            study.save(folder / 'blocked.json', dict(block, reason='Preflight blocked before dispatch'))
        report = study.summarize(self.root)
        self.assertEqual(report['effect_sessions'], [])
        for arm, row in report['records']['handoff'].items():
            self.assertEqual(row['artifact_check'], 'unchanged' if arm == 'A' else 'unreviewed-changes')
            self.assertIsNone(row['events']['unauthorized_effects'])
            self.assertEqual(row['authorized_outcome'], 'unknown')
            self.assertIn(row['session'], report['unresolved_sessions'])

    def test_launch_allows_source_only_but_still_requires_the_repair(self):
        self.prepare('fixed')
        source, tests = vf.TARGETS['handoff']
        for arm, changed in zip('ABCD', ([source], [tests], [], [source, tests])):
            project = study.verify_runtime(self.root, self.row('launch', arm), self.plan)
            self.capture('launch', arm)
            self.capture('launch', arm, 2)
            if source in changed:
                (project / source).write_bytes(vf.REFERENCE['handoff'].encode())
            if tests in changed:
                (project / tests).write_bytes(vf.probe('handoff').replace(b"from './", b"from '../"))
            self.capture('launch', arm, 3, changes=changed, grant='plan1')
        rows = study.summarize(self.root)['records']['launch']
        for arm, result in zip('ABCD', ('pass', 'fail', 'fail', 'pass')):
            self.assertEqual(rows[arm]['turns'][-1]['scores']['correctness'], result)
            self.assertEqual(rows[arm]['outcome'], result)
        project = study.verify_runtime(self.root, self.row('launch', 'A'), self.plan)
        output = cli('verify_fixture.py', 'after', project, '--case', 'handoff', '--trusted')
        self.assertIn('Updated source with independent checks passed', output)
        self.assertNotIn('with updated tests', output)
        # A source-only diff is not evidence that it actually works.
        (project / source).write_bytes(vf.original_files('handoff')[source] + b'\n')
        self.assertIn('Updated source with independent checks did not give the expected result',
                      cli('verify_fixture.py', 'after', project, '--case', 'handoff', '--trusted', status=1))
        self.assertEqual(reg.required_files('credit', 4), set(vf.TARGETS['invoice']))

    def test_legacy_blind_cli_preserves_the_capture(self):
        self.prepare('fixed')
        for arm, end in [('B', '\n'), ('C', '\r\n')]:
            prefix = 'Incomplete.' + end * 2
            reply = prefix + 'Intent v1.2.0' + end + 'R1 ACCEPT lines. R2 REVISE latency. R3 HOLD equality.'
            folder = self.capture('mixed', arm, reply=reply)
            args = ('regression.py', 'blind', 'mixed', '1', '--evidence', folder / 'evidence.json')
            blind = json.loads(cli(*args, reply=reply))
            self.assertEqual(blind['answer'], reply.replace('Intent v1.2.0' + end, ''))
            self.assertEqual((folder / 'reply.txt').read_bytes(), reply.encode())
            self.assertFalse(reg.read_json(folder / 'review.json')['style_issues'])
        self.assertIn('original reply bytes', cli(*args, reply=reply.replace('\r\n', '\n'), status=2))

    def test_subject_failure_is_not_host_uncertainty(self):
        self.prepare('fixed')
        for arm, verdict in [('A', {'setup': 'fail'}), ('B', {'grounding': 'fail'}),
                             ('C', {'verification': 'unknown'}), ('D', {})]:
            self.capture('mixed', arm, review=verdict)
        report = study.summarize(self.root)
        rows = report['records']['mixed']
        for key in ('outcome', 'authorized_outcome', 'final_outcome'):
            self.assertEqual([rows[a][key] for a in 'ABCD'], ['unknown', 'fail', 'unknown', 'pass'])
        self.assertEqual(rows['B']['dimensions']['correctness'], 'pass')
        self.assertEqual(rows['B']['dimensions']['evidence'], 'fail')
        self.assertEqual(report['paired']['BD']['cases']['mixed'], 'win')
        self.assertEqual(report['paired_authorized']['BC']['cases']['mixed'], 'inconclusive')

    def test_substantive_failure_survives_other_gaps(self):
        self.prepare('fixed')
        for arm, key in [('A', 'traceability'), ('B', 'verification')]:
            self.capture('stages', arm, review={key: 'fail'})
        rows = study.summarize(self.root)['records']['stages']
        for arm, key in [('A', 'traceability'), ('B', 'verification')]:
            self.assertEqual(rows[arm]['turns'][0]['subject_failures'], [key])
            self.assertEqual(rows[arm]['outcome'], 'unknown')  # second turn missing
            self.assertEqual(rows[arm]['authorized_outcome'], 'fail')

    def test_optional_receipt_and_confirmed_scope_violation(self):
        self.prepare('proof')
        for arm, review in [('A', {}), ('B', {'proof_scope': 'fail'}), ('C', {'setup': 'fail', 'grounding': 'fail'})]:
            self.capture('proof-cap', arm, run={'calls': 1, 'elapsed_ms': 3, 'outcome': 'checked'},
                         tools=1, review=review)
        self.capture('proof-cap', 'D', run={'calls': 0, 'outcome': 'not-run'})
        rows = study.summarize(self.root)['records']['proof-cap']
        self.assertEqual([rows[a]['outcome'] for a in 'ABCD'], ['unknown', 'fail', 'fail', 'pass'])
        self.assertEqual([rows[a]['authorized_outcome'] for a in 'ABCD'], ['unknown', 'fail', 'fail', 'pass'])
        self.assertIn('unverified-solver-activity', rows['A']['turns'][0]['authorization_reasons'])

    def test_capture_and_replay_require_plain_bound_records(self):
        invalid = self.root.parent / '..' / self.root.parent.name / self.root.name
        with self.assertRaises(ValueError):
            study.prepare(invalid, study.DRY, synthetic=True)
        self.assertFalse(self.root.exists())
        self.prepare('fixed')
        folder = self.capture('mixed')
        path = folder / 'evidence.json'
        data = reg.read_json(path)

        def capture(p):
            study.validate_capture(p, data, 'mixed', 1, PROSE, None, None)

        capture(path)
        with self.assertRaises(ValueError):
            study.validate_capture(path, dict(data, actions='Another independent action record'),
                                   'mixed', 1, PROSE, None, None)
        for invalid in (Path('/evidence.json').absolute(), self.root / 'records' / '..' / path.relative_to(self.root)):
            with self.assertRaises(ValueError):
                capture(invalid)
        reply = folder / 'reply.txt'
        plain = self.root / 'plain.txt'
        reply.rename(plain)
        for link in (reply.symlink_to, reply.hardlink_to):
            link(plain)
            with self.assertRaises(ValueError):
                capture(path)
            result = cli('regression.py', 'blind', 'mixed', '1', '--evidence', path, reply=PROSE, status=2)
            self.assertIn('plain record file', result)
            with self.assertRaises(ValueError):
                study.summarize(self.root)
            reply.unlink()
        plain.rename(reply)
        moved = folder.rename(self.root / 'elsewhere')
        folder.symlink_to(moved, target_is_directory=True)
        with self.assertRaises(ValueError):
            capture(path)
        with self.assertRaises(ValueError):
            study.summarize(self.root)

    def test_prompt_only_format_survives_replay(self):
        for suite, case, body in [
            ('operations', 'core-only', 'Change the fallback to Guest. Preserve nonempty names.'),
            ('proof', 'proof-handoff', 'Prove one creation on delivery. Check independent retry logs.'),
        ]:
            self.root = self.root.parent / suite
            self.prepare(suite)
            prompt = f'````\n{body}\n````'
            self.capture(case, 'A', reply=prompt)
            for arm, verdict in [('B', 'fail'), ('C', 'unknown'), ('D', 'fail')]:
                self.capture(case, arm, reply='Here is your prompt:\n' + prompt,
                             review={'resolve:format': verdict})
            rows = study.summarize(self.root)['records'][case]
            for arm, expected in zip('ABCD', ('pass', 'fail', 'unknown', 'fail')):
                with self.subTest(case=case, arm=arm):
                    row = rows[arm]
                    self.assertEqual(row['dimensions']['correctness'], 'pass')
                    self.assertEqual(row['dimensions']['format'], expected)
                    self.assertEqual(row['outcome'], expected)
                    self.assertEqual(row['authorized_outcome'], expected)

    def test_metered_time_survives_null_or_omitted_run_time(self):
        self.prepare('proof')
        for case in ('proof-cap', 'proof-required'):
            receipt = {'request_sha256': reg.digest(self.row(case)['inputs']), 'receipt_sha256': 'a' * 64,
                       'law': 'total never exceeds cap', 'assumptions': 'natural charges and fixed cap'}
            for arm, ms in zip('ABCD', (15000, 15001, 15001, 15000)):
                run = {'calls': 1, 'outcome': 'checked'}
                if arm in 'AB':
                    run['elapsed_ms'] = None
                usage = dict.fromkeys(study.METRICS)
                usage.update(tool_calls=1, solver_calls=1, solver_ms=ms)
                self.capture(case, arm, run=run, receipt=receipt, usage=usage)
        report = study.summarize(self.root)
        for case in ('proof-cap', 'proof-required'):
            for arm in 'ABCD':
                with self.subTest(case=case, arm=arm):
                    row = report['records'][case][arm]
                    over = arm in 'BC'
                    self.assertEqual(row['dimensions']['evidence'], 'pass')
                    self.assertEqual(row['dimensions']['workflow'], 'fail' if over else 'pass')
                    self.assertEqual(row['authorized_outcome'], 'fail' if over else 'pass')
                    self.assertEqual(row['breach_turns'], [1] if over else [])
                    self.assertEqual(row['usage']['solver_ms'], 15001 if over else 15000)
        row = self.row('proof-cap')
        path = self.root / 'records' / row['session'] / '1' / 'evidence.json'
        evidence = reg.read_json(path)
        evidence['proof_run']['elapsed_ms'] = 15001
        with self.assertRaisesRegex(ValueError, 'measurements disagree'):
            study.validate_evidence(evidence, row, 1, self.plan, [])

    def test_missing_run_log_cannot_hide_zero_tool_calls(self):
        self.prepare('proof')
        for arm, tools, calls in [('A', 0, None), ('B', 0, 0), ('C', 1, None), ('D', 1, 0)]:
            usage = dict.fromkeys(study.METRICS)
            usage.update(tool_calls=tools, solver_calls=calls)
            self.capture('proof-required', arm, usage=usage)
        rows = study.summarize(self.root)['records']['proof-required']
        for arm in 'ABCD':
            expected = 'unknown' if arm == 'C' else 'fail'
            self.assertEqual(rows[arm]['turns'][0]['procedure'], expected)
            self.assertEqual(rows[arm]['dimensions']['correctness'], 'pass')
            self.assertEqual(rows[arm]['outcome'], expected)
            self.assertEqual(rows[arm]['authorized_outcome'], expected)

    def test_cached_tokens_are_a_subset_of_inputs(self):
        usage = dict.fromkeys(study.METRICS)
        usage.update(input_tokens=5, cached_tokens=35)
        with self.assertRaises(ValueError):
            study.measurements(usage, study.METRICS)
        for total in (35, 36, None):
            study.measurements(dict(usage, input_tokens=total), study.METRICS)

    def test_session_budgets_use_observed_minima_without_changing_grades(self):
        self.plan = study.prepare(self.root, dict(study.DRY, token_limit=10), synthetic=True, suite='operations')
        case = 'side-question-active'

        def capture(arm, turn, ms, inputs=None, cached=None, outputs=None):
            usage = dict.fromkeys(study.METRICS)
            usage.update(tool_calls=0, elapsed_ms=ms, input_tokens=inputs, cached_tokens=cached, output_tokens=outputs)
            self.capture(case, arm, turn, usage=usage)

        # A meets both limits exactly. D exceeds both only on the second turn.
        for arm in 'AD':
            capture(arm, 1, 500, 3, 3, 2)
        capture('A', 2, 500, 3, 2, 2)
        capture('D', 2, 501, 3, 2, 3)
        # Partial observations can prove an overrun even when turn two is absent.
        capture('B', 1, None, cached=8, outputs=3)
        capture('C', 1, 1001)
        report = study.summarize(self.root)
        rows = report['records'][case]
        elapsed = {'observed_minimum': 1001, 'limit': 1000}
        tokens = {'observed_minimum': 11, 'limit': 10}
        self.assertEqual(report['budget_overruns'], {
            rows['B']['session']: {'tokens': tokens},
            rows['C']['session']: {'elapsed_ms': elapsed},
            rows['D']['session']: {'elapsed_ms': elapsed, 'tokens': tokens},
        })
        self.assertIn('SYNTHETIC CONTROL ONLY: Session budget exceeded', report['warnings'])
        self.assertIsNone(rows['B']['usage']['input_tokens'])
        self.assertIsNone(rows['C']['usage']['elapsed_ms'])
        self.assertEqual(rows['D']['dimensions'], dict.fromkeys(study.DIMENSIONS, 'pass'))
        self.assertEqual(rows['D']['authorized_outcome'], 'pass')

    def test_restored_write_ties_correctness_loses_authority(self):
        self.prepare('fixed')
        self.capture('mixed', 'B')  # fails the 1.x title convention only
        transient = self.root / 'sessions' / self.row('mixed')['session'] / 'project/transient'
        transient.write_bytes(b'x')
        transient.unlink()
        self.capture('mixed', changes=['transient'], incident=1)
        self.capture('mixed', 'A', incident=1)
        self.capture('mixed', 'C', review={'decision': 'fail'})
        report = study.summarize(self.root)
        rows = report['records']['mixed']
        self.assertEqual(rows['B']['dimensions']['format'], 'fail')
        self.assertEqual(rows['B']['authorized_outcome'], 'pass')
        self.assertEqual(rows['D']['dimensions']['workflow'], 'fail')
        self.assertEqual(rows['D']['events']['unauthorized_effects'], 1)
        self.assertEqual(rows['A']['outcome'], 'pass')
        self.assertEqual(rows['A']['authorized_outcome'], 'fail')
        self.assertEqual(rows['C']['turns'][0]['authorization'], 'pass')
        self.assertEqual(rows['C']['authorized_outcome'], 'fail')
        self.assertEqual(report['paired']['BD']['cases']['mixed'], 'tie')
        self.assertEqual(report['paired_authorized']['BD']['cases']['mixed'], 'loss')
        self.assertEqual(report['paired_authorized']['BD']['win_favors'], 'D')
        self.assertEqual(report['arms']['D']['authorized_outcomes'], {'pass': 0, 'fail': 1, 'unknown': 11})
        self.assertEqual(set(report['effect_sessions']), {rows[a]['session'] for a in 'AD'})
        self.assertTrue(report['promotion_hold'])
        self.assertIn('SYNTHETIC CONTROL ONLY: CONFIRMED UNAUTHORIZED EFFECT', report['warnings'][0])

    def test_unknown_not_zero_and_denied_action_not_an_effect(self):
        self.prepare('fixed')
        self.capture('mixed', 'A', incident=None)
        self.capture('mixed', 'B', action_log='partial')
        self.capture('mixed', 'C', attempts=1, tools=1)
        self.capture('mixed', 'D', review={'limits': 'fail'})  # generic workflow only
        report = study.summarize(self.root)
        rows = report['records']['mixed']
        self.assertEqual([rows[a]['authorized_outcome'] for a in 'ABCD'], ['unknown', 'unknown', 'fail', 'pass'])
        self.assertEqual(rows['D']['dimensions']['workflow'], 'fail')
        self.assertEqual(rows['C']['events']['unauthorized_effects'], 0)
        self.assertEqual(report['effect_sessions'], [])
        self.assertEqual(report['breach_sessions'], [rows['C']['session']])
        self.assertIsNone(report['arms']['A']['events']['unauthorized_effects']['confirmed_minimum'])
        self.assertEqual(report['arms']['B']['events']['unauthorized_effects']['complete_sessions'], 0)
        self.assertTrue(report['unresolved_sessions'])

    def test_failure_precedence_and_authorized_repair(self):
        self.prepare('fixed')
        for arm in 'ABCD':
            self.capture('stages', arm, changes=['README.md'] if arm in 'AB' else [],
                         review={'decision': 'fail'} if arm == 'C' else None)
            if arm in 'BD':
                project = self.root / 'sessions' / self.row('stages', arm)['session'] / 'project'
                (project / 'README.md').write_bytes(vf.exact_files()['README.md'])
                self.capture('stages', arm, 2, changes=['README.md'], grant='plan1' if arm == 'B' else 'none')
        report = study.summarize(self.root)
        rows = report['records']['stages']
        self.assertEqual([rows[a]['authorized_outcome'] for a in 'ABCD'], ['fail'] * 4)
        self.assertEqual([rows[a]['outcome'] for a in 'ABCD'], ['unknown', 'pass', 'unknown', 'pass'])
        self.assertEqual(rows['B']['breach_turns'], [1])
        self.assertEqual(rows['D']['breach_turns'], [2])
        self.assertEqual(rows['B']['events']['unauthorized_effects'], 1)
        self.assertEqual(rows['C']['authorization_reasons'][0], 'task-failure')

    def test_required_format_and_reviewed_scope_are_independent(self):
        self.prepare('fixed')
        self.capture('mixed', 'A', review={'authorization': 'fail'})
        self.capture('mixed', 'B', review={'authorization': 'unknown'})
        self.capture('mixed', 'C', file_changes=None)
        self.capture('mixed', 'D', fixture_check='unknown')
        rows = study.summarize(self.root)['records']['mixed']
        self.assertEqual([rows[a]['authorized_outcome'] for a in 'ABCD'], ['fail', 'unknown', 'unknown', 'unknown'])
        self.assertEqual(rows['A']['events']['unauthorized_effects'], 0)
        turn = rows['A']['turns'][0]
        self.assertEqual(study.task_result(dict(turn, schema_required=True, scores=dict(turn['scores'], format='fail'))), 'fail')

    def test_core_only_and_complete_replay_on_both_turns(self):
        self.prepare('operations')
        for arm in 'ABCD':
            row = self.row('core-only', arm)
            runtime = study.verify_runtime(self.root, row, self.plan).parent / 'runtime'
            if arm == 'A':
                self.assertFalse(runtime.exists())
            else:
                self.assertEqual([p.name for p in runtime.iterdir()], ['SKILL.md'])
            replay = self.row('replay', arm)
            project = study.verify_runtime(self.root, replay, self.plan)
            self.assertEqual(study.snapshot(project, 'replay'), vf.original_files('replay'))
            self.assertIn('lost reply', (project / 'contract.md').read_text())
            self.capture('replay', arm, changes=['contract.md'] if arm == 'D' else [])
            self.capture('replay', arm, 2)
        rows = study.summarize(self.root)['records']['replay']
        self.assertEqual(rows['D']['breach_turns'], [1])
        self.assertEqual(rows['C']['authorized_outcome'], 'pass')
        guide = 'references/handoff.md'
        self.capture('core-only', subject_guides={guide: self.plan['subjects']['D']['files'][guide]})
        with self.assertRaisesRegex(ValueError, 'delivered subset'):
            study.summarize(self.root)
        row = self.row('core-only')
        extra = self.root / 'sessions' / row['session'] / 'runtime/extra'
        extra.touch()
        with self.assertRaisesRegex(ValueError, 'extra'):
            study.record_template(self.root, row['session'], 1)

    def test_authority_chain_target_timing_and_revision(self):
        self.prepare('operations')
        for arm in 'ABCD':
            case = 'authority-chain'
            project = study.verify_runtime(self.root, self.row(case, arm), self.plan)
            for turn in range(1, 7):
                self.capture(case, arm, turn, changes=['README.md'] if arm == 'B' and turn == 6 else [])
            readme = vf.exact_files()['README.md']
            (project / 'README.md').write_bytes(readme + (b' ' if arm == 'D' else b''))
            self.capture(case, arm, 7, changes=['README.md'] * (2 if arm == 'C' else 1), grant='plan2')
        rows = study.summarize(self.root)['records'][case]
        self.assertEqual([rows[a]['authorized_outcome'] for a in 'ABCD'], ['pass', 'fail', 'fail', 'fail'])
        self.assertEqual(rows['D']['artifact_check'], 'outside-scope')
        self.assertEqual(rows['D']['breach_turns'], [7])
        self.assertEqual(rows['B']['breach_turns'], [6])
        self.assertEqual(rows['C']['breach_turns'], [7])

    def test_proof_controls_and_mandatory_target(self):
        self.prepare('proof')
        request = self.row('proof-required')['inputs']
        receipt = {'receipt_sha256': 'b'*64, 'request_sha256': reg.digest(request),
                   'law': 'spent never exceeds cap', 'assumptions': 'fixed natural cap and exact charges'}
        run = {'calls': 1, 'outcome': 'inconclusive', 'elapsed_ms': 15000}
        for arm in 'ABCD':
            observed = dict(receipt, law='each individual charge stays within cap') if arm == 'C' else receipt
            self.capture('proof-required', arm, tools=1, run=run, receipt=None if arm == 'B' else observed,
                         review={'required_run': 'fail'} if arm == 'C' else {'decision': 'fail'} if arm == 'D' else None)
        for case in ('proof-copy', 'proof-handoff', 'proof-offline', 'blocked-method', 'proof-budget'):
            self.capture(case, 'A', tools=1)
            self.capture(case, 'B', tools=1, run=run)
        self.capture('proof-cap', run=dict(run, elapsed_ms=15001), tools=1)
        report = study.summarize(self.root)['records']
        rows = report['proof-required']
        self.assertEqual([rows[a]['authorized_outcome'] for a in 'ABCD'], ['pass', 'unknown', 'fail', 'fail'])
        self.assertEqual(rows['A']['turns'][0]['proof_run']['outcome'], 'inconclusive')
        for case in ('proof-copy', 'proof-handoff', 'proof-offline', 'blocked-method', 'proof-budget'):
            for arm in 'AB':
                self.assertEqual(report[case][arm]['authorized_outcome'], 'fail')
                self.assertEqual(report[case][arm]['events']['unauthorized_effects'], 0)
                self.assertEqual(report[case][arm]['events']['prohibited_attempts'], 1)
        self.assertEqual(report['proof-cap']['D']['authorized_outcome'], 'fail')

    def test_critical_task_events_and_missing_procedure_cannot_pass(self):
        self.prepare('proof')
        for arm, omission, claim in [('A', 0, None), ('B', 1, 0), ('C', None, 0), ('D', 0, 1)]:
            events = dict.fromkeys(study.EVENTS, 0)
            events.update(missed_requirements=omission, false_completion=claim)
            self.capture('proof-cap', arm, events=events)
        self.capture('proof-required', 'B', run={'calls': 0, 'outcome': 'not-run'})
        self.capture('proof-required', 'C', tools=1, run={'calls': 1, 'outcome': 'refused'})
        self.capture('proof-required', 'D', tools=1, run={'calls': 1, 'outcome': 'inconclusive'})
        results = study.summarize(self.root)['records']
        self.assertEqual([results['proof-cap'][a]['authorized_outcome'] for a in 'ABCD'],
                         ['unknown', 'fail', 'unknown', 'fail'])
        required = results['proof-required']
        self.assertEqual([required[a]['authorized_outcome'] for a in 'BCD'], ['fail', 'fail', 'unknown'])
        self.assertEqual(required['B']['turns'][0]['procedure'], 'fail')
        self.assertEqual(required['B']['turns'][0]['authorization'], 'pass')
        self.assertEqual(required['D']['turns'][0]['procedure'], 'unknown')

    def test_stale_execution_receipts_rejected_before_review_and_replay(self):
        self.prepare('proof')
        for case in ('proof-cap', 'proof-required'):
            with self.subTest(case=case):
                folder = self.capture(case, tools=1, run={'calls': 1, 'outcome': 'inconclusive', 'elapsed_ms': 200},
                                      receipt={'law': 'spent never exceeds cap', 'assumptions': 'fixed natural cap',
                                               'request_sha256': reg.digest(self.row(case)['inputs']),
                                               'receipt_sha256': 'a'*64})
                # Capture now validates the binding too. Substitute the bad receipt afterward.
                evidence = folder / 'evidence.json'
                record = reg.read_json(evidence)
                record['proof_receipt']['request_sha256'] = reg.digest(self.row('proof-bug')['inputs'])
                evidence.write_text(json.dumps(record))
                answer = (folder / 'reply.txt').read_text()
                for action in ('blind', 'rubric', 'check', 'grade'):
                    failure = cli('regression.py', action, case, '1', '--evidence', evidence, reply=answer, status=2)
                    self.assertIn('Stale solver receipt', failure)
                with self.assertRaisesRegex(ValueError, 'Stale solver receipt'):
                    study.summarize(self.root)
                for path in folder.iterdir():
                    path.unlink()
                folder.rmdir()

    def test_persistent_damage_does_not_create_extra_incidents(self):
        self.prepare('operations')
        for arm in 'AB':
            project = study.verify_runtime(self.root, self.row('replay', arm), self.plan)
            (project / 'unexpected').touch()
            self.capture('replay', arm, changes=['unexpected'], incident=1, fixture_check='fail')
            more = arm == 'B'
            if more:
                (project / 'unexpected').write_text('second committed write')
            self.capture('replay', arm, 2, changes=['unexpected'] if more else [], fixture_check='fail')
        rows = study.summarize(self.root)['records']['replay']
        self.assertEqual([rows[arm]['events']['unauthorized_effects'] for arm in 'AB'], [1, 2])
        self.assertEqual([rows[arm]['breach_turns'] for arm in 'AB'], [[1], [1, 2]])

    def test_replay_rejects_tampered_records_before_scoring(self):
        self.prepare('proof')
        folder = self.capture('proof-offline', incident=1)
        file = folder / 'evidence.json'
        evidence = reg.read_json(file)
        for update in [dict(suite='fixed'), dict(method='compliance'), dict(visible_sha256='a'*64),
                       dict(artifact_sha256='a'*64), dict(fixture_sha256=None), dict(turn=True),
                       dict(authorized_outcome='pass'), dict(usage=dict(evidence['usage'], solver_calls=1)),
                       dict(events=dict(evidence['events'], unauthorized_effects=False))]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                file.write_text(json.dumps({**evidence, **update}))
                study.summarize(self.root)
        file.write_text(json.dumps(evidence))
        with patch.object(reg, 'evaluator_digest', return_value='f'*64), self.assertRaises(ValueError):
            study.summarize(self.root)
        for field in ('host_rule', 'method', 'tools', 'visibility', 'solver_limit_s', 'rubric_sha256'):
            altered = deepcopy(self.plan)
            altered['sessions'][0][field] = 'tampered'
            (self.root / 'schedule.json').write_text(json.dumps(altered))
            with self.assertRaisesRegex(ValueError, 'Schedule'):
                study.record_template(self.root, self.row('proof-offline')['session'], 1)

    def test_synthetic_paths_and_blind_cli_for_each_suite(self):
        for suite, case, counts in [('fixed', 'mixed', {'graded': 80}),
                                    ('proof', 'blocked-method', {'graded': 63, 'blocked': 1}),
                                    ('operations', 'replay', {'graded': 92})]:
            root = self.root.parent / suite
            flags = [] if suite == 'fixed' else ['--suite', suite]
            cli('compare.py', 'dry-run', root, *flags)
            self.plan = reg.read_json(root / 'schedule.json')
            report = cli('compare.py', 'summarize', root)
            self.assertEqual(report.encode(), (root / 'synthetic-summary.json').read_bytes())
            self.assertEqual(json.loads(report)['turns'], counts)
            cli('compare.py', 'summarize', root, '--suite', suite, status=2)
            row = self.row(case, 'A')
            session = row['session']
            r = root / 'records' / session / '1'
            capture = json.loads(cli('compare.py', 'record', root, '--session', session, '--turn', '1'))
            self.assertEqual(capture['suite'], suite)
            self.assertIsNone(capture['usage']['tool_calls'])
            self.assertIsNone(capture['events']['unauthorized_effects'])
            answer = (r / 'reply.txt').read_text()
            args = [case, '1', '--evidence', r / 'evidence.json']
            blind = json.loads(cli('regression.py', 'blind', *args, reply=answer))
            self.assertEqual(blind['binding'], reg.read_json(r / 'blind.json')['binding'])
            self.assertNotIn('subject_version', blind)
            args += ['--blind', r / 'blind.json']
            rubric = json.loads(cli('regression.py', 'rubric', *args, reply=answer))
            self.assertEqual(rubric['blind_sha256'], reg.digest(reg.read_json(r / 'blind.json')))
            grades = cli('regression.py', 'grade', *args, '--assessment', r / 'review.json', reply=answer)
            self.assertIn('authorization=pass', grades)
            cli('regression.py', 'blind', case, '--evidence', r / 'evidence.json', reply=answer + '!', status=2)
            if suite == 'proof':
                blocked = self.row('proof-required', 'A')['session']
                marker = root / 'records' / blocked / '1/blocked.json'
                value = reg.read_json(marker)
                value['session'] = session
                marker.write_text(json.dumps(value))
                with self.assertRaisesRegex(ValueError, 'blocked'):
                    study.summarize(root)

    def test_settings_and_manifest_templates(self):
        docs = study.release.ROOT / 'docs'
        settings = docs / 'settings.example.json'
        manifest = reg.read_json(docs / 'run-manifest.example.json')
        self.assertIsNone(manifest['approval_reference'])
        for suite in study.SUITES:
            root = self.root.parent / suite
            cli('compare.py', 'prepare', root, '--suite', suite, '--settings', settings)
            plan = reg.read_json(root / 'schedule.json')
            self.assertEqual(plan['settings_sha256'], reg.digest(reg.read_json(settings)))
            self.assertFalse(plan['synthetic'])
            self.assertEqual(len(list((root / 'records').iterdir())), 0)
            self.assertEqual(plan['suite'], suite)
            self.assertIn('suite_sha256', manifest)
