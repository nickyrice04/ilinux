"""Synthetic crash model for the DSH checkpoint change. No file, sync or clock is used.

A Python port of the turn loop (agent-loop/src/agent.ts:314-420) and of the checkpoint
policy, before and after checkpoint.patch. It is a port, not the shipped TypeScript.

A crash state is (events that survived, outside effects that happened). The backend may
write buffered events at any time, so every prefix from the last completed checkpoint to
the newest event can survive. A policy is no weaker than another when it adds no state.
"""
from collections import namedtuple

STEPS = 3
Policy = namedtuple('Policy', 'pre request tool')


class Stop(Exception):
    pass


class Choices:
    """Depth-first enumeration of every combination of choices, by replay."""

    def __init__(self):
        self.path, self.at = [], 0

    def pick(self, name, options):
        if self.at == len(self.path):
            self.path.append([name, options, 0])
        entry = self.path[self.at]
        self.at += 1
        assert entry[0] == name
        return entry[1][entry[2]]

    def advance(self):
        self.at = 0
        while self.path and self.path[-1][2] == len(self.path[-1][1]) - 1:
            self.path.pop()
        if not self.path:
            return False
        self.path[-1][2] += 1
        return True

    def key(self):
        return tuple((name, options[i]) for name, options, i in self.path)


class World:
    def __init__(self):
        self.events, self.durable, self.effects = [], 0, ()
        self.states, self.syncs, self.faults = set(), 0, []
        self.mark()

    def mark(self):
        self.states.update((n, self.effects) for n in range(self.durable, len(self.events) + 1))

    def log(self, kind):
        self.events.append(kind)
        self.mark()

    def flush(self):
        if self.durable < len(self.events):  # An empty buffer writes nothing.
            self.syncs += 1
        self.durable = len(self.events)
        self.mark()

    def effect(self, name, sealed=True):
        if sealed and self.durable != len(self.events):
            self.faults.append(name)
        self.effects += (name,)
        self.mark()


def before(world, step, claimed, downstream):
    world.flush()
    return downstream()


def staged(world, step, claimed, downstream):
    """checkpoint.patch"""
    if step == 1 or claimed > 0:
        world.flush()
        return downstream()
    accepted = False
    try:
        decision = downstream()
        accepted = decision is not None
        return decision
    finally:
        if not accepted:
            world.flush()


def wide(world, step, claimed, downstream):
    """Alternative that also skips the checkpoint for new input."""
    follows = False
    try:
        decision = downstream()
        follows = decision is not None and (decision > 0 or (step > 1 and claimed == 0))
        return decision
    finally:
        if not follows:
            world.flush()


def never(world, step, claimed, downstream):
    return downstream()


POLICIES = {
    'current': Policy(before, True, True),
    'staged': Policy(staged, True, True),
    'wide': Policy(wide, True, True),
    'no step checkpoint': Policy(never, True, True),
    'no request checkpoint': Policy(before, False, True),
    'no tool checkpoint': Policy(before, True, False),
}


def turn(world, policy, choose, hook):
    """One turn. `hook` mounts a listener that runs a command when it sees new input."""
    ends, count, claimed = None, 0, 1
    world.log('turn/start')
    try:
        while True:
            step = count + 1
            if claimed:
                world.log('inbox')

            def downstream():
                if hook and claimed:
                    world.effect(f'hook{step}', sealed=False)
                answer = choose(f'listener{step}', ('enter', 'empty', 'reject', 'throw') if claimed
                                else ('enter', 'reject', 'throw'))
                if answer == 'throw':
                    raise Stop
                return {'enter': claimed, 'empty': 0, 'reject': None}[answer]

            decision = policy.pre(world, step, claimed, downstream)
            if decision is None or (ends and not decision) or (count == 0 and not decision):
                break
            if choose(f'outer{step}', ('accept', 'reject')) == 'reject':  # A listener mounted outside the policy.
                break
            world.log('step/start')
            count = step
            try:
                if choose(f'prepare{step}', ('ok', 'throw')) == 'throw':
                    raise Stop
                for _ in range(decision):
                    world.log('user/message')
                world.log('request')
                if policy.request:
                    world.flush()
                world.effect(f'model{step}')
                tools = choose(f'tools{step}', (0, 1, 2) if step < STEPS else (0,))
                world.log('assistant/message')
                for index in range(tools):
                    world.log('tool/call')
                    if policy.tool:
                        world.flush()
                    world.effect(f'tool{step}.{index}')
                    world.log('tool/result')
                ends = None if tools else 'completed'
            finally:
                world.log('step/end')
            claimed = choose(f'steer{step}', (0, 1)) if step < STEPS else 0
            if ends and not claimed:
                break
    except Stop:
        pass
    world.log('turn/end')


def explore(hook=False):
    """Yield (choices, {policy: World}) for every path, with identical choices for each policy."""
    choices = Choices()
    while True:
        row = {}
        for name, policy in POLICIES.items():
            choices.at = 0
            world = World()
            turn(world, policy, choices.pick, hook)
            row[name] = world
        yield choices.key(), row
        if not choices.advance():
            return


def tool_turn(name, steps, tools=1):
    """Checkpoints with real work in one ordinary turn of `steps` tool steps and an answer."""
    global STEPS
    keep, STEPS = STEPS, steps + 1
    try:
        def choose(key, options):
            if key.startswith('tools'):
                return tools if int(key[5:]) <= steps else 0
            return 0 if key.startswith('steer') else options[0]
        world = World()
        turn(world, POLICIES[name], choose, False)
        return world.syncs
    finally:
        STEPS = keep


def summary(hook):
    """Count paths per policy. on_timer: the turn ended with more left to the 200 ms batch than today."""
    rows = {name: dict(new_states=0, unsafe_effects=0, on_timer=0, more_syncs=0, fewer_syncs=0) for name in POLICIES}
    total = 0
    for _, row in explore(hook):
        total += 1
        base = row['current']
        for name, world in row.items():
            r = rows[name]
            r['new_states'] += not world.states <= base.states
            r['unsafe_effects'] += bool(world.faults)
            r['on_timer'] += world.durable < base.durable
            r['more_syncs'] += world.syncs > base.syncs
            r['fewer_syncs'] += world.syncs < base.syncs
    return total, rows


if __name__ == '__main__':
    for hook in (False, True):
        total, rows = summary(hook)
        print(f'{total} paths, command hook {"mounted" if hook else "absent"}')
        for name, row in rows.items():
            print(f'  {name:22}', ' '.join(f'{k}={v}' for k, v in row.items()))
    print('waited checkpoints in a turn with N single-tool steps')
    for steps in (0, 1, 3, 10):
        print(f'  N={steps:<3}', ' '.join(f'{name}={tool_turn(name, steps)}' for name in ('current', 'staged', 'wide')))
