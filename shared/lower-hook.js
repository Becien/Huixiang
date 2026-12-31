;(() => {
 let syncing=false;
 HXShared.start({
    busy:()=>busy||syncing,ready:()=>!!stage?.ready&&!busy&&!syncing,
    dirty:()=>!!(stage?.ready&&(dirty()||targetWidth!=='')),stamp:()=>stage?.stamp||null,
    label:q=>desc[q.key]?.name||q.key,
    async sync(s){
      if(!s.detail&&s.owner==='ai'){location.replace('/portrait?token='+encodeURIComponent(window.HXT));return;}
      syncing=true;
      try{await adopt(await api('lower_state'),false);}
      finally{syncing=false;}
    },
    focus(items){
      if(!items.length)return;
      for(const e of document.querySelectorAll('.hx-pulse'))e.classList.remove('hx-pulse');
      tab='all';makeFields();
      const wrap=controls.get(items[0].key)?.[2];
      if(wrap){wrap.classList.add('hx-pulse');$('sliders').scrollTop+=wrap.getBoundingClientRect().top-$('sliders').getBoundingClientRect().top-32;}
    }
 });
})();
