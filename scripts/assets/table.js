/* Display-only controls, inspired by the legacy ordered pin/sort catalogue.
   No decisions, observations, scores or inclusion are written by this view. */
'use strict';
(() => {
const packet=JSON.parse(document.getElementById('packet').textContent);
const config=document.getElementById('display-config')?JSON.parse(document.getElementById('display-config').textContent):(packet.task?.view||{});
const labels=Object.assign({model:'Модель · версія',search:'Пошук',differences:'Лише відмінності',restore:'Відновити приховані',hide:'Приховати',pin:'Закріпити',unpin:'Відкріпити',details:'Деталі',unknown:'Немає даних',source:'Джерело',columns:'Колонки',theme:'Тема',previous:'Назад',next:'Далі',download:'Завантажити пакет',status:'Стан',all:'Усі',verified:'verified',critical:'Увага: приховані важливі колонки',local:'Зміни вигляду локальні; це не рішення покупця.',sort:'Сортування: натисніть заголовок; Shift додає другу колонку.'},config.labels||{});
const products=packet.products||[], observations=packet.observations||[], sources=new Map((packet.sources||[]).map(s=>[s.id,s]));
const byId=new Map(products.map(p=>[p.id,p]));
const groups=new Map(); for(const o of observations){const key=JSON.stringify([o.product_id,o.field]);if(!groups.has(key))groups.set(key,[]);groups.get(key).push(o);}
const observed=[...new Set(observations.map(o=>o.field))];
const fields=(config.fields||[]).map(f=>typeof f==='string'?{key:f,label:f}:f);
if(!config.fields)for(const key of observed)if(!fields.some(f=>f.key===key))fields.push({key,label:key});
const allFields=[...new Map([...fields,...observed.map(key=>({key,label:key}))].map(f=>[f.key,f])).values()];
const fieldMap=new Map(fields.map(f=>[f.key,f]));
const columns=['__model',...fields.map(f=>f.key)];
// Namespace is deliberately explicit for refresh continuity. Without one, stable
// product identities form the namespace; unrelated lists never share state.
const storageKey='purchase-view:v1:'+JSON.stringify(config.project_id?['project',config.project_id]:['products',products.map(p=>[p.id,p.name,p.variant]).sort((a,b)=>a[0].localeCompare(b[0]))]);
let state={order:columns,hidden:[],pins:[],sort:[],removed:[],selected:[],query:'',status:'',differences:false,selectedOnly:false,theme:'system'},storageIssue='';
try{const saved=JSON.parse(localStorage.getItem(storageKey)||'null');if(saved&&typeof saved==='object'){for(const k of ['hidden','pins','removed','selected'])if(Array.isArray(saved[k]))state[k]=saved[k].filter(x=>typeof x==='string');if(Array.isArray(saved.order))state.order=[...new Set(saved.order.filter(k=>columns.includes(k))),...columns.filter(k=>!saved.order.includes(k))];if(Array.isArray(saved.sort))state.sort=saved.sort.filter(s=>columns.includes(s.key)&&[1,-1].includes(s.direction));for(const k of ['query','status','theme'])if(typeof saved[k]==='string')state[k]=saved[k];state.differences=saved.differences===true;state.selectedOnly=saved.selectedOnly===true;}}catch(e){storageIssue='Не вдалося прочитати локальний стан.';}
state.order=['__model',...state.order.filter(k=>k!=='__model')];state.hidden=state.hidden.filter(k=>fieldMap.has(k));state.pins=state.pins.filter(key=>fieldMap.has(key));state.removed=state.removed.filter(id=>byId.has(id));
const app=document.getElementById('app');
function el(tag,text,attrs={}){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;for(const [k,v]of Object.entries(attrs))n.setAttribute(k,v);return n;}
function button(text,action,attrs={}){const b=el('button',text,{type:'button',...attrs});b.addEventListener('click',action);return b;}
function safeUrl(url){try{const u=new URL(url);return ['http:','https:'].includes(u.protocol)&&u.hostname&&!u.username&&!u.password?u.href:null;}catch(e){return null;}}
function link(text,url){const safe=safeUrl(url);if(!safe)return el('span',text);return el('a',text,{href:safe,target:'_blank',rel:'noopener noreferrer'});}
function persist(){try{localStorage.setItem(storageKey,JSON.stringify(state));}catch(e){storageIssue='Локальне збереження недоступне; залишайте файл відкритим.';}render();}
function title(key){return key==='__model'?labels.model:(fieldMap.get(key)?.label||key);}
// The static fallback and the interactive table use the same resolved evidence.
const projected=new Map(config.display_cells.map(([id,key,...cell])=>[JSON.stringify([id,key]),cell]));
const evidence=new Map(observations.map(o=>[o.id,o]));
const inactive=new Set(config.inactive_observation_ids||[]);
const cellCache=new Map();
// Prices shown together or drawn on the same scale must describe like quantities and markets.
function measurementContext(o){
  const defaultSingle=o.terms==='single unit; no membership'||(o.kind!=='offer'&&o.quantity===undefined);
  return [o.conditions,o.load,o.load_unit,o.terms,o.condition,o.market,o.quantity??(defaultSingle?1:null),o.rule];
}
function cell(id,key){const ck=JSON.stringify([id,key]);if(cellCache.has(ck))return cellCache.get(ck);const field=fieldMap.get(key)||{}, req=field.requirement||{};const obs=groups.get(ck)||[];
const [status,ref,unit='',converted]=projected.get(ck)||['unknown'];
const source=status==='resolved'?evidence.get(ref):null;
const value=source?(converted??source.value):null;
const outside=obs.length&&obs.every(o=>inactive.has(o.id));
const reason=status==='conflicting'?'Суперечливі дані':req.load_required&&req.load==null?'Потрібне навантаження покупця':
  outside?'Інша версія або умови':(ref||labels.unknown);
const text=source?(String(value)+' '+unit).trim():reason;
const result={value,context:source?JSON.stringify([unit,...measurementContext(source)]):null,unit,status,text,obs};
cellCache.set(ck,result);
return result;
}
function detail(id){const p=byId.get(id),dialog=el('dialog');const heading=el('h2',p.name+' · '+p.variant);dialog.append(heading);dialog.append(button('Закрити',()=>dialog.close()));for(const f of allFields){const c=cell(id,f.key);dialog.append(el('h3',title(f.key)),el('p',c.text));for(const o of c.obs){const block=el('details'),sum=el('summary',({verified:'Підтверджено',unchecked:'Не перевірено',inaccessible:'Недоступне',no_result:'Не знайдено',conflicting:'Суперечливо'}[o.status]||'Невідомо')+(o.related_version?' · інша версія':inactive.has(o.id)?' · поза поточним порівнянням':'')+' · '+o.id);block.append(sum,el('p',[o.value??labels.unknown,o.unit||o.currency||'',o.conditions,o.market,o.quantity!=null?'Кількість '+o.quantity:null,o.seller,o.terms,o.date].filter(x=>x!=null&&x!=='').join(' · '),{class:'evidence'}));const s=sources.get(o.source_id);if(s){block.append(link(labels.source,s.location),el('p',s.location),el('p',s.text,{class:'evidence'}),el('small',s.date||''));}dialog.append(block);}}app.append(dialog);dialog.addEventListener('close',()=>dialog.remove());dialog.showModal();}
let chooserOpen=false;
let page=0;const pageSize=80;
function visibleRows(){const q=state.query.toLocaleLowerCase();const selected=new Set(state.selected);let rows=products.filter(p=>!state.removed.includes(p.id)&&(!q||(p.name+' '+p.variant+' '+p.id).toLocaleLowerCase().includes(q))&&(!state.selectedOnly||selected.has(p.id))&&(!state.status||fields.some(f=>cell(p.id,f.key).status===state.status)));
rows.sort((a,b)=>{for(const sort of state.sort){const va=sort.key==='__model'?a.name:cell(a.id,sort.key).value,vb=sort.key==='__model'?b.name:cell(b.id,sort.key).value;if(va===vb)continue;if(va===null)return 1;if(vb===null)return -1;const cmp=typeof va==='number'&&typeof vb==='number'?va-vb:String(va).localeCompare(String(vb),undefined,{numeric:true});if(cmp)return cmp*sort.direction;}return 0;});return rows;}
function render(){
const active=document.activeElement,focus=active?.id,position=active?.selectionStart;
const oldScroll=active?.closest('.scroll');
const offsets=oldScroll&&[oldScroll.scrollLeft,oldScroll.scrollTop];
app.replaceChildren();document.getElementById('fallback').hidden=true;document.documentElement.dataset.theme=['dark','light'].includes(state.theme)?state.theme:'system';
app.append(el('p',labels.local,{class:'muted'}));const controls=el('div',undefined,{class:'controls'});const search=el('input',undefined,{id:'search',type:'search','aria-label':labels.search,placeholder:labels.search});search.value=state.query;search.addEventListener('input',()=>{state.query=search.value;page=0;persist();});controls.append(search);
const status=el('select',undefined,{'aria-label':labels.status,id:'status'});for(const [v,t]of [['',labels.all],['resolved','Підтверджені'],['unknown','Прогалини'],['conflicting','Суперечливі']]){const o=el('option',t,{value:v});status.append(o);}status.value=state.status;status.addEventListener('change',()=>{state.status=status.value;page=0;persist();});controls.append(status);
const diff=el('input',undefined,{type:'checkbox',id:'differences'});diff.checked=state.differences;diff.addEventListener('change',()=>{state.differences=diff.checked;persist();});const dl=el('label');dl.append(diff,' '+labels.differences);controls.append(dl);const only=el('input',undefined,{type:'checkbox',id:'only-selected'});only.checked=state.selectedOnly;only.addEventListener('change',()=>{state.selectedOnly=only.checked;page=0;persist();});const onlyLabel=el('label');onlyLabel.append(only,' Лише вибрані ('+state.selected.length+')');controls.append(onlyLabel);
controls.append(button(labels.restore+' ('+state.removed.length+')',()=>{state.removed=[];persist();},{id:'restore'}),button('Скинути вибір',()=>{state.selected=[];persist();},{id:'clear'}));
const theme=el('select',undefined,{'aria-label':labels.theme,id:'theme'});for(const [value,text]of [['system','Системна тема'],['light','Світла'],['dark','Темна']])theme.append(el('option',text,{value}));theme.value=state.theme;theme.addEventListener('change',()=>{state.theme=theme.value;persist();});controls.append(theme);
controls.append(button(labels.download,()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(packet,null,2)],{type:'application/json'}));const a=el('a','',{href:url,download:'purchase-packet.json'});a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}));app.append(controls);
const chooser=el('details');chooser.open=chooserOpen;chooser.addEventListener('toggle',()=>{chooserOpen=chooser.open;});chooser.append(el('summary',labels.columns));for(const key of state.order.filter(k=>k!=='__model')){const line=el('div',undefined,{class:'column'}),input=el('input',undefined,{type:'checkbox',id:'show-'+key,'aria-label':title(key)});input.checked=!state.hidden.includes(key);input.addEventListener('change',()=>{state.hidden=input.checked?state.hidden.filter(k=>k!==key):[...state.hidden,key];persist();});line.append(input,el('span',title(key)),button(state.pins.includes(key)?labels.unpin:labels.pin,()=>{state.pins=state.pins.includes(key)?state.pins.filter(k=>k!==key):[...state.pins,key];chooserOpen=true;persist();},{id:'pin-'+key}));for(const [delta,text]of [[-1,'←'],[1,'→']])line.append(button(text,()=>{const order=state.pins.includes(key)?state.pins:state.order;const i=order.indexOf(key),j=i+delta;if(j>=(order===state.pins?0:1)&&j<order.length){[order[i],order[j]]=[order[j],order[i]];chooserOpen=true;persist();}},{id:'move-'+delta+'-'+key,'aria-label':title(key)+' '+text}));chooser.append(line);}app.append(chooser);
const hiddenCritical=fields.filter(f=>f.critical&&state.hidden.includes(f.key));if(hiddenCritical.length)app.append(el('p',labels.critical+': '+hiddenCritical.map(f=>f.label||f.key).join(', '),{class:'warning'}));if(storageIssue)app.append(el('p',storageIssue,{role:'status'}));
const rows=visibleRows();let cols=['__model',...state.pins.filter(k=>!state.hidden.includes(k)),...state.order.filter(k=>k!=='__model'&&!state.pins.includes(k)&&!state.hidden.includes(k))];if(state.differences)cols=cols.filter(k=>k==='__model'||new Set(rows.map(p=>cell(p.id,k).text)).size>1||fieldMap.get(k)?.critical);
const criticalGaps=[];for(const p of rows)for(const f of fields.filter(f=>f.critical)){const c=cell(p.id,f.key);if(c.status!=='resolved')criticalGaps.push(p.name+' · '+p.variant+': '+title(f.key)+' — '+c.text);}if(criticalGaps.length){const d=el('details');d.open=criticalGaps.length<=3;d.append(el('summary','Важливі прогалини ('+criticalGaps.length+')'+(criticalGaps.length>3?' · '+criticalGaps.slice(0,2).join('; '):'')));for(const text of criticalGaps)d.append(el('p',text,{class:'warning'}));app.append(d);}
app.append(el('small',labels.sort));const count=el('p',rows.length+' / '+products.length,{role:'status'});app.append(count);const scroll=el('div',undefined,{class:'scroll',tabindex:'0','aria-label':'Таблиця порівняння'}),table=el('table'),head=el('thead'),hr=el('tr');for(const key of cols){const th=el('th',undefined,{scope:'col'}),s=state.sort.find(x=>x.key===key);if(s)th.setAttribute('aria-sort',s.direction===1?'ascending':'descending');th.append(button(title(key)+(s?' '+(s.direction===1?'↑':'↓')+' '+(state.sort.indexOf(s)+1):''),event=>{const old=state.sort.find(x=>x.key===key);const item={key,direction:old?-old.direction:1};state.sort=event.shiftKey?[...state.sort.filter(x=>x.key!==key),item]:[item];persist();},{id:'sort-'+key}));hr.append(th);}head.append(hr);table.append(head);const body=el('tbody');page=Math.min(page,Math.max(0,Math.ceil(rows.length/pageSize)-1));
const current=rows.slice(page*pageSize,(page+1)*pageSize);const numericMax=new Map();
for(const key of cols){
  if(key==='__model')continue;
  let context,max=0;
  for(const product of rows){
    const entry=cell(product.id,key);
    if(typeof entry.value!=='number')continue;
    if(context!==undefined&&entry.context!==context){max=0;break;}
    context=entry.context;
    max=Math.max(max,entry.value);
  }
  if(max>0)numericMax.set(key,max);
}
for(const p of current){const tr=el('tr');for(const key of cols){const td=el(key==='__model'?'th':'td');if(key==='__model'){td.setAttribute('scope','row');td.append(link(p.name+' · '+p.variant,p.url),el('small',p.id));const cuts=(config.exclusions||[]).filter(e=>e.id===p.id);if(config.comparison_pending?.[p.id]?.includes('origin'))td.append(el('p','Походження кандидата потребує перевірки; не бере участі в порівнянні.',{class:'warning'}));if(cuts.length)td.append(el('p',(cuts.some(e=>e.decision_id)?'Виключено рішенням: ':'Поза дозволеними джерелами: ')+cuts.map(e=>e.decision_id?e.decision_id+' ('+e.reason+')':e.reason).join(', '),{class:'warning'}));const actions=el('div',undefined,{class:'controls'});actions.append(button(labels.details,()=>detail(p.id)),button(labels.hide,()=>{state.removed.push(p.id);persist();},{id:'hide-'+p.id}));const select=el('input',undefined,{type:'checkbox',id:'select-'+p.id,'aria-label':'Вибрати '+p.name});select.checked=state.selected.includes(p.id);select.addEventListener('change',()=>{state.selected=select.checked?[...state.selected,p.id]:state.selected.filter(x=>x!==p.id);persist();});actions.append(select);td.append(actions);}else{const c=cell(p.id,key);td.append(el('span',c.text,{class:c.status==='resolved'?'':'warning'}));if(typeof c.value==='number'&&c.value>=0&&numericMax.get(key)>0){const bar=el('div',undefined,{class:'bar','aria-hidden':'true'});bar.style.width=(100*c.value/numericMax.get(key))+'%';td.append(bar);}if(c.obs.length){const pending=c.obs.filter(o=>o.status!=='verified'||inactive.has(o.id));if(pending.length)td.append(el('small','Окремі непідтверджені / пов’язані свідчення: '+pending.length));}}tr.append(td);}body.append(tr);}table.append(body);scroll.append(table);app.append(scroll);
const paging=el('div',undefined,{class:'controls'});const prev=button(labels.previous,()=>{page--;render();},{id:'prev-page'}),next=button(labels.next,()=>{page++;render();},{id:'next-page'});prev.disabled=page===0;next.disabled=(page+1)*pageSize>=rows.length;paging.append(prev,el('span',(page+1)+' / '+Math.max(1,Math.ceil(rows.length/pageSize))),next);app.append(paging);let left=0;for(let i=0;i<cols.length;i++){if(i>0&&!state.pins.includes(cols[i]))break;const cells=table.querySelectorAll('tr > :nth-child('+(i+1)+')');for(const node of cells){node.classList.add('pinned');node.style.left=left+'px';}left+=hr.children[i].getBoundingClientRect().width;}
if(offsets)[scroll.scrollLeft,scroll.scrollTop]=offsets;
if(focus){
  // Follow the field or product identity across reordering, not the old index.
  let target=document.getElementById(focus);
  if(!target&&oldScroll)target=scroll;
  if(target===prev&&prev.disabled)target=next;
  if(target===next&&next.disabled)target=prev;
  target?.focus({preventScroll:!!offsets});
  if(typeof position==='number'&&target?.type==='search')target.setSelectionRange(position,position);
}
}
render();
})();
