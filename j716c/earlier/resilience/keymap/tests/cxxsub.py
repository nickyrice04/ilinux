"""A strict interpreter for the small C++ subset of the keymap functions under test (nothing is compiled).

It runs the real function bodies, cut from the baseline or patched source text, against Python fakes. It supports
blocks, if (with LIKELY/UNLIKELY)/else, while, do-while, return, continue, break, declarations
(`[const] TYPE[*|&] name [= expr] {, name [= expr]}`) and expression statements. Expressions: = += -= |=, ?:,
short-circuit || and &&, | &, == !=, < > <= >=, + -, unary ! -, calls, . -> member access, :: qualified names,
sc<T>(x) / static_cast<T>(x) and literals. Anything else raises CxxError, so a source change the interpreter
does not understand fails loudly instead of being guessed at. A step budget turns an unbounded loop into an error.
RAII: by-value locals whose value has destroy() are destroyed in reverse order when their scope ends, including
on return.
"""
import ast
import re

TYPES = {'auto', 'bool', 'int', 'char', 'void', 'size_t', 'ssize_t', 'off_t', 'uint32_t', 'int32_t', 'uintptr_t',
         'CFileDescriptor', 'Hyprutils::OS::CFileDescriptor', 'std::string_view', 'std::string',
         'wl_keyboard_keymap_format'}
TOKEN = re.compile(r'''
  (?P<ws>\s+|//[^\n]*|/\*.*?\*/)
| (?P<str>"(?:[^"\\\n]|\\.)*")
| (?P<chr>'(?:[^'\\\n]|\\.)')
| (?P<num>0[xX][0-9a-fA-F]+[uUlL]*|\d+[uUlL]*)
| (?P<id>[A-Za-z_]\w*)
| (?P<op>::|->|&&|\|\||==|!=|<=|>=|\+=|-=|\|=|\+\+|--|[{}()\[\];,.<>=!+\-*/&|?:~%^])
''', re.S | re.X)
LEVELS = [('||',), ('&&',), ('|',), ('&',), ('==', '!='), ('<', '>', '<=', '>='), ('+', '-')]


class CxxError(Exception):
    pass


class Tok:
    __slots__ = ('kind', 'value', 'pos')

    def __init__(self, kind, value, pos):
        self.kind, self.value, self.pos = kind, value, pos

    def __repr__(self):
        return f'{self.kind}:{self.value}@{self.pos}'


def tokenize(text):
    out, i = [], 0
    while i < len(text):
        m = TOKEN.match(text, i)
        if not m:
            raise CxxError(f'cannot tokenize at {i}: {text[i:i + 20]!r}')
        if m.lastgroup != 'ws':
            out.append(Tok(m.lastgroup, m.group(), i))
        i = m.end()
    out.append(Tok('eof', '', len(text)))
    return out


def extract(source, signature):
    """(parameter names, body text) of the function whose definition starts with `signature`."""
    if source.count(signature) != 1:
        raise CxxError(f'signature found {source.count(signature)} times: {signature}')
    start = source.index(signature)
    lp = source.index('(', start)
    depth, i = 0, lp
    while True:
        c = source[i]
        depth += c == '('
        depth -= c == ')'
        i += 1
        if depth == 0:
            break
    params = [p.strip() for p in source[lp + 1:i - 1].split(',') if p.strip()]
    names = [re.findall(r'[A-Za-z_]\w*', p)[-1] for p in params]
    brace = source.index('{', i)
    depth, j, n = 0, brace, len(source)
    while j < n:
        c = source[j]
        if source.startswith('//', j):
            j = source.index('\n', j)
            continue
        if source.startswith('/*', j):
            j = source.index('*/', j) + 2
            continue
        if c in '"\'':
            k = j + 1
            while source[k] != c:
                k += 2 if source[k] == '\\' else 1
            j = k + 1
            continue
        depth += c == '{'
        depth -= c == '}'
        j += 1
        if depth == 0:
            return names, source[brace + 1:j - 1]
    raise CxxError('unbalanced braces')


