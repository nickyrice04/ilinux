"""Speaker-route review of a PipeWire graph (pw-dump JSON) for the J716c speaker protection.

Replacement for live/run.py graph_checks() and eval_graph(). Standard library only, pure functions of
the dump text or the parsed dump: nothing here opens a file, device, socket or process.

The review separates three questions the old checks merged:
  safe             does the graph show any way to reach the speaker or sense PCM other than through
                   the protect stage? (False on any violation; None when the graph cannot tell)
  protected_route  is a complete, paired protect stage wired into the speaker sink right now?
  complete         is the dump a whole, consistent graph? (an empty, truncated, malformed or
                   inconsistent dump is never a pass)

Verdicts, most severe first:
  unsafe        a violation: a bypass link, a second PCM owner, an unrecognized route on the speaker
                card, a duplicate or impersonated protection node, a mismatched protect pair
  inconclusive  the graph cannot show either way (incomplete dump, a card that cannot be resolved,
                a protect route that is wired but not provably working, an active sink with no route)
  powered-down  legitimately idle: no speaker sink, or a quiet sink with no inputs. Safe, not proof.
  hold          the protect stage holds its output on the hold sink. Safe, not proof.
  protected     the only route into the speaker sink is the paired protect stage, with sense bound

Only `protected` passes the v2 'protect-stage' row, so a v2 'audio-graph' pass means a proven route.
Every row keeps its v2 name and boolean 'ok' (bridge.admission.REQUIRED['audio-graph']) and adds
'status' (pass | fail | inconclusive) and 'reasons' (fixed codes, see REASONS).

Evidence never carries client data: only the five protection node names below, the label 'other',
fixed reason codes, link states from a fixed set, counts and booleans. No object id, client name,
node name, path, property value or exception text is copied out, also on malformed input.
"""
from dataclasses import dataclass
import json
import re

SCHEMA = 'bridge79-audio-graph-review/2'
# Row names and order of bridge.admission.REQUIRED['audio-graph'] (schema v2).
ROWS = ('pw-dump', 'speaker-pcm-owner', 'sense-pcm-owner', 'speaker-inputs', 'protect-outputs',
        'sense-outputs', 'protect-stage')
SINK, SENSE = 'sgv2.speaker.j716', 'sgv2.sense.j716'
PROTECT_IN, PROTECT_OUT, HOLD = 'alsa_output.platform-sound.RawSpeakers', 'sgv2.protect.j716.out', 'sgv2.hold.j716'
KNOWN = (SINK, SENSE, PROTECT_IN, PROTECT_OUT, HOLD)
OTHER = 'other'
MAX_OBJECTS = 20000
MAX_TEXT = 4 << 20                       # the caller reads at most bounded.GRAPH bytes
MAX_PATH = 256

T_CORE, T_CLIENT = 'PipeWire:Interface:Core', 'PipeWire:Interface:Client'
T_NODE, T_LINK, T_DEVICE = 'PipeWire:Interface:Node', 'PipeWire:Interface:Link', 'PipeWire:Interface:Device'
LINK_STATES = ('error', 'unlinked', 'init', 'negotiating', 'allocating', 'paused', 'active')
LINK_READY = ('paused', 'active')
SINK_QUIET = ('suspended', 'idle', 'creating')

