(() => {
  const tasks = [
  {
    "step": "1_base_infer",
    "groups": [
      [
        "Label",
        "U · T · F after propagation."
      ],
      [
        "Depth",
        "Depth 0 contains the base facts. Compare depth 1, 2 and beyond."
      ],
      [
        "Recency",
        "0 · 1 · 2+ valid assignment records."
      ],
      [
        "Recency flip",
        "Whether the latest two valid assignments have different values."
      ]
    ]
  },
  {
    "step": "2_forward_retract",
    "groups": [
      [
        "Distance",
        "1 hop · 2 hops · 3+ hops downstream."
      ],
      [
        "Remaining support",
        "Other valid support remains / no valid support remains."
      ],
      [
        "Target label",
        "Predict U, T or F after support maintenance. A changed justification can still leave the same label."
      ]
    ]
  },
  {
    "step": "3_backward_retract",
    "groups": [
      [
        "Cut depth",
        "0.5 · 1.0 · 1.5 · 2.0."
      ],
      [
        "Remaining support",
        "Valid support remains / no valid support remains."
      ],
      [
        "Target label",
        "Predict the resolved U/T/F label. Cutting an edge does not automatically remove its source belief."
      ]
    ]
  },
  {
    "step": "4_recompute",
    "groups": [
      [
        "Distance from CF",
        "1 hop · 2 hops · 3+ rule hops from the CF node."
      ],
      [
        "Before computation",
        "Compare with the state immediately before CF-triggered computation."
      ],
      [
        "Target label",
        "Predict the resolved label of nodes changed by CF-triggered rules."
      ]
    ]
  }
];
  const tabs = [...document.querySelectorAll('.task-tabs button')];
  const ns='http://www.w3.org/2000/svg';
  const make=(tag,attrs,text,parent)=>{
    const e=document.createElementNS(ns,tag);
    Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,v));
    if(text)e.textContent=text;
    parent.appendChild(e);
    return e;
  };
  const chatExamples={
    0:{setting:['Base: A = T','r1: A = T → B = F','Operation: initial propagation'],question:'After propagation, what is the label of node B?',label:'F'},
    3:{setting:['Initial beliefs: A = T, C = F, D = T','r1: A = T → B = T','r2: B = F → C = T','r3: C = T → D = F','Before CF assignment: B = U (previous assignment retracted).','Other nodes retain their current values.'],question:'Set B = F. What is the label of node D?',label:'F'}
  };
  const definitions=[
    ['T1. Propagation','Which value follows from the base facts?', 'Apply the available rules in order. If several records support the query, take the newest valid one. No withdrawal or cut occurs here.',1],
    ['T2. Conclusion retraction','What happens to a conclusion when a premise is withdrawn?', 'Follow the affected rules downstream. Remove invalid support and look for an earlier record. Only the optional RHP case propagates a restored value.',6],
    ['T3. Premise retraction','What happens to a premise when support for its conclusion is cut?', 'Use the supplied depth to identify which upstream rules or facts to remove. Check the surviving records for the premise. The optional RHP case then follows its restored value.',7],
    ['T4. Counterfactual propagation','What follows from the new assumption?', 'Begin with the target held at U. Assign the counterfactual value, then follow applicable rules. Continue from a visited node only when its value changes.',8]
  ];
  function updateDefinition(index){
    const [title,task,input,rule]=definitions[index];
    document.getElementById('definition-task-title').textContent=title;
    document.getElementById('definition-task-text').textContent=task;
    document.getElementById('definition-input-context').textContent=input;
    const inputs=document.querySelector('.definition-inputs');
    inputs.querySelector('a').href='../rules/#rule-'+rule;
    inputs.querySelectorAll('[data-task-input]').forEach(token=>token.remove());
    const change=['','Belief to withdraw','Conclusion and cut depth','Counterfactual value'][index];
    if(change) {
      const token=document.createElement('span');
      token.dataset.taskInput='change';
      token.textContent=change;
      inputs.insertBefore(token,inputs.lastElementChild);
    }
  }
  function renderChatTokens(element,text){
    element.replaceChildren();
    for(const token of text.split(/(\b[TFU]\b|\br\d+\b|\b[A-E]\b)/g)){
      if(['T','F','U'].includes(token)){
        const span=document.createElement('span');span.className=`chat-value-${token}`;span.textContent=token;element.appendChild(span);
      }else if(/^r\d+$/.test(token)){
        const span=document.createElement('span');span.className='chat-rule-id chat-symbol-badge';span.textContent=token;element.appendChild(span);
      }else if(/^[A-E]$/.test(token)){
        const span=document.createElement('span');span.className='chat-node-id chat-symbol-badge';span.textContent=token;element.appendChild(span);
      }else element.appendChild(document.createTextNode(token));
    }
  }
  const settingGraph=document.createElementNS(ns,'svg');
  settingGraph.setAttribute('viewBox','0 0 360 200');
  settingGraph.setAttribute('role','img');
  settingGraph.classList.add('chat-setting-graph');
  function drawSettingGraph(recency,premise=false,cf=false){
    settingGraph.replaceChildren();
    settingGraph.setAttribute('viewBox','0 0 420 210');
    settingGraph.setAttribute('aria-label',cf?'CF assignment B = F triggers B to C and C to D.':premise?'Cancel conclusion C and cut upstream premise B at depth 1.0. E supplies an earlier F support to B when recency is enabled.':'A to B to C to D; E supplies an earlier F support to C when recency is enabled.');
    const defs=make('defs',{},null,settingGraph);
    const marker=make('marker',{id:'chat-rule-arrow',viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:5,markerHeight:5,orient:'auto'},null,defs);
    make('path',{d:'M0 0L10 5L0 10Z',fill:'#927b83'},null,marker);
    const positions=premise?{A:[30,45],B:[180,100],C:[390,45],D:[390,170],E:[30,175]}:{A:[30,75],B:[145,75],C:[265,75],D:[390,75],E:[145,180]};
    const edges=cf?[['A','B','r1','T','T'],['B','C','r2','F','T'],['C','D','r3','T','F']]:premise?[['A','B','r2','T','T'],['B','C','r3','T','T'],['B','D','r4','F','T']]:[['A','B','r1','T','T'],['B','C','r3','T','T'],['C','D','r4','F','T']];
    if(recency)edges.push(premise?['E','B','r1','T','F']:['E','C','r2','T','F']);
    edges.forEach(([from,to,id,input,output])=>{
      const [x,y]=positions[from],[tx,ty]=positions[to];
      const dx=tx-x,dy=ty-y,length=Math.hypot(dx,dy);
      make('path',{d:`M${x+dx/length*20} ${y+dy/length*20}L${tx-dx/length*23} ${ty-dy/length*23}`,fill:'none',stroke:'#927b83','stroke-width':1.5,'marker-end':'url(#chat-rule-arrow)'},null,settingGraph);
      const label=make('text',{x:(x+tx)/2+(from==='E'?25:0),y:(y+ty)/2+(from==='E'?20:-16),'text-anchor':'middle',class:'mini-rule-label'},null,settingGraph);
      make('tspan',{},`${id}: `,label);make('tspan',{fill:input==='T'?'#28794c':'#c43b4b'},input,label);make('tspan',{},' → ',label);make('tspan',{fill:output==='T'?'#28794c':'#c43b4b'},output,label);
    });
    if(recency){
      const focus=forwardRecompute?'D':premise?'B':'C';
      const [x,y]=positions[focus];
      make('rect',{x:x-25,y:y-25,width:50,height:50,rx:6,fill:'#843e5410',stroke:'#843e54','stroke-width':1.8,'aria-label':`Focus: node ${focus}`},null,settingGraph);
    }
    Object.entries(positions).filter(([name])=>recency||name!=='E').forEach(([name,[x,y]])=>{
      make('circle',{cx:x,cy:y,r:18,fill:'#fffefa',stroke:'#b6a4aa'},null,settingGraph);
      make('text',{x,y:y+5,'text-anchor':'middle',class:'mini-node-label'},name,settingGraph);
    });
    if(!cf){
    const [cancelX,cancelY]=positions[premise?'C':'B'];
    make('path',{d:`M${cancelX-13} ${cancelY+14}L${cancelX+13} ${cancelY-14}`,stroke:'#a64159','stroke-width':2.2,'stroke-linecap':'round'},null,settingGraph);
    make('text',{x:cancelX,y:cancelY+33,'text-anchor':'middle',class:'mini-rule-label'},'Retracted',settingGraph);
    if(premise){
      const [bx,by]=positions.B;
      make('path',{d:`M${bx-13} ${by+14}L${bx+13} ${by-14}`,stroke:'#a64159','stroke-width':2.2,'stroke-linecap':'round'},null,settingGraph);
      make('text',{x:bx,y:by+34,'text-anchor':'middle',class:'mini-rule-label'},'Cut 1.0',settingGraph);
    }
    const history=make('g',{'aria-label':`${premise?'B':'C'} history: ${recency?'older F, newest T':'T'}`},null,settingGraph);
    const hx=premise?260:290,hy=premise?146:120;
    make('text',{x:hx,y:hy-8,'text-anchor':'middle',class:'mini-rule-label'},'History',history);
    const values=recency?['T','F']:['T'];
    values.forEach((value,i)=>{
      const y=hy+i*27;
      make('rect',{x:hx-13,y,width:26,height:23,rx:4,fill:value==='T'?'#e7eee4':'#f2e5e7',stroke:value==='T'?'#a5bca8':'#c5a1ac'},null,history);
      make('text',{x:hx,y:y+16,'text-anchor':'middle',class:'mini-node-label',style:`fill:${value==='T'?'#28794c':'#c43b4b'}`},value,history);
    });
    make('text',{x:hx+20,y:hy+16,class:'mini-rule-label'},'Newest',history);
    }else{
      const [x,y]=positions.B;
      make('rect',{x:x-25,y:y-25,width:50,height:50,rx:7,fill:'none',stroke:'#a58ac4','stroke-width':1.8},null,settingGraph);
      make('text',{x,y:y+39,'text-anchor':'middle',class:'mini-rule-label',style:'fill:#8b70a8'},'CF = F',settingGraph);
    }
  }
  document.querySelector('.agent-setting').appendChild(settingGraph);
  let forwardRecompute=false,t2Recency=false,currentChatIndex=0;
  const chatModes={1:'none',2:'none'};
  document.querySelectorAll('[data-recompute]').forEach(button=>button.addEventListener('click',()=>{
    chatModes[currentChatIndex]=button.dataset.recompute;
    updateChat(currentChatIndex);
  }));
  function updateChat(index){
    currentChatIndex=index;
    const mode=chatModes[index]||'none';forwardRecompute=mode==='true';t2Recency=mode!=='none';
    document.querySelectorAll('[data-recompute]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.recompute===mode)));
    document.querySelector('[data-recompute="false"]').textContent=index===2?'Earlier premise support':'Earlier conclusion support';
    document.querySelector('[data-recompute="true"]').textContent=index===2?'RHP · Backward':'RHP · Forward';
    settingGraph.hidden=index===0;
    settingGraph.style.display=index>0?'block':'none';
    document.querySelector('.agent-setting').classList.toggle('has-rule-graph',index>0);
    if(index>0)drawSettingGraph(index===3?false:t2Recency,index===2,index===3);
    const example=index===1?{
      setting:[`Base: A = T${t2Recency?', E = T':''}`,'r1: A = T → B = T',...(t2Recency?['r2: E = T → C = F']:[]),'r3: B = T → C = T','r4: C = F → D = T'],
      question:`Cancel B = T. What is the label of node ${forwardRecompute?'D':'C'}?`,
      label:forwardRecompute?'T':t2Recency?'F':'U'
    }:index===2?{
      setting:[`Base: A = T${t2Recency?', E = T':''}`,...(t2Recency?['r1: E = T → B = F']:[]),'r2: A = T → B = T','r3: B = T → C = T','r4: B = F → D = T'],
      question:`Cancel C = T with cut depth 1.0. What is the label of node ${forwardRecompute?'D':'B'}?`,
      label:forwardRecompute?'T':t2Recency?'F':'U'
    }:chatExamples[index];
    const why = [
      'A is true, so r1 assigns F to B.',
      forwardRecompute ? 'C falls back to F. With RHP enabled, r4 now assigns T to D.'
        : t2Recency ? 'With B withdrawn, r3 loses its premise. The earlier F from r2 still supports C.'
        : 'With B withdrawn, r3 loses its premise. Nothing else supports C.',
      forwardRecompute ? 'B falls back to F. With RHP enabled, r4 now assigns T to D.'
        : t2Recency ? 'The cut removes support for B = T. The earlier F from r1 survives.'
        : 'The cut removes support for B = T. No other record supports B.',
      'The assumption B = F activates r2, giving C = T. Rule r3 then gives D = F.'
    ][index];
    document.getElementById('definition-output-text').textContent=example.question;
    document.querySelector('.definition-answer').textContent=JSON.stringify({label:example.label});
    document.getElementById('definition-reason').textContent=why;
    document.getElementById('chat-reason').textContent=why;
    document.getElementById('chat-policy').textContent=index===1||index===2
      ? forwardRecompute ? 'After restoring a value, run RHP.' : 'Restore surviving values without fresh propagation.'
      : '';
    renderChatTokens(document.querySelector('.agent-setting>code'),example.setting.join('\n'));
    renderChatTokens(document.querySelector('.user-message .message-content p'),example.question);
    renderChatTokens(document.querySelector('.agent-json'),JSON.stringify({label:example.label}));
  }
  function select(index, focus = false, updateLink = true) {
    tabs.forEach((tab,i) => {tab.setAttribute('aria-selected', String(i===index));tab.tabIndex=i===index?0:-1;});
    if (updateLink) {
      const url = new URL(location.href);
      url.searchParams.set('task',index+1);
      url.hash = document.querySelector('.task-view-tabs [aria-selected="true"]').getAttribute('aria-controls');
      history.replaceState(null,'',url);
    }
    window.SymRevTaskGraph.select(index);
    document.getElementById('t2-variants').hidden=index!==1&&index!==2;
    updateChat(index);
    updateDefinition(index);
    document.getElementById('task-panel').setAttribute('aria-labelledby',tabs[index].id);
    const task=tasks[index];
    document.getElementById('task-step').textContent=task.step;
    const groups=document.getElementById('task-strata');groups.replaceChildren();
    const list=document.createElement('dl');groups.appendChild(list);
    task.groups.forEach(([name,description])=>{const row=document.createElement('div'),term=document.createElement('dt'),detail=document.createElement('dd');term.textContent=name;detail.textContent=description;row.append(term,detail);list.appendChild(row);});
    if(focus)tabs[index].focus();
  }
  tabs.forEach((tab,index) => {
    tab.addEventListener('click',()=>select(index));
    tab.addEventListener('keydown',event=>{
      let next;
      if(['ArrowDown','ArrowRight'].includes(event.key))next=(index+1)%tabs.length;
      if(['ArrowUp','ArrowLeft'].includes(event.key))next=(index-1+tabs.length)%tabs.length;
      if(event.key==='Home')next=0;
      if(event.key==='End')next=tabs.length-1;
      if(next!==undefined){event.preventDefault();select(next,true);}
    });
  });
  const initialTask=Number(new URLSearchParams(location.search).get('task'))-1;
  select(tabs[initialTask] ? initialTask : 0, false, false);
})();
