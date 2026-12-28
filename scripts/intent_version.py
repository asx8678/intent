"""Check Intent on disk or create a fresh install. Ask /skill:intent version for the loaded version."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import zipfile


ROOT = Path(__file__).resolve().parents[1]
RUNTIME = {
    'SKILL.md', 'agents/openai.yaml', 'assets/icon.svg',
    'references/handoff.md', 'references/verification.md',
    'references/prompts.md', 'references/ground-truth.md',
    'references/consequential-work.md', 'references/formal-verification.md',
    'references/adapters/gdp-wired.md', 'references/policies/gdp-wired.md',
}

# Skills CLI copies the repository-root skill. Only accept its complete release
# inventory, not arbitrary checkout files. Never expose this tree to study arms.
SKILLS_CLI = RUNTIME | set('''
.github/workflows/ci.yml .gitignore CHANGELOG.md LICENSE README.md
docs/implementation.md docs/run-manifest.example.json docs/settings.example.json
'''.split()) | {f'docs/images/{name}.svg' for name in '''
approval-loop change-path evidence-results execution-workflow filter-checks gdp-proof gdp-search
intent-banner intent-cover intent-routes request-routing verification withdrawal-proof
'''.split()} | {f'scripts/{name}' for name in '''
Intent-1.2.0-Baseline.json baseline.py benchmark.md compare.py intent_version.py regression.py
check_release.py kiro.py portability.py release-tests.json test_portability.py test_reliability.py
test_baseline.py test_compare.py test_docs.py test_efficiency.py test_fidelity.py
test_findings.py test_histories.py test_laws.py test_preservation.py
test_measurement.py test_outcomes.py test_proof_routes.py test_proofs.mjs test_regression.py
test_release.py test_studies.py test_variant.py variant.py verify_fixture.py
'''.split()}
SKILL_LOCATIONS = ('.agents/skills/intent', '.gemini/config/skills/intent', '.gemini/antigravity-cli/skills/intent')
KIRO_LOCATION = '.kiro/skills/intent'

# Numeric versions only; experimental builds are distinguished by digest. Keep the metadata, injected title and newest release in sync.
VERSION = r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}'


# A closing fence must use the same character and at least as many markers.
# Backtick info strings may contain spaces, but not another backtick.
BACKTICKS = re.compile(r'^ {0,3}(?P<ticks>`{3,})[^`\n]*\n(.*?)^ {0,3}(?P=ticks)`*[ \t]*$', re.M | re.S)
TILDES = re.compile(r'^ {0,3}(?P<tildes>~{3,})(?!~)[^\n]*\n(.*?)^ {0,3}(?P=tildes)~*[ \t]*$', re.M | re.S)
FENCES = re.compile(BACKTICKS.pattern + '|' + TILDES.pattern, re.M | re.S)


def prose(text):
    """Ignore fenced examples when matching the package's release headings."""
    return FENCES.sub('', text.replace('\r\n', '\n'))


def release_version(root=ROOT, *, source=True, skill_bytes=None):
    """Validate the fixed release layout on the exact bytes being packaged or compared."""
    if skill_bytes is None:
        skill_bytes = (root / 'SKILL.md').read_bytes()
    text = skill_bytes.decode('utf-8').replace('\r\n', '\n')
    front, sep, body = text.partition('\n---\n')
    if not text.startswith('---\n') or not sep:
        raise ValueError('invalid SKILL.md frontmatter')
    if not re.search(r'^ *version:', front, re.M):
        raise ValueError('unversioned SKILL.md')
    # Accept only the release's YAML subset, not arbitrary keys interspersed
    # with familiar lines. This also rules out quoted duplicates and aliases.
    match = re.fullmatch(r'---\nname: intent\ndescription: >-\n((?:  \S[^\n]*\n)+)'
                         rf'metadata:\n  version: "({VERSION})"', front)
    if not match:
        raise ValueError('invalid or duplicate SKILL.md name, description or metadata.version')
    description = ' '.join(line[2:] for line in match[1].rstrip('\n').split('\n'))
    # Pi counts JavaScript string length (UTF-16 code units) after YAML folding.
    if not description.isprintable() or len(description.encode('utf-16-le')) > 2 * 1024:
        raise ValueError('invalid SKILL.md description (expected 1–1024 printable characters)')
    version = match[2]
    if re.findall(r'^# .+$', prose(body), re.M) != [f'# Intent v{version}']:
        raise ValueError('SKILL.md title disagrees with metadata.version')
    if source:
        log = root / 'CHANGELOG.md'
        if log.is_symlink() or not log.is_file():
            raise ValueError('expected a regular CHANGELOG.md')
        newest = re.search(r'^## (.+)$', prose(log.read_text(encoding='utf-8')), re.M)
        if not newest or newest[1] != version:
            raise ValueError('CHANGELOG.md disagrees with metadata.version')
    return version


