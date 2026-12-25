(() => {
  const host=document.getElementById('task-visual');
  const ns='http://www.w3.org/2000/svg';
  let data=null,axis=0,cut='1.0',filter='all',support='all',outcome='all',interval='phase',selected=null,labelType=null,retractionStage='after',forwardRecompute=false,t2Recency=false,propagationGraph=false,premisePropagation=false,cfStage='after';
  const titles=['Propagation · Label Types','Conclusion retraction · downstream region','Premise retraction · upstream region','CF Rule Propagation'];
  const node=(tag,attrs,parent,text)=>{const n=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>n.setAttribute(k,v));if(text!==undefined)n.textContent=text;parent.appendChild(n);return n;};
  function html(tag,text,parent,className){const n=document.createElement(tag);if(text)n.textContent=text;if(className)n.className=className;parent.appendChild(n);return n;}
  function control(parent,label,options,current,change){const wrap=html('label',null,parent,'graph-filter');html('span',label,wrap);const select=html('select',null,wrap);for(const [value,text] of options){const option=html('option',text,select);option.value=value;}select.value=current;select.addEventListener('change',()=>{change(select.value);selected=null;render();});}
  const tooltip=document.createElement('div');tooltip.id='label-type-tooltip';tooltip.className='label-type-tooltip';tooltip.setAttribute('role','tooltip');tooltip.hidden=true;document.body.appendChild(tooltip);
  let tooltipOwner=null;
  function hideTip(){tooltip.hidden=true;tooltipOwner=null;}
  function showTip(button,text){
    tooltipOwner=button;tooltip.textContent=text;tooltip.hidden=false;
    const rect=button.getBoundingClientRect(),box=tooltip.getBoundingClientRect();
    tooltip.style.left=`${Math.max(8,Math.min(innerWidth-box.width-8,rect.left+rect.width/2-box.width/2))}px`;
    const above=rect.top-box.height-9;
    tooltip.style.top=`${above>=8?above:rect.bottom+9}px`;
  }
  addEventListener('scroll',hideTip,true);addEventListener('resize',hideTip);
  document.addEventListener('keydown',event=>{if(event.key==='Escape')hideTip();});
  function help(parent,name,description){
    const button=html('button','?',parent,'label-help');button.type='button';button.setAttribute('aria-label',`${name} explanation`);button.setAttribute('aria-describedby',tooltip.id);
    button.addEventListener('mouseenter',()=>showTip(button,description));
    button.addEventListener('mouseleave',()=>{if(document.activeElement!==button)hideTip();});
    button.addEventListener('focus',()=>showTip(button,description));button.addEventListener('blur',hideTip);
    button.addEventListener('click',()=>showTip(button,description));
  }
  function render(){
    hideTip();
    host.replaceChildren();const visualHeader=html('div',null,host,'task-visual-header');html('h4',titles[axis],visualHeader);
    if(!data){html('p','Loading a verified partial-base example…',host);return;}
    const retraction=axis===1||axis===2;
    const computation=axis===3,structured=retraction||computation;
    const showPropagation=axis===2?premisePropagation:propagationGraph;
    const t2=computation?data.cf_explore:axis===2?data.premise_explore[cut][showPropagation?'propagation':'base']:showPropagation?data.conclusion_propagation:data.conclusion_explore;
    if(retraction){
      const switcher=html('div',null,visualHeader,'propagation-switch');
      const button=html('button',showPropagation?'Disable RHP':'Enable RHP',switcher);
      button.type='button';button.setAttribute('aria-pressed',String(showPropagation));
      button.addEventListener('click',()=>{if(axis===2)premisePropagation=!premisePropagation;else propagationGraph=!propagationGraph;labelType=null;selected=null;render();});
      if(showPropagation)html('span',axis===2?`RHP: a restored premise activates new rules. ${t2.effects.affected_nodes.length} node labels are affected.`:`RHP: r9999 activates after the existing rules, then propagates through Layers 3–5. ${t2.effects.affected_nodes.length} node labels are affected.`,switcher);
    }
    html('p',computation?`CF assignment: ${t2.value}. The CF node starts at U after retracting its previous assignment. Other nodes retain their current values.`:retraction?`Base assignment: ${t2.graph.facts.length} / ${data.base_count} nodes. ${axis===2?'Inspect premises upstream of the selected conclusion.':'Inspect conclusions downstream of the cancelled belief.'}`:`Base assignment: ${data.assigned_base_count} / ${data.base_count} nodes. Unassigned base nodes start at U.`,host,'example-base-context');
    if(retraction){
      const stages=html('div',null,host,'retraction-stages');
      for(const [value,label] of [['before','Before'],['after',axis===2?'Retract premises':'Retract conclusions']]){
        const button=html('button',label,stages);button.type='button';button.setAttribute('aria-pressed',String(retractionStage===value));
        button.addEventListener('click',()=>{retractionStage=value;selected=null;render();});
      }
      stages.appendChild(host.querySelector('.propagation-switch'));
    }
    if(computation){
      const stages=html('div',null,host,'retraction-stages cf-computation-stages');
      for(const [value,label] of [['before','Before CF assignment'],['after','Assign CF & propagate']]){
        const button=html('button',label,stages);button.type='button';button.setAttribute('aria-pressed',String(cfStage===value));
        button.addEventListener('click',()=>{cfStage=value;selected=null;render();});
      }
    }
    const graph=structured?t2.graph:data.graph;
    const sourceNode=structured?t2.node:data.cf.node;
    const controls=html('div',null,host,'graph-filters');

    if(axis===2){
      const depthControl=html('div',null,controls,'cut-depth-control');
      html('span','Cut depth',depthControl);
      const buttons=html('div',null,depthControl,'cut-depth-buttons');
      buttons.setAttribute('role','group');buttons.setAttribute('aria-label','Cut depth');
      for(const value of ['0.5','1.0','1.5','2.0']){
        const button=html('button',value,buttons);button.type='button';button.dataset.cutDepth=value;
        button.setAttribute('aria-pressed',String(cut===value));
        button.addEventListener('click',()=>{cut=value;labelType=null;selected=null;render();});
      }
    }
    const revision=data.revisions[cut],states=revision.states;
    const phase=['inference','forward_retraction','backward_retraction','recomputation'][axis];
    const after=computation?t2[cfStage]:retraction?t2[retractionStage]:states[phase];
    const base=Object.fromEntries(graph.nodes.map(n=>[n.id,'U']));graph.facts.forEach(f=>base[f.node]=f.value);
    const prior=axis===0?base:structured?t2.before.values:axis===2?states.forward_retraction.values:interval==='whole'?states.inference.values:states.backward_retraction.values;
    const live=n=>after.histories[n].filter(e=>e.valid&&e.eligible);
    const distance=new Map([[sourceNode,0]]);
    for(const n of graph.nodes){if(!distance.has(n.id))continue;for(const r of graph.rules.filter(r=>r.premise.node===n.id)){const next=distance.get(n.id)+1;distance.set(r.head.node,Math.min(distance.get(r.head.node)??Infinity,next));}}
    if(axis===2){
      distance.clear();distance.set(sourceNode,0);
      for(const n of [...graph.nodes].reverse()){
        if(!distance.has(n.id))continue;
        for(const r of graph.rules.filter(r=>r.head.node===n.id))distance.set(r.premise.node,Math.min(distance.get(r.premise.node)??Infinity,distance.get(n.id)+1));
      }
    }
    const cutNodes=new Set(axis===2?t2.cut.components.filter(c=>c.literal).map(c=>c.literal.node):[]);
    const allTypeColumns=[
      ...Array.from({length:data.depth},(_,depth)=>({key:`depth-${depth}`,label:depth===0?'0 · Base':String(depth),matches:n=>n.layer===depth})),
      ...[0,1,2].map(count=>({key:`recency-${count}`,label:count===2?'2+':String(count),matches:n=>count===2?live(n.id).length>=2:live(n.id).length===count})),
      ...[true,false].map(flip=>({key:`flip-${flip}`,label:flip?'Yes':'No',matches:n=>{const records=live(n.id);return records.length>=2&&(records.at(-1).value!==records.at(-2).value)===flip;}}))
    ];
    const typeColumns=retraction?[
      ...[1,2,3].map(hop=>({key:`hop-${hop}`,label:hop===3?'3+':String(hop),matches:n=>hop===3?distance.get(n.id)>=3:distance.get(n.id)===hop})),
      ...[1,2].map(count=>({key:`history-${count}`,label:count===1?'1':'2+',matches:n=>{const size=t2.before.histories[n.id].filter(e=>e.valid&&e.eligible).length;return count===1?size===1:size>=2;}})),
      ...[0,1,2].map(count=>({key:`remaining-${count}`,label:count===2?'2+':String(count),matches:n=>count===2?live(n.id).length>=2:live(n.id).length===count})),
      ...[true,false].map(changed=>({key:`changed-${changed}`,label:changed?'Changed':'Maintained',matches:n=>(prior[n.id]!==after.values[n.id])===changed})),
      {key:'recompute-source',label:'Rule source',matches:n=>retractionStage==='after'&&t2.effects.trigger_nodes.includes(n.id)},
      {key:'recompute-affected',label:'Label affected',matches:n=>retractionStage==='after'&&t2.effects.affected_nodes.includes(n.id)}
    ]:computation?[
      ...['U','T','F'].map(value=>({key:`before-${value}`,label:value,matches:n=>prior[n.id]===value})),
      ...[0,1,2].map(count=>({key:`support-${count}`,label:count===2?'2+':String(count),matches:n=>count===2?live(n.id).length>=2:live(n.id).length===count})),
      ...[1,2,3].map(hop=>({key:`hop-${hop}`,label:hop===3?'3+':String(hop),matches:n=>hop===3?distance.get(n.id)>=3:distance.get(n.id)===hop}))
    ]:allTypeColumns;
    const labelCandidates=computation?graph.nodes.filter(n=>t2.affected_nodes.includes(n.id)):retraction?graph.nodes.filter(n=>(distance.get(n.id)??0)>0||(axis===2&&t2.effects.affected_nodes.includes(n.id))):graph.nodes;
    if(axis===0||structured){
      const section=html('div',null,host,'label-types');
      const heading=html('div',null,section,'label-types-heading');html('strong','Label Types',heading);
      const reset=html('button','All nodes',heading);reset.type='button';reset.addEventListener('click',()=>{labelType=null;selected=null;render();});
      const scroll=html('div',null,section,'label-matrix-scroll');
      scroll.tabIndex=0;
      scroll.setAttribute('role','region');
      scroll.setAttribute('aria-label','Node counts by label and condition');
      const table=html('table',null,scroll,'label-matrix');
      if(retraction){
        table.classList.add('conclusion-matrix');
        const colgroup=html('colgroup',null,table);
        [6,4.5,4.5,4.5,6,6,5,5,5,10,10,16.75,16.75].forEach(width=>{const col=html('col',null,colgroup);col.style.width=`${width}%`;});
      }
      const caption=html('caption','Node counts in this graph · click a cell to highlight its targets',table);
      const head=html('thead',null,table),groups=html('tr',null,head);
      const valueHead=html('th','Value',groups);valueHead.rowSpan=2;valueHead.scope='col';
      for(const [name,count,description] of (retraction?[
        ['Distance',3,axis===2?'Number of edges upstream from the selected conclusion.':'Number of edges downstream from the retracted node.'],
        [axis===2?'Premise history':'Conclusion history',2,'Valid assignments before retraction.'],
        ['Remaining support',3,'Surviving valid assignments at the displayed checkpoint.'],
        ['Value change',2,'Compare the resolved label before retraction with the displayed label.'],
        ['RHP',2,'RHP (Retraction + History-based Propagation). Rule source: a restored value activates a new rule. Label affected: a node whose label changes through RHP.']
      ]:computation?[
        ['Label before CF propagation',3,'Existing labels of downstream nodes before assigning the CF value. Only the CF target starts at U.'],
        ['Support after propagation',3,'Surviving valid assignments after CF-triggered propagation.'],
        ['Distance from CF',3,'Rule hops from the assigned CF node.']
      ]:[
        ['Depth',data.depth,'The node’s layer in the graph. Base facts are at depth 0.'],
        ['Recency',3,'Number of surviving valid assignment records. The newest valid record governs.'],
        ['Recency flip',2,'The newest two valid assignments have different values. Applies only to nodes with 2+ records.']
      ])){
        const th=html('th',null,groups);th.colSpan=count;th.scope='colgroup';
        const heading=html('span',null,th,'label-group-title');const title=html('span',name,heading);if(retraction&&name==='Remaining support')title.innerHTML='Remaining<br>support';help(heading,name,description);
      }
      const columns=html('tr',null,head);
      typeColumns.forEach(column=>{
        const th=html('th',null,columns);th.scope='col';
        const button=html('button',column.label,th,'label-column-button');button.type='button';button.dataset.labelColumn=column.key;
        button.setAttribute('aria-pressed',String(labelType?.key===column.key));
        button.addEventListener('click',()=>{labelType=labelType?.key===column.key?null:{value:null,key:column.key};selected=null;render();});
      });
      const body=html('tbody',null,table);
      for(const value of (structured?['T','F','U']:['U','T','F'])){
        const row=html('tr',null,body);const th=html('th',value,row);th.scope='row';
        typeColumns.forEach(column=>{
          const count=labelCandidates.filter(n=>after.values[n.id]===value&&column.matches(n)).length;
          const cell=html('td',null,row),button=html('button',String(count),cell,'label-matrix-cell');button.type='button';
          button.dataset.labelValue=value;button.dataset.labelType=column.key;
          button.setAttribute('aria-label',`${value}, ${column.key}, ${count} nodes`);
          button.setAttribute('aria-pressed',String(labelType?.value===value&&labelType?.key===column.key));
          button.classList.toggle('empty',count===0);
          button.addEventListener('click',()=>{labelType=labelType?.value===value&&labelType?.key===column.key?null:{value,key:column.key};selected=null;render();});
        });
      }
      html('p',computation?'Select labels of nodes changed by CF-triggered rules.':retraction?axis===2?'Select a column or label count to highlight premises and recomputation effects.':'Select a column or label count to highlight downstream conclusions.':'Select a column to filter the graph or a cell to narrow it by value. Depth 0 contains base facts. Recency counts valid records. Flip compares the two newest records.',section,'label-types-note');
    }
    const targets=new Set(graph.nodes.filter(n=>{
      const count=live(n.id).length,changed=prior[n.id]!==after.values[n.id];
      if(axis===0)return !labelType||((!labelType.value||after.values[n.id]===labelType.value)&&typeColumns.find(column=>column.key===labelType.key).matches(n));
      if(retraction)return labelCandidates.some(candidate=>candidate.id===n.id)&&(!labelType||((!labelType.value||after.values[n.id]===labelType.value)&&typeColumns.find(column=>column.key===labelType.key).matches(n)));
      if(computation)return t2.affected_nodes.includes(n.id)&&(!labelType||((!labelType.value||after.values[n.id]===labelType.value)&&typeColumns.find(column=>column.key===labelType.key).matches(n)));
      if((retraction||axis===2)&&support!=='all'&&(support==='yes'?count===0:count!==0))return false;
      return outcome==='all'||after.values[n.id]===outcome;
    }).map(n=>n.id));
    const summary=html('div',null,host,'graph-summary');
    html('strong',`${targets.size} evaluation targets`,summary);
    html('span',axis===0?(labelType?`${labelType.value?labelType.value+' · ':''}${labelType.key.replace('-', ' ')}`:'All label types'):['U','T','F'].map(value=>`${[...targets].filter(n=>after.values[n]===value).length} ${value}`).join(' · '),summary);
    const graphBox=html('div',null,host,'task-graph-box');
    const resetButton=host.querySelector('.label-types-heading>button');
    if(resetButton){
      const toolbar=html('div',null,graphBox,'task-graph-toolbar');
      toolbar.appendChild(resetButton);
    }
    const scroll=html('div',null,graphBox,'task-graph-scroll');
    const svg=node('svg',{viewBox:retraction&&showPropagation?'0 0 920 625':'0 0 920 510',role:'group','aria-label':`${titles[axis]}. Highlighted nodes are evaluation targets.`},scroll);
    const defs=node('defs',{},svg);
    for(const [name,color] of [['T','#3b9160'],['F','#b25b73'],['idle','#c2c5bc'],['cut','#b37c8c'],['propagation','#3979bd']]){const m=node('marker',{id:`task-edge-${name}`,viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:5,markerHeight:5,orient:'auto'},defs);node('path',{d:'M0 0 L10 5 L0 10z',fill:color},m);}
    const pos=Object.fromEntries(graph.nodes.map(n=>[n.id,{x:55+n.layer*155,y:95+n.lane*85}]));
    for(let layer=0;layer<data.depth;layer++)node('text',{x:55+layer*155,y:30,'text-anchor':'middle',class:'tg-layer'},svg,layer===0?'Base':`Layer ${layer}`);
    const selectedEdges=new Set();
    if(selected)for(const e of live(selected))selectedEdges.add(e.source);
    for(const r of graph.rules){
      const a=pos[r.premise.node],b=pos[r.head.node];const cutRule=after.disabled_rules.includes(r.id)||(retraction&&retractionStage==='after'&&t2.before.histories[r.head.node].some(e=>e.source===r.id&&e.valid&&e.eligible)&&!after.histories[r.head.node].some(e=>e.source===r.id&&e.valid&&e.eligible));
      const valid=after.histories[r.head.node].some(e=>e.source===r.id&&e.valid&&e.eligible);
      const relevant=targets.has(r.premise.node)||targets.has(r.head.node);
      const kind=cutRule?'cut':valid&&computation&&cfStage==='after'&&t2.activated_rules.includes(r.id)?'propagation':valid&&retraction&&showPropagation&&retractionStage==='after'&&t2.effects.activated_rules.includes(r.id)?'propagation':valid?r.head.value:'idle';
      const line=node('path',{d:`M${a.x+25} ${a.y} C${a.x+85} ${a.y} ${b.x-85} ${b.y} ${b.x-31} ${b.y}`,fill:'none',stroke:{T:'#3b9160',F:'#b25b73',idle:'#c2c5bc',cut:'#b37c8c',propagation:'#3979bd'}[kind],'stroke-width':selectedEdges.has(r.id)||(computation&&cfStage==='after'&&t2.activated_rules.includes(r.id))||(retraction&&retractionStage==='after'&&t2.effects.activated_rules.includes(r.id))?3:valid?1.6:1,'stroke-dasharray':cutRule?'5 4':valid?'none':'2 5',opacity:selected?selectedEdges.has(r.id)?1:.08:relevant?(valid||cutRule?.85:.15):.07,'marker-end':`url(#task-edge-${kind})`},svg);
      node('title',{},line,`${r.id}: ${r.premise.node}=${r.premise.value} → ${r.head.node}=${r.head.value}${cutRule?' · cut':''}`);
    }
    for(const n of graph.nodes){
      const p=pos[n.id],target=targets.has(n.id),cf=computation&&n.id===sourceNode,source=retraction&&n.id===t2.node,cutPremise=axis===2&&retractionStage==='after'&&cutNodes.has(n.id),changed=prior[n.id]!==after.values[n.id];
      if(source||cf)node('rect',{x:p.x-37,y:p.y-40,width:80,height:80,rx:11,fill:'#f0eaf7',stroke:'#b49bce','stroke-width':1.4},svg);
      if(target&&!source&&!cf)node('rect',{x:p.x-34,y:p.y-37,width:76,height:73,rx:10,fill:computation?'#e5eef8':retraction&&showPropagation&&t2.effects.affected_nodes.includes(n.id)?'#e5eef8':'#eee3e8',stroke:computation?'#9db9d9':retraction&&showPropagation&&t2.effects.affected_nodes.includes(n.id)?'#9db9d9':'#c2a5b0','stroke-width':.8},svg);
      if(retraction&&retractionStage==='after'){
        const trigger=t2.effects.trigger_nodes.includes(n.id),affected=t2.effects.affected_nodes.includes(n.id);
        if(trigger||affected)node('rect',{x:p.x-29,y:p.y-30,width:58,height:60,rx:10,fill:'none',stroke:trigger?'#a37533':'#3979bd','stroke-width':2.5,'aria-label':trigger?'RHP: new rule source':'Label affected by RHP'},svg);
      }
      const group=node('g',{role:'button',tabindex:0,'aria-label':`${n.id}, ${after.values[n.id]}, label ${after.values[n.id]}${target?', evaluation target':''}`,'aria-pressed':String(selected===n.id),opacity:target||cf||source||(axis===2&&cutNodes.has(n.id))?1:.35,class:'tg-node'},svg);
      node('rect',{x:p.x-24,y:p.y-25,width:48,height:50,rx:9,fill:source||cf?'#fcfaff':'#fff',stroke:source||cf?'#a58ac4':source?'#843e54':cf?'#8255b4':selected===n.id?'#843e54':'#9fa995','stroke-width':source||cf?1.8:source||cf||selected===n.id?2.5:1.2},group);
      node('text',{x:p.x,y:p.y+(changed?1:8),'text-anchor':'middle',class:'tg-value',fill:after.values[n.id]==='F'?'#b25b73':after.values[n.id]==='T'?'#3b9160':'#7b8177'},group,after.values[n.id]);
      if(changed){
        node('text',{x:p.x,y:p.y+17,'text-anchor':'middle',class:'tg-prior'},group,prior[n.id]);
        node('path',{d:`M${p.x-7} ${p.y+22}L${p.x+7} ${p.y+6}`,stroke:'#af8a94','stroke-width':1.5,'stroke-linecap':'round','aria-label':`Previous value ${prior[n.id]} withdrawn`},group);
      }
      if(retraction&&showPropagation&&n.id===t2.added_node)node('text',{x:p.x,y:p.y+48,'text-anchor':'middle',class:'tg-propagation-label'},svg,'r9999 · propagation starts');
      if(axis===2&&retractionStage==='after'&&cutNodes.has(n.id))node('text',{x:p.x,y:p.y+44,'text-anchor':'middle',class:'tg-premise-cut'},svg,'Premise cut');
      if(source)node('text',{x:p.x,y:p.y+57,'text-anchor':'middle',class:'tg-reference-node'},svg,axis===2?'Conclusion':retractionStage==='before'?'Source':'Cancelled');
      if(cf)node('text',{x:p.x,y:p.y+57,'text-anchor':'middle',class:'tg-cf'},svg,`CF = ${t2.value}`);
      const records=after.histories[n.id],height=Math.min(9,53/Math.max(1,records.length));
      records.forEach((e,i)=>{const y=p.y+25-(i+1)*height;node('rect',{x:p.x+28,y,width:8,height:height-1,rx:1,fill:!e.valid?'#d9d5d0':e.source==='CF'?'#8255b4':e.value==='T'?'#3b9160':'#b25b73',stroke:e.id===after.governors[n.id]?'#4b3d44':'none','stroke-width':1},group);});
      const click=()=>{selected=selected===n.id?null:n.id;render();};group.addEventListener('click',click);group.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();click();}});
    }
    const info=html('div',null,host,'task-node-info');info.hidden=!selected;
    if(selected){const n=graph.nodes.find(n=>n.id===selected);html('strong',`${targets.has(selected)?'Evaluation target':'Context node'} · Layer ${n.layer}, row ${n.lane+1}`,info);html('span',`Label: ${after.values[selected]} · prior value: ${prior[selected]} · ${live(selected).length} valid supports${retraction&&distance.has(selected)?` · ${distance.get(selected)} hop(s)`:''}${computation&&distance.has(selected)?` · ${distance.get(selected)} hop(s) from CF`:''}`,info);}
  }
  window.SymRevTaskGraph={setRecompute(value,recency){forwardRecompute=value;t2Recency=recency;labelType=null;selected=null;render();},select(index){axis=index;filter='all';support='all';outcome='all';interval='phase';selected=null;labelType=null;render();}};
  fetch('../assets/task-partial-base.json?v=16').then(r=>{if(!r.ok)throw Error('Example unavailable');return r.json();}).then(graph=>{data=graph;render();}).catch(error=>{host.replaceChildren();html('p',`Unable to load graph: ${error.message}. Open this page using shells/serve.sh.`,host);});
})();
