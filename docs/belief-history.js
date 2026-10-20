/* Each cell is an actual support record, never an operation snapshot. */
(() => {
  'use strict';
  function cells(state,node) {
    return state.histories[node].map(event=>({
      id:event.id,source:event.source,value:event.value,premise:event.premise,
      valid:event.valid,eligible:event.eligible,
      current:event.id===state.governors[node]
    }));
  }
  function layout(count,capacity=count) {
    const slots=Math.max(4,count,capacity);
    const gap=Math.min(1,44/(slots*4));
    const height=(44-gap*(slots-1))/slots;
    return Array.from({length:count},(_,index)=>({y:22-height-index*(height+gap),height}));
  }
  globalThis.SymRevBeliefHistory={cells,layout};
})();