REASONS = {
    # pw-dump row: the dump is not a whole graph (inconclusive)
    'pw-dump-not-run': 'pw-dump did not exit 0',
    'graph-unreadable': 'no dump text, or it is not valid JSON',
    'graph-duplicate-key': 'a JSON object repeats a key, so a property could be read two ways',
    'graph-not-a-list': 'the dump is not a JSON array of objects',
    'graph-empty': 'the dump has no objects',
    'graph-too-large': f'more than {MAX_OBJECTS} objects',
    'object-malformed': 'an object lacks an integer id, a type, or a usable info/props block',
    'object-id-duplicate': 'two objects share an id',
    'core-missing': 'no PipeWire core object: not a complete pw-dump',
    'no-nodes': 'no node objects',
    'link-malformed': 'a link lacks its node ids',
    'link-dangling': 'a link names a node that is not in the dump (truncated or changing graph)',
    'reference-dangling': "a node's client.id or device.id names an object that is not in the dump",
    'graph-unavailable': 'not evaluated: the dump is unusable',
    'graph-incomplete': 'a protected route cannot be proven from an incomplete dump',
    'review-error': 'internal error while reviewing; nothing from the dump is reported',
    # PCM owner rows
    'pcm-owned-by-other-node': 'a node other than the protection node drives this PCM (fail)',
    'pcm-route-unrecognized': 'a node uses the speaker card through an alias or an unknown device (fail)',
    'pcm-route-unresolved': 'an ALSA node names a card by index that cannot be matched, or no card (inconclusive)',
    'sink-not-on-speaker-pcm': 'the speaker sink name is used by a node that is not on the speaker PCM (fail)',
    'sense-not-on-sense-pcm': 'the sense name is used by a node that is not on the sense PCM (fail)',
    # link rows (fail)
    'speaker-input-bypass': 'something other than the protect output links into the speaker sink',
    'protect-output-unexpected': 'the protect output links to something other than the speaker or hold sink',
    'sense-output-unexpected': 'the sense source links to something other than the protect input',
    # protect-stage row
    'known-node-duplicate': 'a protection node name appears more than once (fail)',
    'protect-node-is-alsa': 'a protect or hold node is an ALSA device node (fail)',
    'protect-stage-incomplete': 'the protect output feeds the speaker without a protect input (fail)',
    'protect-pair-mismatch': 'protect input and output are not one filter (node.link-group differs) (fail)',
    'protect-pair-unknown': 'protect input and output carry no node.link-group to pair them (inconclusive)',
    'protect-link-not-established': 'at least one protect-to-speaker link is not established',
    'protect-output-split': 'the protection output is linked to the speaker and the hold sink at once',
    'protect-owner-unknown': 'the protection nodes cannot be attributed to a single owner',
    'protect-node-unavailable': 'a required node has an error, transitional or unknown state',
    'speaker-sink-error': 'the speaker sink is in the error state (inconclusive)',
    'sense-unbound': 'the sense source is not linked into the protect input (inconclusive)',
    'held': 'the protect stage holds its output on the hold sink: safe, no protected route (inconclusive)',
    'powered-down': 'no speaker sink, or a quiet one with no inputs: safe, no protected route (inconclusive)',
    'speaker-active-without-route': 'the speaker sink runs with no protect route into it (inconclusive)',
    'speaker-state-unknown': 'the speaker sink has no inputs and an unknown state (inconclusive)',
}


@dataclass(frozen=True)
class Expect:
    """What the protected graph must look like. The defaults are the J716c sgv2 graph."""
    card: str = 'AppleJ716'              # ALSA card id of the speaker card
    speaker_device: int = 1              # 01-01 Secondary: the speakers
    sense_device: int = 2                # 01-02 Speaker Sense
    other_devices: frozenset = frozenset({0})   # 01-00 Primary (jack): legitimate for other nodes
    pair_by_link_group: bool = True      # protect input and output must share node.link-group
    require_sense_bound: bool = True     # a protected route needs sense linked into the protect input


EXPECT = Expect()


# ---- small, strict readers (never str() an arbitrary value: it could be huge or deeply nested) ----

def _int(v):
    if type(v) is int and v >= 0:
        return v
    if type(v) is str and re.fullmatch(r'[0-9]{1,9}', v):
        return int(v)
    return None


def _text(v):
    return v if type(v) is str else None


def _dict(v):
    return v if type(v) is dict else None


# ---- ALSA routes ----

UCM_PREFIX = re.compile(r'_ucm[0-9]{4}\.')
PLUGIN = re.compile(r'([A-Za-z0-9_]+)(?::(.*))?', re.S)
NO_HARDWARE = ('null',)
DIRECT = ('hw', 'plughw', 'dmix', 'dsnoop')     # CARD and DEV map straight to a hardware PCM


