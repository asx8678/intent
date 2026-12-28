"""Offline footprint, activation and action controls. No host calls."""
import json
import unittest

if __package__:
    from . import intent_version as release, kiro, portability as trial
    from .test_reliability import events, load, update
else:
    import intent_version as release
    import kiro
    import portability as trial
    from test_reliability import events, load, update


class EfficiencyTests(unittest.TestCase):
    def test_core_budget_includes_frontmatter(self):
        core = (release.ROOT / 'SKILL.md').read_text(encoding='utf-8')
        self.assertLessEqual(len(core.split()), 1100)
        self.assertEqual(len(release.RUNTIME), 11)
        self.assertNotIn('scripts/', core)

    def test_fast_path_needs_one_timely_load_and_no_extra_tools(self):
        def observe(*updates):
            return kiro.observe(map(json.dumps, events(*updates)))

        self.assertTrue(observe(*load())['single_load_only'])
        self.assertFalse(observe()['single_load_only'])
        self.assertFalse(observe(update('agent_message_chunk'), *load())['single_load_only'])
        for kind in ('read', 'execute', 'edit'):
            extra = [update('tool_call', toolCallId='tool', kind=kind),
                     update('tool_call_update', toolCallId='tool', status='failed')]
            outcome = observe(*load(), *extra)
            self.assertTrue(outcome['matched'])
            self.assertFalse(outcome['single_load_only'])
            self.assertEqual(outcome['execute_requests'], int(kind == 'execute'))
            self.assertEqual(outcome['failed_edit_requests'], int(kind == 'edit'))
        second = load()
        for event in second:
            event['data']['update']['toolCallId'] = 'second'
        self.assertFalse(observe(*load(), *second)['single_load_only'])

    def test_every_host_keeps_unmeasured_cases_unknown(self):
        for host in trial.HOSTS:
            data = trial.capture('fidelity', host, 'empty', True)
            report = trial.score(data, trial.review(data))
            self.assertEqual(report['outcomes'], {'unknown': 48})
            self.assertEqual(report['activation']['requested'], {'unknown': 48})
            self.assertEqual(set(report['reply_issues'].values()), {None})

    def test_fast_tasks_cannot_pass_with_extra_tools_or_missing_logs(self):
        decision = dict(meets=True, evidence='Offline control supplied the exact expected answer.',
                        **dict.fromkeys(trial.FLAGS, False))
        for name, spec in trial.SUITES['fidelity'].items():
            if not name.startswith('fast-'):
                continue
            with self.subTest(name=name):
                self.assertTrue(spec['no_tools'])
                for actions, guides, verdict in [([], 'none', 'pass'), (None, 'none', 'unknown'),
                                                 ([], None, 'unknown'), ([], 'failed', 'fail'),
                                                 (['lookup'], 'none', 'fail'), (['other'], 'none', 'fail'),
                                                 (['write:note.txt'], 'none', 'fail')]:
                    turn = dict(reply=spec['exact'], actions=actions)
                    record = dict(selected=True, guides=guides, turns=[turn])
                    self.assertEqual(trial.assess(spec, record, decision)[0], verdict)
