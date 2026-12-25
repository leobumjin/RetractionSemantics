(() => {
  'use strict';
  const nodes = [
    ['A',90,240], ['C',300,240], ['D',510,240],
    ['E',720,115], ['F',930,115], ['G',720,365], ['H',930,365]
  ];
  const edges = [
    ['A','C','T → T'], ['C','D','T → T'], ['D','E','T → T'],
    ['E','F','T → T'], ['D','G','F → F'], ['G','H','F → F']
  ];
  const stages = ['Initial beliefs', 'Retract D', 'Set D false'];
  const initial = 'A supports C, which supports D. Because D is true, E and F are true. G and H are still unknown.';
  const descriptions = {
    edit: [
      initial,
      'E and F depended on D. Both become unknown, and C loses its own support.',
      'The new assumption makes G and H false. E and F remain unknown, as does C.'
    ],
    cached_rebuild: [
      initial,
      'A stays true, so propagation stops there. E and F keep their stored values. C becomes unknown.',
      'The new assumption makes G and H false. E and F stay true. C remains unknown.'
    ]
  };
  // Frames within each timeline segment follow the actual direction of support.
  const editFrames=[
    [
      {values:'TUUUUUU',active:[],frontier:0,regions:[]},
      {values:'TTUUUUU',active:[0],frontier:1,regions:[]},
      {values:'TTTUUUU',active:[0,1],frontier:2,regions:[]},
      {values:'TTTTUUU',active:[0,1,2],frontier:3,regions:[]},
      {values:'TTTTTUU',active:[0,1,2,3],frontier:4,regions:[]}
    ],
    [
      {values:'TTTTTUU',active:[0,1,2,3],retractD:true,frontier:2,regions:[]},
      {values:'TTUTTUU',active:[0,3],cut:[2],frontier:2,regions:['forward']},
      {values:'TTUUTUU',active:[0],cut:[2],retract:[3],frontier:3,regions:['forward']},
      {values:'TTUUUUU',active:[0],cut:[2],retract:[3],frontier:4,regions:['forward']},
      {values:'TTUUUUU',active:[0],cut:[1,2],retract:[3],frontier:1,regions:['forward','backward']},
      {values:'TUUUUUU',active:[],cut:[0,1,2],retract:[3],frontier:1,regions:['forward','backward']}
    ],
    [
      {values:'TUFUUUU',active:[],cut:[0,1,2],retract:[3],frontier:2,edited:true,regions:['forward','backward','recompute']},
      {values:'TUFUUFU',active:[4],cut:[0,1,2],retract:[3],frontier:5,edited:true,regions:['forward','backward','recompute']},
      {values:'TUFUUFF',active:[4,5],cut:[0,1,2],retract:[3],frontier:6,edited:true,regions:['forward','backward','recompute']}
    ]
  ];
  // The cached Rebuild frontier does not reach E or F in this example.
  const rebuildFrames=[
    editFrames[0],
    [
      editFrames[1][0],
      {values:'TTUTTUU',active:[0],frontier:0,regions:['forward']},
      {values:'TUUTTUU',active:[],cut:[0,1],frontier:1,regions:['forward','backward']}
    ],
    editFrames[2].map(frame=>({
      ...frame, values:frame.values.slice(0,3)+'TT'+frame.values.slice(5), cut:[0,1], retract:[]
    }))
  ];
  const procedures={edit:editFrames, cached_rebuild:rebuildFrames};
  const choices=document.querySelectorAll('input[name="procedure"]');
  let method=document.querySelector('input[name="procedure"]:checked').value;
  const explanation=document.getElementById('stage-explanation');
  const svg=document.getElementById('revision-graph'), ns='http://www.w3.org/2000/svg';
  document.querySelector('.process').hidden=false;
  function element(tag,attributes,parent,text) {
    const item=document.createElementNS(ns,tag);
    Object.entries(attributes).forEach(([key,value])=>item.setAttribute(key,value));
    if(text!==undefined) item.textContent=text;
    parent.appendChild(item); return item;
  }
  const defs=element('defs',{},svg);
  ['normal','active','retract','cut'].forEach((kind,i)=>{
    const marker=element('marker',{id:`arrow-${kind}`,viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:5,markerHeight:5,orient:'auto'},defs);
    element('path',{d:'M 0 0 L 10 5 L 0 10 z',fill:['#bcc4b9','#507459','#c18a4d','#b75465'][i]},marker);
  });
  for(const [name,color] of [['forward','#bf7d35'],['backward','#b28b30'],['recompute','#843e54']]){
    const marker=element('marker',{id:`arrow-operation-${name}`,viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:5,markerHeight:5,orient:'auto'},defs);
    element('path',{d:'M0 0L10 5L0 10Z',fill:color},marker);
  }
  const regions=[
    {number:2,name:'Backward Retraction',x:200,y:140,width:200,height:180,kind:'backward'},
    {number:1,name:'Forward Retraction',x:628,y:15,width:394,height:174,kind:'forward'},
    {number:3,name:'Recompute',x:628,y:265,width:394,height:174,kind:'recompute'}
  ].map(region=>{
    const group=element('g',{class:`operation-region ${region.kind}`,'data-operation':region.kind},svg);
    element('rect',{x:region.x,y:region.y,width:region.width,height:region.height,rx:14},group);
    const center=region.x+region.width/2;
    const twoLines=region.kind!=='recompute';
    // Center the badge and title together, with a consistent gap between them.
    const titleWidth=region.kind==='backward'?108:region.kind==='forward'?102:116;
    const badgeSize=30,gap=10,totalWidth=badgeSize+gap+titleWidth;
    const headingLeft=center-totalWidth/2;
    const badgeX=headingLeft+badgeSize/2;
    const titleX=headingLeft+badgeSize+gap+titleWidth/2;
    const badgeY=region.y+(twoLines?32:21);
    element('circle',{cx:badgeX,cy:badgeY,r:15,class:'region-number-circle'},group);
    element('text',{x:badgeX,y:badgeY,'text-anchor':'middle','dominant-baseline':'central',class:'region-number'},group,String(region.number));
    const label=element('text',{x:titleX,y:region.y+27,'text-anchor':'middle',class:'region-label'},group);
    if(twoLines){
      element('tspan',{x:titleX,dy:0},label,region.kind==='backward'?'Backward':'Forward');
      element('tspan',{x:titleX,dy:22},label,'Retraction');
    }else label.textContent=region.name;
    return {group,label};
  });
  const forkX=594,forkY=240;
  element('path',{d:`M 574 ${forkY} H ${forkX}`,class:'graph-edge fork-stem'},svg);
  element('circle',{cx:forkX,cy:forkY,r:3,class:'fork-junction'},svg);
  const edgeElements=edges.map(([from,to,label])=>{
    const a=nodes.find(n=>n[0]===from),b=nodes.find(n=>n[0]===to);
    const branching=from==='D';
    const x1=branching?forkX:a[1]+64,x2=b[1]-70,y=a[2];
    const path=branching
      ? `M ${x1} ${y} C ${x1+18} ${y+(b[2]-y)*0.35} ${x2-34} ${b[2]} ${x2-14} ${b[2]} H ${x2}`
      : `M ${x1} ${y} L ${x2} ${b[2]}`;
    const line=element('path',{d:path,class:'graph-edge'},svg);
    const length=line.getTotalLength();
    const labelPoint=line.getPointAtLength(length*(branching?0.4:0.5));
    const caption=element('text',{
      x:labelPoint.x-(branching?6:0),
      y:labelPoint.y+(branching?(b[2]<y?-28:32):-18),
      'text-anchor':branching?'end':'middle',class:'edge-label'
    },svg,label);
    let block=null;
    if(['A','C','D','E'].includes(from)&&!['G','H'].includes(to)){
      const point=line.getPointAtLength(length*(branching?0.62:0.5));
      block=element('g',{transform:`translate(${point.x},${point.y})`,class:'edge-break'},svg);
      element('circle',{r:7,class:'edge-break-background'},block);
      element('path',{d:'M -4 -4 L 4 4 M -4 4 L 4 -4',class:'edge-break-cross'},block);
    }
    return {line,caption,block};
  });
  const nodeElements=nodes.map(([name,x,y])=>{
    const group=element('g',{transform:`translate(${x},${y})`},svg);
    element('rect',{x:-61,y:-37,width:122,height:93,rx:10,class:'node-circle'},group);
    element('text',{x:-46,y:-15,class:'node-name'},group,name);
    if(name==='A') element('text',{x:46,y:-16,'text-anchor':'end',class:'simple-base'},group,'BASE');
    const value=element('text',{x:0,y:17,'text-anchor':'middle',class:'single-value'},group);
    const reason=element('text',{x:0,y:41,'text-anchor':'middle',class:'single-reason'},group);
    const slash=name==='D'?element('path',{d:'M -14 23 L 14 -9',class:'value-slash',visibility:'hidden'},group):null;
    return {group,value,reason,slash};
  });
  const editLabel=element('text',{x:510,y:190,'text-anchor':'middle',class:'edit-transition'},svg,'U → F');
  let current=0,timer=null,playback='stopped',stageElapsed=0,frameStarted=0;
  const stageDurations=[4500,5400,3600];
  let drawnFrame=null;
  const play=document.getElementById('play-process');
  choices.forEach(input=>input.addEventListener('change',()=>{
    method=input.value;
    stop();
    render(current);
  }));
  const buttons=stages.map((stage,index)=>{
    const button=document.createElement('button'); button.type='button';
    const number=document.createElement('span');number.className='step-index';number.textContent=String(index+1).padStart(2,'0');
    const label=document.createElement('span');label.className='step-label';label.textContent=stage;
    button.appendChild(number);button.appendChild(label);
    button.addEventListener('click',()=>{stop();render(index);});
    document.querySelector('.process-steps').appendChild(button);return button;
  });
  function updatePlay(){
    const active=playback!=='stopped';
    play.textContent=active?'■ Stop':'▶ Play';
    play.setAttribute('aria-pressed',String(active));
    play.setAttribute('aria-label',active?'Stop playback':'Play all three stages');
  }
  function stop(){
    cancelAnimationFrame(timer);timer=null;playback='stopped';updatePlay();
  }
  function paintProgress(fraction){
    buttons.forEach((button,i)=>{
      button.style.setProperty('--step-progress',i<current?'1':i===current?String(fraction):'0');
      button.classList.toggle('step-complete',i<current);
    });
  }
  function start(){
    cancelAnimationFrame(timer);timer=null;
    if(document.hidden||playback==='stopped')return;
    frameStarted=null;
    function tick(now){
      if(document.hidden||playback==='stopped')return;
      if(frameStarted===null)frameStarted=now;
      stageElapsed+=Math.max(0,now-frameStarted);frameStarted=now;
      const fraction=Math.max(0,Math.min(1,stageElapsed/stageDurations[current]));
      paintProgress(fraction);
      drawFrame(fraction);
      if(fraction===1){
        if(current===stages.length-1){stop();return;}
        render((current+1)%stages.length);start();return;
      }
      timer=requestAnimationFrame(tick);
    }
    timer=requestAnimationFrame(tick);
  }
  play.addEventListener('click',()=>{
    if(playback!=='stopped'){stop();return;}
    playback='playing';render(0);updatePlay();start();
  });
  function render(index){
    current=index;
    stageElapsed=0;
    paintProgress(playback==='stopped'?1:0);
    buttons.forEach((button,i)=>{if(i===index)button.setAttribute('aria-current','step');else button.removeAttribute('aria-current');});
    drawnFrame=null;
    drawFrame(playback==='stopped'?1:0);
  }
  function drawFrame(fraction){
    const frames=procedures[method][current];
    const cached=method==='cached_rebuild'&&current>0;
    const frameIndex=Math.max(0,Math.min(frames.length-1,Math.floor(fraction*frames.length)));
    const frameKey=`${current}-${frameIndex}`;
    if(drawnFrame===frameKey)return;
    drawnFrame=frameKey;
    const frame=frames[frameIndex];
    const before=procedures[method][0].at(-1).values;
    const changed=nodes.filter(([name],i)=>name!=='D'&&before[i]!==frame.values[i]);
    const count=changed.length+' of '+(nodes.length-1)+' other beliefs changed.';
    if(current===0){
      explanation.textContent=descriptions[method][current];
    }else{
      const label=document.createElement('strong');
      label.textContent=count;
      explanation.replaceChildren(label);
      if(frameIndex===frames.length-1) explanation.append(' '+descriptions[method][current]);
    }
    svg.dataset.stage=String(current+1);svg.dataset.frame=String(frameIndex);
    svg.style.setProperty('--frontier-color',current===0?'#507459':current===1?(frame.regions.includes('backward')?'#b28b30':'#bf7d35'):'#843e54');
    regions.forEach(({group,label})=>{
      if(group.dataset.operation==='forward'){
        group.classList.toggle('cached',cached);
        label.children[0].textContent=cached?'Stored':'Forward';
        label.children[1].textContent=cached?'values':'Retraction';
      }
      const visible=frame.regions.includes(group.dataset.operation);
      group.classList.toggle('is-resolved',visible);
      group.setAttribute('visibility',visible?'visible':'hidden');
    });
    editLabel.setAttribute('visibility',frame.edited?'visible':'hidden');
    edgeElements.forEach(({line,caption,block},i)=>{
      const kind=frame.cut?.includes(i)?'cut':frame.retract?.includes(i)?'retract':frame.active.includes(i)?'active':'normal';
      const edgeOperation=i<2?'backward':i<4?'forward':'recompute';
      const operation=frame.regions.includes(edgeOperation)&&!(cached&&edgeOperation==='forward')?edgeOperation:null;
      line.setAttribute('class',`graph-edge ${kind}${operation?` operation-${operation}`:''}`);
      line.setAttribute('marker-end',`url(#arrow-${operation?`operation-${operation}`:kind})`);
      caption.setAttribute('class',`edge-label ${kind}${operation?` operation-${operation}`:''}`);
      if(block)block.setAttribute('visibility',kind==='cut'||kind==='retract'?'visible':'hidden');
    });
    const supports=['Base','A = T','C = T','D = T','E = T','D = F','G = F'];
    nodeElements.forEach(({group,value,reason,slash},i)=>{
      const state=frame.values[i];
      const pending=current===0&&state==='U';
      const frontier=i===frame.frontier;
      group.setAttribute('class',`belief-node node-${{T:'true',F:'false',U:'unknown'}[state]}${frame.edited&&i===2?' node-edited':''}${pending?' is-pending':''}${frontier?' node-frontier':''}`);
      const support=state==='U'?(current>0&&i>0&&i<5?'No valid support':'—')
        :frame.edited&&i===2?'Assumed'
        :frame.retractD&&i===2?'Retracted'
        :cached&&(i===3||i===4)?'Stored value':supports[i];
      const retainedRetraction=i===2&&!!frame.retractD;
      value.textContent=retainedRetraction?'T':state;
      value.classList.toggle('retracted-value',retainedRetraction);
      value.setAttribute('x',retainedRetraction?-8:0);value.setAttribute('y',retainedRetraction?22:17);
      reason.textContent=support;
      if(slash){
        slash.setAttribute('visibility',retainedRetraction?'visible':'hidden');
        slash.setAttribute('d',retainedRetraction?'M -23 29 L 7 -7':'M -14 23 L 14 -9');
      }
      group.setAttribute('role','img');group.setAttribute('aria-label',`${nodes[i][0]}: ${state}. ${support}`);
    });
    document.getElementById('graph-description').textContent=nodes.map(([name],i)=>
      name+' is '+{T:'true',F:'false',U:'unknown'}[frame.values[i]]
    ).join(', ')+'.';
  }
  document.addEventListener('visibilitychange',start);
  // Show the retraction itself until the reader requests playback.
  render(1);
  updatePlay();
})();