def _unquote(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in '"\'':
        return s[1:-1]
    return s


def _split(args):
    parts, cur, quote = [], [], None
    for ch in args:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
        elif ch in '"\'':
            quote = ch
            cur.append(ch)
        elif ch == ',':
            parts.append(''.join(cur))
            cur = []
        else:
            cur.append(ch)
    if quote:
        raise ValueError('unterminated quote')
    parts.append(''.join(cur))
    return parts


def parse_alsa_path(path, depth=0):
    """[(card, device)] an ALSA PCM name reaches. card: the card as written, or None when it names no
    card (the ALSA default card). device: an int, or None when the PCM is an alias whose device is
    decided by ALSA configuration. [] for a PCM with no hardware. ValueError when unparseable."""
    if type(path) is not str or not path or len(path) > MAX_PATH or depth > 3:
        raise ValueError('bad ALSA path')
    path = UCM_PREFIX.sub('', path.strip(), count=1)
    m = PLUGIN.fullmatch(path)
    if not m:
        raise ValueError('bad ALSA path')
    plugin, rest = m.group(1).lower(), m.group(2)
    if plugin in NO_HARDWARE:
        return []
    if plugin == 'plug':
        if not rest:
            raise ValueError('plug without a slave')
        slave = rest.strip()
        if slave.upper().startswith('SLAVE='):
            slave = slave[6:]
        return parse_alsa_path(_unquote(slave), depth + 1)
    named, positional = {}, []
    for tok in _split(rest or ''):
        key, eq, value = tok.partition('=')
        if eq and re.fullmatch(r'\s*[A-Za-z_]+\s*', key):
            named[key.strip().upper()] = _unquote(value)
        elif tok.strip():
            positional.append(_unquote(tok))
    card = named.get('CARD', positional[0] if positional else None)
    if plugin in DIRECT:
        dev = named.get('DEV', named.get('DEVICE', positional[1] if len(positional) > 1 else None))
        return [(card, _int(dev) if dev is not None else None)]
    return [(card, None)]            # front, sysdefault, default, surround*, iec958, hdmi, card-specific


def _card_class(card, expect, card_index):
    """'speaker', 'other' or 'unknown' for a card as written in a path or property."""
    if card is None:
        return 'unknown'                 # the ALSA default card: could be any card
    if type(card) is int or re.fullmatch(r'\s*[0-9]{1,3}\s*', card):
        if card_index is None or _int(str(card_index)) is None:
            return 'unknown'
        return 'speaker' if int(card) == int(card_index) else 'other'
    return 'speaker' if card.strip() == expect.card else 'other'


CARD_INDEX_KEYS = ('alsa.card', 'api.alsa.pcm.card', 'api.alsa.card')
CARD_NAME_KEYS = ('alsa.id', 'api.alsa.card.id', 'alsa.card_name', 'api.alsa.card.name')
DEVICE_KEYS = ('alsa.device', 'api.alsa.pcm.device')


def node_route(props, device_props, expect=EXPECT, card_index=None):
    """How a node reaches ALSA: ('none',), ('other',), ('unresolved',) or ('speaker', devices) where
    devices is a set of ints and None (None: an alias or a missing device on the speaker card)."""
    alsa, speaker, unresolved = False, False, False
    devices = set()
    path_devices = None
    for source in (props, device_props or {}):
        path = source.get('api.alsa.path')
        if path is not None:
            alsa = True
            try:
                pairs = parse_alsa_path(path)
            except ValueError:
                unresolved = True
                pairs = []
            for card, dev in pairs:
                cls = _card_class(card, expect, card_index)
                if cls == 'speaker':
                    speaker = True
                    if source is props:
                        path_devices = (path_devices or set()) | {dev}
                elif cls == 'unknown':
                    unresolved = True
        for key in CARD_INDEX_KEYS:
            if key in source:
                alsa = True
                i = _int(source[key])
                cls = 'unknown' if i is None else _card_class(i, expect, card_index)
                speaker |= cls == 'speaker'
                unresolved |= cls == 'unknown'
        for key in CARD_NAME_KEYS:          # names only ever add a match, never clear one
            if _text(source.get(key)) == expect.card:
                alsa = speaker = True
    factory = _text(props.get('factory.name')) or ''
    if factory.startswith('api.alsa.'):
        alsa = True
    if not speaker:
        if unresolved or (alsa and not _has_route(props, device_props)):
            return ('unresolved',)
        return ('other',) if alsa else ('none',)
    if path_devices is not None:
        devices |= path_devices
    for key in DEVICE_KEYS:
        if key in props:
            devices.add(_int(props[key]))
    if not devices:
        devices.add(None)                    # on the speaker card with no device: unrecognized
    return ('speaker', devices)


def _has_route(props, device_props):
    keys = ('api.alsa.path', *CARD_INDEX_KEYS)
    return any(k in props for k in keys) or any(k in (device_props or {}) for k in keys)


# ---- review ----

class _Row:
    def __init__(self, name):
        self.name, self.fails, self.unsure, self.detail = name, set(), set(), {}

    def status(self):
        return 'fail' if self.fails else 'inconclusive' if self.unsure else 'pass'

    def out(self):
        status = self.status()
        return {'name': self.name, 'ok': status == 'pass', 'status': status,
                'reasons': sorted(self.fails | self.unsure), **self.detail}


def parse(text):
    """(dump, reason): the parsed dump, or None and a fixed reason code. Duplicate keys are refused."""
    if type(text) is not str or len(text) > MAX_TEXT:
        return None, 'graph-unreadable'

    def unique(pairs):
        d = dict(pairs)
        if len(d) != len(pairs):
            raise KeyError('duplicate')
        return d
    def reject(_):
        raise ValueError('non-finite')
    try:
        return json.loads(text, object_pairs_hook=unique, parse_constant=reject), None
    except KeyError:
        return None, 'graph-duplicate-key'
    except (ValueError, RecursionError, TypeError):
        return None, 'graph-unreadable'


def review_text(text, *, card_index=None, ran=True, expect=EXPECT):
    """Review pw-dump output text. See review()."""
    dump, reason = parse(text)
    return review(dump, card_index=card_index, ran=ran, expect=expect, unreadable=reason)


def review(dump, *, card_index=None, ran=True, expect=EXPECT, unreadable=None):
    """The review of one parsed pw-dump. Never raises; never copies client data into the result."""
    try:
        return _review(dump, card_index, ran, expect, unreadable)
    except Exception:  # noqa: BLE001 - the message could carry dump content, so it is dropped
        rows = {n: _Row(n) for n in ROWS}
        for r in rows.values():
            r.unsure.add('review-error')
        return _finish(rows, 'unknown', {})


def _review(dump, card_index, ran, expect, unreadable):
    rows = {n: _Row(n) for n in ROWS}
    dump_row = rows['pw-dump']
    if not ran:
        dump_row.unsure.add('pw-dump-not-run')
    fatal = unreadable or ('graph-unreadable' if dump is None else 'graph-not-a-list' if type(dump) is not list
                           else 'graph-empty' if not dump else 'graph-too-large' if len(dump) > MAX_OBJECTS
                           else None)
    if fatal:
        dump_row.unsure.add(fatal)
        for r in rows.values():
            if r is not dump_row:
                r.unsure.add('graph-unavailable')
        return _finish(rows, 'unknown', {})

    # -- objects --
    seen, nodes, links, devices, clients, core = set(), {}, [], {}, set(), False
    for o in dump:
        o = _dict(o)
        oid = _int(o.get('id')) if o is not None and type(o.get('id')) is int else None
        kind = _text(o.get('type')) if o is not None else None
        if oid is None or kind is None:
            dump_row.unsure.add('object-malformed')
            continue
        if oid in seen:
            dump_row.unsure.add('object-id-duplicate')
            continue
        seen.add(oid)
        info = _dict(o.get('info'))
        if kind == T_CORE:
            if core or oid != 0 or info is None:
                dump_row.unsure.add('object-malformed')
            core = True
        elif kind == T_CLIENT:
            clients.add(oid)
        elif kind in (T_NODE, T_DEVICE):
            props = _dict((info or {}).get('props'))
            if props is None:
                dump_row.unsure.add('object-malformed')
                props = {}
            if kind == T_NODE:
                nodes[oid] = {'props': props, 'state': _text((info or {}).get('state'))}
            else:
                devices[oid] = props
        elif kind == T_LINK:
            a = _int((info or {}).get('output-node-id'))
            b = _int((info or {}).get('input-node-id'))
            state = _text((info or {}).get('state'))
            if a is None or b is None:
                dump_row.unsure.add('link-malformed')
                continue
            links.append((a, b, state if state in LINK_STATES else None))
    if not core:
        dump_row.unsure.add('core-missing')
    if not nodes:
        dump_row.unsure.add('no-nodes')
    if any(a not in nodes or b not in nodes for a, b, _ in links):
        dump_row.unsure.add('link-dangling')
    for n in nodes.values():
        for key, pool in (('client.id', clients), ('device.id', devices)):
            if key in n['props']:
                ref = _int(n['props'][key])
                if ref is None or ref not in pool:
                    dump_row.unsure.add('reference-dangling')

    # -- protection nodes by name --
    ids = {k: [] for k in KNOWN}
    for i, n in nodes.items():
        name = _text(n['props'].get('node.name'))
        if name in ids:
            ids[name].append(i)
    stage = rows['protect-stage']
    if any(len(v) > 1 for v in ids.values()):
        stage.fails.add('known-node-duplicate')
    label_of = {i: k for k, v in ids.items() for i in v}

    def label(i):
        return label_of.get(i, OTHER if i in nodes else 'unknown')

    # -- PCM ownership --
    speaker_row, sense_row = rows['speaker-pcm-owner'], rows['sense-pcm-owner']
    owners = {expect.speaker_device: set(), expect.sense_device: set()}
    routes = {}
    for i, n in nodes.items():
        dev_props = devices.get(_int(n['props'].get('device.id'))) if 'device.id' in n['props'] else None
        route = node_route(n['props'], dev_props, expect, card_index)
        routes[i] = route
        if route[0] == 'unresolved':
            speaker_row.unsure.add('pcm-route-unresolved')
            sense_row.unsure.add('pcm-route-unresolved')
        elif route[0] == 'speaker':
            for dev in route[1]:
                if dev in owners:
                    owners[dev].add(i)
                elif dev is None or dev not in expect.other_devices:
                    speaker_row.fails.add('pcm-route-unrecognized')
                    sense_row.fails.add('pcm-route-unrecognized')
    for row, dev, name, wrong in ((speaker_row, expect.speaker_device, SINK, 'sink-not-on-speaker-pcm'),
                                  (sense_row, expect.sense_device, SENSE, 'sense-not-on-sense-pcm')):
        mine = set(ids[name])
        if owners[dev] - mine:
            row.fails.add('pcm-owned-by-other-node')
        for i in mine:
            if i not in owners[dev] and routes[i][0] != 'unresolved':
                row.fails.add(wrong)
        row.detail['owners'] = {'expected': len(owners[dev] & mine), OTHER: len(owners[dev] - mine)}
    for name in (PROTECT_IN, PROTECT_OUT, HOLD):
        if any(routes[i][0] != 'none' for i in ids[name]):
            stage.fails.add('protect-node-is-alsa')

    # -- links --
    sink, sense, p_in, p_out, hold = (set(ids[k]) for k in KNOWN)

    def counts(endpoints):
        out = {}
        for i in endpoints:
            out[label(i)] = out.get(label(i), 0) + 1
        return dict(sorted(out.items()))
    into_sink = [a for a, b, _ in links if b in sink]
    from_out = [b for a, b, _ in links if a in p_out]
    from_sense = [b for a, b, _ in links if a in sense]
    # A link whose far end is missing from the dump cannot be judged either way: inconclusive.
    for row, ends, allowed, reason in (('speaker-inputs', into_sink, p_out, 'speaker-input-bypass'),
                                       ('protect-outputs', from_out, sink | hold, 'protect-output-unexpected'),
                                       ('sense-outputs', from_sense, p_in, 'sense-output-unexpected')):
        if any(i in nodes and i not in allowed for i in ends):
            rows[row].fails.add(reason)
        if any(i not in nodes for i in ends):
            rows[row].unsure.add('link-dangling')
    rows['speaker-inputs'].detail['sources'] = counts(set(into_sink))
    rows['protect-outputs'].detail['targets'] = counts(set(from_out))
    rows['sense-outputs'].detail['targets'] = counts(set(from_sense))

    # -- protect stage and state --
    groups = [_text(nodes[i]['props'].get('node.link-group')) for i in (*p_in, *p_out)]
    pair_unknown = False
    if expect.pair_by_link_group and len(p_in) == 1 and len(p_out) == 1:
        g_in, g_out = groups
        if g_in or g_out:
            if g_in != g_out:
                stage.fails.add('protect-pair-mismatch')
        else:
            pair_unknown = True
    to_sink = [s for a, b, s in links if a in p_out and b in sink]
    to_hold = any(a in p_out and b in hold for a, b, _ in links)
    sense_links = [s for a, b, s in links if a in sense and b in p_in]
    sense_bound = bool(sense_links) and all(s in LINK_READY for s in sense_links)
    sink_state = nodes[next(iter(sink))]['state'] if len(sink) == 1 else None
    if to_sink:
        state = 'protected'
        if not p_in:
            stage.fails.add('protect-stage-incomplete')
        if not all(s in LINK_READY for s in to_sink):
            stage.unsure.add('protect-link-not-established')
        if to_hold:
            stage.unsure.add('protect-output-split')
        if any(nodes[i]['state'] not in ('running', 'suspended', 'idle') for i in sink | sense | p_in | p_out):
            stage.unsure.add('protect-node-unavailable')
        # A link group alone does not prove the two halves belong to one filter.
        pair_owners = {_int(nodes[i]['props'].get('client.id')) for i in p_in | p_out}
        if len(pair_owners) != 1 or None in pair_owners:
            stage.unsure.add('protect-owner-unknown')
        if sink_state == 'error':
            stage.unsure.add('speaker-sink-error')
        if pair_unknown:
            stage.unsure.add('protect-pair-unknown')
        if expect.require_sense_bound and not sense_bound:
            stage.unsure.add('sense-unbound')
    elif to_hold:
        state = 'hold'
        stage.unsure.add('held')
        if pair_unknown:
            stage.unsure.add('protect-pair-unknown')
    elif not sink or sink_state in SINK_QUIET:
        state = 'powered-down'
        stage.unsure.add('powered-down')
    elif sink_state == 'running':
        state = 'active-without-route'
        stage.unsure.add('speaker-active-without-route')
    elif sink_state == 'error':
        state = 'error'
        stage.unsure.add('speaker-sink-error')
    else:
        state = 'unknown'
        stage.unsure.add('speaker-state-unknown')
    if dump_row.status() != 'pass':
        stage.unsure.add('graph-incomplete')

    topology = {
        'present': {k: len(v) for k, v in ids.items()},
        'links': sorted({(label(a), label(b), s or 'unknown') for a, b, s in links
                         if a in label_of or b in label_of}),
        'objects': {'nodes': len(nodes), 'links': len(links), 'devices': len(devices), 'clients': len(clients)},
    }
    topology['links'] = [list(x) for x in topology['links']]
    return _finish(rows, state, topology)


def _finish(rows, state, topology):
    checks = [rows[n].out() for n in ROWS]
    status = {c['name']: c['status'] for c in checks}
    reasons = sorted({r for c in checks for r in c['reasons']})
    if 'fail' in status.values():
        verdict, safe = 'unsafe', False
    elif any(status[n] != 'pass' for n in ROWS[:-1]):
        verdict, safe = 'inconclusive', None
    elif status['protect-stage'] == 'pass':
        verdict, safe = 'protected', True
    elif state in ('hold', 'powered-down') and set(rows['protect-stage'].unsure) == {
            'held' if state == 'hold' else 'powered-down'}:
        verdict, safe = state, True
    else:
        verdict, safe = 'inconclusive', None
    return {'schema': SCHEMA, 'verdict': verdict, 'safe': safe, 'protected_route': verdict == 'protected',
            'state': state, 'reasons': reasons, 'checks': checks, 'topology': topology}


def summary(result):
    """The evidence fields for the run's 'measured' block (no checks; those go to the v2 rows)."""
    return {k: result[k] for k in ('schema', 'verdict', 'safe', 'protected_route', 'state', 'reasons', 'topology')}


def exit_code(result):
    """0 protected, 1 unsafe, 2 anything else (powered-down, hold, inconclusive): run.py's convention."""
    return 0 if result['verdict'] == 'protected' else 1 if result['verdict'] == 'unsafe' else 2


def consistent(rows, measured, passed):
    """Cross-check redacted evidence. This cannot prove the underlying samples were genuine."""
    if (type(passed) is not bool or type(measured) is not dict or measured.get('schema') != SCHEMA
            or type(rows) is not list or len(rows) != len(ROWS)
            or measured.get('verdict') != ('protected' if passed else 'unsafe')
            or measured.get('protected_route') is not passed or measured.get('safe') is not passed):
        return False
    reasons = set()
    failed = False
    for key, row in zip(ROWS, rows):
        if type(row) is not dict or row.get('name') != key:
            return False
        status, why = row.get('status'), row.get('reasons')
        if (status not in ('pass', 'fail', 'inconclusive') or row.get('ok') is not (status == 'pass')
                or type(why) is not list or any(type(x) is not str or x not in REASONS for x in why)
                or bool(why) != (status != 'pass') or why != sorted(set(why))):
            return False
        reasons.update(why)
        failed |= status == 'fail'
    if measured.get('reasons') != sorted(reasons):
        return False
    if not passed:
        return failed
    if reasons or measured.get('state') != 'protected':
        return False

    def exact_counts(value, expected):
        return type(value) is dict and value == expected and all(type(c) is int for c in value.values())

    owners = {'expected': 1, OTHER: 0}
    if not (exact_counts(rows[1].get('owners'), owners) and exact_counts(rows[2].get('owners'), owners)
            and exact_counts(rows[3].get('sources'), {PROTECT_OUT: 1})
            and exact_counts(rows[4].get('targets'), {SINK: 1})
            and exact_counts(rows[5].get('targets'), {PROTECT_IN: 1})):
        return False
    topo = _dict(measured.get('topology')) or {}
    present = _dict(topo.get('present')) or {}
    links, counts = topo.get('links'), _dict(topo.get('objects')) or {}
    if (set(present) != set(KNOWN) or any(type(n) is not int or n != 1 and (k != HOLD or n != 0)
                                          for k, n in present.items())
            or type(links) is not list or set(counts) != {'nodes', 'clients', 'devices', 'links'}
            or any(type(v) is not int or not 0 <= v <= MAX_OBJECTS for v in counts.values())
            or counts['nodes'] < sum(present.values()) or counts['clients'] < 1
            or counts['links'] < len(links)):
        return False
    required = {(PROTECT_OUT, SINK), (SENSE, PROTECT_IN)}
    seen = set()
    for item in links:
        if (type(item) is not list or len(item) != 3 or not all(type(s) is str for s in item)
                or any(k not in (*KNOWN, OTHER) for k in item[:2])
                or item[2] not in (*LINK_STATES, 'unknown')):
            return False
        a, b, state = item
        if a in (PROTECT_OUT, SENSE) or b == SINK:
            if (a, b) not in required or state not in LINK_READY:
                return False
            seen.add((a, b))
    return seen == required
