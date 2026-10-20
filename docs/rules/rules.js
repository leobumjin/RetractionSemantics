(() => {
  const tabs = [...document.querySelectorAll('.rule-selector [role="tab"]')];
  const panels = tabs.map(tab => document.getElementById(tab.getAttribute('aria-controls')));
  function select(index, focus = false) {
    tabs.forEach((tab, i) => {
      tab.setAttribute('aria-selected', String(i === index));
      tab.tabIndex = i === index ? 0 : -1;
      panels[i].hidden = i !== index;
    });
    if (focus) tabs[index].focus();
  }
  function fromHash() {
    const hash = location.hash === '#rule-6-1' ? '#rule-6' : ['#rule-7-1', '#rule-7-2'].includes(location.hash) ? '#rule-7' : location.hash;
    const index = panels.findIndex(panel => `#${panel.id}` === hash);
    select(index < 0 ? 0 : index);
  }
  tabs.forEach((tab, i) => {
    tab.addEventListener('click', () => {
      select(i);
      history.replaceState(null, '', `#${panels[i].id}`);
    });
    tab.addEventListener('keydown', event => {
      let index;
      if (event.key === 'ArrowDown' || event.key === 'ArrowRight') index = (i + 1) % tabs.length;
      if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') index = (i - 1 + tabs.length) % tabs.length;
      if (event.key === 'Home') index = 0;
      if (event.key === 'End') index = tabs.length - 1;
      if (index !== undefined) {
        event.preventDefault(); select(index, true);
        history.replaceState(null, '', `#${panels[index].id}`);
      }
    });
  });
  addEventListener('hashchange', fromHash);
  fromHash();
})();

