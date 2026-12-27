"""Offline tests for eyelinux-ui.patch. Nothing is compiled, opened or measured.

The patch is applied in memory. The new C++ and QML functions are then read out of the
patched sources and run by the small interpreter below, on the made-up readings from
../test_headroom.py. That checks their logic, not that Qt accepts or draws them.
"""
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import test_headroom as T       # Also blocks live reads.

ROOT = HERE.parents[3]
PATCH = (HERE/'eyelinux-ui.patch').read_text()
FILES = {p.split('\n', 1)[0].removeprefix('summit/eyelinux/'): p for p in PATCH.split('--- a/')[1:]}


def patched(name):
    """Apply the hunks to the current file. A hunk that has already landed is left alone."""
    text = (ROOT/'summit/eyelinux'/name).read_text()
    for hunk in re.split(r'^@@.*\n', FILES[name], flags=re.M)[1:]:
        lines = hunk.splitlines(keepends=True)
        old, new = (''.join(x[1:] for x in lines if x[0] in ' '+side) for side in '-+')
        if new not in text:
            assert text.count(old) == 1, f'{name} differs from the reviewed source'
            text = text.replace(old, new)
    return text


def added(name):
    return '\n'.join(x[1:] for x in FILES[name].splitlines() if x[:1] == '+' and x[:3] != '+++')


CPP, QML = patched('src/backend.cpp'), patched('src/Main.qml')
DANISH = json.loads(patched('src/i18n/da.json'))


# A small interpreter for the plain subset of JavaScript and C++ that the new functions use.
class Text(str):
    length = property(len)

    def arg(self, value):
        lowest = min(re.findall(r'%\d', self))
        return Text(self.replace(lowest, value))


class List(list):
    length = property(len)

    def push(self, x):
        self.append(x)

    def join(self, by):
        return Text(by.join(self))


class Number:
    def __init__(self, value):
        self.value = value

    def toLocaleString(self, locale, form, digits):
        assert form == 'f'
        text = f'{self.value:,.{digits}f}'
        return Text(text.translate(str.maketrans(',.', '.,')) if locale == 'da' else text)


class Json:                     # QJsonValue and QJsonObject
    def __init__(self, v):
        self.v = v

    def value(self, k): return Json(self.v.get(k))
    def contains(self, k): return k in self.v
    def isObject(self): return isinstance(self.v, dict)
    def toObject(self): return Json(self.v if self.isObject() else {})
    def toString(self): return self.v if isinstance(self.v, str) else ''
    def toDouble(self, other): return self.v if type(self.v) in (int, float) else other


class Map(dict):                # QVariantMap
    def value(self, k): return SimpleNamespace(toMap=lambda: Map(self.get(k) or {}))
    def contains(self, k): return k in self
    def isEmpty(self): return not self


TOKEN = re.compile(r'\s+|//.*|("(?:[^"\\]|\\.)*"|\d+(?:\.\d+)?|\w+|===|!==|[=!<>]=|&&|\|\||.)')
LEVELS = (('||',), ('&&',), ('===', '!==', '==', '!='), ('<', '>', '<=', '>='), ('+', '-'), ('*', '/'))
MATHS = {'===': lambda a, b: a == b, '!==': lambda a, b: a != b, '<': lambda a, b: a < b, '>': lambda a, b: a > b,
         '<=': lambda a, b: a <= b, '>=': lambda a, b: a >= b, '+': lambda a, b: Text(a+b) if isinstance(a, str) else a+b,
         '-': lambda a, b: a-b, '*': lambda a, b: a*b, '/': lambda a, b: a/b}
MATHS |= {'==': MATHS['==='], '!=': MATHS['!==']}


class Return(Exception):
    pass