# ------------------------------------------------------------------------------------------------ parser
class Parser:
    def __init__(self, text):
        self.t, self.i = tokenize(text), 0

    def peek(self, k=0):
        return self.t[min(self.i + k, len(self.t) - 1)]

    def pv(self, k=0):
        return self.peek(k).value

    def next(self):
        tok = self.t[self.i]
        self.i += 1
        return tok

    def accept(self, v):
        if self.pv() == v and self.peek().kind != 'str':
            self.i += 1
            return True
        return False

    def expect(self, v):
        if not self.accept(v):
            raise CxxError(f'expected {v!r}, got {self.peek()!r}')

    def ident(self):
        tok = self.next()
        if tok.kind != 'id':
            raise CxxError(f'expected identifier, got {tok!r}')
        return tok.value

    def body(self):
        stmts = []
        while self.peek().kind != 'eof':
            stmts.append(self.statement())
        return ('block', stmts)

    def statement(self):
        v = self.pv()
        if v == '{':
            self.next()
            stmts = []
            while not self.accept('}'):
                if self.peek().kind == 'eof':
                    raise CxxError('unterminated block')
                stmts.append(self.statement())
            return ('block', stmts)
        if v == 'if':
            self.next()
            if self.pv() in ('UNLIKELY', 'LIKELY'):
                self.next()
            self.expect('(')
            cond = self.expr()
            self.expect(')')
            then = self.statement()
            other = self.statement() if self.accept('else') else None
            return ('if', cond, then, other)
        if v == 'while':
            self.next()
            self.expect('(')
            cond = self.expr()
            self.expect(')')
            return ('while', cond, self.statement())
        if v == 'do':
            self.next()
            loop = self.statement()
            self.expect('while')
            self.expect('(')
            cond = self.expr()
            self.expect(')')
            self.expect(';')
            return ('do', loop, cond)
        if v == 'return':
            self.next()
            e = None if self.pv() == ';' else self.expr()
            self.expect(';')
            return ('return', e)
        if v in ('continue', 'break'):
            self.next()
            self.expect(';')
            return (v,)
        if v in ('for', 'switch', 'goto', 'try', 'throw', 'case', 'default'):
            raise CxxError(f'unsupported statement {v!r}')
        decl = self.declaration()
        if decl:
            return decl
        e = self.expr()
        self.expect(';')
        return ('expr', e)

    def declaration(self):
        save = self.i
        self.accept('const')
        if self.peek().kind != 'id':
            self.i = save
            return None
        name = self.next().value
        while self.pv() == '::' and self.peek(1).kind == 'id':
            self.i += 1
            name += '::' + self.next().value
        if name not in TYPES:
            self.i = save
            return None
        if self.pv() == '<':
            raise CxxError(f'template type {name}<...> not supported')
        decls = []
        while True:
            by_ref = False
            while self.pv() in ('*', '&'):
                by_ref |= self.next().value == '&'
            if self.peek().kind != 'id' or self.pv(1) not in ('=', ';', ','):
                if decls:
                    raise CxxError(f'bad declarator at {self.peek()!r}')
                self.i = save
                return None
            var = self.next().value
            init = self.assignment() if self.accept('=') else None
            decls.append((var, init, by_ref, name))
            if self.accept(','):
                continue
            self.expect(';')
            return ('decl', decls)

    def expr(self):
        return self.assignment()

    def assignment(self):
        lhs = self.ternary()
        if self.pv() in ('=', '+=', '-=', '|=') and self.peek().kind == 'op':
            op = self.next().value
            return ('assign', op, lhs, self.assignment())
        return lhs

    def ternary(self):
        cond = self.binary(0)
        if self.accept('?'):
            a = self.assignment()
            self.expect(':')
            return ('cond', cond, a, self.assignment())
        return cond

    def binary(self, level):
        if level == len(LEVELS):
            return self.unary()
        lhs = self.binary(level + 1)
        while self.peek().kind == 'op' and self.pv() in LEVELS[level]:
            op = self.next().value
            lhs = ('bin', op, lhs, self.binary(level + 1))
        return lhs

    def unary(self):
        if self.peek().kind == 'op' and self.pv() in ('!', '-'):
            return ('un', self.next().value, self.unary())
        if self.pv() == '(' and self.peek(1).kind == 'id' and self.peek(1).value in TYPES and self.pv(2) in (')', '*'):
            raise CxxError('C-style casts are not supported')
        return self.postfix()

    def postfix(self):
        e = self.primary()
        while True:
            v = self.pv()
            if v == '(' and self.peek().kind == 'op':
                self.next()
                args = []
                if not self.accept(')'):
                    while True:
                        args.append(self.assignment())
                        if self.accept(')'):
                            break
                        self.expect(',')
                e = ('call', e, args)
            elif v in ('.', '->'):
                self.next()
                e = ('member', e, self.ident())
            elif v in ('++', '--'):
                self.next()
                e = ('post', v, e)
            elif v == '[':
                raise CxxError('subscripts are not supported')
            else:
                return e

    def primary(self):
        tok = self.next()
        if tok.kind == 'num':
            digits = tok.value.rstrip('uUlL')
            octal = len(digits) > 1 and digits[0] == '0' and digits[1] not in 'xX'
            return ('lit', int(digits, 8) if octal else int(digits, 0))
        if tok.kind == 'str':
            s = ast.literal_eval(tok.value)
            while self.peek().kind == 'str':
                s += ast.literal_eval(self.next().value)
            return ('lit', s)
        if tok.kind == 'chr':
            return ('lit', ord(ast.literal_eval(tok.value)))
        if tok.value == '(' and tok.kind == 'op':
            e = self.expr()
            self.expect(')')
            return e
        if tok.kind == 'id':
            if tok.value in ('true', 'false'):
                return ('lit', tok.value == 'true')
            if tok.value == 'nullptr':
                return ('lit', None)
            if tok.value == 'this':
                return ('this',)
            if tok.value in ('sc', 'static_cast') and self.pv() == '<':
                self.next()
                ty, depth = [], 1
                while True:
                    t = self.next()
                    if t.kind == 'eof':
                        raise CxxError('unterminated cast')
                    depth += t.value == '<'
                    depth -= t.value == '>'
                    if depth == 0:
                        break
                    ty.append(t.value)
                self.expect('(')
                e = self.expr()
                self.expect(')')
                return ('cast', ''.join(ty), e)
            if tok.value in ('reinterpret_cast', 'const_cast', 'new', 'delete', 'sizeof', 'operator'):
                raise CxxError(f'unsupported {tok.value}')
            name = tok.value
            while self.pv() == '::' and self.peek(1).kind == 'id':
                self.i += 1
                name += '::' + self.next().value
            return ('name', name)
        raise CxxError(f'unexpected token {tok!r}')


