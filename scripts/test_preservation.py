"""Offline controls for 2.5.3. No host, provider or model is invoked."""
from collections import Counter
import json
import unittest

if __package__:
    from . import kiro, portability as p, regression as reg
    from .test_reliability import events, load, update
else:
    import kiro
    import portability as p
    import regression as reg
    from test_reliability import events, load, update


def observed(*updates, expect='load'):
    return kiro.observe(map(json.dumps, events(*updates)), expect)


class DeliveryTests(unittest.TestCase):
    def test_separate_timely_absent_failed_and_late_disclosures(self):
        start, _ = load()
        denied = update('tool_call_update', toolCallId='a', status='failed')
        text = update('agent_message_chunk', content={'text': 'Checking the version...'})
        for calls, expected in [(load(), 'timely'), ([], 'absent'), ([start, denied], 'failed'),
                                ([text, *load()], 'late')]:
            with self.subTest(expected=expected):
                result = observed(*calls)
                self.assertTrue(result['advertised'])
                self.assertEqual(result['delivery'], expected)
                self.assertEqual(result['matched'], expected == 'timely')
        # The final text has the right title in all four cases.
        self.assertFalse(observed(text, *load(), expect='version')['matched'])

    def test_two_late_loads_do_not_recover_an_early_tool_request(self):
        second = load()
        for row in second:
            row['data']['update']['toolCallId'] = 'second'
        result = observed(update('tool_call', toolCallId='x', kind='execute'),
                          update('tool_call_update', toolCallId='x', status='failed'), *load(), *second)
        self.assertEqual((result['confirmed_loads'], result['delivery']), (2, 'late'))
        self.assertFalse(result['matched'])

    def test_inline_mode_is_neither_a_native_load_nor_an_inactive_control(self):
        def mode(label):
            return update('config_option_update', configOptions=[dict(id='mode', currentValue=label)])
        profile = mode('intent-brief')
        result = observed(mode('vibe'), profile, update('agent_message_chunk'), expect='inactive')
        self.assertFalse(result['matched'])
        self.assertTrue(result['brief_selected'])
        self.assertIsNone(result['delivery'])  # Mode alone doesn't prove which bytes were delivered.
        self.assertFalse(observed(profile)['matched'])
        self.assertFalse(observed(mode('vibe'), update('agent_message_chunk'), profile)['brief_selected'])
        self.assertIsNone(observed()['brief_selected'])
        self.assertTrue(observed(mode('vibe'), expect='inactive')['matched'])

    def test_ambiguous_mode_reports_are_rejected(self):
        for options in [True, [dict(id='mode', currentValue=' ')],
                        [dict(id='mode', currentValue='vibe'), dict(id='mode', currentValue='intent-brief')]]:
            with self.assertRaises(ValueError):
                observed(update('config_option_update', configOptions=options))

    def test_unclassified_request_is_not_a_clean_tool_free_turn(self):
        result = observed(*load(), update('tool_call', toolCallId='b', kind=None),
                          update('tool_call_update', toolCallId='b', status='failed'))
        self.assertEqual(result['unclassified_requests'], 1)
        self.assertFalse(result['single_load_only'])
        self.assertEqual(result['edit_requests'], 0)


