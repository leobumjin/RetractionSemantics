/* Compare rendered history bars with the exported oracle, including multiple supports and retractions. */
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const root=path.resolve(__dirname,'../..');
class Element {
  constructor(tag='div'){this.tag=tag;this.attrs={};this.children=[];this.events={};this.style={};}
  setAttribute(key,value){this.attrs[key]=String(value);}
  appendChild(child){this.children.push(child);return child;}
  replaceChildren(){this.children=[];}
  addEventListener(name,callback){this.events[name]=callback;}
}
const endpoints={inference:0,forward_retraction:1,backward_retraction:2,recomputation:3};
const operations=['inference','forward_retraction','backward_retraction','recomputation'];
const flush=async()=>{for(let i=0;i<5;i++)await new Promise(resolve=>setImmediate(resolve));};
async function check(version){
  const ids={},get=id=>ids[id]??=new Element();
  const page=path.join(root,'docs',version);
  const ctx={document:{getElementById:get,createElement:t=>new Element(t),createElementNS:(_,t)=>new Element(t)},
    fetch:async url=>({ok:true,json:async()=>JSON.parse(fs.readFileSync(path.resolve(page,url.split('?')[0]),'utf8'))})};
  for(const file of ['../belief-history.js','graph-regions.js','graphs.js'])vm.runInNewContext(fs.readFileSync(path.resolve(page,file),'utf8'),ctx);
  const click=(key,value)=>{
    const button=get('gallery-'+key).children.find(b=>b.value===value);
    assert(button,`${version}: missing ${key}=${value}`);assert(!button.disabled);button.events.click();
  };
  await flush();
  const assets=path.join(root,'docs/assets',version+'-graphs');
  const catalog=JSON.parse(fs.readFileSync(path.join(assets,'index.json'),'utf8'));
  let checkpoints=0,cellsChecked=0;
  for(const entry of catalog.graphs){
    for(const [key,value] of [['support',entry.support_mode],['difficulty',entry.difficulty],['split',entry.split],['graph',entry.graph_id]]){
      click(key,value);await flush();
    }
    const graph=JSON.parse(fs.readFileSync(path.join(assets,entry.file),'utf8'));
    const pairs=graph.graph.rules.map(r=>r.premise.node+':'+r.head.node);
    assert.equal(new Set(pairs).size,pairs.length,'Parallel signed edges are forbidden');
    for(const [cut,revision] of Object.entries(graph.revisions)){
      const positions=Object.fromEntries(graph.graph.nodes.map(n=>[n.id,{x:50+n.layer*125,y:92+n.lane*76}]));
      for(const phase of Object.keys(endpoints)){
        const regions=ctx.SymRevRegions.plan(graph,revision,phase);
        assert(regions.every(r=>['forward','backward','recompute','cf-path'].includes(r.kind)));
        if(phase==='inference')assert.equal(regions.length,0);
        if(phase==='forward_retraction')assert(regions.every(r=>r.kind==='forward'));
        for(const region of regions){
          if(region.kind==='backward'){
            const expected=revision.cut.components.filter(c=>c.kind==='literal').map(c=>c.literal.node).sort();
            assert.equal([...region.nodes].sort().join(','),[...new Set(expected)].join(','));
            assert.equal(region.edges.length,Math.ceil(Number(cut)));
          }
          for(const box of ctx.SymRevRegions.boxes(graph,region,positions)){
            assert(box.x>=0&&box.y>=0&&box.x+box.width<=100+(graph.depth-1)*125&&box.y+box.height<=148+(graph.width-1)*76);
            const included=graph.graph.nodes.filter(n=>{const p=positions[n.id];return p.x>box.x&&p.x<box.x+box.width&&p.y>box.y&&p.y<box.y+box.height;}).map(n=>n.id).sort();
            assert.equal(included.join(','),[...box.nodes].sort().join(','));
            const cf=positions[graph.cf.node];
            if(region.kind!=='cf-path')assert(!(cf.x+27<box.x+box.width&&cf.x+37>box.x&&cf.y+22>box.y&&cf.y-22<box.y+box.height),'Other regions must not include the CF history bar');
          }
        }
      }
      const before=revision.states.backward_retraction,after=revision.states.recomputation;
      const born=new Set();
      for(const [node,events] of Object.entries(after.histories)){
        const prior=new Set(before.histories[node].map(e=>e.id));
        for(const e of events)if(!prior.has(e.id)&&e.valid&&e.eligible)born.add(node+':'+e.source+':'+e.value);
      }
      const expectedNodes=new Set([graph.cf.node]),expectedEdges=new Set(),literals=new Set([graph.cf.node+':'+graph.cf.value]);let grew=true;
      while(grew){grew=false;for(const rule of graph.graph.rules){
        if(literals.has(rule.premise.node+':'+rule.premise.value)&&after.values[rule.premise.node]===rule.premise.value&&!after.disabled_rules.includes(rule.id)&&born.has(rule.head.node+':'+rule.id+':'+rule.head.value)){
          expectedNodes.add(rule.head.node);expectedEdges.add(rule.id);
          const literal=rule.head.node+':'+rule.head.value;
          if(!literals.has(literal)){literals.add(literal);grew=true;}
        }
      }}
      const pathRegion=ctx.SymRevRegions.cfPath(graph,revision);
      assert.equal(pathRegion.nodes.slice().sort().join(','),[...expectedNodes].sort().join(','));
      assert.equal(pathRegion.edges.slice().sort().join(','),[...expectedEdges].sort().join(','));
      for(const phase of ['inference','forward_retraction','backward_retraction'])assert(!ctx.SymRevRegions.plan(graph,revision,phase).some(r=>r.kind==='cf-path'));
      click('step','backward_retraction');click('cut',cut);
      for(const [step,last] of Object.entries(endpoints)){
        click('step',step);
        const svg=get('gallery-svg');
        const state=revision.states[step];
        const supported=new Set(Object.values(state.histories).flat().filter(e=>e.valid&&e.eligible).map(e=>e.source));
        function checkEdges(){
          const edges=svg.children.filter(n=>n.attrs['data-rule-id']);assert.equal(edges.length,graph.graph.rules.length);
          for(const edge of edges){
            const rule=graph.graph.rules.find(r=>r.id===edge.attrs['data-rule-id']);
            const matches=state.values[rule.premise.node]===rule.premise.value;
            const active=matches&&!state.disabled_rules.includes(rule.id)&&supported.has(rule.id);
            assert.equal(edge.attrs['data-active'],String(active));
            assert.equal(edge.attrs['data-premise-matches'],String(matches));
            if(!active){
              assert(edge.attrs.class.includes('inactive'));
              assert(!edge.attrs.class.split(' ').includes('related'),'Clicking an incident node must not activate a false-premise rule');
              assert.equal(edge.attrs.style,'stroke:#b9c0b2');
              assert.equal(edge.attrs['marker-end'],'url(#gallery-arrow-inactive)');
            }else assert(edge.attrs.style.startsWith('stroke:url('));
          }
        }
        checkEdges();
        const dormant=graph.graph.rules.find(r=>state.values[r.premise.node]!==r.premise.value);
        if(dormant){
          const choose=()=>svg.children.find(n=>n.attrs.class?.startsWith('gallery-node ')&&n.attrs['aria-label'].startsWith(dormant.premise.node+':')).events.click();
          choose();checkEdges();choose();checkEdges();
        }
        const nodes=svg.children.filter(n=>n.attrs.class?.startsWith('gallery-node '));
        assert.equal(nodes.length,graph.width*graph.depth);
        for(const node of nodes){
          const id=node.attrs['aria-label'].split(':')[0];
          const bar=node.children.find(c=>c.attrs.class==='gallery-belief-bar');assert(bar);
          const records=revision.states[step].histories[id];
          const cells=bar.children.filter(c=>c.attrs.class?.startsWith('gallery-belief-cell'));
          assert.equal(cells.length,records.length,'One cell per actual activation; never one per step');
          assert.equal(Number(bar.attrs['data-record-count']),records.length);
          let previousY=Infinity;
          for(let i=0;i<records.length;i++){
            const cell=cells[i],event=records[i],rect=cell.children.find(c=>c.tag==='rect');
            const value=cell.children.find(c=>c.tag==='text');
            assert(Number(rect.attrs.y)<previousY,'Activation order must rise from bottom to top');previousY=Number(rect.attrs.y);
            assert(Number(rect.attrs.y)>=-22.001&&Number(rect.attrs.y)+Number(rect.attrs.height)<=22.001);
            assert.equal(cell.attrs['data-event-id'],event.id);
            assert.equal(cell.attrs['data-source'],event.source);
            assert.equal(cell.attrs['data-value'],event.value);
            assert.equal(cell.attrs['data-valid'],String(event.valid));
            assert.equal(cell.attrs['data-eligible'],String(event.eligible));
            assert.equal(cell.attrs.class.includes(' current'),event.id===revision.states[step].governors[id]);
            assert.equal(cell.attrs.class.includes(' retracted'),!(event.valid&&event.eligible));
            assert.equal(cell.children.some(c=>c.attrs.class==='gallery-belief-retracted-mark'),!(event.valid&&event.eligible));
            if(Number(rect.attrs.height)>=5)assert.equal(value.textContent,event.value);
            const x=50+graph.graph.nodes.find(n=>n.id===id).layer*125;
            assert(x+Number(rect.attrs.x)+Number(rect.attrs.width)<=Number(svg.attrs.viewBox.split(' ')[2]));
            cellsChecked++;
          }
          const chronology=step==='inference'?['inference']:['inference','target_assignment',...operations.slice(1,last+1)];
          const history=chronology.map(p=>revision.states[p].values[id]).filter((v,i,a)=>!i||v!==a[i-1]);
          assert.equal(node.attrs['data-value-history'],history.join(''));
          assert.equal(Number(node.attrs['data-replacement-count']||0),step!=='inference'?history.length-1:0);
        }
        if(step==='recomputation'){
          const choices=get('gallery-operation-legend').children;
          const pathIndex=choices.findIndex(b=>b.className.includes('cf-path'));
          assert(pathIndex>0&&choices[pathIndex-1].className.includes('recompute'));
          choices[pathIndex].events.click();
          const visible=svg.children.filter(n=>n.attrs['data-region-kind']);
          assert.equal(visible.length,1);assert.equal(visible[0].attrs['data-region-kind'],'cf-path');
          assert.equal(visible[0].attrs['data-region-nodes'].split(',').sort().join(','),pathRegion.nodes.slice().sort().join(','));
          get('gallery-operation-legend').children.find(b=>b.className.includes('cf-path')).events.click();
        }
        checkpoints++;
      }
    }
  }
  // Multiple rules can assign the same value; retraction must preserve both records.
  const history=Array.from({length:12},(_,i)=>({id:'e'+i,source:'r'+(i%5),value:i%3?'T':'F',valid:i!==11,eligible:true,premise:null}));
  const state={histories:{X:history},governors:{X:'e10'}};
  const cells=ctx.SymRevBeliefHistory.cells(state,'X');assert.equal(cells.length,12);
  assert.equal(cells.filter(c=>c.current).length,1);assert(cells[10].current);assert(!cells[11].valid);
  assert.equal(cells[1].value,cells[2].value);assert.notEqual(cells[1].id,cells[2].id);
  const layout=ctx.SymRevBeliefHistory.layout(12,12);assert.equal(layout.length,12);
  for(const cell of layout)assert(cell.height>0&&cell.y>=-22.001&&cell.y+cell.height<=22.001);
  assert.equal(ctx.SymRevBeliefHistory.cells({histories:{X:[]},governors:{X:null}},'X').length,0,'U has no invented belief record');
  // A derived support can preserve the same value; an unsupported U is not a proof.
  const proofRules=[
    ['same','CF','T','B','T'],['old','B','T','C','F'],
    ['lost','CF','T','D','F'],['wrong','CF','F','E','T'],
    ['qf','CF','T','Q','F'],['qt','R','T','Q','T'],['z','Q','T','Z','F']
  ].map(([id,p,pv,h,hv])=>({id,premise:{node:p,value:pv},head:{node:h,value:hv}}));
  const proofNodes=['CF','R','B','C','D','E','Q','Z'];
  const event=(id,source,value,valid=true)=>({id,source,value,valid,eligible:true});
  const proofBefore={histories:Object.fromEntries(proofNodes.map(n=>[n,[]]))};
  proofBefore.histories.C=[event('old-c','old','F')];
  const proofAfter={values:{CF:'T',R:'T',B:'T',C:'F',D:'U',E:'T',Q:'T',Z:'F'},disabled_rules:[],histories:{
    CF:[],R:[],B:[event('new-b','same','T')],C:proofBefore.histories.C,
    D:[event('new-d','lost','F',false)],E:[event('new-e','wrong','T')],
    Q:[event('q-f','qf','F'),event('q-t','qt','T')],Z:[event('new-z','z','F')]
  }};
  const proof=ctx.SymRevRegions.cfPath({cf:{node:'CF',value:'T'},graph:{nodes:proofNodes.map(id=>({id})),rules:proofRules}},
    {states:{backward_retraction:proofBefore,recomputation:proofAfter}});
  assert.equal(proof.nodes.slice().sort().join(','),'B,CF,Q');
  assert.equal(proof.edges.slice().sort().join(','),'qf,same');
  console.log(`${version}: ${catalog.graph_count} graphs, ${checkpoints} checkpoints, ${cellsChecked} cells passed.`);
}
(async()=>{const registry=JSON.parse(fs.readFileSync(path.join(root,'versions/registry.json'),'utf8'));for(const version of registry.active_versions)await check(version);})().catch(error=>{console.error(error);process.exitCode=1;});
