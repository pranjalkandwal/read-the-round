(()=>{
'use strict';
const $=id=>document.getElementById(id);
const TABS=['scout','drill','results'];
const ui={
  sub:$('brand-sub'),pill:$('mode-pill'),match:$('meta-matchup'),splits:$('meta-splits'),
  dc:$('tab-drill-count'),rc:$('tab-results-count'),
  reload:$('btn-reload'),rcBox:$('reload-confirm'),rcOk:$('btn-reload-confirm'),rcNo:$('btn-reload-cancel'),
  live:$('live-status'),load:$('state-loading'),err:$('state-error'),
  eTitle:$('error-title'),eDetail:$('error-detail'),retry:$('btn-retry'),
  p:{scout:$('panel-scout'),drill:$('panel-drill'),results:$('panel-results')},
  tabs:TABS.map(k=>$('tab-'+k))
};
const S={data:null,tab:'scout',side:0,insp:null,di:0,priors:true,missOnly:false,picks:Object.create(null),locks:Object.create(null),resCf:false};
const isO=v=>v&&typeof v==='object'&&!Array.isArray(v);
const isS=v=>typeof v==='string'&&v.trim().length>0;
const isN=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0;
const isI=v=>Number.isInteger(v)&&v>=0;
const pct=(c,n)=>n>0?Math.round((c/n)*1000)/10:0;
const fmtP=p=>p.toFixed(p%1?1:0)+'%';
const heat=(c,m)=>c>0&&m>0?Math.max(1,Math.min(10,Math.round(c/m*10))):0;
const sideCls=s=>/def/i.test(s)?'side-badge--defense':'side-badge--attack';
const say=t=>{ui.live.textContent='';setTimeout(()=>{ui.live.textContent=t;},15);};
const h=(tag,a,...k)=>{
  const e=document.createElement(tag);
  if(a)for(const[p,v]of Object.entries(a)){
    if(v==null)continue;
    if(p.startsWith('aria-')){e.setAttribute(p,String(v));continue;}
    if(v===false)continue;
    if(p==='style'){const match=/^width:(\d+(?:\.\d+)?)%$/.exec(String(v));if(match)e.style.width=Math.min(100,Number(match[1]))+'%';continue;}
    if(p==='cls')e.className=v;
    else if(p==='on')for(const[ev,fn]of Object.entries(v))e.addEventListener(ev,fn);
    else if(p==='text')e.textContent=String(v);
    else e.setAttribute(p,v===true?'':String(v));
  }
  for(const c of k.flat())if(c!=null&&c!==false)e.append(c.nodeType?c:document.createTextNode(String(c)));
  return e;
};
const chkCounts=(o,zs,lbl)=>{
  if(!isO(o))throw Error(lbl+' must be an object');
  const out=Object.create(null),allowed=new Set(zs.map(z=>z.id));
  for(const[k,v]of Object.entries(o)){if(!allowed.has(k)||!isI(v))throw Error(lbl+'.'+k+' invalid');out[k]=v;}
  for(const z of zs)if(!(z.id in out))out[z.id]=0;
  return out;
};
const validate=d=>{
  if(!isO(d)||d.schemaVersion!==1||!['synthetic','licensed-local'].includes(d.mode))throw Error('Invalid scouting schema or mode');
  for(const k of['mode','team','map','metric'])if(!isS(d[k]))throw Error('Missing '+k);
  const pv=d.provenance;
  if(!isO(pv)||!isS(pv.label)||!Array.isArray(pv.notes)||!pv.notes.every(n=>typeof n==='string'))throw Error('Invalid provenance');
  for(const k of['trainSeries','holdoutSeries','trainRounds','holdoutRounds'])if(!isI(pv[k]))throw Error('Invalid provenance.'+k);
  if(!Array.isArray(d.zones)||d.zones.length!==9)throw Error('zones must have 9 items');
  const ids=new Set(),pos=new Set();
  const zones=d.zones.map(z=>{
    if(!isO(z)||!isS(z.id)||typeof z.label!=='string'||!isI(z.row)||!isI(z.col)||z.row>2||z.col>2)throw Error('Invalid zone');
    const pk=z.row+','+z.col;
    if(ids.has(z.id)||pos.has(pk))throw Error('Duplicate zone');
    ids.add(z.id);pos.add(pk);
    return{id:z.id,label:z.label,row:z.row,col:z.col};
  }).sort((a,b)=>a.row-b.row||a.col-b.col);
  if(!Array.isArray(d.tendencies)||!d.tendencies.length)throw Error('tendencies required');
  const tendencies=d.tendencies.map(t=>{
    if(!isO(t)||!isS(t.side)||!isN(t.sample))throw Error('Invalid tendency');
    if(t.topZone!=null&&t.topZone!==''&&!ids.has(t.topZone))throw Error('Unknown topZone');
    if(t.topProbability!=null&&(!isN(t.topProbability)||t.topProbability>1))throw Error('Invalid topProbability');
    const counts=chkCounts(t.counts,zones,'counts');if(!isI(t.sample)||Object.values(counts).reduce((a,b)=>a+b,0)!==t.sample)throw Error('Tendency sample mismatch');
    return{side:t.side,sample:t.sample,counts,topZone:t.topZone||null,topProbability:t.topProbability??0};
  });
  if(!Array.isArray(d.drills))throw Error('drills must be an array');
  const dids=new Set();
  const drills=d.drills.map(r=>{
    if(!isO(r)||!isS(r.id)||dids.has(r.id)||!isS(r.side)||typeof r.context!=='string'||!isN(r.sample))throw Error('Invalid drill');
    if(r.baselineZone!=null&&r.baselineZone!==''&&!ids.has(r.baselineZone))throw Error('Unknown baselineZone');
    if(r.actualZone!=null&&r.actualZone!==''&&!ids.has(r.actualZone))throw Error('Unknown actualZone');
    dids.add(r.id);
    const priorCounts=chkCounts(r.priorCounts,zones,'priorCounts');if(!isI(r.sample)||Object.values(priorCounts).reduce((a,b)=>a+b,0)!==r.sample)throw Error('Drill sample mismatch');
    return{id:r.id,side:r.side,context:r.context,sample:r.sample,priorCounts,
      baselineZone:r.baselineZone||null,actualZone:r.actualZone||null,evidence:r.evidence??'',ability:typeof r.ability==='string'?r.ability:''};
  });
  return{mode:d.mode,team:d.team,map:d.map,metric:d.metric,provenance:pv,zones,tendencies,drills};
};
const zBy=id=>S.data?S.data.zones.find(z=>z.id===id)||null:null;
const hasProg=()=>Object.keys(S.picks).length>0||Object.keys(S.locks).length>0;
const stats=()=>{
  let done=0,scor=0,hit=0,base=0;
  for(const r of S.data.drills){
    if(!S.locks[r.id])continue;
    done++;
    if(r.actualZone){scor++;if(S.locks[r.id]===r.actualZone)hit++;if(r.baselineZone===r.actualZone)base++;}
  }
  return{done,total:S.data.drills.length,scor,hit,base,unsc:done-scor};
};
const updChrome=()=>{
  if(!S.data)return;
  const d=S.data,pv=d.provenance,m=d.mode.toLowerCase(),st=stats();
  ui.sub.textContent=d.metric;
  const isSyn=/synth/.test(m),isLic=/licens|real|live/.test(m);
  ui.pill.className='mode-pill '+(isSyn?'mode-pill--synthetic':isLic?'mode-pill--licensed':'mode-pill--unknown');
  ui.pill.textContent=(isSyn?'Synthetic':isLic?'Licensed':d.mode)+' · '+pv.label;
  ui.match.textContent=d.team+' · '+d.map;
  ui.splits.textContent='Train '+pv.trainSeries+'S/'+pv.trainRounds+'R · Holdout '+pv.holdoutSeries+'S/'+pv.holdoutRounds+'R';
  ui.dc.hidden=st.total===0;ui.dc.textContent=st.done+'/'+st.total;
  ui.rc.hidden=st.done===0;ui.rc.textContent=String(st.done);
};
const setTab=(k,foc)=>{
  S.tab=k;
  ui.tabs.forEach((b,i)=>{const a=TABS[i]===k;b.setAttribute('aria-selected',String(a));b.tabIndex=a?0:-1;if(a&&foc)b.focus();});
  if(S.data)render();
};
const showState=w=>{
  ui.load.hidden=w!=='load';ui.err.hidden=w!=='err';
  for(const k of TABS)ui.p[k].hidden=w!=='app'||S.tab!==k;
};
const gridEl=({zones,counts,sample,topZ,insp,pick,actual,base,locked,showHeat,onPick,lbl})=>{
  const sum=zones.reduce((a,z)=>a+(counts[z.id]||0),0),den=sample>0?sample:sum;
  const mx=Math.max(0,...zones.map(z=>counts[z.id]||0));
  return h('div',{cls:'tactical-frame'},
    h('span',{cls:'axis-label axis-label--n','aria-hidden':'true',text:'N'}),
    h('span',{cls:'axis-label axis-label--s','aria-hidden':'true',text:'S'}),
    h('span',{cls:'axis-label axis-label--w','aria-hidden':'true',text:'W'}),
    h('span',{cls:'axis-label axis-label--e','aria-hidden':'true',text:'E'}),
    h('span',{cls:'corner-coord corner-coord--nw','aria-hidden':'true',text:'0,0'}),
    h('span',{cls:'corner-coord corner-coord--ne','aria-hidden':'true',text:'0,2'}),
    h('span',{cls:'corner-coord corner-coord--sw','aria-hidden':'true',text:'2,0'}),
    h('span',{cls:'corner-coord corner-coord--se','aria-hidden':'true',text:'2,2'}),
    h('div',{cls:'zone-grid',role:'group','aria-label':lbl},
      zones.map((z,i)=>{
        const c=counts[z.id]||0,p=pct(c,den),hl=showHeat?heat(c,mx):0;
        const cl=['zone-cell','heat-'+hl];
        if(locked)cl.push('zone-cell--locked');
        if(insp===z.id)cl.push('zone-cell--inspected');
        if(pick===z.id)cl.push(locked&&actual&&pick!==actual?'zone-cell--reveal-pick-miss':'zone-cell--picked');
        if(locked&&actual===z.id)cl.push('zone-cell--reveal-actual');
        if(locked&&base===z.id)cl.push('zone-cell--reveal-baseline');
        const tags=[];
        if(topZ===z.id&&den>0&&!locked)tags.push(h('span',{cls:'ztag ztag--top',text:'TOP'}));
        if(pick===z.id)tags.push(h('span',{cls:'ztag ztag--pick',text:'PICK'}));
        if(locked&&actual===z.id)tags.push(h('span',{cls:'ztag ztag--actual',text:'ACTUAL'}));
        if(locked&&base===z.id)tags.push(h('span',{cls:'ztag ztag--base',text:'BASE'}));
        const al=z.id+' '+z.label+(showHeat?', '+c+' of '+den+' ('+fmtP(p)+')':'')+(pick===z.id?', picked':'')+(locked&&actual===z.id?', actual':'')+(locked&&base===z.id?', baseline':'');
        return h('button',{type:'button',cls:cl.join(' '),disabled:locked,'aria-label':al,'aria-pressed':(insp===z.id||pick===z.id),on:{click:()=>onPick&&onPick(z.id)}},
          h('div',{cls:'zone-cell__top'},h('span',{cls:'zone-code',text:z.id}),h('span',{cls:'zone-key',text:String(i+1)})),
          h('div',{cls:'zone-cell__center'},
            showHeat?h('span',{cls:'zone-pct'+(c===0?' zone-pct--quiet':''),text:fmtP(p)}):h('span',{cls:'zone-pct zone-pct--quiet',text:z.label}),
            showHeat?h('span',{cls:'zone-ratio',text:c+'/'+den}):h('span',{cls:'zone-sublabel',text:pick===z.id?'Selected':'Select'})
          ),
          showHeat?h('div',{cls:'zone-cell__bar'+(c===0?' zone-cell__bar--empty':'')},h('div',{cls:'zone-cell__fill',style:'width:'+Math.min(100,p)+'%'})):null,
          tags.length?h('div',{cls:'zone-tags'},tags):null
        );
      })
    )
  );
};
const legendEl=(showHeat,rev)=>h('div',{cls:'board-caption'},
  showHeat?h('div',{cls:'heat-legend'},h('span',{text:'Low'}),h('div',{cls:'heat-ramp'},[0,1,2,3,4].map(i=>h('span',{cls:'heat-ramp__'+i}))),h('span',{text:'High'})):null,
  rev?h('div',{cls:'marker-legend'},
    h('span',{cls:'marker-item'},h('span',{cls:'marker-swatch marker-swatch--pick'}),'Pick'),
    h('span',{cls:'marker-item'},h('span',{cls:'marker-swatch marker-swatch--base'}),'Baseline'),
    h('span',{cls:'marker-item'},h('span',{cls:'marker-swatch marker-swatch--actual'}),'Actual')
  ):null
);
const provEl=d=>{
  const pv=d.provenance;
  return h('details',{cls:'provenance-details'},
    h('summary',{cls:'provenance-summary',text:'Provenance · '+pv.label}),
    h('div',{cls:'provenance-body'},
      h('div',{cls:'prov-grid'},
        h('span',{cls:'metric-kv__label',text:'Mode'}),h('span',{cls:'metric-kv__val',text:d.mode}),
        h('span',{cls:'metric-kv__label',text:'Source'}),h('span',{cls:'metric-kv__val',text:pv.label}),
        h('span',{cls:'metric-kv__label',text:'Train split'}),h('span',{cls:'metric-kv__val',text:pv.trainSeries+' series / '+pv.trainRounds+' rounds'}),
        h('span',{cls:'metric-kv__label',text:'Holdout'}),h('span',{cls:'metric-kv__val',text:pv.holdoutSeries+' series / '+pv.holdoutRounds+' rounds'})
      ),
      pv.notes.length?h('ul',{cls:'prov-notes'},pv.notes.map(n=>h('li',{text:n}))):null
    )
  );
};
const renderScout=()=>{
  const d=S.data,t=d.tendencies[S.side]||d.tendencies[0],zs=d.zones;
  const sum=zs.reduce((a,z)=>a+(t.counts[z.id]||0),0),den=t.sample>0?t.sample:sum;
  if(!S.insp||!zBy(S.insp))S.insp=(t.topZone&&zBy(t.topZone)?t.topZone:zs[0].id);
  const iz=zBy(S.insp),ic=t.counts[iz.id]||0,tz=t.topZone?zBy(t.topZone):null;
  const topP=t.topProbability>0?t.topProbability*100:(tz?pct(t.counts[tz.id]||0,den):0);
  const ranked=[...zs].sort((a,b)=>(t.counts[b.id]||0)-(t.counts[a.id]||0)||a.id.localeCompare(b.id));
  const mx=ranked.length?(t.counts[ranked[0].id]||0):0;
  const panel=ui.p.scout;panel.replaceChildren(
    h('div',{cls:'split-layout'},
      h('div',{cls:'board-column'},
        h('div',{cls:'board-toolbar'},
          h('div',{cls:'segmented',role:'group','aria-label':'Select side'},
            d.tendencies.map((td,i)=>h('button',{type:'button',cls:'segmented__btn','aria-pressed':i===S.side,on:{click:()=>{S.side=i;S.insp=td.topZone||zs[0].id;renderScout();say(td.side+' side selected');}}},
              td.side,h('span',{cls:'segmented__count',text:String(td.sample)})
            ))
          ),
          h('span',{cls:'side-badge '+sideCls(t.side),text:t.side})
        ),
        gridEl({zones:zs,counts:t.counts,sample:t.sample,topZ:t.topZone,insp:S.insp,showHeat:true,lbl:t.side+' zone counts',onPick:id=>{S.insp=id;renderScout();say('Inspected '+id);}}),
        legendEl(true,false)
      ),
      h('div',{cls:'detail-column'},
        h('div',{cls:'summary-head'},
          h('h2',{cls:'summary-title',text:t.side+' prior tendency'}),
          h('div',{cls:'summary-stat-line'},
            h('span',{cls:'summary-stat-big',text:t.sample>0&&tz?tz.id:'—'}),
            h('span',{cls:'summary-stat-sub',text:t.sample>0&&tz?tz.label+' · '+fmtP(topP):'No samples'})
          ),
          h('p',{cls:'summary-note',text:t.sample+' sampled rounds on '+d.map+'. Cast origin only.'})
        ),
        t.sample===0?h('div',{cls:'notice notice--empty',role:'status'},h('span',{cls:'notice__icon',text:'!'}),'No '+t.side+' rounds recorded in training split.'):
        t.sample<10?h('div',{cls:'notice notice--caution',role:'status'},h('span',{cls:'notice__icon',text:'!'}),'Small sample (n='+t.sample+'). Treat prior with caution.'):null,
        h('div',{cls:'inspector-band inspector-band--pinned'},
          h('div',{cls:'inspector-top'},h('span',{cls:'inspector-title',text:iz.id+' — '+iz.label}),h('span',{cls:'eyebrow eyebrow--muted',text:'R'+iz.row+' C'+iz.col})),
          h('div',{cls:'inspector-metrics'},
            h('span',{cls:'metric-kv__label',text:'Count'}),h('span',{cls:'metric-kv__val',text:ic+' / '+den}),
            h('span',{cls:'metric-kv__label',text:'Share'}),h('span',{cls:'metric-kv__val',text:fmtP(pct(ic,den))})
          )
        ),
        h('div',{cls:'rank-section__head'},h('h3',{cls:'section-heading',text:'Zone ranking'}),h('span',{cls:'section-meta',text:den+' total'})),
        h('div',{cls:'rank-list'},ranked.map(z=>{
          const c=t.counts[z.id]||0,p=pct(c,den);
          return h('button',{type:'button',cls:'rank-row-btn','aria-pressed':z.id===S.insp,on:{click:()=>{S.insp=z.id;renderScout();}}},
            h('span',{cls:'rank-code',text:z.id}),
            h('span',{cls:'rank-label',text:z.label}),
            h('span',{cls:'rank-track'},h('span',{cls:'rank-fill',style:'width:'+(mx>0?Math.round(c/mx*100):0)+'%'})),
            h('span',{cls:'rank-count',text:String(c)}),
            h('span',{cls:'rank-pct',text:fmtP(p)})
          );
        })),
        provEl(d),
        h('div',{cls:'cta-row'},
          h('button',{type:'button',cls:'btn-coral',disabled:!d.drills.length,on:{click:()=>setTab('drill',true)},text:d.drills.length?'Start drills ('+d.drills.length+')':'No drills available'})
        )
      )
    )
  );
};
const evRows=ev=>{
  if(ev==null||ev==='')return null;
  if(typeof ev==='string')return[h('div',{cls:'evidence-row'},h('span',{cls:'evidence-key',text:'Evidence'}),h('span',{cls:'evidence-val',text:ev}))];
  if(Array.isArray(ev))return ev.map((x,i)=>h('div',{cls:'evidence-row'},h('span',{cls:'evidence-key',text:'#'+(i+1)}),h('span',{cls:'evidence-val',text:typeof x==='string'?x:JSON.stringify(x)})));
  if(isO(ev))return Object.entries(ev).map(([k,v])=>h('div',{cls:'evidence-row'},h('span',{cls:'evidence-key',text:k}),h('span',{cls:'evidence-val',text:typeof v==='object'?JSON.stringify(v):String(v)})));
  return null;
};
const renderDrill=()=>{
  const d=S.data,panel=ui.p.drill;
  if(!d.drills.length){panel.replaceChildren(h('div',{cls:'notice notice--empty',role:'status'},h('span',{cls:'notice__icon',text:'!'}),'No held-out drills available in this artifact.'));return;}
  S.di=Math.max(0,Math.min(d.drills.length-1,S.di));
  const r=d.drills[S.di],lk=S.locks[r.id],pk=lk||S.picks[r.id]||null,isLk=!!lk,sc=!!r.actualZone;
  const hit=isLk&&sc&&lk===r.actualZone;
  const lockNow=()=>{if(isLk||!S.picks[r.id])return;S.locks[r.id]=S.picks[r.id];updChrome();renderDrill();say(sc?(S.locks[r.id]===r.actualZone?'Locked: hit '+r.actualZone:'Locked: missed. Actual '+r.actualZone):'Locked: unscorable');};
  const nextD=()=>{if(S.di<d.drills.length-1){S.di++;renderDrill();say('Drill '+(S.di+1));}else setTab('results',true);};
  const pz=pk?zBy(pk):null,az=isLk&&r.actualZone?zBy(r.actualZone):null,bz=isLk&&r.baselineZone?zBy(r.baselineZone):null;
  panel.replaceChildren(
    h('div',{cls:'drill-header'},
      h('div',{cls:'drill-progress-wrap'},
        h('div',{cls:'drill-title-line'},
          h('h2',{cls:'summary-title',text:'Drill '+(S.di+1)+' of '+d.drills.length}),
          h('span',{cls:'drill-id',text:r.id}),
          h('span',{cls:'side-badge '+sideCls(r.side),text:r.side})
        ),
        h('div',{cls:'stepper-dots',role:'group','aria-label':'Drill progress'},
          d.drills.map((dr,i)=>{
            const dc=['step-dot'];
            if(i===S.di)dc.push('step-dot--current');
            if(S.locks[dr.id])dc.push(!dr.actualZone?'step-dot--unscorable':S.locks[dr.id]===dr.actualZone?'step-dot--hit':'step-dot--miss');
            else if(S.picks[dr.id])dc.push('step-dot--draft');
            return h('button',{type:'button',cls:dc.join(' '),'aria-label':'Go to drill '+(i+1)+(i===S.di?', current':''),on:{click:()=>{S.di=i;renderDrill();}},text:String(i+1)});
          })
        )
      )
    ),
    h('div',{cls:'split-layout'},
      h('div',{cls:'board-column'},
        h('div',{cls:'board-toolbar'},
          h('span',{cls:'side-badge '+sideCls(r.side),text:r.side+' · n='+r.sample}),
          h('button',{type:'button',cls:'toggle-btn','aria-pressed':S.priors,on:{click:()=>{S.priors=!S.priors;renderDrill();}},text:S.priors?'Hide priors':'Show priors'})
        ),
        gridEl({zones:d.zones,counts:r.priorCounts,sample:r.sample,insp:null,pick:pk,actual:isLk?r.actualZone:null,base:isLk?r.baselineZone:null,locked:isLk,showHeat:S.priors,lbl:'Choose cast origin zone',onPick:id=>{if(isLk)return;S.picks[r.id]=id;renderDrill();say('Selected '+id);}}),
        legendEl(S.priors,isLk)
      ),
      h('div',{cls:'detail-column'},
        h('h3',{cls:'drill-context-title',text:r.context||'No context provided.'}),
        h('div',{cls:'drill-meta-strip'},
          h('span',{cls:'eyebrow eyebrow--muted',text:'Prior n='+r.sample}),
          h('span',{cls:'eyebrow eyebrow--amber',text:d.map})
        ),
        r.sample===0?h('div',{cls:'notice notice--caution',role:'status'},h('span',{cls:'notice__icon',text:'!'}),'No prior rounds for this context.'):null,
        !isLk?h('div',{cls:'lock-panel'},
          h('p',{cls:'lock-status',text:pk?'Draft pick: '+pk+(pz?' ('+pz.label+')':''):'Select one of the 9 zones.'}),
          h('p',{cls:'sealed-note',text:'Actual zone, ability, and evidence stay sealed until you lock.'}),
          h('div',{cls:'cta-row'},
            h('button',{type:'button',cls:'btn-coral',disabled:!pk,on:{click:lockNow},text:'Lock choice'})
          ),
          h('p',{cls:'shortcut-hint',text:'Keys 1–9 select zone · Enter locks draft.'})
        ):h('div',{cls:'reveal-card '+(sc?(hit?'reveal-card--hit':'reveal-card--miss'):'')},
          h('p',{cls:'reveal-verdict '+(sc?(hit?'reveal-verdict--hit':'reveal-verdict--miss'):'reveal-verdict--neutral'),text:sc?(hit?'Correct read':'Missed read'):'Unscorable drill'}),
          h('div',{cls:'compare-grid'},
            h('div',{cls:'compare-box'},h('span',{cls:'compare-box__label',text:'Your pick'}),h('span',{cls:'compare-box__value',text:pk||'—'}),h('span',{cls:'compare-box__sub',text:pz?pz.label:''})),
            h('div',{cls:'compare-box'},h('span',{cls:'compare-box__label',text:'Baseline'}),h('span',{cls:'compare-box__value',text:r.baselineZone||'—'}),h('span',{cls:'compare-box__sub',text:bz?bz.label:'Prior top'})),
            h('div',{cls:'compare-box compare-box--actual'},h('span',{cls:'compare-box__label',text:'Actual'}),h('span',{cls:'compare-box__value',text:r.actualZone||'—'}),h('span',{cls:'compare-box__sub',text:az?az.label:'None'}))
          ),
          h('div',{cls:'evidence-block'},
            h('div',{cls:'evidence-row'},h('span',{cls:'evidence-key',text:'Ability'}),h('span',{cls:'evidence-val',text:r.ability||'Unspecified'})),
            evRows(r.evidence),
            h('p',{cls:'evidence-caveat',text:'Cast origin only — not landing location.'})
          )
        ),
        h('div',{cls:'cta-row'},
          h('button',{type:'button',cls:'btn-ghost',disabled:S.di===0,on:{click:()=>{S.di--;renderDrill();}},text:'Previous'}),
          h('button',{type:'button',cls:'btn-teal',on:{click:nextD},text:S.di<d.drills.length-1?'Next drill':'View results'})
        )
      )
    )
  );
};
const renderResults=()=>{
  const d=S.data,st=stats(),panel=ui.p.results;
  if(!st.done){
    panel.replaceChildren(
      h('div',{cls:'notice notice--empty',role:'status'},h('span',{cls:'notice__icon',text:'!'}),'No completed drills yet. Lock a scenario to populate results.'),
      h('div',{cls:'cta-row'},h('button',{type:'button',cls:'btn-coral',disabled:!d.drills.length,on:{click:()=>setTab('drill',true)},text:'Go to Drill'})),
      provEl(d)
    );return;
  }
  const uAcc=pct(st.hit,st.scor),bAcc=pct(st.base,st.scor);
  const doneList=d.drills.map((r,i)=>({r,i,lk:S.locks[r.id]})).filter(x=>x.lk);
  const rows=S.missOnly?doneList.filter(x=>x.r.actualZone&&x.lk!==x.r.actualZone):doneList;
  panel.replaceChildren(
    h('div',{cls:'summary-head'},
      h('h2',{cls:'summary-title',text:'Session results'}),
      h('div',{cls:'summary-stat-line'},
        h('span',{cls:'summary-stat-big',text:st.hit+'/'+st.scor}),
        h('span',{cls:'summary-stat-sub',text:'User '+fmtP(uAcc)+' vs baseline '+fmtP(bAcc)+' ('+st.base+'/'+st.scor+')'})
      ),
      h('p',{cls:'summary-note',text:'Completed '+st.done+' of '+st.total+' drills'+(st.unsc?' ('+st.unsc+' unscorable excluded from accuracy)':'')+'. Metrics cover completed scenarios only.'})
    ),
    h('div',{cls:'board-toolbar'},
      h('div',{cls:'segmented',role:'group','aria-label':'Filter results'},
        h('button',{type:'button',cls:'segmented__btn','aria-pressed':!S.missOnly,on:{click:()=>{S.missOnly=false;renderResults();}},text:'All ('+doneList.length+')'}),
        h('button',{type:'button',cls:'segmented__btn','aria-pressed':S.missOnly,on:{click:()=>{S.missOnly=true;renderResults();}},text:'Missed ('+doneList.filter(x=>x.r.actualZone&&x.lk!==x.r.actualZone).length+')'})
      ),
      S.resCf?h('div',{cls:'inline-confirm'},
        h('span',{cls:'inline-confirm__text',text:'Clear all picks & locks?'}),
        h('div',{cls:'inline-confirm__actions'},
          h('button',{type:'button',cls:'btn-coral btn-sm',on:{click:()=>{S.picks=Object.create(null);S.locks=Object.create(null);S.resCf=false;S.di=0;updChrome();renderResults();say('Session reset');}},text:'Confirm reset'}),
          h('button',{type:'button',cls:'btn-ghost btn-sm',on:{click:()=>{S.resCf=false;renderResults();}},text:'Cancel'})
        )
      ):h('button',{type:'button',cls:'btn-danger-ghost btn-sm',on:{click:()=>{S.resCf=true;renderResults();}},text:'Reset session'})
    ),
    rows.length?h('div',{cls:'rank-list'},rows.map(({r,i,lk})=>{
      const ok=r.actualZone&&lk===r.actualZone,sc=!!r.actualZone;
      return h('button',{type:'button',cls:'rank-row-btn',on:{click:()=>{S.di=i;setTab('drill',true);}}},
        h('span',{cls:'rank-code',text:r.id}),
        h('span',{cls:'rank-label',text:r.side+' · '+r.context}),
        h('span',{cls:'rank-count',text:lk+'→'+(r.actualZone||'—')}),
        h('span',{cls:'reveal-verdict '+(sc?(ok?'reveal-verdict--hit':'reveal-verdict--miss'):'reveal-verdict--neutral'),text:sc?(ok?'HIT':'MISS'):'N/A'})
      );
    })):h('div',{cls:'notice notice--caution',role:'status'},h('span',{cls:'notice__icon',text:'!'}),'No missed drills in completed scenarios.'),
    provEl(d),
    h('div',{cls:'cta-row'},h('button',{type:'button',cls:'btn-teal',on:{click:()=>setTab('drill',true)},text:'Back to Drill'}))
  );
};
const render=()=>{showState('app');if(S.tab==='scout')renderScout();else if(S.tab==='drill')renderDrill();else renderResults();};
const loadData=async()=>{
  ui.rcBox.hidden=true;
  ui.pill.className='mode-pill mode-pill--loading';ui.pill.textContent='Loading local data';
  showState('load');
  try{
    const res=await fetch('/api/scout',{headers:{Accept:'application/json'},cache:'no-store'});
    if(!res.ok)throw Error('HTTP '+res.status+' '+res.statusText);
    const json=await res.json();
    S.data=validate(json);
    S.picks=Object.create(null);S.locks=Object.create(null);S.di=0;S.side=0;S.insp=null;S.resCf=false;
    updChrome();render();say('Loaded '+S.data.team+' on '+S.data.map);
  }catch(e){
    S.data=null;
    ui.pill.className='mode-pill mode-pill--unknown';ui.pill.textContent='Data unavailable';
    ui.eTitle.textContent='Could not load /api/scout';
    ui.eDetail.textContent=e&&e.message?e.message:'Invalid response';
    ui.dc.hidden=true;ui.rc.hidden=true;
    showState('err');say('Error loading scouting data');
  }
};
ui.tabs.forEach((b,i)=>{
  b.addEventListener('click',()=>setTab(TABS[i],false));
  b.addEventListener('keydown',e=>{
    const m={ArrowRight:1,ArrowLeft:-1,Home:-i,End:TABS.length-1-i}[e.key];
    if(m==null)return;e.preventDefault();
    setTab(TABS[(i+m+TABS.length)%TABS.length],true);
  });
});
ui.reload.addEventListener('click',()=>{if(S.data&&hasProg()){ui.rcBox.hidden=false;ui.rcOk.focus();}else loadData();});
ui.rcOk.addEventListener('click',loadData);
ui.rcNo.addEventListener('click',()=>{ui.rcBox.hidden=true;ui.reload.focus();});
ui.retry.addEventListener('click',loadData);
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!ui.rcBox.hidden){ui.rcBox.hidden=true;ui.reload.focus();return;}
  if(!S.data||S.tab!=='drill'||!S.data.drills.length)return;
  const tg=e.target;if(tg&&(tg.tagName==='INPUT'||tg.tagName==='TEXTAREA'||tg.tagName==='SELECT'))return;
  const r=S.data.drills[S.di];if(!r||S.locks[r.id])return;
  if(e.key>='1'&&e.key<='9'){const z=S.data.zones[Number(e.key)-1];if(z){S.picks[r.id]=z.id;renderDrill();say('Selected '+z.id);}}
  else if(e.key==='Enter'&&S.picks[r.id]&&(tg===document.body||tg.classList.contains('zone-cell'))){e.preventDefault();S.locks[r.id]=S.picks[r.id];updChrome();renderDrill();say('Locked '+S.locks[r.id]);}
});
loadData();
})();
