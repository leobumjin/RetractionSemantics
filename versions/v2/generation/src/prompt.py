"""Resolve only permitted inputs; exclude answers and diagnostic workload fields."""
INPUT_FIELDS = ('query_node_id', 'query_step', 'counterfactual_node_id',
                'counterfactual_value', 'backward_retraction_type')


def model_input(query, graph, belief_base, instructions):
    if graph['graph_id'] != query['graph_id'] or belief_base['belief_base_id'] != query['belief_base_id'] or belief_base['graph_id'] != graph['graph_id']:
        raise ValueError('Graph/base/query reference mismatch')
    if instructions['query_schema'] != query['query_schema']:
        raise ValueError('Instruction/query schema mismatch')
    return {'instruction': instructions['instruction'], 'graph': graph,
            'belief_base': belief_base, 'query': {key: query[key] for key in INPUT_FIELDS}}