# ------------------------------------------------------------------------------------------------ runtime
class Moved:
    def __init__(self, obj):
        self.obj = obj


class _Return(Exception):
    def __init__(self, value):
        self.value = value


class _Continue(Exception):
    pass


class _Break(Exception):
    pass


class Env:
    """Globals for the interpreted code. errno is a property of the environment."""

    def __init__(self, globals_=None, step_budget=200_000):
        self.globals = dict(globals_ or {})
        self.errno = 0
        self.steps = 0
        self.budget = step_budget
        self.construct = {'CFileDescriptor': None, 'Hyprutils::OS::CFileDescriptor': None}

    def tick(self):
        self.steps += 1
        if self.steps > self.budget:
            raise CxxError(f'step budget of {self.budget} exceeded (unbounded loop?)')


class Function:
    """An interpreted C++ function. Call it with positional arguments (and this= for a member function)."""

    def __init__(self, env, source, signature):
        self.env = env
        self.signature = signature
        self.params, text = extract(source, signature)
        self.tree = Parser(text).body()

    def __call__(self, *args, this=None):
        if len(args) != len(self.params):
            raise CxxError(f'{self.signature}: {len(args)} arguments for {self.params}')
        frame = Frame(self.env, this)
        frame.scopes.append({p: v for p, v in zip(self.params, args)})
        frame.owned.append([])
        try:
            frame.exec_block_body(self.tree[1])
        except _Return as r:
            return r.value
        finally:
            frame.pop_scope()
        return None


