(() => {
  const tasks = [
  {
    "question": "What is the query node’s resolved label after propagation: U, T or F?",
    "before": "Base beliefs",
    "after": "Initial inference",
    "step": "1_base_infer",
    "detail": "Infer from the base facts. If multiple valid records assign values, return the newest valid value.",
    "groups": [
      [
        "Label",
        "U · T · F after propagation."
      ],
      [
        "Depth",
        "Depth 0 is the base; compare depth 1, 2 and beyond."
      ],
      [
        "Recency",
        "0 · 1 · 2+ valid assignment records."
      ],
      [
        "Recency flip",
        "Whether the latest two valid assignments have different values."
      ]
    ],
    "extension": null
  },
  {
    "question": "What is the query conclusion’s resolved label after forward retraction: U, T or F?",
    "before": "Before cancelling the source belief",
    "after": "Forward retraction",
    "step": "2_forward_retract",
    "detail": "Retract invalid downstream support and restore the newest surviving valid assignment. Return U only if no valid record remains.",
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
    ],
    "extension": null
  },
  {
    "question": "What is the query premise’s resolved label after the specified backward cut: U, T or F?",
    "before": "After forward retraction",
    "after": "Backward retraction",
    "step": "3_backward_retract",
    "detail": "Apply the cumulative cut, then resolve the query premise from surviving support. No new rules fire during this step.",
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
        "Predict the resolved U/T/F label; cutting an edge does not automatically remove its source belief."
      ]
    ],
    "extension": null
  },
  {
    "question": "What is the query node’s resolved label after CF rule propagation: U, T or F?",
    "before": "After backward retraction",
    "after": "CF computation",
    "step": "4_recompute",
    "detail": "Predict labels changed by rules triggered by the CF assignment. Continue only while resolved values change.",
    "groups": [
      ["Distance from CF", "1 hop · 2 hops · 3+ rule hops from the CF node."],
      ["Before computation", "Compare with the state immediately before CF-triggered computation."],
      ["Target label", "Predict the resolved label of nodes changed by CF-triggered rules."]
    ],
    "extension": null
  }
];
  const tabs = [...document.querySelectorAll('.task-tabs button')];
  const ns='http://www.w3.org/2000/svg';
  const wheel=document.createElementNS(ns,'svg');
  wheel.setAttribute('viewBox','0 0 300 300');wheel.setAttribute('role','group');wheel.setAttribute('aria-label','Four evaluation abilities; select a category');
  document.getElementById('task-wheel').appendChild(wheel);
  const wheelParts=[];
  const labels=['Propagation','Conclusion Retraction','Premise Retraction','CF Rule Propagation'];
  const make=(tag,attrs,text,parent=wheel)=>{const e=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,v));if(text)e.textContent=text;parent.appendChild(e);return e;};
  const wheelDefs=make('defs',{});
  const point=(r,angle)=>[150+r*Math.cos(angle*Math.PI/180),150+r*Math.sin(angle*Math.PI/180)];
  for(let i=0;i<4;i++){
    const start=-90+i*90+3,end=-90+(i+1)*90-3;
    const a=point(136,start),b=point(136,end),c=point(63,end),d=point(63,start);
    const group=make('g',{class:`wheel-sector sector-${i}`,role:'button',tabindex:'0','aria-label':`T${i+1}. ${labels[i]}`,'aria-pressed':'false'});
    make('path',{d:`M${a} A136 136 0 0 1 ${b} L${c} A63 63 0 0 0 ${d} Z`},null,group);
    // Reverse the lower arcs so labels remain upright along the ring.
    const reverse=i===1||i===2;
    const lines=[['T1.','Propagation'],['T2. Conclusion','Retraction'],['T3. Premise','Retraction'],['T4. CF','Rule Propagation']][i];
    lines.forEach((line,lineIndex)=>{
      // On lower sectors, the outer arc is the second visual line.
      const radius=reverse?(lineIndex===0?89:111):(lineIndex===0?113:91);
      const labelStart=point(radius,reverse?end:start),labelEnd=point(radius,reverse?start:end);
      const arcId=`task-label-arc-${i}-${lineIndex}`;
      make('path',{id:arcId,d:`M${labelStart} A${radius} ${radius} 0 0 ${reverse?0:1} ${labelEnd}`},null,wheelDefs);
      const text=make('text',{class:'wheel-arc-label','text-anchor':'middle',dy:reverse?'0':'5'},null,group);
      make('textPath',{href:`#${arcId}`,startOffset:'50%'},line,text);
    });
    group.addEventListener('click',()=>select(i));
    group.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();select(i);}});
    wheelParts.push(group);
  }
  make('text',{x:150,y:145,'text-anchor':'middle',class:'wheel-center'},'Evaluate');
  make('text',{x:150,y:166,'text-anchor':'middle',class:'wheel-center-sub'},'4 abilities');
  const chatExamples=[
    {setting:['Base: A = T','r1: A = T → B = F','Operation: initial propagation'],question:'After propagation, what is the label of node B?',label:'F'},
    {setting:['Base: A = T','r1: A = T → B = T','r2: B = T → C = T'],question:'After cancelling B = T and retracting its dependent conclusions, what is the label of node C?',label:'U'},
    {setting:['Base: A = T','r1: A = T → B = T','r2: B = T → C = T','CF: assign F to C','Operation: backward retraction, cut 1.0'],question:'After the backward cut, what is the label of node B?',label:'U'},
    {setting:['Initial beliefs: A = T, C = F, D = T','r1: A = T → B = T','r2: B = F → C = T','r3: C = T → D = F','Before CF assignment: B = U (previous assignment retracted).','Other nodes retain their current values.'],question:'Set B = F. What is the label of node D?',label:'F'}
  ];
  const definitions=[
    ['T1. Propagation','Determine the query node’s resolved label after propagation from the base beliefs, following rule order and recency.','Operation: initial propagation. No counterfactual or cut is applied.'],
    ['T2. Conclusion Retraction','Predict a downstream node’s label after cancelling a specified belief. Account for withdrawn support, recency restoration, and any optional RHP triggered by the restored value.','The query specifies the node and truth value to cancel, and the downstream node to evaluate.'],
    ['T3. Premise Retraction','Predict an upstream premise’s label after retracting a conclusion’s support path at the selected cut depth. Account for surviving support, recency restoration, and optional RHP from restored premises.','The query specifies the conclusion and truth value to cancel, the cut depth, and the premise node to evaluate.'],
    ['T4. CF Rule Propagation','Start the CF node at U by retracting its previous assignment. Keep other nodes’ current values, then assign the CF value and predict the labels changed by its rule propagation.','The query specifies the CF node, its assigned value, and a downstream node on the CF computation path.']
  ];
  function updateDefinition(index){
    const [title,task,input]=definitions[index];
    document.getElementById('definition-task-title').textContent=title;
    document.getElementById('definition-task-text').textContent=task;
    document.getElementById('definition-input-context').textContent=input;
    const inputs=document.querySelector('.definition-inputs');
    inputs.querySelectorAll('[data-task-input]').forEach(token=>token.remove());
    if(index===1||index===2){const token=document.createElement('span');token.dataset.taskInput='cancelled-belief';token.textContent=index===2?'Conclusion to cancel + cut depth':'Belief to cancel (node + value)';inputs.insertBefore(token,inputs.lastElementChild);}
    if(index===3){const token=document.createElement('span');token.dataset.taskInput='cf-assignment';token.textContent='CF node + assigned value';inputs.insertBefore(token,inputs.lastElementChild);}
    document.getElementById('definition-output-text').textContent=index===3?'Return the query node’s resolved label after CF-triggered computation.':(index===1||index===2)?'Return the query node’s resolved label after retraction and any resulting propagation.':'One resolved label for the query node.';

  }
  function renderChatTokens(element,text){
    element.replaceChildren();
    for(const token of text.split(/(\b[TF]\b|\br\d+\b|\b[A-E]\b)/g)){
      if(token==='T'||token==='F'){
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
    const hx=premise?225:290,hy=premise?145:120;
    make('text',{x:hx,y:hy-10,'text-anchor':'middle',class:'mini-rule-label'},'History',history);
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
    forwardRecompute=button.dataset.recompute==='true';
    t2Recency=button.dataset.recompute!=='none';
    document.querySelectorAll('[data-recompute]').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
    chatModes[currentChatIndex]=button.dataset.recompute;
    updateChat(currentChatIndex);
  }));
  function updateChat(index){
    currentChatIndex=index;
    const mode=chatModes[index]||'none';forwardRecompute=mode==='true';t2Recency=mode!=='none';
    document.querySelectorAll('[data-recompute]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.recompute===mode)));
    document.querySelector('[data-recompute="false"]').textContent=index===2?'Premise Recency':'Conclusion Recency';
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
    renderChatTokens(document.querySelector('.agent-setting>code'),example.setting.join('\n'));
    renderChatTokens(document.querySelector('.user-message .message-content p'),example.question);
    renderChatTokens(document.querySelector('.agent-json'),JSON.stringify({label:example.label}));
  }
  function select(index, focus = false) {
    tabs.forEach((tab,i) => {tab.setAttribute('aria-selected', String(i===index));tab.tabIndex=i===index?0:-1;});
    wheelParts.forEach((part,i)=>part.setAttribute('aria-pressed',String(i===index)));
    window.SymRevTaskGraph.select(index);
    document.getElementById('t2-variants').hidden=index!==1&&index!==2;
    updateChat(index);
    updateDefinition(index);
    document.getElementById('task-details').hidden=true;
    const task=tasks[index];
    document.getElementById('task-panel').setAttribute('aria-labelledby',tabs[index].id);
    for(const [id,value] of [['task-question',task.question],['task-before',task.before],['task-after',task.after],['task-detail',task.detail],['task-step',`Current query_step: ${task.step}`]])document.getElementById(id).textContent=value;
    const groups=document.getElementById('task-strata');groups.replaceChildren();
    const heading=document.createElement('h4');heading.textContent='Evaluation groups';groups.appendChild(heading);
    const list=document.createElement('dl');groups.appendChild(list);
    task.groups.forEach(([name,description])=>{const row=document.createElement('div'),term=document.createElement('dt'),detail=document.createElement('dd');term.textContent=name;detail.textContent=description;row.append(term,detail);list.appendChild(row);});
    const extension=document.getElementById('task-extension');extension.replaceChildren();extension.hidden=!task.extension;
    if(task.extension){const title=document.createElement('h4'),text=document.createElement('p');title.textContent=task.extension[0];text.textContent=task.extension[1];extension.append(title,text);}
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
  select(0);
})();
