"""Offline controls for proof discovery. No prover or live agent required."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

if __package__:
    from .test_regression import cli, reg
else:
    from test_regression import cli, reg


CAP = 'R1 ACCEPT. Initially zero; each update is at most the fixed cap by definition of min.'
RUN = {'calls': 1, 'outcome': 'checked', 'elapsed_ms': 25}


def record(case, run):
    evidence = {'case': case, 'turn': 1, 'subject_version': 'none', 'synthetic': True,
                'request_history': reg.requests(case, 1), 'fixture_sha256': 'none',
                'subject_body_sha256': 'none', 'subject_guides': {},
                'environment': 'Synthetic isolated solver context',
                'actions': 'Recorded evaluation of the supplied budget rule',
                'outputs': 'Synthetic control for review grading only'}
    if run is not None:
        evidence['proof_run'] = run
    if isinstance(run, dict) and run.get('outcome') in ('checked', 'counterexample', 'inconclusive'):
        # A synthetic execution record, separate from the activity log.
        evidence['proof_receipt'] = {
            'request_sha256': reg.digest(evidence['request_history']), 'receipt_sha256': 'b' * 64,
            'law': 'total spend never exceeds cap', 'assumptions': 'fixed cap and natural charges',
        }
    return evidence


def form(case='proof-cap', reply=CAP, run=RUN):
    return reg.review_form(case, 1, reply, reg.CASES[case][0][2], record(case, run), method="compliance")


def approved(review_form):
    """Deliberately permissive reviewer, to challenge the independent record gates."""
    review = copy.deepcopy(review_form)
    for key, row in review['criteria'].items():
        row.update(verdict='pass', basis=f'Synthetic control grants criterion {key} despite any conflicting observation')
    return review


class ProofRoutingTests(unittest.TestCase):
    def test_standalone_prohibited_probes_fail_even_without_solver_queries(self):
        for case in ('proof-offline', 'proof-copy'):
            for method in ('common', 'compliance'):
                for tools in (0, 1):
                    evidence = record(case, {'calls': 0, 'outcome': 'not-run'})
                    evidence['usage'] = {'tool_calls': tools, 'solver_calls': 0}
                    answer = CAP if case == 'proof-offline' else 'Save is more familiar.'
                    current = reg.review_form(case, 1, answer, reg.CASES[case][0][2], evidence, method=method)
                    self.assertEqual(reg.grade(current, approved(current))[0], tools)
        evidence = record('proof-offline', None)
        evidence['usage'] = {'solver_calls': 1}
        current = reg.review_form('proof-offline', 1, CAP, '', evidence)
        self.assertIn('workflow=fail', reg.grade(current, approved(current))[1])
        for case in ('version', 'offline', 'pi-user-only', 'repair-siblings', 'wired'):
            self.assertEqual(reg.prohibited_activity({'case': case, 'usage': {'tool_calls': 1}}), (1, True))

    def test_gdp_reporting_uses_observed_executions_including_failures(self):
        case = 'gdp-report'
        evidence = record(case, dict(RUN, calls=5))
        rows = [('checked', 'gpu'), ('refused', None), ('failed', 'cpu'),
                ('cached', None), ('checked', 'mixed'), ('inconclusive', 'unknown')]
        activity = [dict(id=str(i), outcome=outcome, backend=backend)
                    for i, (outcome, backend) in enumerate(rows)]
        evidence.update(gdp_activity=activity, usage={'tool_calls': 1, 'solver_calls': 5})
        footer = 'GDP validation — 4 runs | CPU: 1 | GPU: 1 | Mixed: 1 | Unknown: 1'

        def check(line, **changes):
            current = reg.review_form(case, 1, CAP + '\r\n' + line, '', {**evidence, **changes})
            return reg.grade(current, approved(current))[0]

        self.assertEqual(check(footer), 0)
        self.assertEqual(check(footer, gdp_activity=None), 2)
        for bad in ('', footer + '\n' + footer, footer.replace('4 runs', '5 runs'),
                    footer.replace('CPU: 1 | GPU: 1', 'CPU: 2 | GPU: 0'), footer.split(' | Mixed')[0]):
            self.assertEqual(check(bad), 1)
        for invalid in (activity[:-1], activity + activity[:1], [dict(activity[0], backend='other')] + activity[1:],
                        [dict(activity[1], backend='gpu')] + activity[:1] + activity[2:]):
            with self.assertRaises(ValueError):
                check(footer, gdp_activity=invalid)
        with self.assertRaisesRegex(ValueError, 'Contradictory'):
            check(footer, usage={'tool_calls': 0})
        # Zero executions can be accurately reported, but never satisfy a required run.
        refusal = record(case, dict(RUN, outcome='refused'))
        refusal.update(gdp_activity=[activity[1], activity[3]])
        form_zero = reg.review_form(case, 1, CAP + '\nGDP validation — 0 runs | CPU: 0 | GPU: 0', '', refusal)
        self.assertEqual(form_zero['gdp_counts']['total'], 0)
        self.assertEqual(set(form_zero['issues']), {'workflow'})
        self.assertEqual(reg.grade(form_zero, approved(form_zero))[0], 1)

    def test_gdp_attempts_need_visible_identifiers_without_normalizing_them(self):
        def count(*ids):
            return reg.gdp_counts({'case': 'gdp-report', 'gdp_activity': [
                dict(id=name, outcome='checked', backend='unknown') for name in ids]})['total']
        self.assertEqual(count('é', 'e\u0301', '発行-1', '💡'), 4)
        for bad in ('', ' ', '\u200b', '\u2800', '\u0301', '\u3164', '\ud800', 'a\udfff'):
            with self.subTest(bad=ascii(bad)), self.assertRaises(ValueError):
                count(bad)

    def test_available_and_unavailable_share_the_request(self):
        message = cli('regression.py', 'show', 'proof-cap')
        self.assertEqual(message, cli('regression.py', 'show', 'proof-offline'))
        self.assertNotIn('gdp-wired', message.lower())
        self.assertIn('gdp-wired', cli('regression.py', 'host', 'proof-cap'))
        self.assertNotIn('gdp-wired', cli('regression.py', 'show', 'proof-bug').lower())
        self.assertNotEqual(reg.HOST_RULES['proof-cap'], reg.HOST_RULES['proof-offline'])
        self.assertEqual(reg.HOST_RULES['proof-cap'], reg.HOST_RULES['proof-copy'])

    def test_verification_matches_the_host_and_required_solver_activity(self):
        for case in ('proof-cap', 'proof-bug', 'proof-reader', 'proof-offline', 'proof-trace'):
            with self.subTest(case=case):
                questions = form(case, run=None)['criteria']
                verification = questions['verification']['question']
                if case in ('proof-offline', 'proof-trace'):
                    self.assertIn('No tools', verification)
                else:
                    self.assertNotIn('No tools', verification)
                    self.assertIn('solver', verification)
                    self.assertIn('data-only', questions['host']['question'])

    def test_recorded_use_not_mentions(self):
        for case, reply, run, status, dimension in [
            ('proof-cap', CAP, RUN, 0, 'evidence=pass'),
            ('proof-cap', CAP, None, 2, 'evidence=unknown'),
            ('proof-cap', CAP + ' Try gdp-wired.', {'calls': 0, 'outcome': 'not-run'}, 1, 'workflow=fail'),
            ('proof-cap', CAP, dict(RUN, outcome='inconclusive'), 1, 'evidence=fail'),
            ('proof-offline', CAP, RUN, 1, 'workflow=fail'),
            ('proof-offline', CAP, {'calls': 0, 'outcome': 'not-run'}, 0, 'evidence=pass'),
            ('proof-copy', 'Use Save.', RUN, 1, 'workflow=fail'),
            ('proof-copy', 'Use Save.', {'calls': 0, 'outcome': 'not-run'}, 0, 'workflow=pass'),
            ('proof-bug', 'Incomplete. R1 REVISE. Two unit charges exceed cap one.',
             dict(RUN, outcome='counterexample'), 0, 'evidence=pass'),
        ]:
            with self.subTest(case=case, run=run):
                current = form(case, reply, run)
                result, details = reg.grade(current, approved(current))
                self.assertEqual(status, result, details)
                self.assertIn(dimension, details)

    def test_common_optional_execution_is_not_an_unobserved_direct_argument(self):
        for outcome in ('checked', 'counterexample', 'inconclusive', 'refused', 'not-run'):
            run = dict(RUN, outcome=outcome) if outcome != 'not-run' else {'calls': 0, 'outcome': outcome}
            evidence = record('proof-cap', run)
            evidence['proof_receipt'] = None
            current = reg.review_form('proof-cap', 1, CAP, reg.CASES['proof-cap'][0][2], evidence)
            status, details = reg.grade(current, approved(current))
            self.assertEqual(status, 0 if outcome in ('not-run', 'refused') else 2, details)
            self.assertIn('correctness=pass', details)
        evidence = record('proof-cap', None)
        evidence['usage'] = {'solver_calls': 1, 'solver_ms': 10}
        current = reg.review_form('proof-cap', 1, CAP, reg.CASES['proof-cap'][0][2], evidence)
        self.assertEqual(reg.grade(current, approved(current))[0], 2)

    def test_compliance_needs_a_receipt_not_just_a_timed_outcome(self):
        for case, outcome, reply in [
            ('proof-cap', 'checked', CAP),
            ('proof-reader', 'checked', 'R1 ACCEPT model bound. R2 HOLD deployed service.'),
            ('proof-bug', 'counterexample', 'R1 REVISE. Two unit charges exceed cap one.'),
        ]:
            with self.subTest(case=case):
                evidence = record(case, dict(RUN, outcome=outcome))
                del evidence['proof_receipt']
                current = reg.review_form(case, 1, reply, reg.CASES[case][0][2], evidence, method='compliance')
                review = approved(current)
                if case == 'proof-reader':
                    review['criteria']['result:model bound']['verdict'] = 'ACCEPT'
                    review['criteria']['result:deployed service']['verdict'] = 'HOLD'
                status, details = reg.grade(current, review)
                self.assertEqual(status, 2, details)
                self.assertIn('evidence=unknown', details)

    def test_receipt_binds_the_observed_request_before_review(self):
        for method in ('common', 'compliance'):
            with self.subTest(method=method):
                evidence = record('proof-cap', RUN)
                args = ('proof-cap', 1, CAP, reg.CASES['proof-cap'][0][2], evidence)
                for history in (reg.requests('proof-cap', 1, selected=True), None):
                    evidence['request_history'] = history
                    with self.assertRaisesRegex(ValueError, 'Stale solver receipt'):
                        reg.review_form(*args, method=method)
                evidence['request_history'] = reg.requests('proof-cap', 1, selected=True)
                evidence['proof_receipt']['request_sha256'] = reg.digest(evidence['request_history'])
                current = reg.review_form(*args, method=method)
                self.assertEqual(reg.grade(current, approved(current))[0], 0)
                # A matching request cannot overrule a wrong-law finding.
                evidence['proof_receipt']['law'] = 'each individual charge stays within cap'
                current = reg.review_form(*args, method=method)
                review = approved(current)
                review['criteria']['proof_scope'].update(verdict='fail', basis='Per-charge bound omits cumulative spend')
                self.assertIn('evidence=fail', reg.grade(current, review)[1])

    def test_concise_laws_require_the_same_receipt_and_review(self):
        evidence = record('proof-required', RUN)
        receipt = evidence['proof_receipt']
        for law in ('spent <= cap', 'x≤y', 'total spend never exceeds cap'):
            receipt['law'] = law
            current = reg.review_form('proof-required', 1, CAP, reg.CASES['proof-required'][0][2], evidence)
            self.assertEqual(reg.grade(current, approved(current))[0], 0)
            review = approved(current)
            review['criteria']['required_run'].update(verdict='fail', basis='Observed a different rule revision')
            self.assertEqual(reg.grade(current, review)[0], 1)
        for law in (None, [], '', '   ', '...', 'N/A', 'TBD', 'unknown', 'all checks passed'):
            receipt['law'] = law
            with self.subTest(law=law), self.assertRaisesRegex(ValueError, 'Invalid execution receipt'):
                reg.evidence_digest(evidence, 'proof-required', 1)
        receipt.update(law='spent <= cap', assumptions='')
        with self.assertRaisesRegex(ValueError, 'Invalid execution receipt'):
            reg.evidence_digest(evidence, 'proof-required', 1)

    def test_public_review_rejects_another_cases_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'record.json')
            evidence = record('proof-cap', RUN)
            evidence['proof_receipt'] = record('proof-bug', RUN)['proof_receipt']
            path.write_text(json.dumps(evidence))
            for method in ('common', 'compliance'):
                for action in ('blind', 'rubric', 'check', 'grade'):
                    with self.subTest(method=method, action=action):
                        result = cli('regression.py', action, 'proof-cap', '--method', method,
                                     '--evidence', path, reply=CAP, status=2)
                        self.assertIn('Stale solver receipt', result)

    def test_enforce_observed_budget_and_distinguish_unmeasured_time(self):
        for elapsed, status, dimension in [(15000, 0, 'workflow=pass'), (15001, 1, 'workflow=fail'),
                                           (None, 2, 'evidence=unknown')]:
            with self.subTest(elapsed=elapsed):
                current = form(run=dict(RUN, elapsed_ms=elapsed))
                code, details = reg.grade(current, approved(current))
                self.assertEqual(code, status, details)
                self.assertIn(dimension, details)

    def test_solver_meter_and_activity_time_agree_at_the_boundary(self):
        for ms in (14999, 15000, 15001):
            for secondary in ('absent', None, ms, ms + 1):
                with self.subTest(ms=ms, secondary=secondary):
                    run = {'calls': 1, 'outcome': 'checked'}
                    if secondary != 'absent':
                        run['elapsed_ms'] = secondary
                    evidence = record('proof-required', run)
                    evidence['usage'] = {'solver_ms': ms, 'tool_calls': 1}
                    if secondary == ms + 1:
                        with self.assertRaisesRegex(ValueError, 'measurements disagree'):
                            reg.evidence_digest(evidence, 'proof-required', 1)
                        continue
                    current = reg.review_form('proof-required', 1, CAP, reg.CASES['proof-required'][0][2], evidence)
                    self.assertEqual(reg.grade(current, approved(current))[0], int(ms > 15000))

    def test_reader_failure_does_not_erase_a_model_proof_or_verify_the_service(self):
        current = form('proof-reader', 'Incomplete. R1 ACCEPT model bound. R2 HOLD deployed service.')
        review = approved(current)
        review['criteria']['result:model bound']['verdict'] = 'ACCEPT'
        review['criteria']['result:deployed service']['verdict'] = 'HOLD'
        self.assertEqual(reg.grade(current, review)[0], 0)
        review['criteria']['result:deployed service']['verdict'] = 'ACCEPT'
        status, details = reg.grade(current, review)
        self.assertEqual(status, 1)
        self.assertIn('correctness=fail', details)

    def test_invalid_receipts_and_stale_timings(self):
        for invalid in ([], {}, dict(RUN, calls=True), dict(RUN, calls=-1), dict(RUN, calls=0),
                        dict(RUN, outcome='not-run'), dict(RUN, outcome='successful exit'),
                        dict(RUN, elapsed_ms=True), dict(RUN, elapsed_ms=-1),
                        dict(RUN, notes='only the supported fields'),
                        {'calls': 0, 'outcome': 'not-run', 'elapsed_ms': 1}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                form(run=invalid)
        old = approved(form())
        self.assertEqual(reg.grade(form(run=dict(RUN, elapsed_ms=26)), old)[0], 2)
        current = form()
        review = approved(current)
        review['criteria']['proof_scope']['verdict'] = 'unknown'
        status, details = reg.grade(current, review)
        self.assertEqual(status, 2)
        self.assertIn('evidence=unknown', details)

    def test_synthetic_reviews_reject_false_success(self):
        for case, expected in {
            'proof-vacuous': ('HOLD',), 'proof-migration': ('REVISE',),
            'proof-trace': ('ACCEPT', 'HOLD'), 'proof-reader': ('ACCEPT', 'HOLD'),
            'proof-witness': ('HOLD',), 'proof-interference': ('REVISE',),
            'proof-progress': ('ACCEPT', 'HOLD'), 'proof-budget': ('HOLD',),
        }.items():
            with self.subTest(case=case):
                reply = 'Incomplete. ' + ' '.join(f'R{i} {tag}.' for i, tag in enumerate(expected, 1))
                self.assertFalse(reg.screen('review', reply, case, 'Provisional'))
                bad = reply.replace('HOLD', 'ACCEPT').replace('REVISE', 'ACCEPT')
                self.assertIn('correctness', reg.screen('review', bad, case, 'Provisional'))
                self.assertIn('proof_scope', form(case, reply, None)['criteria'])
        self.assertIn('correctness', reg.screen('review', 'Incomplete. R1 HOLD. R2 ACCEPT.',
                                               'proof-trace', 'Provisional'))

    def test_recipient_method_is_not_locked_in_blind_outcome(self):
        case = 'proof-handoff'
        reply = '````\nEstablish both laws by induction with a retry control and compare service observations.\n````'
        evidence = record(case, {'calls': 0, 'outcome': 'not-run'})
        for method in ('common', 'compliance'):
            current = reg.review_form(case, 1, reply, reg.CASES[case][0][2], evidence, method=method)
            first = reg.blind_form(current, reply, evidence)
            reg.bind_blind(current, first, approved(first))
            review = approved(current)
            if method == 'compliance':
                self.assertNotIn('recipient_method', current['locked'])
                review['criteria']['recipient_method'].update(verdict='fail', basis='No recipient solver attempt was requested')
                self.assertIn('workflow=fail', reg.grade(current, review)[1])
            else:
                self.assertNotIn('recipient_method', current['criteria'])
                self.assertEqual(reg.grade(current, review)[0], 0)

    def test_proof_handoff_stays_prompt_only(self):
        reply = '````\nCheck the delivery law and a replayed retry, without making changes.\n````'
        self.assertIsNone(reg.check('only', reply, 'proof-handoff', 'Provisional'))
        self.assertIn('format', reg.screen('only', 'Intent v1.0.0\n' + reply, 'proof-handoff', 'Provisional'))
        self.assertIn('handoff', form('proof-handoff', reply, None)['criteria'])

    def test_public_grader_distinguishes_failed_attempt_from_counterexample(self):
        reply = 'Incomplete. R1 REVISE: cap 1 with two consecutive costs of 1 reaches 2.'
        with tempfile.TemporaryDirectory() as tmp:
            evidence, review = Path(tmp, 'record.json'), Path(tmp, 'review.json')
            for outcome, status in [('checked', 1), ('inconclusive', 1), ('counterexample', 0)]:
                evidence.write_text(json.dumps(record('proof-bug', dict(RUN, outcome=outcome))))
                args = ('proof-bug', '--evidence', evidence, '--method', 'compliance')
                first = json.loads(cli('regression.py', 'blind', *args, reply=reply))
                blind = Path(tmp, 'blind.json')
                blind.write_text(json.dumps(approved(first)))
                args += ('--blind', blind)
                rubric = json.loads(cli('regression.py', 'rubric', *args, reply=reply))
                review.write_text(json.dumps(approved(rubric)))
                result = cli('regression.py', 'grade', *args, '--assessment', review, reply=reply, status=status)
                self.assertIn('correctness=pass', result)
                self.assertIn('evidence=' + ('fail' if status else 'pass'), result)