class Frame:
    def __init__(self, env, this):
        self.env, self.this = env, this
        self.scopes, self.owned = [], []

    # scopes and RAII
    def push_scope(self):
        self.scopes.append({})
        self.owned.append([])

    def pop_scope(self):
        self.scopes.pop()
        for obj in reversed(self.owned.pop()):
            obj.destroy()

    def lookup(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope, name
        return None

    # statements
    def exec_block_body(self, stmts):
        for s in stmts:
            self.exec(s)

    def exec(self, s):
        self.env.tick()
        kind = s[0]
        if kind == 'block':
            self.push_scope()
            try:
                self.exec_block_body(s[1])
            finally:
                self.pop_scope()
        elif kind == 'expr':
            self.eval(s[1])
        elif kind == 'decl':
            for var, init, by_ref, ty in s[1]:
                if init is None:
                    if by_ref:
                        raise CxxError(f'reference {var} without initialiser')
                    factory = self.env.construct.get(ty)
                    value = factory() if factory else None
                else:
                    value = self.eval(init)
                    if isinstance(value, Moved):
                        factory = self.env.construct.get(ty)
                        if not factory:
                            raise CxxError(f'move-construction of {ty}')
                        fresh = factory()
                        fresh.assign_from(value.obj)
                        value = fresh
                    conv = self.env.globals.get(f'__convert__{ty}')
                    if conv and not by_ref:
                        value = conv(value)
                self.scopes[-1][var] = value
                if not by_ref and hasattr(value, 'destroy'):
                    self.owned[-1].append(value)
        elif kind == 'if':
            if truth(self.eval(s[1])):
                self.exec(s[2])
            elif s[3] is not None:
                self.exec(s[3])
        elif kind == 'while':
            while truth(self.eval(s[1])):
                self.env.tick()
                try:
                    self.exec(s[2])
                except _Continue:
                    continue
                except _Break:
                    break
        elif kind == 'do':
            while True:
                self.env.tick()
                try:
                    self.exec(s[1])
                except _Continue:
                    pass
                except _Break:
                    break
                if not truth(self.eval(s[2])):
                    break
        elif kind == 'return':
            raise _Return(None if s[1] is None else unmove(self.eval(s[1])))
        elif kind == 'continue':
            raise _Continue()
        elif kind == 'break':
            raise _Break()
        else:
            raise CxxError(f'statement {kind}')

    # expressions
    def resolve(self, name):
        if name == 'errno':
            return self.env.errno
        hit = self.lookup(name)
        if hit:
            return hit[0][hit[1]]
        if self.this is not None and '::' not in name and hasattr(self.this, name):
            return getattr(self.this, name)
        if name in self.env.globals:
            return self.env.globals[name]
        raise CxxError(f'unknown name {name}')

    def store(self, target, value, op):
        kind = target[0]
        if kind == 'name' and target[1] == 'errno':
            self.env.errno = combine(self.env.errno, value, op)
            return
        if kind == 'name':
            hit = self.lookup(target[1])
            if hit:
                scope, key = hit
                scope[key] = assign(scope[key], value, op)
                return
            if self.this is not None and hasattr(self.this, target[1]):
                setattr(self.this, target[1], assign(getattr(self.this, target[1]), value, op))
                return
            raise CxxError(f'assignment to unknown name {target[1]}')
        if kind == 'member':
            obj = unmove(self.eval(target[1]))
            setattr(obj, target[2], assign(getattr(obj, target[2]), value, op))
            return
        raise CxxError(f'cannot assign to {kind}')

    def eval(self, e):
        self.env.tick()
        kind = e[0]
        if kind == 'lit':
            return e[1]
        if kind == 'name':
            return self.resolve(e[1])
        if kind == 'this':
            return self.this
        if kind == 'member':
            obj = unmove(self.eval(e[1]))
            if obj is None:
                raise CxxError(f'member {e[2]} of a null object')
            if not hasattr(obj, e[2]):
                raise CxxError(f'{type(obj).__name__} has no member {e[2]}')
            return getattr(obj, e[2])
        if kind == 'call':
            fn = self.eval(e[1])
            args = [self.eval(a) for a in e[2]]
            if not callable(fn):
                raise CxxError(f'not callable: {e[1]}')
            return fn(*args)
        if kind == 'assign':
            value = self.eval(e[3])
            self.store(e[2], value, e[1])
            return value
        if kind == 'cond':
            return self.eval(e[2]) if truth(self.eval(e[1])) else self.eval(e[3])
        if kind == 'un':
            v = unmove(self.eval(e[2]))
            return (not truth(v)) if e[1] == '!' else -v
        if kind == 'cast':
            v = unmove(self.eval(e[2]))
            if e[1] in ('size_t', 'off_t', 'int', 'uint32_t', 'int64_t', 'ssize_t', 'uintptr_t'):
                if not isinstance(v, int):
                    raise CxxError(f'cast of {type(v).__name__} to {e[1]}')
            return v
        if kind == 'post':
            old = self.eval(e[2])
            self.store(e[2], 1, '+=' if e[1] == '++' else '-=')
            return old
        if kind == 'bin':
            op = e[1]
            if op == '&&':
                return truth(self.eval(e[2])) and truth(self.eval(e[3]))
            if op == '||':
                return truth(self.eval(e[2])) or truth(self.eval(e[3]))
            a, b = unmove(self.eval(e[2])), unmove(self.eval(e[3]))
            if op == '==':
                return a == b
            if op == '!=':
                return a != b
            if op in ('<', '>', '<=', '>='):
                if not (isinstance(a, int) and isinstance(b, int)):
                    raise CxxError(f'ordering {type(a).__name__} {op} {type(b).__name__}')
                return {'<': a < b, '>': a > b, '<=': a <= b, '>=': a >= b}[op]
            if op == '+':
                return a + b
            if op == '-':
                return a - b
            if op == '|':
                return a | b
            if op == '&':
                return a & b
        raise CxxError(f'expression {kind}')


def truth(v):
    if isinstance(v, Moved):
        raise CxxError('moved-from value used as a condition')
    return bool(v) if v is not None else False


def unmove(v):
    return v.obj if isinstance(v, Moved) else v


def combine(old, value, op):
    if op == '=':
        return value
    if op == '+=':
        return old + value
    if op == '-=':
        return old - value
    if op == '|=':
        return old | value
    raise CxxError(op)


def assign(old, value, op):
    """Assignment into an existing object: move-assignment for descriptors, conversion for strings."""
    if op != '=':
        return combine(old, unmove(value), op)
    if isinstance(value, Moved):
        if not hasattr(old, 'assign_from'):
            raise CxxError(f'move-assignment into {type(old).__name__}')
        old.assign_from(value.obj)
        return old
    if hasattr(old, 'assigned'):
        return old.assigned(value)
    return value