class Code:
    def __init__(self, source):
        self.t = [m[1] for m in TOKEN.finditer(source) if m[1]] + [None]
        self.i = 0

    def take(self, *wanted):
        if self.t[self.i] in wanted:
            self.i += 1
            return self.t[self.i-1]

    def need(self, wanted):
        assert self.take(wanted), f'expected {wanted!r} near {self.t[self.i-3:self.i+3]}'

    def list(self, end):
        out = []
        while not self.take(end):
            out.append(self.expr())
            self.take(',')
        return out

    def expr(self):
        test = self.binary(0)
        if not self.take('?'):
            return test
        yes = self.expr()
        self.need(':')
        no = self.expr()
        return lambda e: yes(e) if test(e) else no(e)

    def binary(self, level):
        if level == len(LEVELS):
            return self.unary()
        left = self.binary(level+1)
        while op := self.take(*LEVELS[level]):
            left = self.joined(op, left, self.binary(level+1))
        return left

    def joined(self, op, a, b):
        if op == '||':
            return lambda e: a(e) or b(e)
        if op == '&&':
            return lambda e: a(e) and b(e)
        return lambda e: MATHS[op](a(e), b(e))

    def unary(self):
        if self.take('!'):
            x = self.unary()
            return lambda e: not x(e)
        if self.take('-'):
            x = self.unary()
            return lambda e: -x(e)
        if self.take('typeof'):
            x = self.unary()
            return lambda e: {type(None): 'undefined', bool: 'boolean', int: 'number', float: 'number'}.get(type(x(e)), 'object')
        token = self.t[self.i]
        self.i += 1
        if token == '(':
            x = self.expr()
            self.need(')')
        elif token == '[':
            items = self.list(']')
            x = lambda e: List(i(e) for i in items)
        elif token[0] == '"':
            x = lambda e: Text(json.loads(token))
        elif token[0].isdigit():
            x = lambda e: float(token) if '.' in token else int(token)
        else:
            assert re.fullmatch(r'\w+', token), token
            x = lambda e: e[token]
        while op := self.take('.', '(', '['):
            x = self.after(op, x)
        return x

    def after(self, op, x):
        if op == '(':
            args = self.list(')')
            return lambda e: x(e)(*(a(e) for a in args))
        if op == '[':
            key = self.expr()
            self.need(']')
            self.slot = x, key
            return lambda e: x(e)[key(e)]
        name = self.t[self.i]
        self.i += 1
        def member(e):
            o = x(e)
            if type(o) is dict:             # A JavaScript object. A missing key is undefined.
                return o.get(name)
            return getattr(Number(o) if type(o) in (int, float) else o, name)
        return member

    def statement(self):
        if self.take('{'):
            body = []
            while not self.take('}'):
                body.append(self.statement())
            return lambda e: [s(e) for s in body]
        if self.take('if'):
            self.need('(')
            test = self.expr()
            self.need(')')
            yes = self.statement()
            no = self.statement() if self.take('else') else lambda e: None
            return lambda e: yes(e) if test(e) else no(e)
        if self.take('const'):
            names = []
            while not names or self.take(','):
                name = self.t[self.i]
                self.i += 1
                self.need('=')
                names.append((name, self.expr()))
            self.take(';')
            return lambda e: [e.__setitem__(n, x(e)) for n, x in names]
        if self.take('return'):
            x = self.expr()
            self.take(';')
            def leave(e):
                raise Return(x(e))
            return leave
        x = self.expr()
        if self.take('='):                  # map["key"] = value
            owner, key = self.slot
            value = self.expr()
            x = lambda e: owner(e).__setitem__(key(e), value(e))
        self.take(';')
        return x

    def run(self, env):
        env = dict(env)
        try:
            while self.t[self.i] is not None:
                self.statement()(env)
        except Return as r:
            return r.args[0]
        return env


def body(source, start):
    """The text between the braces that follow start, which must occur once."""
    assert source.count(start) == 1, start
    at = begin = source.index('{', source.index(start)+len(start)-1)+1
    depth = 1
    while depth:
        depth += {'{': 1, '}': -1}.get(source[at], 0)
        at += 1
    return source[begin:at-1]


def cpp(source):
    source = re.sub(r'QVariantMap out\{(.*?)\};', lambda m: 'const out=map('+re.sub(r'\{("\w+"),(.*?)\}', r'\1,\2', m[1])+');', source)
    return re.sub(r'\b(?:const )?(?:auto|bool|double) ', 'const ', source.replace('return {};', 'return map();'))


def to_map(*pairs):
    return Map(zip(pairs[::2], pairs[1::2]))


SAMPLE = cpp(body(CPP, 'QVariantMap headroomSample(const QJsonObject &h) {'))
KEEP = CPP[CPP.index('        const bool sampled='):CPP.index('        m_info = next;')]


def parsed(data):
    return Code(SAMPLE).run({'h': Json(data).toObject(), 'map': to_map})


def arrive(data, at, before=()):
    """What backend.info holds after a successful check, as done() builds it."""
    found = parsed(data)
    fresh = Map(at=clock(at), **({'headroom': found} if found else {}))
    return Code(cpp(KEEP)).run({'next': fresh, 'm_info': Map(before)})['next']