(() => {
  const stage = (label, values, title, detail, options = {}) => ({label, values, title, detail, ...options});
  const examples = {
    '1': {heading:'Activation from base facts · rule order and dependencies', stages:[
      stage('Base',['T','U','U','U'],'r1 and r2 are both applicable.','The true base fact matches both premises. r3 must wait for an inferred T at its source.'),
      stage('1 · r1',['T','T','U','U'],'Activate r1 before r2.','Both are applicable from the same base fact; the lower-numbered rule activates first.',{active:0}),
      stage('2 · r2',['T','T','F','U'],'Activate r2 next.','The remaining applicable base rule derives F on the lower branch.',{active:1}),
      stage('3 · r3',['T','T','F','T'],'Continue along the dependency.','r3 now uses the T derived by r1. A rule cannot activate before its premise exists.',{active:2})]},
    '2': {heading:'Three rule activations → one support history', stages:[
      stage('Base',['U'],'No rule support yet.','Three true source beliefs can activate three rules. The destination is initially U.'),
      stage('1 · r1',['T'],'r1 adds T support.','The destination becomes T. The first history segment records r1.'),
      stage('2 · r2',['T'],'r2 adds another T support.','The value stays T, but the newer r2 support now governs. r1 remains valid.'),
      stage('3 · r3',['F'],'r3 adds F support — F now governs.','The newest valid support wins. Earlier T supports remain recorded; this is not a majority vote.') ]},
    '3': {heading:'Retract source beliefs → invalidate their downstream support', stages:[
      stage('Before',['F'],'Latest support r3 governs: F.','The same three supports from example A-2 are present: r1=T, r2=T, r3=F.',{removed:[]}),
      stage('Retract source 3',['T'],'F → T: restore r2.','The third source loses T. Its r3 support is invalidated, so the next most recent valid support r2 governs.',{removed:[2]}),
      stage('Retract source 2',['T'],'T → T: restore r1.','The second source loses T. Its r2 support is invalidated. r1 still supports T, so the value stays the same.',{removed:[2,1]}),
      stage('Retract source 1',['U'],'T → U: no support remains.','The first source loses T. All three support records remain visible as retracted history, but none can govern.',{removed:[2,1,0]})]},
    '4': {heading:'RHP · Retract → restore by recency → propagate', stages:[
      stage('Before',['F','U'],'Latest support resolves to F.','The three rules supply T, T and F. The downstream T → T rule is not applicable yet.',{removed:[],path:'before'}),
      stage('Retract source 3',['T','U'],'Source 3 retracts; the middle value restores F → T.','Cancel r3 support. The surviving r2=T support now governs, making the downstream T → T rule applicable.',{removed:[2],path:'restored'}),
      stage('Propagate T',['T','T'],'Propagate T to the downstream node.','The T → T rule fires from the restored value and creates new T support downstream.',{removed:[2],path:'new'})]},
    '5': {heading:'Add an external CF value · keep existing support history', stages:[
      stage('Original graph',['F'],'The existing rule supports resolve to F.','r1=T, r2=T and newest r3=F remain in the support history.',{removed:[],cfPhase:'original'}),
      stage('Add CF value',['T'],'Add CF=T without a rule justification.','Keep all existing support records. The external CF assignment determines the current value; it is not an activation of an incoming rule.',{removed:[],cfPhase:'assigned'})]},
    '6': {nodes:['D','E','F'],cf:0,heading:'Withdraw old support, one downstream node at a time',edges:[[0,1,'r1: T → T'],[1,2,'r2: T → T']],stages:[
      stage('Before CF',['T','T','T'],'The T path supports both downstream beliefs.','The target is T. Each upper node has one T support from its predecessor.',{active:[0,1]}),
      stage('Assign CF: F',['F','T','T'],'Target: T → F.','Add the external CF value F. The upper nodes still show their previous T beliefs; their old support must now be checked.',{focus:0}),
      stage('Retract first',['F','U','T'],'First downstream node: T → U.','Its rule requires target=T, which no longer holds. Retract that support. No alternative support remains at this node.',{focus:1,cut:[0]}),
      stage('Retract next',['F','U','U'],'Next downstream node: T → U.','Its predecessor is now U, so its T support also becomes invalid. The lower F path remains uncomputed throughout this phase.',{focus:2,cut:[0,1]})]},
    '7': {nodes:['B','C','D'],cf:2,heading:'Cut follows the frozen initial support path',edges:[[0,1,'T → T'],[1,2,'T → T']],stages:[
      stage('Cut 0.5',['T','T','F'],'Cut the incoming edge to the target.','Both upstream nodes remain T. An edge cut leaves its source belief intact.',{cut:[1],focus:1}),
      stage('Cut 1.0',['T','U','F'],'Also purge the nearest upstream T belief.','That node has no other support here and becomes U. Opposite support would be preserved.',{cut:[1],focus:1}),
      stage('Cut 1.5',['T','U','F'],'Also cut the next upstream edge.','Cuts are cumulative; the farthest upstream node still retains T.',{cut:[0,1],focus:0}),
      stage('Cut 2.0',['U','U','F'],'Also purge the next upstream T belief.','That node becomes U here. The external CF assignment stays protected.',{cut:[0,1],focus:0})]},
    '8': {nodes:['D','E','F'],cf:0,heading:'Revision process',stages:[
      stage('Base',['T','U','U'],'Start from the inferred base state.','The T path is active. The external CF assignment is introduced before retraction.',{fullValues:['T','T','T','T','T','U','U']}),
      stage('Retraction (forward and backward)',['F','U','U'],'Retract old support in both directions.','Cut upstream support and retract the old downstream T beliefs. No new rules fire.',{fullValues:['T','U','F','U','U','U','U']}),
      stage('Assign and Recompute',['F','F','F'],'Assign CF=F, then activate the F path.','Use the protected CF assignment F and propagate it through the lower branch. The previous T path stays retracted.',{fullValues:['T','U','F','U','U','F','F']})]}

  };
  const ns='http://www.w3.org/2000/svg';
  function el(tag,attrs,parent,text) {const n=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>n.setAttribute(k,v));if(text!==undefined)n.textContent=text;parent.appendChild(n);return n;}
  function recentSupportGraph(svg, state, index) {
    svg.setAttribute('viewBox','0 0 740 410');
    const defs=el('defs',{},svg);
    for(const [kind,color] of [['on','#38755c'],['off','#c3cbbd']]) {
      const marker=el('marker',{id:`recent-${kind}`,viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:6,markerHeight:6,orient:'auto'},defs);
      el('path',{d:'M0 0 L10 5 L0 10z',fill:color},marker);
    }
    el('text',{x:70,y:30,'text-anchor':'middle',class:'activation-caption'},svg,'Source beliefs');
    el('text',{x:550,y:30,'text-anchor':'middle',class:'activation-caption'},svg,'Resolved belief');
    const retracting=Array.isArray(state.removed);
    const removed=state.removed||[];
    const governing=retracting?[2,1,0].find(i=>!removed.includes(i)):index-1;
    const sourceYs=[90,205,320];
    sourceYs.forEach((y,i)=>{
      const withdrawn=removed.includes(i);
      const fired=!state.purgeTarget&&(retracting?!withdrawn:index>i),latest=!state.purgeTarget&&governing===i;
      el('path',{d:`M106 ${y} C270 ${y} 345 205 510 205`,fill:'none',stroke:withdrawn||state.purgeTarget?'#be8790':fired?'#38755c':'#c3cbbd','stroke-width':latest?3.5:2,'stroke-dasharray':fired?'none':'5 5','marker-end':`url(#recent-${fired?'on':'off'})`},svg);
      el('rect',{x:34,y:y-36,width:72,height:72,rx:12,fill:'white',stroke:'#829674','stroke-width':1.5},svg);
      el('text',{x:70,y:y+10,'text-anchor':'middle',class:'activation-value',fill:withdrawn?'#7b8177':'#27834d'},svg,withdrawn?'U':'T');
      if(withdrawn){
        el('text',{x:70,y:y+60,'text-anchor':'middle',class:'support-bar-caption',style:'fill:#b46f7b'},svg,'T retracted');
        el('text',{x:390,y:205+(y-205)*.2,'text-anchor':'middle',class:'context-cut'},svg,'×');
      }
      const cx=260,cy=y-27;
      el('rect',{x:cx-85,y:cy-21,width:170,height:40,rx:8,fill:latest?'#eaf2e5':'white',stroke:latest?'#7b9a6b':'#dbe1d5'},svg);
      el('rect',{x:cx-78,y:cy-15,width:35,height:28,rx:5,fill:latest?'#405b47':'#eef0e9'},svg);
      el('text',{x:cx-60,y:cy+4,'text-anchor':'middle',class:'activation-rule-id',fill:latest?'white':'#607056'},svg,`r${i+1}`);
      el('text',{x:cx+17,y:cy+5,'text-anchor':'middle',class:'activation-rule-expression'},svg,i===2?'T → F':'T → T');
    });
    el('rect',{x:514,y:169,width:72,height:72,rx:12,fill:'white',stroke:index?'#38755c':'#bdc6b6','stroke-width':index?3:1.5},svg);
    el('text',{x:550,y:215,'text-anchor':'middle',class:'activation-value',fill:state.values[0]==='F'?'#b3455b':'#27834d'},svg,state.values[0]);
    // Three discrete records, oldest at the bottom; each block is one activation, not a score.
    el('text',{x:654,y:105,'text-anchor':'middle',class:'support-bar-caption'},svg,'Newest ↑');
    el('rect',{x:623,y:120,width:62,height:171,rx:8,fill:'#f1f3ed',stroke:'#d4dccd'},svg);
    ['T','T','F'].forEach((value,i)=>{
      const y=238-i*54,filled=retracting||index>i,current=!state.purgeTarget&&governing===i,withdrawn=state.purgeTarget||removed.includes(i);
      el('rect',{x:629,y,width:50,height:46,rx:5,fill:withdrawn?'#eeece8':filled?(value==='T'?'#e3f0e4':'#f8e4e9'):'#fafbf8',stroke:current?'#344b40':filled?'#bdcdb8':'#e0e5d9','stroke-width':current?2.5:1},svg);
      if(filled)el('text',{x:654,y:y+29,'text-anchor':'middle',class:'support-bar-value',fill:withdrawn?'#a58b8f':value==='T'?'#27834d':'#b3455b'},svg,value);
      if(withdrawn)el('path',{d:`M637 ${y+37} L671 ${y+9}`,stroke:'#b46f7b','stroke-width':2},svg);
      el('text',{x:704,y:y+28,'text-anchor':'middle',class:'activation-rule-id',fill:filled?'#506249':'#acb4a5'},svg,`r${i+1}`);
    });
    el('text',{x:654,y:317,'text-anchor':'middle',class:'support-bar-caption'},svg,'History');
    el('text',{x:550,y:367,'text-anchor':'middle',class:'activation-caption'},svg,state.purgeTarget?'Rule supports retracted':retracting?(governing===undefined?'All support retracted → U':'Crossed = retracted · outline = current'):index?'Outlined segment = governing support':'Empty bar = no rule support');
  }
  function cfTargetGraph(svg,state,index) {
    recentSupportGraph(svg,state,3);
    if(index===1) {
      el('rect',{x:500,y:154,width:100,height:102,rx:15,fill:'none',stroke:'#8255b4','stroke-width':2.5},svg);
      el('text',{x:550,y:139,'text-anchor':'middle',class:'cf-request-caption'},svg,'CF target');
      // Extend the same history bar upward. CF is the newest record, not a separate node.
      const bar=[...svg.querySelectorAll('rect')].find(r=>r.getAttribute('x')==='623');
      if(bar){bar.setAttribute('y','66');bar.setAttribute('height','225');}
      const newest=[...svg.querySelectorAll('text')].find(t=>t.textContent==='Newest ↑');
      if(newest)newest.setAttribute('y','51');
      svg.querySelectorAll('rect').forEach(rect=>{
        if(rect.getAttribute('x')==='629')rect.setAttribute('stroke-width','1');
      });
      el('rect',{x:629,y:76,width:50,height:46,rx:5,fill:'#eee4f6',stroke:'#8255b4','stroke-width':2.5},svg);
      el('text',{x:654,y:105,'text-anchor':'middle',class:'support-bar-value',fill:'#8255b4'},svg,'T');
      el('text',{x:704,y:104,'text-anchor':'middle',class:'activation-rule-id',fill:'#8255b4'},svg,'CF');
      const caption=[...svg.querySelectorAll('text')].find(t=>t.textContent==='Crossed = retracted · outline = current');
      if(caption)caption.remove();
    }
  }
  function changedValueGraph(svg,state,index) {
    recentSupportGraph(svg,state,3);
    svg.setAttribute('viewBox','0 0 1040 430');
    const current=state.values[1],propagated=state.path==='new';
    const defs=svg.querySelector('defs');
    const marker=el('marker',{id:'changed-propagation',viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:6,markerHeight:6,orient:'auto'},defs);
    el('path',{d:'M0 0 L10 5 L0 10z',fill:propagated?'#38755c':'#bcc7b6'},marker);
    el('path',{d:'M586 205 C605 205 590 330 620 330 H750 C825 330 860 280 902 220',fill:'none',stroke:propagated?'#38755c':'#c3cbbd','stroke-width':propagated?3:2,'stroke-dasharray':propagated?'none':'6 5','marker-end':'url(#changed-propagation)'},svg);
    el('rect',{x:715,y:307,width:164,height:40,rx:8,fill:propagated?'#eaf2e5':'white',stroke:propagated?'#7b9a6b':'#dbe1d5'},svg);
    el('rect',{x:722,y:313,width:35,height:28,rx:5,fill:propagated?'#405b47':'#eef0e9'},svg);
    el('text',{x:740,y:332,'text-anchor':'middle',class:'activation-rule-id',fill:propagated?'white':'#607056'},svg,'r4');
    el('text',{x:814,y:333,'text-anchor':'middle',class:'activation-rule-expression'},svg,'T → T');
    el('text',{x:943,y:115,'text-anchor':'middle',class:'activation-caption'},svg,'Downstream');
    el('rect',{x:907,y:169,width:72,height:72,rx:12,fill:'white',stroke:propagated?'#38755c':'#829674','stroke-width':propagated?3:1.5},svg);
    el('text',{x:943,y:215,'text-anchor':'middle',class:'activation-value',fill:current==='T'?'#27834d':'#7b8177'},svg,current);
    const box=(x,y,width,height,label,color)=>{
      el('rect',{x,y,width,height,rx:10,fill:'none',stroke:color,'stroke-width':1.8,'stroke-dasharray':'5 4'},svg);
      el('text',{x:x+width/2,y:y-12,'text-anchor':'middle',class:'changed-focus-label',fill:color},svg,label);
    };
    box(22,273,96,112,'1 · Source 3',index>=1?'#b46f7b':'#9ca594');
    box(501,158,99,95,'2 · Restore F → T',index>=1?'#38755c':'#9ca594');
    box(703,293,188,68,'3 · Propagate T',propagated?'#38755c':'#9ca594');
    if(propagated)box(893,155,100,100,'New support','#38755c');
  }
  function activationGraph(svg, state, index) {
    svg.setAttribute('viewBox','0 0 740 400');
    const coords=[[70,200],[370,100],[370,300],[670,100]];
    const edges=[[0,1,'r1: T → T'],[0,2,'r2: T → F'],[1,3,'r3: T → T']];
    const defs=el('defs',{},svg);
    for(const [kind,color] of [['active','#38755c'],['waiting','#bdc6b6']]) {
      const m=el('marker',{id:`activation-${kind}`,viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:6,markerHeight:6,orient:'auto'},defs);
      el('path',{d:'M0 0 L10 5 L0 10z',fill:color},m);
    }
    el('text',{x:70,y:35,'text-anchor':'middle',class:'activation-caption'},svg,'Base fact');
    el('text',{x:370,y:35,'text-anchor':'middle',class:'activation-caption'},svg,'First derived layer');
    el('text',{x:670,y:35,'text-anchor':'middle',class:'activation-caption'},svg,'Next layer');
    edges.forEach(([a,b,label],i)=>{
      const [ax,ay]=coords[a],[bx,by]=coords[b],fired=index>i;
      const x1=ax+39,x2=bx-43;
      el('path',{d:`M${x1} ${ay} C${x1+80} ${ay} ${x2-80} ${by} ${x2} ${by}`,fill:'none',stroke:fired?'#38755c':'#bdc6b6','stroke-width':state.active===i?4:2,'stroke-dasharray':fired?'none':'5 5','marker-end':`url(#activation-${fired?'active':'waiting'})`},svg);
      // A compact rule card sits clear of the edge, with the same internal alignment.
      const x=(ax+bx)/2, y=i===0?104:i===1?294:48;
      const selected=state.active===i;
      el('rect',{x:x-85,y,width:170,height:39,rx:8,fill:selected?'#eaf2e5':'#fff',stroke:selected?'#7b9a6b':'#dbe1d5','stroke-width':1},svg);
      el('rect',{x:x-78,y:y+6,width:35,height:27,rx:5,fill:selected?'#405b47':'#eef0e9'},svg);
      el('text',{x:x-60,y:y+24,'text-anchor':'middle',class:'activation-rule-id',fill:selected?'white':'#607056'},svg,`r${i+1}`);
      el('text',{x:x+17,y:y+25,'text-anchor':'middle',class:'activation-rule-expression'},svg,label.split(': ')[1]);
    });
    coords.forEach(([x,y],i)=>{
      const current=state.values[i];
      el('rect',{x:x-36,y:y-36,width:72,height:72,rx:12,fill:'white',stroke:i===0?'#708b59':index===i?'#38755c':'#bdc6b6','stroke-width':index===i?3:1.5},svg);
      el('text',{x,y:y+11,'text-anchor':'middle',class:'activation-value',fill:current==='F'?'#b3455b':current==='T'?'#27834d':'#7b8177'},svg,current);
    });
  }
  function contextGraph(svg, id, data, state, index) {
    svg.setAttribute('viewBox','0 0 1040 480');
    const coords=[[80,245],[270,245],[470,245],[710,130],[940,130],[710,370],[940,370]];
    let values=['T','T','T','T','T','U','U'];
    const maps={'1':[0,1,2],'4':[2,5],'5':[2],'6':[2,3,4],'6-1':[2,5],'7':[0,1,2],'7-1':[2,3],'7-2':[2,3],'8':[2,5,6]};
    const map=maps[id];state.values.forEach((v,i)=>values[map[i]]=v);
    if(state.fullValues)values=[...state.fullValues];
    if(id==='1'){values[3]='U';values[4]='U';}
    if(['7-1','7-2'].includes(id)&&index>=2)values[4]='U';
    const cf=['5','6','7','8'].includes(id)?2:-1;
    const focus=state.focus===undefined?-1:map[state.focus];
    const regions=[
      [190,110,160,245,'Upstream support','#f8edf0','#d8a7b5'],
      [625,35,397,180,'Old T consequences','#fbf1e5','#dfbd8e'],
      [625,280,397,180,'New F consequences','#edf4e9','#adc69c']
    ];
    if(id==='7') {
      // Cumulative scope: incoming edge, predecessor, next edge, next predecessor.
      const [left, width] = [[323, 92], [204, 211], [130, 285], [15, 400]][index];
      regions[0] = [left, 181, width, 155, 'Upstream cut', '#f8edf0', '#d8a7b5'];
    }
    if(id==='8') {
      regions[0][4]='Backward retraction';
      regions[1][4]='Forward retraction';
      regions[2][4]='Recompute';
    }
    if(id==='6') {
      regions[0][4]='Upstream retained';
      regions[1][4]='Old T support · retract downstream';
      regions[2][4]='F path · no new inference';
    }
    regions.forEach(([x,y,w,h,label,fill,stroke],regionIndex)=>{
      el('rect',{x,y,width:w,height:h,rx:14,fill,stroke,'stroke-width':1,'data-region':regionIndex===0?'upstream':'downstream'},svg);
      if(id==='8'&&regionIndex===0) {
        const heading=el('text',{x:x+w/2,y:y+25,'text-anchor':'middle',class:'context-region'},svg);
        el('tspan',{x:x+w/2,dy:0},heading,'Backward');
        el('tspan',{x:x+w/2,dy:22},heading,'Retraction');
      } else {
        el('text',{x:x+w/2,y:id==='7'&&regionIndex===0?137:y+27,'text-anchor':'middle',class:'context-region'},svg,label);
      }
    });
    const defs=el('defs',{},svg);
    const arrow=(kind,color)=>{const m=el('marker',{id:`context-${id}-${kind}`,viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:6,markerHeight:6,orient:'auto'},defs);el('path',{d:'M0 0 L10 5 L0 10z',fill:color},m);};
    arrow('on','#448058');arrow('off','#c38a92');arrow('idle','#bdc6b6');
    const edges=[[0,1,'T → T'],[1,2,'T → T'],[2,3,'T → T'],[3,4,'T → T'],[2,5,'F → F'],[5,6,'F → F']];
    if(id==='1')edges[1][2]='T → F';
    if(['7-1','7-2'].includes(id))edges.push([2,3,'F → F']);
    edges.forEach(([a,b,label],i)=>{
      const [ax,ay]=coords[a],[bx,by]=coords[b];
      const premise=label.startsWith('T')?'T':'F';
      let kind=values[a]===premise && values[b]!=='U'?'on':'idle';
      const originalA=['T','T','T','T','T','U','U'][a];
      if(originalA===premise && values[a]!==premise)kind='off';
      if(id==='7'&&((i===1)||(index>=2&&i===0)))kind='off';
      if(['7-1','7-2'].includes(id)&&i===1&&index>=1)kind='off';
      if(id==='8'&&index>=1&&i===0)kind='off';
      if(id==='1'&&i>1)kind='idle';
      const sourceX=ax+51,targetX=bx-55;
      let path=`M${sourceX} ${ay} L${targetX} ${by}`;
      if(a===2)path=`M${sourceX} ${ay} C${sourceX+55} ${ay} ${targetX-55} ${by} ${targetX} ${by}`;
      if(i===6)path=`M${sourceX} ${ay+15} C${sourceX+70} ${ay+70} ${targetX-45} ${by+65} ${targetX} ${by+20}`;
      el('path',{d:path,fill:'none',stroke:{on:'#448058',off:'#c38a92',idle:'#bdc6b6'}[kind],'stroke-width':kind==='on'?3:2,'stroke-dasharray':kind==='on'?'none':'5 5','marker-end':`url(#context-${id}-${kind})`},svg);
      const lx=(sourceX+targetX)/2,ly=(ay+by)/2+(i===6?65:-17);
      el('text',{x:lx,y:ly,'text-anchor':'middle',class:'context-rule',opacity:kind==='idle'?.6:1},svg,label);
      if(kind==='off')el('text',{x:lx,y:(ay+by)/2+6,'text-anchor':'middle',class:'context-cut'},svg,'×');
    });
    coords.forEach(([x,y],i)=>{
      const previous=['T','T','T','T','T','U','U'][i];
      const changed=values[i]!==previous;
      el('rect',{x:x-49,y:y-49,width:98,height:98,rx:12,fill:'white',stroke:i===cf?'#8255b4':i===0?'#708b59':'#b9c9b2','stroke-width':i===cf?3:1.5},svg);
      el('text',{x,y:y+2,'text-anchor':'middle',class:'context-value',fill:values[i]==='F'?'#b3455b':values[i]==='T'?'#27834d':'#6e756c'},svg,values[i]);
      if(changed){el('text',{x,y:y+31,'text-anchor':'middle',class:'context-old','text-decoration':'line-through'},svg,previous);}
      let reason=i===0?'Base fact':i===cf?(id==='5'&&index===2?'CF assigned':'CF target'):changed?(values[i]==='U'?'Support removed':'Value changed'):'Existing support';
      if(id==='6') {
        if(i===cf)reason=index===0?'Current: T':'External CF: F';
        else if(i===1)reason='Support retained';
        else if(i>=5)reason='Not computed';
        else if(i===3)reason=index===0?'T support valid':index===1?'Old support · stale':'No valid support';
        else if(i===4)reason=index<=1?'T support valid':index===2?'Old support · stale':'No valid support';
      }
      if(id==='8') {
        if(i===cf)reason=index===0?'Current: T':index===1?'External CF: F':'External CF: F';
        else if(i===1)reason=index===0?'T support valid':'Signed belief retracted';
        else if(i===3||i===4)reason=index===0?'T support valid':'Old support retracted';
        else if(i>=5)reason=index===2?'New F support':'Not computed';
      }
      if(id!=='8')el('text',{x,y:y+78,'text-anchor':'middle',class:'context-note',style:i===cf?'fill:#8255b4':''},svg,reason);
    });
    el('text',{x:80,y:35,'text-anchor':'middle',class:'context-region'},svg,'Base');
    if(cf!==-1)el('text',{x:470,y:155,'text-anchor':'middle',class:'context-cf'},svg,id==='6'?(index===0?'CF: T → F next':'CF assigned: F'):id==='8'?'CF: F':'CF request: F');
    if(id!=='8')el('text',{x:25,y:470,class:'context-note'},svg,'Solid = supported path · dashed + × = withdrawn support · faded = inactive · crossed value = previous state');
  }
  document.querySelectorAll('[data-example]').forEach(figure=>{
    const id=figure.dataset.example, data=examples[id];
    figure.querySelector('.example-heading').textContent=data.heading || (data.history?'Support history':'Base → support → revision paths');
    const controls=figure.querySelector('.example-stages');
    const buttons=data.stages.map((state,i)=>{const b=document.createElement('button');b.type='button';b.textContent=state.label;b.addEventListener('click',()=>render(i));controls.appendChild(b);return b;});
    function render(index) {
      const state=data.stages[index];buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(index===i)));
      const canvas=figure.querySelector('.example-canvas');canvas.replaceChildren();
      const svg=el('svg',{viewBox:'0 0 620 250',role:'img','aria-label':`${state.label}. ${state.title} ${state.detail}`},canvas);
      if(id==='1') {
        activationGraph(svg, state, index);
      } else if(id==='5') {
        cfTargetGraph(svg, state, index);
      } else if(id==='4') {
        changedValueGraph(svg, state, index);
      } else if(id==='2'||id==='3') {
        recentSupportGraph(svg, state, index);
      } else if(data.history) {
        el('text',{x:55,y:35,class:'example-note'},svg,'Value');
        el('text',{x:55,y:80,class:'example-node-value'},svg,state.values[0]);
        el('text',{x:180,y:30,class:'example-note'},svg,'Oldest → newest');
        state.records.forEach(([rule,value,status],i)=>{
          const y=52+i*72;
          el('rect',{x:180,y,width:395,height:56,rx:8,class:'example-support-row',opacity:status==='retracted'?.5:1,'stroke-width':status==='governing'?2:1},svg);
          el('text',{x:200,y:y+34,class:'example-support-text','text-decoration':status==='retracted'?'line-through':'none'},svg,`${rule}: ${value}`);
          el('text',{x:550,y:y+34,class:'example-note','text-anchor':'end'},svg,status);
        });
      } else {
        contextGraph(svg, id, data, state, index);
      }
      const event=figure.querySelector('.example-event');event.replaceChildren();
      const title=document.createElement('strong');title.textContent=state.title;event.appendChild(title);
      const detail=document.createElement('span');detail.textContent=state.detail;event.appendChild(detail);
    }
    render(0);
  });
})();
