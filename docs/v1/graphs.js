(() => {
  'use strict';
  const host = document.getElementById('graph-explorer');
  if (!host) return;
  const byId = id => document.getElementById(id);
  const controls = Object.fromEntries(Object.entries({support:'mixed',difficulty:'fixed',split:'train',graph:'',cut:'1.0',step:'inference'})
    .map(([key,value])=>[key,{value,group:byId(`gallery-${key}`)}]));
  const previousGraph = byId('gallery-previous'), nextGraph = byId('gallery-next');
  const svg = byId('gallery-svg'), status = byId('gallery-status'), details = byId('gallery-details');
  const ns = 'http://www.w3.org/2000/svg';
  const previous = {inference:'base', forward_retraction:'target_assignment',
    backward_retraction:'forward_retraction', recomputation:'backward_retraction'};
  let catalog = [], matches = [], current = null, selected = null, activeRegion = null, request = 0;
  const cache = new Map();
  const CACHE_LIMIT = 3;
  function el(tag, attrs, parent, content) {
    const node = document.createElementNS(ns, tag);
    for (const [key,value] of Object.entries(attrs)) node.setAttribute(key,value);
    if (content !== undefined) node.textContent = content;
    parent.appendChild(node); return node;
  }
  function text(tag, content, parent, className) {
    const node = document.createElement(tag); node.textContent = content;
    if (className) node.className = className;
    parent.appendChild(node); return node;
  }
  async function json(url) {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`Unable to load graph data (${response.status}).`);
    return response.json();
  }
  function syncChoices() {
    controls.cut.disabled = ['inference','forward_retraction'].includes(controls.step.value);
    for (const [key,control] of Object.entries(controls)) {
      for (const button of control.group.children) {
        button.setAttribute('aria-pressed',String(button.value===control.value));
        button.disabled = key==='cut' && controls.cut.disabled;
      }
    }
    const index=matches.findIndex(g=>g.graph_id===controls.graph.value);
    previousGraph.disabled=index<=0;
    nextGraph.disabled=index<0||index>=matches.length-1;
  }
  function choice(key,value,label,title) {
    const button=document.createElement('button');button.type='button';button.value=value;
    button.textContent=label;
    if(title){button.title=title;button.setAttribute('aria-label',title);}
    button.addEventListener('click',()=>{
      controls[key].value=value;syncChoices();
      if(['support','difficulty','split'].includes(key))filter();
      else if(key==='graph')load();
      else render();
    });
    controls[key].group.appendChild(button);return button;
  }
  function filter() {
    const old=controls.graph.value;
    matches=catalog.filter(g=>['support','difficulty','split'].every(key=>{
      const field=key==='support'?'support_mode':key;
      return !controls[key].value||controls[key].value===g[field];
    }));
    controls.graph.group.replaceChildren();
    matches.forEach(g=>{
      const number=catalog.indexOf(g)+1;
      choice('graph',g.graph_id,String(number).padStart(2,'0'),
        `Graph ${number} · Support 1–2 · ${g.difficulty} · ${g.split} · ${g.width} × ${g.depth}`);
    });
    controls.graph.value=matches.some(g=>g.graph_id===old)?old:matches[0]?.graph_id||'';
    syncChoices();
    if(!matches.length){
      request++;current=null;svg.replaceChildren();details.replaceChildren();
      status.textContent='No graphs match these filters.';return;
    }
    load();
  }
  async function load() {
    const token = ++request;
    status.textContent = 'Loading graph…'; current = null;
    svg.replaceChildren(); details.replaceChildren();
    const entry = catalog.find(g => g.graph_id === controls.graph.value);
    if (!entry) return;
    try {
      if (!cache.has(entry.graph_id)) cache.set(entry.graph_id, await json(`../assets/v1-graphs/${entry.file}`));
      if (token !== request) return;
      current = cache.get(entry.graph_id);
      cache.delete(entry.graph_id); cache.set(entry.graph_id, current);
      while (cache.size > CACHE_LIMIT) cache.delete(cache.keys().next().value);
      selected = null;
      render();
    } catch (error) {if (token === request) status.textContent = error.message;}
  }
  function base() {
    const values = Object.fromEntries(current.graph.nodes.map(n => [n.id,'U']));
    current.graph.facts.forEach(f => {values[f.node] = f.value;}); return values;
  }
  function valueHistory(states, phase, node) {
    const phases=['inference','target_assignment','forward_retraction','backward_retraction','recomputation'];
    phase={forward_retraction:'forward_retraction',backward_retraction:'backward_retraction'}[phase]||phase;
    const history=[];
    for(const checkpoint of phases.slice(0,phases.indexOf(phase)+1)){
      const value=states[checkpoint].values[node];
      if(history.at(-1)!==value)history.push(value);
    }
    return history;
  }
  function render() {
    if (!current) return;
    const cut = controls.cut.value, phase = controls.step.value;
    const revision = current.revisions[cut];
    const endpoint={forward_retraction:'forward_retraction',backward_retraction:'backward_retraction'}[phase]||phase;
    const state=revision.states[endpoint];
    const before = previous[phase] === 'base' ? base() : revision.states[previous[phase]].values;
    syncChoices();
    svg.replaceChildren(); svg.setAttribute('class',selected?'has-focus':'');
    const width = 100 + (current.depth-1)*125, height = 148 + (current.width-1)*76;
    svg.setAttribute('viewBox',`0 0 ${width} ${height}`);
    svg.setAttribute('preserveAspectRatio','xMidYMid meet');
    el('title',{},svg,`Graph ${catalog.findIndex(g => g.graph_id===current.graph_id)+1}: ${phase.replaceAll('_',' ')}`);
    const defs = el('defs',{},svg);
    const truthColors = {T:'#009b45', F:'#ed2024'};
    for (const [value,color] of Object.entries(truthColors)) {
      const marker = el('marker',{id:`gallery-arrow-${value}`,viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:5,markerHeight:5,orient:'auto'},defs);
      el('path',{d:'M0 0 L10 5 L0 10 Z',fill:color},marker);
    }
    const inactiveArrow=el('marker',{id:'gallery-arrow-inactive',viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:5,markerHeight:5,orient:'auto'},defs);
    el('path',{d:'M0 0 L10 5 L0 10 Z',fill:'#b9c0b2'},inactiveArrow);
    const positions = Object.fromEntries(current.graph.nodes.map(n => [n.id,{x:50+n.layer*125,y:92+n.lane*76}]));
    const regions=globalThis.SymRevRegions.plan(current,revision,phase);
    if(!regions.some(r=>r.kind===activeRegion))activeRegion=null;
    const legend=byId('gallery-operation-legend');
    legend.replaceChildren();
    legend.hidden=!regions.length;
    const labels={forward:['1','Forward Retraction'],
      backward:['2','Backward Retraction'],recompute:['3','Recompute'],'cf-path':['CF','CF-path']};
    for(const region of regions){
      const [code,name]=labels[region.kind];
      const choice=text('button','',legend,`gallery-operation-key ${region.kind}`);
      choice.type='button';
      choice.setAttribute('aria-pressed',String(activeRegion===region.kind));
      choice.title=`${name}: ${region.nodes.length} nodes, ${region.edges.length} edges. ${region.kind==='cf-path'?'Rule-derived support from the assigned CF literal. Includes same-value conclusions; excludes support loss and U without a derivation. ':''}Click to isolate; click again to show all regions.`;
      text('span',code,choice,'gallery-operation-number');
      text('span',name,choice);
      choice.addEventListener('click',()=>{activeRegion=activeRegion===region.kind?null:region.kind;render();});
      if(activeRegion&&activeRegion!==region.kind)continue;
      const group=el('g',{class:`gallery-operation-region ${region.kind}`,
        'data-region-kind':region.kind,'data-region-nodes':region.nodes.join(','),
        'data-region-edges':region.edges.join(','),'data-region-sources':(region.sources||[]).join(',')},svg);
      const literalInfo=(region.literals||[]).map(l=>`${l.node} = ${l.value}`).join(', ');
      el('title',{},group,`${name}: ${region.nodes.length} nodes; ${region.edges.length} edges${literalInfo?`; signed literal cuts: ${literalInfo}`:''}`);
      for(const box of globalThis.SymRevRegions.boxes(current,region,positions)){
        el('rect',{x:box.x,y:box.y,width:box.width,height:box.height,rx:9},group);
      }
    }
    const focusedEdges=new Set(regions.find(r=>r.kind===activeRegion)?.edges||[]);
    svg.setAttribute('class',`${selected?'has-focus ':''}${activeRegion?'has-region-focus':''}`);
    for (let layer=0; layer<current.depth; layer++) el('text',{x:50+layer*125,y:15,'text-anchor':'middle',class:'gallery-layer'},svg,layer===0?'Base facts':`Layer ${layer}`);
    const pairs = new Map();
    current.graph.rules.forEach(rule => {
      const key = `${rule.premise.node}:${rule.head.node}`;
      if (!pairs.has(key)) pairs.set(key,[]);
      pairs.get(key).push(rule.id);
    });
    const governing = new Set(), supported = new Set();
    for (const [node,events] of Object.entries(state.histories)) {
      for(const event of events)if(event.valid&&event.eligible)supported.add(event.source);
      const e = events.find(e => e.id === state.governors[node]); if (e&&e.valid&&e.eligible) governing.add(e.source);
    }
    current.graph.rules.forEach(rule => {
      const a = positions[rule.premise.node], b = positions[rule.head.node];
      const pair = pairs.get(`${rule.premise.node}:${rule.head.node}`);
      const offset = (pair.indexOf(rule.id)-(pair.length-1)/2)*8;
      const x1=a.x+41, x2=b.x-28, mid=(x1+x2)/2;
      const gradientId = `gallery-rule-${rule.id}`;
      const gradient = el('linearGradient',{id:gradientId,gradientUnits:'userSpaceOnUse',
        x1,y1:a.y+offset,x2,y2:b.y+offset},defs);
      // Coincident middle stops give an exact two-color split, without blending.
      for (const [position,value] of [['0%',rule.premise.value],['50%',rule.premise.value],['50%',rule.head.value],['100%',rule.head.value]]) {
        el('stop',{offset:position,'stop-color':truthColors[value]},gradient);
      }
      const cutRule = state.disabled_rules.includes(rule.id);
      const related = rule.premise.node === selected || rule.head.node === selected;
      const premiseMatches=state.values[rule.premise.node]===rule.premise.value;
      const active=!cutRule&&premiseMatches&&supported.has(rule.id);
      const path = el('path',{d:`M${x1} ${a.y+offset} C${mid} ${a.y+offset} ${mid} ${b.y+offset} ${x2} ${b.y+offset}`,
        class:`gallery-edge ${active?'active':'inactive'}${active&&governing.has(rule.id)?' governing':''}${cutRule?' cut':''}${related?' incident':''}${related&&active?' related':''}${focusedEdges.has(rule.id)?' region-related':''}`,
        'data-rule-id':rule.id,'data-active':String(active),'data-premise-matches':String(premiseMatches),
        style:`stroke:${active?`url(#${gradientId})`:'#b9c0b2'}`,'marker-end':`url(#gallery-arrow-${active?rule.head.value:'inactive'})`},svg);
      el('title',{},path,`${rule.id}: ${rule.premise.node} = ${rule.premise.value} → ${rule.head.node} = ${rule.head.value}${cutRule?' · cut':active?(phase==='forward_retraction'||phase==='backward_retraction'?' · surviving existing support (no new inference)':' · active support'):!premiseMatches?' · inactive: premise does not match':' · inactive: no surviving support'}`);
    });
    const historyCapacity=Math.max(4,...Object.values(state.histories).map(events=>events.length));
    current.graph.nodes.forEach(n => {
      const p=positions[n.id], value=state.values[n.id];
      const liveBase=current.graph.facts.some(f=>f.node===n.id&&!state.disabled_facts.includes(f.id));
      const node=el('g',{transform:`translate(${p.x},${p.y})`,class:`gallery-node value-${value}${liveBase?' base':''}${n.id===selected?' selected':''}${n.id===current.cf.node?' cf':''}${before[n.id]!==value?' changed':''}`,
        tabindex:0,role:'button','aria-label':`${n.id}: ${value}, ${before[n.id]===value?'BM':'BU'}${n.id===current.cf.node?', CF target':''}`,'aria-pressed':String(n.id===selected)},svg);
      el('rect',{x:-22,y:-22,width:44,height:44,rx:12},node);
      const history=valueHistory(revision.states,phase,n.id);
      node.setAttribute('data-value-history',history.join(''));
      if(phase!=='inference'&&history.length>1){
        const earlier=history.slice(0,-1);
        const old=el('g',{class:'gallery-previous-value','data-previous-values':earlier.join('')},node);
        const spacing=earlier.length===1?0:Math.min(15,30/(earlier.length-1));
        const fontSize=earlier.length===1?18:earlier.length===2?14:11;
        const centers=earlier.map((_,i)=>(i-(earlier.length-1)/2)*spacing);
        earlier.forEach((v,i)=>{
          const x=centers[i];
          el('text',{x,y:7,'text-anchor':'middle','dominant-baseline':'central',
            class:`gallery-history-value gallery-truth-${v}`,style:`font-size:${fontSize}px`},old,v);
          const half=fontSize*.35;
          el('path',{d:`M ${x-half} ${7+half} L ${x+half} ${7-half}`,
            class:'gallery-value-slash'},old);
        });
        node.setAttribute('data-replacement-count',String(earlier.length));
        el('text',{x:earlier.length===1?8:centers.at(-1),y:-11,'text-anchor':'middle','dominant-baseline':'central',
          class:`gallery-replacement-value gallery-truth-${value}`},node,value);
      }else{
        el('text',{x:0,y:0,'text-anchor':'middle','dominant-baseline':'central',class:'gallery-node-value'},node,value);
      }
      const supportCells=globalThis.SymRevBeliefHistory.cells(state,n.id);
      const cellLayout=globalThis.SymRevBeliefHistory.layout(supportCells.length,historyCapacity);
      const bar=el('g',{class:'gallery-belief-bar','aria-label':'Support history, oldest at bottom',
        'data-record-count':supportCells.length},node);
      el('rect',{x:26.5,y:-22.5,width:11,height:45,rx:2,class:'gallery-belief-track',
        style:'fill:#f3f4ef;stroke:#e0e4da;stroke-width:.5'},bar);
      supportCells.forEach((cell,index)=>{
        const {y,height}=cellLayout[index];
        const active=cell.valid&&cell.eligible;
        const segment=el('g',{class:`gallery-belief-cell${cell.current?' current':''}${!active?' retracted':''}`,
          'data-event-id':cell.id,'data-source':cell.source,'data-value':cell.value,
          'data-valid':String(cell.valid),'data-eligible':String(cell.eligible),
          'aria-label':`${cell.source}: ${cell.value}, ${cell.current?'current':active?'retained':'retracted'}`},bar);
        const color={T:'#009b45',F:'#ed2024',U:'#222'}[cell.value];
        el('rect',{x:27,y,width:10,height,rx:Math.min(1.5,height/4),
          style:`fill:${active?color:'#e4e5e0'};fill-opacity:${cell.current?1:active ? .65 : 1};stroke:${cell.current?'#172216':active?color:'#c8cdc1'};stroke-width:${cell.current?1:.4}`},segment);
        if(height>=5)el('text',{x:32,y:y+height/2,'text-anchor':'middle','dominant-baseline':'central',
          class:'gallery-belief-value',style:`font-size:${Math.min(7,height*.7)}px;fill:${active?'white':'#8c9386'}`},segment,cell.value);
        if(!active)el('path',{d:`M28 ${y+height-1} L36 ${y+1}`,class:'gallery-belief-retracted-mark'},segment);
        const reason=cell.premise?`${cell.premise.node} = ${cell.premise.value}`:cell.source==='CF'?'CF assignment':'Base fact';
        el('title',{},segment,`${cell.id} · ${cell.source} · ${cell.value} because ${reason} · ${cell.current?'current':active?'retained':'retracted'}`);
      });
      if(n.id===current.cf.node) el('text',{x:0,y:36,'text-anchor':'middle',class:'gallery-cf-label'},node,'CF');
      el('title',{},node,`${n.id} · History: ${history.join(' → ')} · This step: ${before[n.id]} → ${value} · ${before[n.id]===value?'BM':'BU'}`);
      const choose=()=>{selected=selected===n.id?null:n.id; render();};
      node.addEventListener('click',choose);
      node.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();choose();svg.querySelector(`[aria-label^="${n.id}:"]`)?.focus();}});
    });
    const graphNo=catalog.findIndex(g=>g.graph_id===current.graph_id)+1;
    const changed=Object.keys(state.values).filter(n=>before[n]!==state.values[n]).length;
    status.textContent=`Graph ${graphNo} of ${catalog.length} · ${current.width*current.depth} nodes · ${current.graph.rules.length} signed rules · ${changed} BU / ${current.width*current.depth-changed} BM${controls.cut.disabled?' · cut-independent':` · cut=${cut}`}`;
    if(!controls.cut.disabled){
      const parts=revision.cut.components;
      status.textContent+=` · ${parts.filter(c=>c.kind==='edge').length} edge cuts / ${parts.filter(c=>c.kind==='literal').length} literal cuts`;
    }
    showDetails(state,before,revision,phase);
  }
  function showDetails(state,before,revision,phase) {
    details.replaceChildren();
    if (!selected) {text('p','Select a node to inspect its value, justifications and phase workload.',details,'detail-note');return;}
    const value=state.values[selected], node=current.graph.nodes.find(n=>n.id===selected);
    text('h3',selected,details);
    text('p',`${before[selected]} → ${value} · ${before[selected]===value?'BM · unchanged':'BU · value changed'}`,details,'gallery-node-summary');
    const history=valueHistory(revision.states,phase,selected);
    text('p',`Value history: ${history.join(' → ')} · ${history.length-1} value changes`,details,'detail-note');
    text('p',`Layer ${node.layer} · ${selected===current.cf.node?'CF target':'Query node'}`,details,'detail-note');
    text('h4','Support history · newest first',details);
    text('p',`${state.histories[selected].filter(e=>e.valid&&e.eligible).length} surviving supports / ${state.histories[selected].length} recorded activations`,details,'detail-note');
    const list=document.createElement('ul');list.className='gallery-beliefs';details.appendChild(list);
    const events=state.histories[selected];
    if(!events.length) text('li','No belief records · U',list);
    [...events].reverse().forEach(e=>{
      const governing=e.id===state.governors[selected];
      const reason=e.premise?`${e.premise.node} = ${e.premise.value}`:e.source==='CF'?'CF assignment':'Base fact';
      const item=text('li',`${e.value} · ${e.source} · ${reason} · ${governing?'current':!e.valid?'retracted':!e.eligible?'ineligible':'retained'}`,list);
      if(!e.valid)item.className='retracted';
    });
    text('h4','Rules touching this node',details);
    const ruleList=document.createElement('ul');ruleList.className='gallery-rules';details.appendChild(ruleList);
    current.graph.rules.filter(r=>r.head.node===selected||r.premise.node===selected).forEach(r=>{
      text('li',`${r.premise.node} = ${r.premise.value} → ${r.head.node} = ${r.head.value}${state.disabled_rules.includes(r.id)?' · cut':''}`,ruleList);
    });
    if(['backward_retraction','recomputation'].includes(phase)){
      text('h4','Backward cut targets',details);
      const parts=document.createElement('ul');parts.className='gallery-rules';details.appendChild(parts);
      revision.cut.components.forEach(c=>{
        if(c.kind==='edge'){
          const r=current.graph.rules.find(r=>r.id===c.edge_id);
          text('li',`${c.depth.toFixed(1)} · edge ${r.premise.node} → ${r.head.node}`,parts);
        }else text('li',`${c.depth.toFixed(1)} · signed belief ${c.literal.node} = ${c.literal.value}`,parts);
      });
    }
    text('h4','Phase workload',details);
    const phases=[phase];
    const inspected=new Set(phases.flatMap(p=>revision.workload[p].evaluated_node_ids));
    const visits=phases.reduce((sum,p)=>sum+revision.workload[p].node_evaluations,0);
    text('p',`Step total: ${inspected.size} distinct nodes · ${visits} node evaluations`,details,'detail-note');
    for(const part of phases){
      const work=revision.workload[part];
      const label=part.replaceAll('_',' ');
      text('p',`${label}: ${work.nodes_evaluated} nodes inspected · ${work.nodes_value_changed} values changed · ${work.beliefs_added} beliefs added`,details,'detail-note');
    }
    text('p',`Graph ID: ${current.graph_id}`,details,'gallery-id');
  }
  const choices = {
    support:[['mixed','1–2']],
    difficulty:[['fixed','5 × 6']],
    split:[['train','Train'],['validation','Validation'],['test','Test']],
    step:[['inference','1 · Infer'],['forward_retraction','2 · Forward'],
      ['backward_retraction','3 · Backward'],['recomputation','4 · Recompute']],
    cut:[['0.5','0.5'],['1.0','1.0'],['1.5','1.5'],['2.0','2.0']]
  };
  for(const [key,options] of Object.entries(choices))options.forEach(([value,label])=>choice(key,value,label));
  function moveGraph(delta){
    const index=matches.findIndex(g=>g.graph_id===controls.graph.value);
    const next=matches[index+delta];if(!next)return;
    controls.graph.value=next.graph_id;syncChoices();load();
  }
  previousGraph.addEventListener('click',()=>moveGraph(-1));
  nextGraph.addEventListener('click',()=>moveGraph(1));
  syncChoices();
  json('../assets/v1-graphs/index.json?v=preview-3').then(index=>{
    catalog=index.graphs; if(!catalog.length)throw new Error('No graphs available.'); filter();
  }).catch(error=>{status.textContent=error.message;});
})();