def clock(text):
    return SimpleNamespace(text=text, toLocaleTimeString=lambda locale, form: Text(text))


def notice(info, language='en', source=QML):
    """Run the real headroomText(), amount() and number(). Return the text the window would show."""
    info = {k: dict(v) if isinstance(v, Map) else v for k, v in dict(info).items()}
    env = {'win': {'snapshot': info}, 'translator': {'language': language}, 'isFinite': lambda x: True,
           'Qt': {'locale': lambda: language}, 'qsTr': lambda s: Text(DANISH[s] if language == 'da' else s)}
    env['number'] = lambda value, digits: Code(body(source, 'function number(value, digits) {')).run({**env, 'value': value, 'digits': digits})
    env['amount'] = lambda mib: Code(body(source, 'function amount(mib) {')).run({**env, 'mib': mib})
    return Code(body(source, 'function headroomText() {')).run(env)


class Notice(unittest.TestCase):
    maxDiff = None

    def show(self, name, **kw):
        return notice(arrive(T.take(name), '14:03:12'), **kw)

    def test_shared_memory_full_while_ram_looks_fine(self):
        self.assertEqual(self.show('incident-like, after the kill'),
            'Shared memory is nearly full: 0 MiB of 61.0 GiB free. '
            'Apps can fail or close when they need more, even with 53.4 GiB of RAM available.\n'
            'Save your work if you can, then close programs you no longer need. '
            'This does not always free shared memory. If it stays low, save everything and restart when convenient.\n'
            'Measured at 14:03:12. Refresh for a new reading.')
        self.assertEqual(self.show('incident-like, after the kill', language='da').split('\n')[0],
            'Den delte hukommelse er næsten fuld: 0 MiB ud af 61,0 GiB er ledig. '
            'Programmer kan fejle eller lukke, når de skal bruge mere, selvom der er 53,4 GiB ledig RAM.')

    def test_each_reading_has_its_own_words(self):
        self.assertEqual(self.show('healthy'), '')
        facts = self.show('incident-like, RAM exhausted').split('\n')[0]
        self.assertEqual(facts, 'Shared memory is nearly full: 0 MiB of 61.0 GiB free. Apps can fail or close when they need more. '
                                'Little RAM is available: 683 MiB. Programs were recently waiting for memory, so apps can stall.')
        facts = self.show('shared files near the limit').split('\n')[0]
        self.assertEqual(facts, 'Shared memory can hold few more files. Apps can fail or close when they need more, even with 111.0 GiB of RAM available.')
        for change, start in (({'available': 700_000}, 'Little RAM is available: 683 MiB.\n'),
                              ({'some': '62.00'}, 'Programs were recently waiting for memory, so apps can stall.\n')):
            text = notice(arrive(T.H.sample(T.readings(**change), T.space), '14:03:12'))
            self.assertTrue(text.startswith(start), text)
            self.assertNotIn('hared memory', text)

    def test_every_combination_is_complete_in_both_languages(self):
        codes = ('shared-space-low', 'shared-files-low', 'ram-low', 'memory-stalls')
        for bits in range(16):
            for ram in (True, False):
                data = T.take('incident-like, after the kill')
                data['attention'] = {c: 'private' for i, c in enumerate(codes) if bits >> i & 1}
                if not ram:
                    data['ram'] = None
                dropped = not ram and 'ram-low' in data['attention']
                for language in ('en', 'da'):
                    text = notice(arrive(data, '14:03:12'), language)
                    self.assertEqual(text == '', not bits or dropped)
                    self.assertNotRegex(text, r'%\d|private|undefined|None|—')
                    for number in ('61.0', '53.4') if language == 'en' else ('61,0', '53,4'):
                        self.assertLessEqual(text.count(number), 1)

    def test_no_sample_shows_nothing(self):
        good = T.take('incident-like, after the kill')
        bad = [None, [], 'x', {}, {**good, 'schema': 'eyelinux-headroom/2'}, {**good, 'attention': None}, {**good, 'attention': ['shared-space-low']},
               {**good, 'shared_memory': None}, {**good, 'shared_memory': {'size_mib': 10, 'free_mib': 11}},
               {**good, 'shared_memory': {'size_mib': '10', 'free_mib': 1}}, {**good, 'shared_memory': {'size_mib': 1e30, 'free_mib': 1}},
               {**good, 'shared_memory': {'size_mib': True, 'free_mib': 0}}]
        for data in bad:
            with self.subTest(str(data)[:60]):
                info = arrive(data, '14:03:12')
                self.assertNotIn('headroom', info)
                self.assertEqual(notice(info), '')
        self.assertEqual(notice({}), '')        # Before the first check, and after a failed one.
        unknown = T.H.sample(T.readings(), T.mock.Mock(side_effect=OSError))
        self.assertEqual(notice(arrive(unknown, '14:03:12')), '')

    def test_older_reading_keeps_its_time(self):
        low = arrive(T.take('incident-like, after the kill'), '14:03:12')
        full_check = arrive(None, '14:09:00', low)
        again = arrive(None, '14:10:00', full_check)
        for info in (full_check, again):
            self.assertTrue(notice(info).endswith('Measured at 14:03:12. The latest check has no newer memory reading.'))
        self.assertEqual(notice(arrive(T.take('healthy'), '14:11:00', again)), '')
        self.assertIn('Measured at 14:12:00. Refresh', notice(arrive(T.take('incident-like, after the kill'), '14:12:00', again)))

    def test_control_a_wrong_rule_is_caught(self):
        for old, new, sample in (('if (!h) return ""', '', None), ('shared && !h.ram_low && typeof', 'shared && typeof', 'incident-like, RAM exhausted')):
            self.assertEqual(QML.count(old), 1)
            broken = QML.replace(old, new)
            if sample is None:
                self.assertRaises(AttributeError, notice, {}, source=broken)
            else:
                self.assertIn('even with 683 MiB of RAM', self.show(sample, source=broken))


