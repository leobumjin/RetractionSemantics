(() => {
  const tabs=[...document.querySelectorAll('.task-view-tabs [role="tab"]')];
  const panels=tabs.map(tab=>document.getElementById(tab.getAttribute('aria-controls')));
  function select(index,focus=false,updateHash=true){
    tabs.forEach((tab,i)=>{tab.setAttribute('aria-selected',String(i===index));tab.tabIndex=i===index?0:-1;panels[i].hidden=i!==index;});
    if(focus)tabs[index].focus();
    if(updateHash)history.replaceState(null,'',`#${panels[index].id}`);
  }
  function fromHash(){const index=panels.findIndex(panel=>`#${panel.id}`===location.hash);select(index<0?0:index,false,false);}
  tabs.forEach((tab,index)=>{
    tab.addEventListener('click',()=>select(index));
    tab.addEventListener('keydown',event=>{
      let next;
      if(event.key==='ArrowRight')next=(index+1)%tabs.length;
      if(event.key==='ArrowLeft')next=(index-1+tabs.length)%tabs.length;
      if(event.key==='Home')next=0;
      if(event.key==='End')next=tabs.length-1;
      if(next!==undefined){event.preventDefault();select(next,true);}
    });
  });
  addEventListener('hashchange',fromHash);fromHash();
})();
