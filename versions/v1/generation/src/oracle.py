"""SymRev: signed unary DAG rules, latest-valid restoration, additive external CF."""
from copy import deepcopy

from cuts import materialize_cut

SEMANTICS = 'symret_v1_support1to2_no_rhp_v1'
RHP_ENABLED = False


def opposite(value):
    return {'T': 'F', 'F': 'T'}[value]


class Oracle:
    def __init__(self, graph, *, rhp_enabled=False):
        if type(rhp_enabled) is not bool or rhp_enabled:
            raise ValueError('v1 requires RHP disabled; recency restoration remains enabled')
        self.graph = graph
        self.nodes = graph['nodes']
        self.order = [n['id'] for n in self.nodes]
        self.layers = {n['id']: n['layer'] for n in self.nodes}
        if len(set(self.order)) != len(self.order):
            raise ValueError('Duplicate node')
        self.rules = {r['id']: r for r in graph['rules']}
        if len(self.rules) != len(graph['rules']):
            raise ValueError('Duplicate rule')
        self.incoming = {n: [] for n in self.order}
        self.children = {n: set() for n in self.order}
        positions = {n: i for i, n in enumerate(self.order)}
        for rule in graph['rules']:
            p, h = rule['premise'], rule['head']
            if p['value'] not in ('T', 'F') or h['value'] not in ('T', 'F'):
                raise ValueError('Rules must use signed T/F literals')
            if self.layers[p['node']] >= self.layers[h['node']] or positions[p['node']] >= positions[h['node']]:
                raise ValueError('Rules must increase layers and follow node order')
            self.incoming[h['node']].append(rule)
            self.children[p['node']].add(h['node'])
        for incoming in self.incoming.values():
            incoming.sort(key=lambda rule: (0, int(rule['id'][1:])) if rule['id'].startswith('r') and rule['id'][1:].isdigit() else (1, rule['id']))
        for fact in graph['facts']:
            if fact['node'] not in self.layers or fact['value'] not in ('T', 'F'):
                raise ValueError('Invalid base fact')

    def empty(self):
        return {'values': dict.fromkeys(self.order, 'U'), 'governors': dict.fromkeys(self.order),
                'histories': {n: [] for n in self.order}, 'disabled_rules': [], 'disabled_facts': [], 'clock': 0,
                'trace': [], 'semantics': SEMANTICS}

    def add(self, state, node, value, source, phase, premise=None):
        state['clock'] += 1
        event = {'id': f"e{state['clock']}", 'value': value, 'source': source,
                 'phase': phase, 'valid': True, 'eligible': True,
                 'premise': deepcopy(premise), 'invalidated_by': None}
        state['histories'][node].append(event)
        self.resolve(state, node)
        state['trace'].append({'operation': 'add', 'phase': phase, 'node': node,
                               'event': event['id'], 'value': value})
        return event

    def resolve(self, state, node):
        winner = next((e for e in reversed(state['histories'][node]) if e['valid'] and e['eligible']), None)
        state['values'][node] = winner['value'] if winner else 'U'
        state['governors'][node] = winner['id'] if winner else None

    def invalidate(self, state, node, event, phase, reason):
        if event['valid']:
            event['valid'] = False
            event['invalidated_by'] = reason
            state['trace'].append({'operation': 'invalidate', 'phase': phase, 'node': node,
                                   'event': event['id'], 'value': event['value'], 'reason': reason})

    def restore(self, state, node, old_value, old_governor, phase):
        """Restore the newest surviving valid record, including the same value."""
        self.resolve(state,node)

    def maintain_node(self, state, node, phase, infer=False, rule_checks=None):
        state['trace'].append({'operation': 'inspect', 'phase': phase, 'node': node,
                               'rule_checks': (len(self.incoming[node]) if infer else 0) if rule_checks is None else rule_checks,
                               'support_checks': sum(e['valid'] for e in state['histories'][node])})
        old, governor = state['values'][node], state['governors'][node]
        for event in state['histories'][node]:
            if event['source'] not in self.rules:
                if event['source'] in state['disabled_facts']:
                    self.invalidate(state, node, event, phase, 'base_literal_cut')
                continue
            rule = self.rules[event['source']]
            premise = rule['premise']
            if rule['id'] in state['disabled_rules'] or state['values'][premise['node']] != premise['value']:
                self.invalidate(state, node, event, phase, 'rule_cut_or_premise_lost')
        self.restore(state, node, old, governor, phase)

    def reachable(self, seeds):
        reached, pending = set(), list(seeds)
        while pending:
            node = pending.pop()
            if node not in reached:
                reached.add(node); pending.extend(self.children[node])
        return reached

    def maintain(self, state, phase, scope=None):
        """Topological invalidation reaches closure on a layered DAG; no births."""
        for node in self.order:
            if scope is None or node in scope:
                self.maintain_node(state, node, phase)

    def infer(self, state, phase, protected=None, scope=None):
        for node in self.order:
            if node == protected or (scope is not None and node not in scope):
                continue
            # Resolve this node after all its premises have reached their final values.
            self.maintain_node(state, node, phase, infer=True)
            for rule in self.incoming[node]:
                p, h = rule['premise'], rule['head']
                if rule['id'] in state['disabled_rules'] or state['values'][p['node']] != p['value']:
                    continue
                if any(e['valid'] and e['source'] == rule['id'] for e in state['histories'][node]):
                    continue
                self.add(state, node, h['value'], rule['id'], phase, p)

    def recompute_cf(self,state,target):
        """Only truth-value changes caused by CF can activate outgoing rules."""
        changed={target}
        for node in self.order:
            if node==target:continue
            triggered=[r for r in self.incoming[node] if r['premise']['node'] in changed]
            if not triggered:continue
            before=state['values'][node]
            self.maintain_node(state,node,'recomputation',rule_checks=len(triggered))
            for rule in triggered:
                premise=rule['premise']
                if rule['id'] in state['disabled_rules'] or state['values'][premise['node']]!=premise['value']:continue
                if any(e['valid'] and e['source']==rule['id'] for e in state['histories'][node]):continue
                self.add(state,node,rule['head']['value'],rule['id'],'recomputation',premise)
            if state['values'][node]!=before:changed.add(node)

    def initial(self):
        state = self.empty()
        for fact in self.graph['facts']:
            self.add(state, fact['node'], fact['value'], fact['id'], 'base')
        self.infer(state, 'inference')
        return state

    def revision(self, cf, cut_depth=1.0):
        state = self.initial()
        checkpoints = {'inference': deepcopy(state)}
        target = cf['node']
        old = state['values'][target]
        if old not in ('T', 'F') or cf['value'] != opposite(old):
            raise ValueError('CF must oppose a known target value')
        cut = materialize_cut(self, state, target, cut_depth)
        # C-1: append an external record; retain every existing target record.
        self.add(state, target, cf['value'], 'CF', 'target_assignment')
        checkpoints['target_assignment'] = deepcopy(state)
        self.maintain(state, 'forward_retraction', self.reachable({target}) - {target})
        checkpoints['forward_retraction'] = deepcopy(state)
        state['disabled_rules'] = list(cut['cut_rules'])
        state['disabled_facts'] = list(cut['cut_facts'])
        # A signed literal purge removes all same-valued supports, including dormant
        # rules, while preserving opposite-valued support. Apply in topological order.
        # Restored upstream beliefs can invalidate more records in either region.
        seeds = {self.rules[r]['head']['node'] for r in cut['cut_rules']}
        seeds.update(f['node'] for f in self.graph['facts'] if f['id'] in cut['cut_facts'])
        self.maintain(state, 'backward_retraction', self.reachable(seeds))
        checkpoints['backward_retraction'] = deepcopy(state)
        # C-2: the protected assignment already exists; seed only its consequences.
        self.recompute_cf(state,target)
        checkpoints['recomputation'] = deepcopy(state)
        return checkpoints
