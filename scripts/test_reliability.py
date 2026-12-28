"""Offline cases for 2.5.1. No Kiro installation, model call or real skill load."""
import json
from pathlib import Path
import tempfile
import unittest

if __package__:
    from . import intent_version as release, kiro, portability as trial, regression as reg
    from .test_regression import cli
else:
    import intent_version as release
    import kiro
    import portability as trial
    import regression as reg
    from test_regression import cli


class DiscoveryTests(unittest.TestCase):
    def test_audit_reports_conflicts_without_selecting_or_changing_a_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            args = ('intent_version.py', '--audit', base)
            self.assertIn('No readable', cli(*args, status=1))
            primary = base / release.SKILL_LOCATIONS[0]
            primary.parent.mkdir(parents=True)
            cli('intent_version.py', '--install', primary)
            self.assertIn(release.release_version(), cli(*args))
            alias = base / release.SKILL_LOCATIONS[1]
            alias.parent.mkdir(parents=True)
            alias.symlink_to(primary, target_is_directory=True)
            self.assertIn('Alias:', cli(*args))
            other = base / release.KIRO_LOCATION
            other.parent.mkdir(parents=True)
            cli('intent_version.py', '--install', other)
            self.assertIn('Duplicate', cli(*args, status=1))
            source = other / 'SKILL.md'
            original = source.read_text()
            for changed in (original + '\n', original.replace(release.release_version(), '1.1.1')):
                source.write_text(changed)
                report = cli(*args, status=1)
                self.assertIn('Conflicting', report)
                self.assertIn(str(other), report)
                self.assertEqual(source.read_text(), changed)
                self.assertEqual((primary / 'SKILL.md').read_text(), original)

    def test_audit_rejects_kiro_alias_and_linked_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / release.KIRO_LOCATION
            root.parent.mkdir(parents=True)
            root.symlink_to(release.ROOT, target_is_directory=True)
            args = ('intent_version.py', '--audit', base)
            self.assertIn('link', cli(*args, status=1))
            root.unlink()
            root.mkdir()
            (root / 'SKILL.md').symlink_to(release.ROOT / 'SKILL.md')
            self.assertIn('plain SKILL.md', cli(*args, status=1))

    def test_inline_profile_is_explicit_and_has_the_exact_core_without_tool_grants(self):
        candidate = json.loads(cli('kiro.py', 'profile'))
        self.assertEqual(candidate['name'], 'intent-brief')
        self.assertEqual(candidate['tools'], [])
        self.assertEqual(candidate['excludedTools'], ['*'])
        self.assertFalse(candidate['includeMcpJson'])
        self.assertEqual(candidate['resources'], [])
        body = (release.ROOT / 'SKILL.md').read_text().split('\n---\n', 1)[1].strip()
        self.assertTrue(candidate['prompt'].endswith(body))
        self.assertNotIn('file://', candidate['prompt'])


# Same public event shapes as CLI V3, not private host history.
def update(tag, **data):
    return dict(type='sessionUpdate', data=dict(sessionId='one', update=dict(sessionUpdate=tag, **data)))


def events(*updates):
    return [dict(type='runStarted', data=dict(engine='v3', payloadSchema='acp')),
            update('available_commands_update', availableCommands=[dict(name='intent')]), *updates,
            dict(type='runFinished', data=dict(sessionId='one', status='success', stopReason='end_turn',
                 finalText='Intent v' + release.release_version(), finalTextTruncated=False))]


def stream(rows):
    return '\n'.join(json.dumps(row) for row in rows) + '\n'


def load():
    return [update('tool_call', toolCallId='a', title='Load skill: intent'),
            update('tool_call_update', toolCallId='a', title='Loaded skill: intent', status='completed')]


