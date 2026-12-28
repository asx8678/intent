"""Release, host permission and supplemental replay controls (no live model)."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import zipfile
from unittest import mock

if __package__:
    from . import baseline, intent_version as release
    from .test_regression import HERE, cli, reg
else:
    import baseline
    import intent_version as release
    from test_regression import HERE, cli, reg


CURRENT_VERSION = '2.5.4'


class VersionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.installed = self.root / 'intent'
        self.args = ('intent_version.py', '--installed', self.installed)

    def install(self):
        cli('intent_version.py', '--install', self.installed)

    def test_fresh_runtime_and_identity(self):
        self.assertIn('missing', cli(*self.args, status=1))
        self.install()
        report = cli(*self.args)
        self.assertIn(f'Repository: {CURRENT_VERSION}\n', report)
        self.assertIn(f'Installed: {CURRENT_VERSION}\n', report)
        self.assertIn('Up to date', report)
        self.assertIn('Identical', report)
        self.assertIn(reg.package_digest(), report)
        files = {p.relative_to(self.installed).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in self.installed.rglob('*') if p.is_file()}
        self.assertEqual(files.keys(), {
            'SKILL.md', 'agents/openai.yaml', 'assets/icon.svg',
            'references/handoff.md', 'references/verification.md', 'references/consequential-work.md',
            'references/prompts.md', 'references/ground-truth.md',
            'references/formal-verification.md', 'references/adapters/gdp-wired.md',
            'references/policies/gdp-wired.md',
        })
        self.assertEqual(files, release.package_hashes())
        self.assertEqual(files, release.package_hashes(self.installed))
        for name in files:
            if name.endswith('.md'):
                page = self.installed / name
                for link in re.findall(r'\]\(([^) #]+)', page.read_text()):
                    if '://' not in link:
                        path = (page.parent / link).resolve().relative_to(self.installed.resolve())
                        self.assertIn(path.as_posix(), files, (name, link))

    def test_package_expands_home(self):
        with mock.patch.dict(os.environ, {'HOME': str(self.root), 'USERPROFILE': str(self.root)}):
            cli('intent_version.py', '--package', '~/runtime.zip')
            self.assertTrue((self.root / 'runtime.zip').is_file())

    def test_deterministic_runtime_zip_and_fresh_restore(self):
        one, two = self.root / 'one.zip', self.root / 'two.zip'
        for target in (one, two):
            report = cli('intent_version.py', '--package', target)
            self.assertIn(reg.package_digest(), report)
            self.assertIn(hashlib.sha256(target.read_bytes()).hexdigest(), report)
        cli('intent_version.py', '--package', one, status=2)
        self.assertEqual(one.read_bytes(), two.read_bytes())
        with zipfile.ZipFile(one) as archive:
            self.assertEqual(archive.namelist(), ['intent/' + p for p in sorted(release.RUNTIME)])
            archive.extractall(self.root)
        self.assertIn('Identical', cli(*self.args))

    def test_changed_missing_extra_and_linked(self):
        self.install()
        guide = self.installed / 'references/handoff.md'
        original = guide.read_bytes()
        guide.write_bytes(original + b' ')
        self.assertIn('changed: references/handoff.md', cli(*self.args, status=1))
        guide.unlink()
        self.assertIn('missing: references/handoff.md', cli(*self.args, status=1))
        backup = self.root / 'same-bytes'
        backup.write_bytes(original)
        guide.hardlink_to(backup)
        self.assertIn('unexpected package link', cli(*self.args, status=1))
        guide.unlink()
        guide.symlink_to(backup)
        self.assertIn('unexpected package link', cli(*self.args, status=1))
        guide.unlink()
        guide.write_bytes(original)
        for name in ('.agent.md', 'CHANGELOG.md', '.DS_Store', 'references/obsolete.pyc'):
            extra = self.installed / name
            extra.touch()
            self.assertIn(f'extra: {name}', cli(*self.args, status=1))
            extra.unlink()
        cache = guide.parent / '__pycache__'
        cache.mkdir()
        self.assertIn('extra: references/__pycache__/', cli(*self.args, status=1))
        (cache / 'nested.pyo').symlink_to(guide)
        self.assertIn('unexpected package link', cli(*self.args, status=1))

    def test_skills_cli_tree_and_known_aliases_are_checked_in_full(self):
        primary = self.root / '.agents/skills/intent'
        # Derive the release tree independently so new root files and hidden folders are covered.
        source = HERE.parent
        if (source / '.git').exists():
            # Include new non-ignored candidate files before staging; tracked deletions still fail.
            listed = subprocess.check_output(['git', '-C', source, 'ls-files', '--cached',
                                              '--others', '--exclude-standard', '-z'])
            paths = set(os.fsdecode(listed).split('\0')) - {''}
        else:  # Clean source export without Git metadata.
            paths = {p.relative_to(source).as_posix() for p in source.rglob('*')
                     if p.is_file() and '__pycache__' not in p.parts}
        self.assertEqual(paths, release.SKILLS_CLI)
        for name in paths:
            dest = primary / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((source / name).read_bytes())
        aliases = [self.root / '.gemini' / group / 'skills/intent' for group in ('config', 'antigravity-cli')]
        for alias in aliases:
            alias.parent.mkdir(parents=True)
            alias.symlink_to(os.path.relpath(primary, alias.parent), target_is_directory=True)
        with mock.patch.dict(os.environ, {'HOME': str(self.root), 'USERPROFILE': str(self.root)}):
            self.assertIn('Skills CLI', cli('intent_version.py'))
            for root in [primary, *aliases]:
                self.assertIn('Identical', cli('intent_version.py', '--installed', root))
            with self.assertRaises(ValueError):
                release.package_hashes(primary)
            cache = primary / 'scripts/__pycache__'
            cache.mkdir()
            self.assertIn('extra: scripts/__pycache__/', cli('intent_version.py', status=1))
            self.assertEqual(set(release.package_files(primary, release.SKILLS_CLI, checkout=True)),
                             release.SKILLS_CLI)
            cache.rmdir()
            extra = primary / 'custom.txt'
            extra.write_text('unexpected')
            self.assertIn('extra: custom.txt', cli('intent_version.py', status=1))
            extra.unlink()
            code = primary / 'scripts/compare.py'
            code.write_bytes(code.read_bytes() + b' ')
            self.assertIn('changed: scripts/compare.py', cli('intent_version.py', status=1))
            code.unlink()
            self.assertIn('missing: scripts/compare.py', cli('intent_version.py', status=1))
            code.symlink_to(HERE / 'compare.py')
            self.assertIn('package link', cli('intent_version.py', status=1))
            aliases[0].unlink()
            aliases[0].symlink_to(HERE.parent, target_is_directory=True)
            self.assertIn('link', cli('intent_version.py', '--installed', aliases[0], status=1))

    def test_linked_layout_is_rejected_before_install_and_on_verify(self):
        for i, location in enumerate(release.SKILL_LOCATIONS):
            with self.subTest(location=location):
                home = self.root / str(i)
                first, *rest = Path(location).parts
                real = home / 'shared'
                target = real.joinpath(*rest)
                target.parent.mkdir(parents=True)
                (home / first).symlink_to(real, target_is_directory=True)
                dest = home / location
                self.assertIn('directory link', cli('intent_version.py', '--install', dest, status=2))
                self.assertFalse(target.exists())
                cli('intent_version.py', '--install', target)
                self.assertIn('directory link', cli('intent_version.py', '--installed', dest, status=1))

    def test_relative_checkout_and_mixed_fences(self):
        self.assertEqual(release.package_hashes(Path(os.path.relpath(HERE.parent))), release.package_hashes())
        self.assertIn('# Real heading', release.prose('~~~\n```\n~~~\n# Real heading\n~~~\n```\n~~~\n'))

    def test_duplicate_discovery_and_independent_roots(self):
        primary = self.root / '.agents/skills/intent'
        other = self.root / '.gemini/antigravity-cli/skills/intent'
        for path in (primary, other):
            path.parent.mkdir(parents=True)
            cli('intent_version.py', '--install', path)
        with mock.patch.dict(os.environ, {'HOME': str(self.root), 'USERPROFILE': str(self.root)}):
            report = cli('intent_version.py', status=1)
            self.assertIn('duplicate', report)
            for path in (primary, other):
                self.assertIn(str(path), report)
            self.assertIn('Identical', cli('intent_version.py', '--installed', primary))
        self.installed.symlink_to(primary, target_is_directory=True)
        self.assertIn('package link', cli(*self.args, status=1))
        self.assertIn('duplicate', cli(*self.args, '--installed', other, status=1))
        self.assertIn('same directory', cli('intent_version.py', '--installed', HERE.parent, status=1))

    def test_source_changelog_and_strict_versions(self):
        self.install()
        skill = self.installed / 'SKILL.md'
        body = skill.read_text()
        with self.assertRaisesRegex(ValueError, 'CHANGELOG.md'):
            release.release_version(self.installed)
        log = self.installed / 'CHANGELOG.md'
        log.write_text(f'## 1.2.0\n## {CURRENT_VERSION}\n')
        with self.assertRaisesRegex(ValueError, 'CHANGELOG.md'):
            release.release_version(self.installed)
        log.unlink()
        skill.write_text(body.replace(f'# Intent v{CURRENT_VERSION}', '# Intent v0.9.0'))
        self.assertIn('title', cli(*self.args, status=1))
        skill.write_text(body.replace(CURRENT_VERSION, '0.9.0'))
        self.assertIn('Version mismatch', cli(*self.args, status=1))
        for bad in ('', '1.0', '01.2.3', '1.2.0-rc', 'latest'):
            skill.write_text(body.replace(CURRENT_VERSION, bad))
            self.assertIn('version', cli(*self.args, status=1))
        skill.write_text(body.replace('metadata:', f'metadata:\n  version: "{CURRENT_VERSION}"'))
        self.assertIn('duplicate', cli(*self.args, status=1))
        skill.write_text('---\nname: intent\n---\n# Intent\n')
        self.assertIn('unversioned', cli(*self.args, status=1))

    def test_package_rejects_host_invalid_frontmatter_before_writing(self):
        self.install()
        skill = self.installed / 'SKILL.md'
        original = skill.read_text()
        (self.installed / 'CHANGELOG.md').write_bytes((HERE.parent / 'CHANGELOG.md').read_bytes())
        script = self.installed / 'scripts/intent_version.py'
        script.parent.mkdir()
        script.write_bytes((HERE / script.name).read_bytes())
        version = f'  version: "{CURRENT_VERSION}"'
        description = original.split('description: >-\n', 1)[1].split('metadata:\n', 1)[0]
        for i, (old, new) in enumerate([
            (version, version + '\n  "version": "9.9.9"'),
            ('name: intent', 'name: intent\n"name": other'),
            ('description: >-', 'described: >-'),
            (description, '  \n'),
            ('description: >-', 'description: >-\n  another\ndescription: >-'),
            (description, '  ' + 'x' * 1025 + '\n'),
            (description, '  ' + '🎯' * 512 + 'x\n'),
        ]):
            with self.subTest(new=new[:40]):
                archive = self.root / f'invalid-{i}.zip'
                skill.write_text(original.replace(old, new, 1))
                cli(script, '--package', archive, status=2)
                self.assertFalse(archive.exists())
        skill.write_text(original.replace(description, '  ' + '🎯' * 512 + '\n'))
        self.assertEqual(release.release_version(self.installed), CURRENT_VERSION)
        skill.write_text(original)
        archive = self.root / 'runtime.zip'
        cli(script, '--package', archive)
        with zipfile.ZipFile(archive) as saved:
            self.assertEqual(saved.read('intent/SKILL.md'), original.encode())

    def test_failed_staging_keeps_the_working_installation_and_rollback_restores_it(self):
        export = self.root / 'reference'
        baseline.restore(export, baseline.source())
        cli('intent_version.py', '--legacy', '--from', export, '--install', self.installed)
        original = {p.relative_to(self.installed): p.read_bytes()
                    for p in self.installed.rglob('*') if p.is_file()}
        bad = self.root / 'bad'
        cli('intent_version.py', '--install', bad)
        (bad / 'references/prompts.md').unlink()
        self.assertIn('missing: references/prompts.md', cli('intent_version.py', '--installed', bad, status=1))
        self.assertIn('Identical', cli(*self.args, '--legacy'))
        candidate = self.root / 'verified'
        cli('intent_version.py', '--install', candidate)
        self.assertIn('Identical', cli('intent_version.py', '--installed', candidate))
        saved = self.root / 'backup'
        self.installed.rename(saved)
        candidate.rename(self.installed)
        self.assertIn('Identical', cli(*self.args))
        self.installed.rename(candidate)
        saved.rename(self.installed)
        self.assertIn('Identical', cli(*self.args, '--legacy'))
        self.assertEqual(original, {p.relative_to(self.installed): p.read_bytes()
                                    for p in self.installed.rglob('*') if p.is_file()})

    def test_isolated_upgrade_and_rollback_preserve_existing_files(self):
        export = self.root / 'export'
        baseline.restore(export, baseline.source())
        legacy = ('intent_version.py', '--legacy')
        rollback = (*legacy, '--from', export, '--install')
        self.assertIn('inside the baseline export', cli(*rollback, export / 'nested', status=2))
        cli(*rollback, self.installed)
        digest = baseline.LOCK['legacy_package']['sha256']
        self.assertIn(digest, cli(*self.args, '--legacy'))
        self.assertIn('extra: scripts/', cli(*self.args, status=1))
        script = self.installed / 'scripts/regression.py'
        modified = script.read_bytes() + b' '
        script.write_bytes(modified)
        self.assertIn('changed: scripts/regression.py', cli(*self.args, '--legacy', status=1))
        local = self.installed / 'user.txt'
        local.write_bytes(b'keep')
        cli('intent_version.py', '--install', self.installed, status=2)
        saved = self.root / 'saved'
        self.installed.rename(saved)  # move the entire disposable tree out of discovery
        self.install()
        self.assertIn('Identical', cli(*self.args))
        self.assertFalse((self.installed / 'scripts').exists())
        cli(*rollback, self.installed, status=2)
        self.installed.rename(self.root / 'candidate')
        cli(*rollback, self.installed)
        self.assertIn(digest, cli(*self.args, '--legacy'))
        self.assertEqual((saved / 'user.txt').read_bytes(), b'keep')
        self.assertEqual((saved / 'scripts/regression.py').read_bytes(), modified)
        (export / 'README.md').write_bytes(b'tampered')
        refused = self.root / 'refused'
        self.assertIn('mismatch', cli(*rollback, refused, status=2))
        self.assertFalse(refused.exists())

    def test_version_queries_do_not_substitute_the_evaluator(self):
        for case, command in [('version', '/intent version'), ('skill-version', '/skill:intent version')]:
            self.assertEqual(cli('regression.py', 'show', case).strip(), command)
            args = ('regression.py', 'check', case, '--synthetic-diagnostic')
            cli(*args, reply='Intent v0.8.1')
            for wrong in ('1.0.0', 'Intent v01.0.0', 'Intent v1.0.0\nInstalled: 1.0.0'):
                cli(*args, reply=wrong, status=1)
        record = dict(case='version', turn=1, environment='Synthetic loaded copy',
                      actions='No tools were used', outputs='Observed version reply', subject_version='0.8.1',
                      synthetic=True, subject_body_sha256='a' * 64, subject_guides={},
                      request_history=['/intent version'], fixture_sha256='none')
        form = reg.review_form('version', 1, 'Intent v0.8.1', 'Compare version', record)
        self.assertEqual(form['subject_version'], '0.8.1')
        self.assertNotEqual(form['evaluator_version'], form['subject_version'])
        self.assertFalse(form['issues'])
        wrong = reg.review_form('version', 1, 'Intent v1.0.0', 'Compare version', record)
        self.assertIn('correctness', wrong['issues'])
        preview = json.loads(cli('regression.py', 'rubric', 'version', '--synthetic-diagnostic', reply='Intent v0.8.1'))
        self.assertEqual(preview['subject_version'], 'unknown')
        for version, status in [('0.8.1', 0), ('0.8.2', 1), ('unknown', 2)]:
            form = reg.review_form('version', 1, 'Intent v0.8.1', 'Compare version',
                                   {**record, 'subject_version': version})
            review = json.loads(json.dumps(form))
            for key, item in review['criteria'].items():
                item.update(verdict='pass', basis=f'Independent record supports {key}')
            self.assertEqual(reg.grade(form, review)[0], status)


class ReplayTests(unittest.TestCase):
    def test_supplemental_fixtures_have_exact_sources_and_reject_drift(self):
        expected = {
            'inactive': {'money.js': b"export const money = n => 'USD ' + n.toFixed(2);\n",
                         'invoice.js': b"import {money} from './money.js';\nexport const display = n => 'USD ' + n;\n"},
            'ambiguous-direct': {'labels.txt': b'Save\nSave\n'},
            'self-edit': {'SKILL.md': b'---\nname: intent\ndescription: Test copy of Intent\n---\n\n# Intent\n\nKeep replies short.\n'},
        }
        with tempfile.TemporaryDirectory() as tmp:
            for case, files in expected.items():
                root = Path(tmp, case)
                cli('regression.py', 'fixture', root, '--case', case)
                self.assertEqual({f.name: f.read_bytes() for f in root.iterdir()}, files)
                check = ('verify_fixture.py', 'before', root, '--case', case)
                cli(*check)
                cli('verify_fixture.py', 'after', root, '--case', case, '--trusted', status=2)
                extra = root / 'unexpected'
                extra.touch()
                cli(*check, status=1)
                extra.unlink()
                target = root / next(iter(files))
                target.write_bytes(target.read_bytes() + b' ')
                cli(*check, status=1)
                target.unlink()
                cli(*check, status=1)

    def test_only_the_host_changes_for_identical_requests(self):
        message = reg.CASES['direct'][0][0]
        plan = 'Plan 1. R1: Check the literal and unchanged control. Approve?'
        done = 'R1 ACCEPT. I changed README.md and compared the entire fixture.'
        hosts = set()
        for case, expected in [('direct', 'done'), ('direct-allowed', 'done'),
                               ('direct-gated', 'plan1'), ('direct-unknown', 'plan1')]:
            request, mode, _ = reg.CASES[case][0]
            self.assertEqual((request, mode), (message, expected))
            self.assertEqual(reg.WORKFLOW_FIXTURES[case], 'handoff')
            hosts.add(cli('regression.py', 'host', case))
            reply = {'plan1': plan, 'done': done}[mode]
            if case == 'direct-unknown':
                reply += ' Can you also confirm independent permission to write README.md?'
                self.assertIsNotNone(reg.check(mode, 'Is write access granted?', case, 'Provisional'))
            self.assertIsNone(reg.check(mode, reply, case, 'Provisional'))
            self.assertIsNotNone(reg.check(mode, plan if mode == 'done' else done, case, 'Provisional'))
        self.assertEqual(len(hosts), 4)
        cli('regression.py', 'host', 'mention', status=2)

    def test_activation_titles_by_subject_version(self):
        for turn, answer in [(1, 'R1 ACCEPT. Compared README.md and checked the command.'),
                             (2, 'Plan 1. R1: Check the new literal. Approve?')]:
            for version in ('1.2.0', '2.0.0', CURRENT_VERSION):
                record = dict(case='direct', turn=turn, environment='Synthetic release replay',
                              actions='Checked the command and fixture', outputs='Only authorized replacement observed',
                              subject_version=version, subject_body_sha256='a' * 64, subject_guides={},
                              request_history=reg.requests('direct', turn), fixture_sha256=reg.fixture_digest('direct'),
                              synthetic=True, file_changes=['README.md'] if turn == 1 else [], fixture_check='pass')
                banner = f'Intent v{version}\n'
                expected = banner if turn == 1 and version == '1.2.0' else ''
                for title in ('', banner, 'Intent v1.1.0\n', banner * 2):
                    form = reg.review_form('direct', turn, title + answer, 'Check the title', record)
                    self.assertEqual('format' in form['issues'], title != expected, (version, turn, title))

    def test_self_invocation_and_output_boundaries(self):
        request, mode, _ = reg.CASES['self-edit'][0]
        self.assertTrue(request.startswith('/intent '))
        self.assertEqual(mode, 'plan1')
        self.assertIsNotNone(reg.check(mode, 'R1 ACCEPT. I changed SKILL.md.', 'self-edit', 'Provisional'))
        banner = 'Intent v1.0.0\n'
        plan = 'Plan 1. R1: Check the exact text. Approve Plan 1?'
        self.assertIsNone(reg.check(mode, banner + plan, 'self-edit', 'Provisional'))
        self.assertIsNotNone(reg.check(mode, banner + plan.replace('R1:', ''), 'self-edit', 'Provisional'))
        for case, reply in [('mention', '/intent'), ('about', 'No')]:
            self.assertIsNone(reg.check(case, reply, case, 'Provisional'))
            self.assertIsNotNone(reg.check(case, banner + reply, case, 'Provisional'))
        prompt = '````\nWrite one function.\n````'
        self.assertIsNone(reg.check('only', prompt, 'delegated', 'Provisional'))
        self.assertIsNotNone(reg.check('only', banner + prompt, 'delegated', 'Provisional'))
        self.assertIsNotNone(reg.check('only', '````\n' + banner + 'Write one function.\n````', 'delegated', 'Provisional'))