class Patch(unittest.TestCase):
    def test_only_adds_lines(self):
        self.assertEqual(set(FILES), {'src/backend.cpp', 'src/Main.qml', 'src/i18n/da.json', 'tests/eyelinux_tests.cpp'})
        self.assertEqual([x for x in PATCH.splitlines() if x[:1] == '-' and x[:4] != '--- '], [])

    def test_starts_nothing(self):
        for name in ('src/backend.cpp', 'src/Main.qml'):
            self.assertNotRegex(added(name), r'(?i)timer|interval|process|\.start|launch|refresh\(|notif|dbus|onActive|signal\(|emit|memoryInfo|binary\(')

    def test_codes_match_the_helper(self):
        used = set(re.findall(r'low\.contains\("([\w-]+)"\)', CPP))
        self.assertEqual(used, set(T.H.ATTENTION))

    def test_words(self):
        strings = re.findall(r'qsTr\("(.*?)"\)', added('src/Main.qml'))
        self.assertEqual(sorted(strings), sorted(json.loads('{'+added('src/i18n/da.json').rstrip(',')+'}')))
        for s in strings:
            self.assertEqual(sorted(re.findall(r'%\d', s)), sorted(re.findall(r'%\d', DANISH[s])))
            self.assertNotRegex(s, r'(?i)\bsafe|\bready|\benough|\bhealthy|\bfits?\b|\bok\b|\bleak|\bjob')
            self.assertNotRegex(DANISH[s], r'(?i)\bsikker|\bklar|\bnok\b|\bsund|\bok\b|\blæk|\bjob')

    def test_layout(self):
        row = body(QML[QML.rindex('RowLayout {', 0, QML.index('"headroomNotice"')):].split('Line {')[0], 'RowLayout {')
        shown = re.search(r'visible: (.*)', row)[1]
        for page, text, expected in ((0, 'x', True), (0, '', False), (1, 'x', False)):
            self.assertEqual(bool(Code(shown).expr()({'win': {'page': page}, 'headroom': {'text': Text(text)}})), expected)
        for line in ('wrapMode: Text.WordWrap', 'Accessible.role: Accessible.AlertMessage', 'Accessible.name: text', 'text: win.headroomText()'):
            self.assertEqual(row.count(line), 1)
        self.assertEqual(row.count('Layout.fillWidth: true'), 2)
        self.assertNotRegex(row, r'elide|\bheight:|implicitHeight|maximumLineCount')
        # Below the buttons, so they do not move when the notice appears.
        order = [QML.index(x) for x in ('model: win.current.actions', '"headroomNotice"', 'model: win.current.rows', 'text: backend.problem')]
        self.assertEqual(order, sorted(order))


if __name__ == '__main__':
    unittest.main()
