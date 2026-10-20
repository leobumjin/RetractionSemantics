/* Operation membership comes from oracle records and explicit cut components. */
(() => {
  'use strict';
  function invalidated(before, after) {
    const nodes = new Set(), edges = new Set();
    for (const [node, events] of Object.entries(after.histories)) {
      const live = new Set(before.histories[node].filter(e => e.valid).map(e => e.id));
      for (const e of events) if (live.has(e.id) && !e.valid) {
        nodes.add(node); edges.add(e.source);
      }
    }
    return {nodes:[...nodes], edges:[...edges]};
  }
  function runs(graph, ids) {
    const wanted = new Set(ids), rows = new Map();
    graph.nodes.filter(n => wanted.has(n.id)).forEach(n => {
      if (!rows.has(n.lane)) rows.set(n.lane, []);
      rows.get(n.lane).push(n);
    });
    const result = [];
    for (const row of rows.values()) {
      row.sort((a,b) => a.layer-b.layer);
      let run = [];
      for (const n of row) {
        if (run.length && n.layer !== run.at(-1).layer+1) {result.push(run); run=[];}
        run.push(n);
      }
      if (run.length) result.push(run);
    }
    return result;
  }
  function cfPath(data,revision) {
    const before=revision.states.backward_retraction,after=revision.states.recomputation;
    const nodes=new Set([data.cf.node]),edges=new Set();
    const proven=new Set([`${data.cf.node}:${data.cf.value}`]);
    for(const node of data.graph.nodes){
      if(node.id===data.cf.node)continue;
      const old=new Set(before.histories[node.id].map(e=>e.id));
      for(const rule of data.graph.rules.filter(r=>r.head.node===node.id)){
        const p=rule.premise,h=rule.head;
        if(!proven.has(`${p.node}:${p.value}`)||after.values[p.node]!==p.value||after.disabled_rules.includes(rule.id))continue;
        const support=after.histories[node.id].some(e=>!old.has(e.id)&&e.source===rule.id&&e.value===h.value&&e.valid&&e.eligible);
        if(support){nodes.add(node.id);edges.add(rule.id);proven.add(`${h.node}:${h.value}`);}
      }
    }
    return {kind:'cf-path',nodes:[...nodes],edges:[...edges]};
  }
  function plan(data, revision, phase) {
    if (phase === 'inference') return [];
    const result = [], states = revision.states;
    const forward = invalidated(states.target_assignment, states.forward_retraction);
    const ruleIds = new Set(data.graph.rules.map(r => r.id));
    forward.edges = forward.edges.filter(id => ruleIds.has(id));
    if (forward.nodes.length) result.push({kind:'forward', ...forward});
    if (phase === 'forward_retraction') return result;
    // Edge-only components never imply that their source node was purged.
    const edges = revision.cut.components.filter(c => c.kind==='edge').map(c => c.edge_id);
    const literals = revision.cut.components.filter(c => c.kind==='literal').map(c => c.literal);
    result.push({kind:'backward', nodes:[...new Set(literals.map(l => l.node))], edges, literals});
    if (phase === 'recomputation') {
      const nodes = new Set(), addedEdges = new Set();
      for (const [node, events] of Object.entries(states.recomputation.histories)) {
        if (node === data.cf.node) continue;
        const old = new Set(states.backward_retraction.histories[node].map(e => e.id));
        for (const e of events) if (!old.has(e.id)) {nodes.add(node); if(ruleIds.has(e.source))addedEdges.add(e.source);}
      }
      result.push({kind:'recompute',nodes:[...nodes],edges:[...addedEdges]});
      result.push(cfPath(data,revision));
    }
    return result;
  }
  function boxes(data, region, positions) {
    if (region.kind==='backward') {
      const points = [];
      region.nodes.forEach(id => {const p=positions[id]; points.push({x:p.x-32,y:p.y},{x:p.x+42,y:p.y});});
      region.edges.forEach(id => {
        const rule=data.graph.rules.find(r=>r.id===id);
        const a=positions[rule.premise.node],b=positions[rule.head.node];
        points.push({x:a.x+41,y:a.y},{x:b.x-27,y:b.y});
      });
      if(!points.length)return [];
      return [{x:Math.min(...points.map(p=>p.x)), y:Math.min(...points.map(p=>p.y))-31,
        width:Math.max(...points.map(p=>p.x))-Math.min(...points.map(p=>p.x)),
        height:Math.max(...points.map(p=>p.y))-Math.min(...points.map(p=>p.y))+62,
        nodes:region.nodes}];
    }
    return runs(data.graph,region.nodes).map(run=>{
      const first=positions[run[0].id],last=positions[run.at(-1).id];
      const padding={forward:27,backward:31,recompute:37,'cf-path':29}[region.kind];
      let left=first.x-padding;
      if(region.kind==='forward'){
        const fromCF=data.graph.rules.some(r=>region.edges.includes(r.id)&&r.premise.node===data.cf.node&&r.head.node===run[0].id);
        const cf=positions[data.cf.node];
        if(fromCF&&cf.y===first.y)left=cf.x+41;
      }
      return {x:left,y:first.y-padding,width:last.x+padding+10-left,
        height:padding*2,nodes:run.map(n=>n.id)};
    });
  }
  globalThis.SymRevRegions = {plan,boxes,cfPath};
})();