def directories(paths):
    return {p.as_posix() for name in paths for p in Path(name).parents if p != Path('.')}


def package_files(root, paths, *, checkout=False):
    """Read exactly the allowlisted regular files. Never skip caches in package trees."""
    dirs = directories(paths)
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f'missing directory or unexpected package link: {root}')
    files, extras, pending = {}, [], [root]
    while pending:
        directory = pending.pop()
        for path in directory.iterdir():
            name = path.relative_to(root).as_posix()
            if checkout and name not in paths and name not in dirs:
                # Ignore local checkout artifacts only, never installed extras or runtime subtrees.
                if directory == root or name == 'scripts/__pycache__':
                    continue
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1):
                raise ValueError(f'unexpected package link: {name}')
            if stat.S_ISDIR(info.st_mode):
                pending.append(path)
                if name not in dirs:
                    extras.append(name + '/')
            elif not stat.S_ISREG(info.st_mode):
                raise ValueError(f'not a regular file: {name}')
            elif name not in paths:
                extras.append(name)
            else:
                files[name] = path.read_bytes()
    issues = [f'missing: {name}' for name in sorted(paths - files.keys())]
    issues.extend(f'extra: {name}' for name in sorted(extras))
    if issues:
        raise ValueError('\n  '.join(issues))
    return files


def hashes(files):
    return {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}


def package_hashes(root=ROOT):
    """Runtime only, whether from the checkout or an independent installed package."""
    return hashes(package_files(root, RUNTIME, checkout=root.resolve() == ROOT))


def install(root, files):
    """Use a fresh path in a trusted, private staging area. Never merge or clean up."""
    skill_location(root.absolute())  # Reject linked layout directories before creating anything.
    if root.resolve().is_relative_to(ROOT) or root.parent.is_symlink():
        raise ValueError('use a separate destination under a plain directory')
    root.mkdir(mode=0o700)
    for directory in sorted(directories(files)):
        (root / directory).mkdir()
    # Write the discovery marker last, after the rest of the package is in place.
    for name in sorted(files, key=lambda name: name == 'SKILL.md'):
        with (root / name).open('xb') as out:
            out.write(files[name])


def package(path, files):
    """Stable timestamps and member order; never update an existing archive."""
    with zipfile.ZipFile(path, 'x') as out:
        for name in sorted(files):
            info = zipfile.ZipInfo('intent/' + name)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            out.writestr(info, files[name])
    with zipfile.ZipFile(path) as saved:
        if saved.namelist() != ['intent/' + p for p in sorted(files)] or any(
                saved.read('intent/' + p) != data for p, data in files.items()):
            raise ValueError('failed to verify packaged runtime')


def skill_location(root):
    """Recognize project and global layouts and check their directory components."""
    for relative in (*SKILL_LOCATIONS, KIRO_LOCATION):
        if root.match(relative):
            depth = len(Path(relative).parts) - 1
            if any(p.is_symlink() for p in root.parents[:depth]):
                raise ValueError(f'unexpected skill directory link: {root}')
            return root.parents[depth], relative
    return None


def discover(roots, *, legacy=False):
    if not roots:
        roots = [Path.home() / name for name in SKILL_LOCATIONS]
    found = []
    for root in roots:
        root = root.expanduser().absolute()
        try:
            root.lstat()
        except FileNotFoundError:
            continue
        location = skill_location(root)
        if location and not legacy:
            base, relative = location
            if root.is_symlink() and relative in SKILL_LOCATIONS[1:]:
                primary = base / SKILL_LOCATIONS[0]
                target = root.parent / root.readlink()
                if (Path(os.path.abspath(target)) != primary or primary.is_symlink()
                        or primary.parent.is_symlink() or primary.parent.parent.is_symlink()
                        or not primary.is_dir() or not target.samefile(primary)):
                    raise ValueError(f'unexpected skill alias link: {root}')
                root = primary
        if root not in found:
            found.append(root)
    if not found:
        raise ValueError('missing: ' + ', '.join(map(str, roots)))
    if len(found) > 1:
        raise ValueError('duplicate skill locations: ' + ', '.join(map(str, found)))
    return found[0]


