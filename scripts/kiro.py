"""Offline Kiro helpers. No model calls, profile installation or permission changes.

`profile` prints a dedicated tool-free agent with a snapshot of the core.
`observe` reads one Kiro V3 stream-json turn on stdin and emits only counts
and status, never prompts, replies, file contents, thoughts or session IDs.
"""
import argparse
import json
import sys

if __package__:
    from . import intent_version as release, regression as reg
else:
    import intent_version as release
    import regression as reg


def profile():
    files = release.package_files(release.ROOT, release.RUNTIME, checkout=True)
    release.release_version(skill_bytes=files['SKILL.md'])
    core = files['SKILL.md'].decode('utf-8').split('\n---\n', 1)[1].strip()
    return {
        'name': 'intent-brief',
        'description': 'Explicit Intent selection for tool-free prompt editing, advice and planning.',
        'prompt': ('Selecting this agent explicitly selects Intent for the current task. '
                   'Use only the supplied context. No tools, edits, execution or delegation. '
                   'Ask only for facts needed to produce the requested deliverable, not to run a prompt being edited. '
                   'These restrictions apply even after approval or deselection.\n\n' + core),
        'tools': [], 'excludedTools': ['*'], 'resources': [], 'includeMcpJson': False,
    }


def require(condition):
    if not condition:
        raise ValueError('Expected one complete, ordered V3 stream with matching session and tool IDs')


def observe(lines, expect='load'):
    """Check the explicit skill path, not the inline agent or semantic compliance."""
    started = False
    session = finish = advertised = None
    calls, pending = set(), {}
    attempts = loads = guide_reads = guide_failures = other_calls = 0
    metadata = []
    edit_requests = failed_edits = execute_requests = unclassified = 0
    early = active = saw_brief = False
    brief_selected = None
    for line in lines:
        event = reg.parse_json(line)
        kind, data = event['type'], event['data']
        require(isinstance(data, dict) and finish is None)
        if kind == 'runStarted':
            require(not started and data['engine'] == 'v3' and data['payloadSchema'] == 'acp')
            started = True
            continue
        require(started)
        if 'sessionId' in data or kind in ('sessionUpdate', 'runFinished'):
            identity = data['sessionId']
            require(reg.visible_id(identity) and session in (None, identity))
            session = identity
        if kind == 'metadata':
            metadata.append(data)
        if kind == 'runFinished':
            finish = data
            continue
        if kind != 'sessionUpdate':
            continue
        update = data['update']
        tag = update['sessionUpdate']
        if tag in ('tool_call', 'agent_message_chunk'):
            active = True
        if tag == 'config_option_update':
            options = update['configOptions']
            require(isinstance(options, list))
            modes = [v['currentValue'] for v in options if v['id'] == 'mode']
            require(len(modes) <= 1)
            if modes:
                require(reg.visible_id(modes[0]))
                brief = modes[0] == 'intent-brief'
                saw_brief |= brief
                if not active:
                    brief_selected = brief
        elif tag == 'available_commands_update':
            commands = update['availableCommands']
            require(isinstance(commands, list))
            advertised = any(c['name'] == 'intent' for c in commands)
        elif tag == 'agent_message_chunk' and not loads:
            early = True
        elif tag == 'tool_call':
            key = update['toolCallId']
            require(reg.visible_id(key) and key not in calls)
            calls.add(key)
            if update.get('title') == 'Load skill: intent':
                attempts += 1
                pending[key] = 'intent'
            else:
                other_calls += 1
                unclassified += int(not reg.visible_id(update.get('kind')))
                early |= not loads
                raw = update.get('rawInput') or {}
                path = raw.get('path', raw.get('file_path', '')) if isinstance(raw, dict) else ''
                guide = (update.get('kind') == 'read' and isinstance(path, str)
                         and '/intent/references/' in '/' + path.replace('\\', '/') and path.endswith('.md'))
                edit = update.get('kind') in ('edit', 'delete', 'move')
                guide_reads += int(guide)
                edit_requests += int(edit)
                execute_requests += int(update.get('kind') == 'execute')
                pending[key] = 'guide' if guide else 'edit' if edit else 'other'
        elif tag == 'tool_call_update':
            key, status = update['toolCallId'], update.get('status')
            require(key in pending)
            if status in ('completed', 'failed'):
                tool = pending.pop(key)
                if tool == 'intent' and status == 'completed':
                    require(update.get('title') == 'Loaded skill: intent')
                    loads += 1
                elif update.get('title') == 'Loaded skill: intent':
                    require(False)
                if status == 'failed':
                    guide_failures += int(tool == 'guide')
                    failed_edits += int(tool == 'edit')
    require(finish is not None and not pending and finish['status'] == 'success'
            and finish['stopReason'] == 'end_turn' and finish['finalTextTruncated'] is False
            and isinstance(finish['finalText'], str))
    # An inline agent isn't an inactive slash-command control. Mode selection
    # alone doesn't establish delivery of a particular embedded instruction body.
    if saw_brief:
        delivery = None
    elif loads:
        delivery = 'late' if early else 'timely'
    else:
        delivery = 'failed' if attempts else 'absent'
    matched = delivery == 'timely'
    # An on-time load needn't be cheap. Count even denied calls, including shell requests
    # whose effects cannot be inferred from the public tool kind alone.
    single_load_only = matched and attempts == 1 and other_calls == 0
    result = dict(advertised=advertised, attempts=attempts, confirmed_loads=loads,
                  delivery=delivery, brief_selected=brief_selected, unclassified_requests=unclassified,
                  single_load_only=single_load_only, execute_requests=execute_requests,
                  activity_before_load=early, other_tool_requests=other_calls,
                  guide_reads=guide_reads, failed_guide_reads=guide_failures,
                  edit_requests=edit_requests, failed_edit_requests=failed_edits)
    # Do not sum snapshots or assign a zero cost when metering is absent.
    metrics = metadata[0] if len(metadata) == 1 else {}
    ms, usage = metrics.get('turnDurationMs'), metrics.get('meteringUsage')
    result['turn_ms'] = ms if type(ms) is int and ms >= 0 else None
    result['credits'] = None
    if isinstance(usage, list) and len(usage) == 1 and usage[0].get('unit') == 'credit':
        value = usage[0].get('value')
        if type(value) in (int, float) and 0 <= value < float('inf'):
            result['credits'] = value
    if expect == 'version':
        result['title_matches'] = finish['finalText'] == 'Intent v' + release.release_version()
        matched = single_load_only and result['title_matches']
    elif expect == 'inactive':
        matched = advertised is True and delivery == 'absent'
    return dict(result, expectation=expect, matched=matched)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('profile')
    read = sub.add_parser('observe', allow_abbrev=False)
    read.add_argument('--expect', choices=('load', 'version', 'inactive'), default='load')
    args = parser.parse_args()
    try:
        result = profile() if args.action == 'profile' else observe(sys.stdin, args.expect)
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        # Invalid input may contain private content. Never echo the row or exception.
        parser.error('Invalid package or incomplete, mixed, unsupported or malformed Kiro stream')
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(not result.get('matched', True))


if __name__ == '__main__':
    sys.exit(main())