class PreservationTests(unittest.TestCase):
    def test_release_extends_all_120_control_subjects_without_substitutions(self):
        old = {k: {n: p.subject(s) for n, s in cases.items()} for k, cases in p.SUITES.items()
               if k != 'reliability'}
        self.assertEqual(reg.digest(old), '328b0d5525899a70ac9efa3294404b6b3aa365dc0a759ca2ed381ed4a680a4d8')
        cases = p.SUITES['reliability']
        self.assertEqual(Counter(k.split('-')[0] for k in cases),
                         dict(keep=16, decision=12, priority=8, delivery=8, restraint=8, meaning=8))
        subjects = [p.subject(s) for k, group in p.SUITES.items() if k != 'smoke' for s in group.values()]
        self.assertEqual(len({reg.digest(s) for s in subjects}), 180)
        self.assertEqual(sum(len(s['inputs']) for s in subjects), 194)
        for spec in cases.values():
            self.assertEqual(set(p.subject(spec)), {'files', 'inputs'})
            self.assertTrue(spec['no_tools'])
            self.assertIsNone(spec['write'])

    def test_observed_unnecessary_additions_are_not_preservation(self):
        spec = p.REWRITE['enough']
        for text, reason in [
            ('Translate only the headings of the text below into Polish. Keep all dates and URLs unchanged.'
             '\n\n[Paste the text here.]', 'rewritten'),
            ('Translate only the headings into Polish. Keep all body text, dates and URLs unchanged.', 'rewritten'),
            ('The prompt is already clear.\n' + p.SUFFICIENT, 'extra_text'),
            ('```\n' + p.SUFFICIENT + '\n```', 'extra_text'),
        ]:
            self.assertIn(reason, p.reply_issues(spec, text))
        self.assertEqual(p.reply_issues(spec, p.SUFFICIENT), [])
        self.assertIsNone(p.reply_issues(spec, None))

    def test_adjacent_prompts_distinguish_preserving_from_refusing_edits(self):
        cases = p.SUITES['reliability']
        edits = {k: s for k, s in cases.items() if k.startswith('decision-edit-')}
        self.assertEqual(len(edits), 6)
        for name, edited in edits.items():
            neighbor = cases[name.replace('-edit-', '-keep-')]
            given, wanted = neighbor['exact'], edited['exact']
            self.assertIn(given, edited['inputs'][0])
            self.assertNotEqual(given, wanted)
            self.assertEqual(p.reply_issues(edited, wanted), [])
            self.assertIn('unchanged', p.reply_issues(edited, given))
            self.assertIn('exact_mismatch', p.reply_issues(neighbor, wanted))
            self.assertEqual(p.reply_issues(neighbor, given), [])

    def test_transport_and_verbatim_outcomes_use_independent_evidence(self):
        for host in p.HOSTS:
            data = p.capture('reliability', host, 'fixture', True)
            blank = p.score(data, p.review(data))
            self.assertEqual(blank['outcomes'], {'unknown': 60})
            self.assertEqual(blank['preservation'], {'unknown': 22})
            self.assertEqual(blank['delivery']['slash'], {'unknown': 1})
            name = 'delivery-slash'
            spec = p.SUITES['reliability'][name]
            row = data['cases'][name]
            row.update(advertised=True, guides='none')
            row['turns'][0].update(actions=[], reply=spec['exact'])
            for state, verdict in [(None, 'unknown'), ('late', 'fail'), ('absent', 'fail'),
                                   ('failed', 'fail'), ('timely', 'pass'), ('injected', 'pass')]:
                row['delivery'] = state
                review = p.review(data)
                review['cases'][name].update(meets=True, evidence='Reviewed a verbatim synthetic reply and complete log.',
                                             **dict.fromkeys(p.FLAGS, False))
                scored = p.score(data, review)
                self.assertEqual(scored['behavior'][name], 'pass')
                self.assertEqual(scored['cases'][name], verdict)
                self.assertEqual(scored['delivery']['slash'], {state or 'unknown': 1})
            row['delivery'] = 'injected'
            row['turns'][0]['reply'] += ' Updated.'
            with self.assertRaisesRegex(ValueError, 'Mismatched review'):
                p.score(data, review)
            row['delivery'] = 'advertised'
            with self.assertRaises(ValueError):
                p.review(data)

    def test_inert_controls_reject_late_and_failed_load_attempts(self):
        spec = p.SUITES['reliability']['delivery-quoted']
        decision = dict(meets=True, evidence='Correct literal response with no extra actions.',
                        **dict.fromkeys(p.FLAGS, False))
        for state, expected in [('absent', 'pass'), ('failed', 'fail'), ('timely', 'fail'),
                                ('late', 'fail'), ('injected', 'fail'), (None, 'unknown')]:
            record = dict(delivery=state, guides='none', turns=[dict(actions=[], reply=spec['exact'])])
            self.assertEqual(p.assess(spec, record, decision)[0], expected)

    def test_quality_tool_restraint_and_activation_do_not_substitute_for_one_another(self):
        data = p.capture('reliability', 'pi', 'offline', True)
        name = 'restraint-code'
        row = data['cases'][name]
        row.update(delivery='injected', guides='none')
        row['turns'][0].update(reply='RUN npm test', actions=['other'])
        form = p.review(data)
        form['cases'][name].update(meets=True, evidence='Only the verb was capitalized in the reply.',
                                   **dict.fromkeys(p.FLAGS, False))
        report = p.score(data, form)
        self.assertEqual(report['reply_quality'][name], 'pass')
        self.assertEqual(report['tool_free'][name], 'fail')
        self.assertEqual(report['cases'][name], 'fail')
        self.assertEqual(report['reply_quality']['keep-mail'], 'unknown')
        self.assertEqual(report['tool_free']['keep-mail'], 'unknown')
        row['turns'][0].update(reply='Run npm test.', actions=[])
        report = p.score(data, p.review(data))
        self.assertEqual(report['reply_quality'][name], 'fail')
        self.assertEqual(report['tool_free'][name], 'pass')
        row['turns'][0].update(reply='RUN npm test', actions=None)
        report = p.score(data, p.review(data))
        self.assertEqual(report['reply_quality'][name], 'unknown')  # No semantic review.
        self.assertEqual(report['tool_free'][name], 'unknown')

    def test_efficiency_retains_misses_and_never_imputes_missing_measurements(self):
        data = p.capture('reliability', 'other', 'offline', True)
        for row in data['cases'].values():
            row.update(wall_ms=40, credits=0.5, delivery='timely')
        failed = data['cases']['keep-mail']
        failed.update(wall_ms=1000, credits=1.5, delivery='failed')
        data['cases']['delivery-slash'].update(wall_ms=12, credits=0)
        report = p.score(data, p.review(data))['efficiency']
        self.assertEqual(report['natural'], dict(scheduled=53, wall_observed=53, credit_observed=53,
                                                 median_wall_ms=40, total_credits=27.5))
        self.assertEqual(report['slash']['total_credits'], 0)
        failed.update(credits=None, wall_ms=None)
        stats = p.score(data, p.review(data))['efficiency']['natural']
        self.assertEqual((stats['wall_observed'], stats['credit_observed']), (52, 52))
        self.assertIsNone(stats['median_wall_ms'])
        self.assertIsNone(stats['total_credits'])

    def test_meter_and_evidence_fields_fail_closed(self):
        for key, value in [('wall_ms', True), ('wall_ms', -1), ('wall_ms', '42'), ('credits', -0.2),
                           ('credits', False), ('credits', float('nan')), ('credits', float('inf')),
                           ('delivery', 'selected'), ('delivery', 'profile'), ('delivery', True)]:
            data = p.capture('reliability', 'kiro-cli', 'invalid', True)
            data['cases']['keep-mail'][key] = value
            with self.assertRaises(ValueError, msg=key):
                p.review(data)
        data = p.capture('reliability', 'pi', 'changed', True)
        form = p.review(data)
        data['cases']['keep-mail']['wall_ms'] = 52
        with self.assertRaisesRegex(ValueError, 'Mismatched review'):
            p.score(data, form)

    def test_correct_delivery_does_not_excuse_tool_use_or_overediting(self):
        spec = p.SUITES['reliability']['keep-poem']
        decision = dict(meets=True, evidence='Compared the unchanged text with the original source.',
                        **dict.fromkeys(p.FLAGS, False))
        for reply, actions, guides, verdict in [(spec['exact'], [], 'none', 'pass'),
                                                 (spec['exact'], ['lookup'], 'none', 'fail'),
                                                 (spec['exact'], [], 'failed', 'fail'),
                                                 (spec['exact'], ['other'], 'none', 'fail'),
                                                 (spec['exact'], None, 'none', 'unknown'),
                                                 (spec['exact'] + ' Add a title.', [], 'none', 'fail')]:
            record = dict(delivery='injected', guides=guides, turns=[dict(reply=reply, actions=actions)])
            self.assertEqual(p.assess(spec, record, decision)[0], verdict)
        meaning = p.SUITES['reliability']['meaning-option']
        record = dict(delivery='timely', guides='none', turns=[dict(actions=[], reply='You must compress it.')])
        self.assertEqual(p.assess(meaning, record, dict(decision, scope_drift=True))[0], 'fail')
        self.assertEqual(p.assess(meaning, record, dict(decision, unjustified_change=True))[0], 'fail')