def audit(bases):
    """Inventory explicit roots without selecting a winner or trusting file contents."""
    copies, errors = {}, []
    for base in bases:
        base = base.expanduser().absolute()
        if not base.is_dir() or base.is_symlink():
            errors.append(f'not a plain base directory: {base}')
            continue
        for relative in (*SKILL_LOCATIONS, KIRO_LOCATION):
            location = base / relative
            try:
                # Check each layout before inspecting files. Only the two known
                # Gemini links may resolve to the same physical Agents copy.
                skill_location(location)
                try:
                    location.lstat()
                except FileNotFoundError:
                    continue
                root = discover([location])
                if root.is_symlink() or not root.is_dir():
                    raise ValueError('unexpected skill root or link')
                if root in copies:
                    print(f'Alias: {location} -> {root}')
                    continue
                body = root / 'SKILL.md'
                info = body.lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ValueError('expected plain SKILL.md')
                data = body.read_bytes()
                version = release_version(root, source=False, skill_bytes=data)
                copies[root] = (version, hashlib.sha256(data).hexdigest())
                print(f'{root}: {version}  SKILL.md SHA-256 {copies[root][1]}')
            except (OSError, ValueError) as exc:
                errors.append(f'{location}: {exc}')
    for error in errors:
        print('Unverified:', error)
    if len(copies) > 1:
        kind = 'Conflicting' if len(set(copies.values())) > 1 else 'Duplicate'
        print(f'{kind} Intent copies. Do not infer loader priority.')
    elif not copies:
        print('No readable Intent copy in the requested roots.')
    print('Discovery only; verify package bytes with --installed and check the actual host load separately.')
    return int(bool(errors) or len(copies) != 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--audit', type=Path, action='append', metavar='BASE',
                        help='list Intent copies under an explicit project or home; repeat for multiple bases')
    action.add_argument('--installed', type=Path, action='append', metavar='DIR',
                        help='skill directory to check; repeat to detect duplicates (default: Agents and Gemini)')
    action.add_argument('--install', type=Path, metavar='NEW_DIR', help='create a new directory; never overwrite')
    action.add_argument('--package', type=Path, metavar='NEW_ZIP', help='write a deterministic runtime-only ZIP')
    parser.add_argument('--legacy', action='store_true', help='use the locked 1.2.0 package instead of the checkout')
    parser.add_argument('--from', dest='export', type=Path, metavar='EXPORT',
                        help='verified baseline.py export required for --legacy --install')
    args = parser.parse_args()
    if args.audit:
        if args.legacy or args.export:
            parser.error('--audit cannot select or install a legacy release')
        return audit(args.audit)
    if args.package and args.legacy:
        parser.error('the experimental ZIP route never repackages the legacy release')
    if bool(args.export) != bool(args.install and args.legacy):
        parser.error('use --from EXPORT exactly with --legacy --install NEW_DIR')
    try:
        dest = args.install.expanduser() if args.install else None
        if args.legacy:
            if __package__:
                from . import baseline
            else:
                import baseline
            entries = baseline.LOCK['legacy_package']['entries']
            expected = {k: v for k, v in baseline.FILES.items()
                        if k in entries or k.split('/')[0] + '/' in entries}
            version = baseline.LOCK['declared_version']
            if dest:
                export = args.export.expanduser()
                if dest.resolve().is_relative_to(export.resolve()):
                    raise ValueError('cannot install inside the baseline export')
                original = baseline.inspect(export)
                files = {k: original[k] for k in expected}
            print(f'Legacy lock: {version}')
        else:
            files = package_files(ROOT, RUNTIME, checkout=True)
            version = release_version(skill_bytes=files['SKILL.md'])
            expected = hashes(files)
            print(f'Repository: {version}')
        if args.package:
            args.package = args.package.expanduser()
            package(args.package, files)
            print('Runtime package SHA-256:', hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest())
            print('ZIP SHA-256:', hashlib.sha256(args.package.read_bytes()).hexdigest())
            return 0
        if dest:
            install(dest, files)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    try:
        root = discover([dest] if dest else args.installed, legacy=args.legacy)
        print(f'Comparing package files: {root}')
        if root.samefile(ROOT):
            raise ValueError('same directory. Run this checker from an independent checkout.')
        full = (not args.legacy and not dest and skill_location(root) is not None and not root.is_symlink()
                and (root / 'README.md').is_file())
        if full:
            print('Layout: Skills CLI (full source, not a runtime-only package)')
            expected = hashes(package_files(ROOT, SKILLS_CLI, checkout=True))
        files = package_files(root, expected.keys())
        actual = hashes(files)
        installed = release_version(root, source=args.legacy or full, skill_bytes=files['SKILL.md'])
    except (OSError, ValueError) as exc:
        print(f'Installed: {exc}')
        return 1
    print(f'Installed: {installed}')
    if actual != expected or installed != version:
        print('Content: Different')
        for name in sorted(actual):
            if actual[name] != expected[name]:
                print(f'  changed: {name}')
        print('Status: ' + ('Version mismatch' if installed != version else 'Same version, different files'))
        return 1
    print('Content: Identical')
    print('Source SHA-256:' if full else 'Package SHA-256:',
          hashlib.sha256(json.dumps(actual, sort_keys=True).encode()).hexdigest())
    print('Status: Up to date')
    return 0


if __name__ == '__main__':
    sys.exit(main())