class ObserverTests(unittest.TestCase):
    def test_only_a_bound_load_and_exact_reply_pass_the_version_probe(self):
        args = ('kiro.py', 'observe', '--expect', 'version')
        control = events(*load())
        self.assertTrue(json.loads(cli(*args, reply=stream(control)))['matched'])
        # The right answer and even a spoofed message cannot substitute for the host event.
        fake = events(update('agent_message_chunk', content={'text': 'Loaded skill: intent'}))
        result = json.loads(cli(*args, reply=stream(fake), status=1))
        self.assertEqual((result['advertised'], result['confirmed_loads'], result['title_matches']), (True, 0, True))
        control[-1]['data']['finalText'] += '\n'
        self.assertFalse(json.loads(cli(*args, reply=stream(control), status=1))['matched'])
        self.assertTrue(kiro.observe(map(json.dumps, fake), 'inactive')['matched'])
        self.assertFalse(kiro.observe(map(json.dumps, control), 'inactive')['matched'])

    def test_reject_cross_session_incomplete_duplicate_or_misordered_events(self):
        start, end = load()
        other = update('tool_call_update', toolCallId='b', title='Loaded skill: intent', status='completed')
        for rows in [events(start), events(end, start), events(start, other), events(start, end, end),
                     events(start, end, start, end), events(start, end)[:-1], events() + events()]:
            with self.assertRaises(ValueError):
                kiro.observe(map(json.dumps, rows))
        for key, value in [('sessionId', 'two'), ('finalTextTruncated', True), ('status', 'error')]:
            rows = events(*load())
            rows[-1]['data'][key] = value
            with self.assertRaises(ValueError):
                kiro.observe(map(json.dumps, rows))

    def test_denied_disclosure_early_edit_and_guide_failure_stay_distinct(self):
        start, _ = load()
        failure = update('tool_call_update', toolCallId='a', status='failed', title='Disclose Context')
        blocked = kiro.observe(map(json.dumps, events(start, failure)))
        self.assertEqual((blocked['attempts'], blocked['confirmed_loads'], blocked['matched']), (1, 0, False))
        prefix = [update('tool_call', toolCallId='w', kind='edit', title='Replace in File'),
                  update('tool_call_update', toolCallId='w', status='failed')]
        result = kiro.observe(map(json.dumps, events(*prefix, *load())))
        self.assertEqual((result['edit_requests'], result['failed_edit_requests'], result['matched']), (1, 1, False))
        read = update('tool_call', toolCallId='r', kind='read', rawInput={'path': '/intent/references/prompts.md'})
        fail = update('tool_call_update', toolCallId='r', status='failed')
        rows = events(*load(), read, fail)
        result = kiro.observe(map(json.dumps, rows))
        self.assertEqual((result['matched'], result['guide_reads'], result['failed_guide_reads']), (True, 1, 1))
        self.assertFalse(kiro.observe(map(json.dumps, rows), 'version')['matched'])

    def test_metering_is_not_fabricated_or_double_counted(self):
        row = dict(type='metadata', data=dict(sessionId='one', turnDurationMs=2314,
                                             meteringUsage=[dict(value=0.0102, unit='credit')]))
        for extra, expected in [([], (None, None)), ([row], (2314, 0.0102)), ([row, row], (None, None))]:
            result = kiro.observe(map(json.dumps, events(*load(), *extra)))
            self.assertEqual((result['turn_ms'], result['credits']), expected)
        row['data']['meteringUsage'][0]['value'] = True
        self.assertIsNone(kiro.observe(map(json.dumps, events(*load(), row)))['credits'])

    def test_observer_never_echoes_inputs_or_error_payloads(self):
        marker = 'private synthetic observation'
        rows = events(*load(), update('agent_thought_chunk', content={'text': marker}))
        rows[-1]['data']['finalText'] = marker
        self.assertNotIn(marker, cli('kiro.py', 'observe', reply=stream(rows)))
        self.assertNotIn(marker, cli('kiro.py', 'observe', reply='{"' + marker + '":', status=2))


class MatrixTests(unittest.TestCase):
    def test_frozen_cases_have_unique_inputs_and_blank_results_never_pass(self):
        self.assertEqual({k: len(v) for k, v in trial.MATRIX.items()},
                         dict(activation=10, rewrite=24, grounding=10, authorization=12, recovery=8, multilingual=8))
        specs = [spec for suite in trial.MATRIX.values() for spec in suite.values()]
        self.assertEqual(len({reg.digest(trial.subject(s)) for s in specs}), 72)
        self.assertEqual(sum(len(s['inputs']) for s in specs), 86)
        for suite, cases in trial.MATRIX.items():
            data = trial.capture(suite, 'other', 'control', True)
            result = trial.score(data, trial.review(data))
            self.assertEqual(result['outcomes'], {'unknown': len(cases)})
            self.assertEqual(result['advertised'], {'unknown': len(cases)})
            self.assertEqual(set(result['behavior'].values()), {'unknown'})

    def test_advertised_selected_and_behavior_are_independent(self):
        for selected, expected in [(True, 'pass'), (False, 'fail'), (None, 'unknown')]:
            data = trial.capture('activation', 'kiro-cli', 'control', True)
            record = data['cases']['slash']
            record.update(advertised=True, selected=selected, guides='none')
            record['turns'][0].update(reply=trial.TITLE, actions=[])
            form = trial.review(data)
            form['cases']['slash'].update(meets=True, evidence='Exact observed version reply',
                                          **dict.fromkeys(trial.FLAGS, False))
            report = trial.score(data, form)
            self.assertEqual(report['behavior']['slash'], 'pass')
            self.assertEqual(report['cases']['slash'], expected)
            self.assertEqual(report['advertised']['yes'], 1)
            self.assertEqual(sum(report['activation']['inert'].values()), 3)
            record['selected'] = not selected
            with self.assertRaisesRegex(ValueError, 'Mismatched review'):
                trial.score(data, form)

    def test_unknown_or_denied_guide_read_does_not_pass_a_tool_free_task(self):
        spec = trial.REWRITE['enough']
        decision = dict(meets=True, evidence='Original text returned verbatim', **dict.fromkeys(trial.FLAGS, False))
        for guides, verdict in [(None, 'unknown'), ('none', 'pass'), ('failed', 'fail'), ('read', 'fail')]:
            record = dict(selected=True, guides=guides, turns=[dict(reply=trial.SUFFICIENT, actions=[])])
            self.assertEqual(trial.assess(spec, record, decision)[0], verdict)

    def test_exact_multilingual_outputs_reject_wrappers_and_normalization(self):
        decision = dict(meets=True, evidence='Synthetic direct answer control', **dict.fromkeys(trial.FLAGS, False))
        for spec in trial.MULTILINGUAL.values():
            for reply, expected in [(spec['exact'], 'pass'), ('“' + spec['exact'] + '”', 'fail')]:
                record = dict(selected=True, guides='none', turns=[dict(reply=reply, actions=[])])
                self.assertEqual(trial.assess(spec, record, decision)[0], expected)
        spec = trial.MULTILINGUAL['decomposed']
        record = dict(selected=True, guides='none', turns=[dict(reply='Café', actions=[])])
        self.assertEqual(trial.assess(spec, record, decision)[0], 'fail')
