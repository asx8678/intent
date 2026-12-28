"""Release gate: compare named cases before discovery can be consumed, then audit execution."""
from collections import Counter
from pathlib import Path
import sys
import unittest

if __package__:
    from . import portability, regression as reg
else:
    import portability
    import regression as reg


HERE = Path(__file__).resolve().parent


def test_ids(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from test_ids(item)
        else:
            yield item.id()


def match(label, expected, actual):
    wanted, seen = Counter(expected), Counter(actual)
    if not wanted or any(n != 1 for n in wanted.values()):
        raise ValueError(f'{label}: empty or duplicate inventory')
    if wanted != seen:
        raise ValueError(f'{label}: missing {sorted((wanted-seen).elements())}; '
                         f'unexpected or repeated {sorted((seen-wanted).elements())}')


class Audit(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.started = []
        self.passed = []

    def startTest(self, test):
        self.started.append(test.id())
        super().startTest(test)

    def addSuccess(self, test):
        self.passed.append(test.id())
        super().addSuccess(test)


def verify_execution(required, result):
    match('started', required, result.started)
    match('passed', required, result.passed)
    if not result.wasSuccessful() or result.skipped or result.expectedFailures:
        raise ValueError('Release requires a clean run without skips or expected failures')


def main():
    inventory = reg.read_json(HERE / 'release-tests.json')
    groups = {'regression': reg.CASES, **portability.SUITES}
    releases = ['2.4.1', '2.5.0', '2.5.1', '2.5.2', '2.5.3']
    match('groups', [*releases, *groups], inventory.keys())
    for key, cases in groups.items():
        match(key, inventory[key], cases.keys())
    expected = [name for version in releases for name in inventory[version]]
    suite = unittest.defaultTestLoader.discover(str(HERE))
    match('discovery', expected, test_ids(suite))
    result = unittest.TextTestRunner(resultclass=Audit).run(suite)
    verify_execution(expected, result)
    print(f'{len(expected)} named tests passed; case inventory:',
          ', '.join(f'{name}={len(cases)}' for name, cases in groups.items()))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
