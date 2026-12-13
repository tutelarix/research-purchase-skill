// Only the view is persisted locally. A buyer can separately export one scoped decision.
'use strict';
(() => {
const packet=JSON.parse(document.getElementById('packet').textContent);
const config=JSON.parse(document.getElementById('display-config').textContent);
const labels=Object.assign({
  model:'Модель · версія',search:'Пошук моделі або ID',differences:'Лише відмінності',
  restore:'Відновити приховані',hide:'Приховати',pin:'Закріпити',unpin:'Відкріпити',
  details:'Деталі',unknown:'Немає даних',source:'Джерело',columns:'Колонки',theme:'Тема',
  previous:'Назад',next:'Далі',download:'Завантажити пакет',status:'Стан даних',all:'Усі стани',
  critical:'Приховані важливі колонки',local:'Фільтри й позначки зберігаються лише в цьому браузері.',
  sort:'Клік по заголовку сортує. Shift + клік додає критерій.'
},config.labels||{});
const app=document.getElementById('app');
const products=packet.products||[], observations=packet.observations||[];
const sources=new Map((packet.sources||[]).map(s=>[s.id,s]));
const byId=new Map(products.map(p=>[p.id,p]));
const groups=new Map();
for(const o of observations){
  const key=JSON.stringify([o.product_id,o.field]);
  if(!groups.has(key))groups.set(key,[]);
  groups.get(key).push(o);
}
const fields=config.fields, fieldMap=new Map(fields.map(f=>[f.key,f]));
const reviewSummary=new Map(config.review_summary||[]);
const observed=[...new Set(observations.map(o=>o.field))];
const detailKeys=[...new Set([...fields.map(f=>f.review_projection?'review':f.key),...observed])];
const columns=['__model',...fieldMap.keys()];
function identity(id){
  const p=byId.get(id);
  return [id,p.name,p.variant,p.brand??null,p.sku??null,p.market??packet.task?.market??null];
}
const roster=products.map(p=>identity(p.id));
const storageKey='purchase-view:v1:'+JSON.stringify(config.project_id?['project',config.project_id]:
  ['products',roster.map(r=>r.slice(0,3)).sort((a,b)=>a[0].localeCompare(b[0]))]);
const state={order:columns,hidden:[],pins:[],sort:[],removed:[],selected:[],query:'',status:'',
  differences:false,selectedOnly:false,theme:'system',roster,newIds:[]};
let storageIssue='',saved=null;
try{saved=JSON.parse(localStorage.getItem(storageKey)||'null');}
catch(e){storageIssue='Не вдалося прочитати локальні налаштування.';}
if(saved&&typeof saved==='object'){
  const list=k=>Array.isArray(saved[k])?[...new Set(saved[k].filter(x=>typeof x==='string'))]:[];
  const order=list('order').filter(key=>fieldMap.has(key));
  state.order=['__model',...order,...[...fieldMap.keys()].filter(key=>!order.includes(key))];
  for(const k of ['hidden','pins'])state[k]=list(k).filter(key=>fieldMap.has(key));
  if(Array.isArray(saved.sort))state.sort=saved.sort.filter(s=>columns.includes(s?.key)&&[1,-1].includes(s.direction));
  for(const k of ['query','status','theme'])if(typeof saved[k]==='string')state[k]=saved[k];
  state.differences=saved.differences===true;
  // Never carry a check mark or a locally hidden row over to a replacement variant.
  const known=Array.isArray(saved.roster)?new Set(saved.roster.map(r=>JSON.stringify(r))):null;
  const unchanged=id=>byId.has(id)&&known?.has(JSON.stringify(identity(id)));
  if(!known&&(list('selected').length||list('removed').length))
    storageIssue='У попередній таблиці не збережено версії моделей. Перевірте позначки й приховайте потрібні рядки знову.';
  state.removed=list('removed').filter(unchanged);
  state.selected=list('selected').filter(id=>unchanged(id)&&!state.removed.includes(id));
  state.selectedOnly=saved.selectedOnly===true&&state.selected.length>0;
  if(known)state.newIds=[...new Set([...list('newIds').filter(id=>byId.has(id)),
    ...products.filter(p=>!unchanged(p.id)).map(p=>p.id)])];
}
function el(tag,text,attrs={}){
  const node=document.createElement(tag);
  if(text!==undefined)node.textContent=text;
  for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);
  return node;
}
function button(text,action,attrs={}){
  const b=el('button',text,{type:'button',...attrs});
  b.addEventListener('click',action);
  return b;
}
function action(id,text,fn,disabled=false,cls=''){
  const b=button(text,fn,{id,class:cls});b.disabled=disabled;return b;
}
function checkbox(id,text,checked,onChange){
  const input=el('input',undefined,{type:'checkbox',id});
  input.checked=checked;input.addEventListener('change',()=>onChange(input.checked));
  const wrap=el('label');wrap.append(input,' '+text);return wrap;
}
function select(id,title,options,current,onChange){
  const s=el('select',undefined,{id,'aria-label':title});
  for(const [value,text] of options)s.append(el('option',text,{value}));
  s.value=current;s.addEventListener('change',()=>onChange(s.value));return s;
}
function safeUrl(url){
  try{const u=new URL(url);return ['http:','https:'].includes(u.protocol)&&u.hostname&&!u.username&&!u.password?u.href:null;}
  catch(e){return null;}
}
function link(text,url){
  const safe=safeUrl(url);
  return safe?el('a',text,{href:safe,target:'_blank',rel:'noopener noreferrer'}):el('span',text);
}
function saveView(){
  try{localStorage.setItem(storageKey,JSON.stringify(state));}
  catch(e){storageIssue='Локальне збереження недоступне. Залишайте файл відкритим.';}
}
function persist(){saveView();render();}
function title(key){return key==='__model'?labels.model:(fieldMap.get(key)?.label||key);}
const formatNumber=new Intl.NumberFormat('uk-UA',{maximumFractionDigits:2});
function reviewCell(id,projection){
  const r=reviewSummary.get(id),value=r?.[projection]??null;
  const count=projection==='rating'?' ('+r?.count+')':'';
  return {value,unit:'/10',context:'["/10"]',status:value===null?'unknown':'resolved',obs:[],
    text:value===null?labels.unknown:formatNumber.format(value)+'/10'+count};
}
function readable(value){
  if(value==null)return labels.unknown;
  if(typeof value!=='object')return String(value);
  if(value.rating!=null||value.finding){
    return [value.finding,value.rating!=null?value.rating+(value.scale?.maximum?'/'+value.scale.maximum:''):null,
      value.count!=null?'Відгуків: '+value.count:null,value.excerpt].filter(Boolean).join(' · ');
  }
  return JSON.stringify(value);
}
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
if(field.review_projection){const result=reviewCell(id,field.review_projection);cellCache.set(ck,result);return result;}
const [status,ref,unit='',converted]=projected.get(ck)||['unknown'];
const source=status==='resolved'?evidence.get(ref):null;
const value=source?(converted??source.value):null;
const outside=obs.length&&obs.every(o=>inactive.has(o.id));
const reason=status==='conflicting'?'Суперечливі дані':req.load_required&&req.load==null?'Потрібне навантаження покупця':
  outside?'Інша версія або умови':(ref||labels.unknown);
const text=source?(readable(value)+' '+unit).trim():reason;
const result={value,context:source?JSON.stringify([unit,...measurementContext(source)]):null,unit,status,text,obs};
cellCache.set(ck,result);
return result;
}
// Filters only change this local view; evidence remains untouched.
let filtersOpen=false;
const filterKinds=new Map(fields.map(field=>{
  const entries=products.map(product=>cell(product.id,field.key)).filter(entry=>entry.status==='resolved');
  const numeric=(entries.length>0||!!field.unit||!!field.review_projection)&&entries.every(entry=>typeof entry.value==='number'&&Number.isFinite(entry.value));
  const contexts=numeric?[...new Set(entries.map(entry=>entry.context))]:[];
  if(numeric&&!contexts.length)contexts.push(JSON.stringify([field.unit||'']));
  return [field.key,{numeric,contexts}];
}));
function filterNumber(value){
  if(typeof value==='string'&&value.trim()==='')return '';
  if(!['number','string'].includes(typeof value))return '';
  const number=Number(value);
  return Number.isFinite(number)?String(number):'';
}
function initFilters(saved){
  state.filters=Object.create(null);
  const input=saved?.filters;
  if(!input||typeof input!=='object'||Array.isArray(input))return;
  for(const field of fields){
    const value=Object.prototype.hasOwnProperty.call(input,field.key)?input[field.key]:null;
    if(!value||typeof value!=='object'||Array.isArray(value))continue;
    const kind=filterKinds.get(field.key);
    const item={unknown:['include','exclude','only'].includes(value.unknown)?value.unknown:'include'};
    if(kind.numeric){
      item.min=filterNumber(value.min);item.max=filterNumber(value.max);
      // A saved range in grams cannot be carried over as kilograms.
      if((item.min!==''||item.max!=='')&&!kind.contexts.includes(value.context)){
        storageIssue='Змінилися одиниці або умови. Перевірте фільтр «'+title(field.key)+'».';
        continue;
      }
      item.context=value.context??kind.contexts[0];
      // Ignore stale invalid ranges instead of silently hiding every model.
      if(item.min!==''&&item.max!==''&&Number(item.min)>Number(item.max))item.min=item.max='';
    }else item.text=typeof value.text==='string'?value.text.trim():'';
    if(filterActive(item))state.filters[field.key]=item;
  }
}
function filterActive(item){return item.unknown!=='include'||!!item.text||item.min!==undefined&&(item.min!==''||item.max!=='');}
function filterCount(){return Object.values(state.filters).filter(filterActive).length;}
function matchesFilters(id){
  for(const field of fields){
    const item=state.filters[field.key];if(!item)continue;
    const entry=cell(id,field.key),kind=filterKinds.get(field.key);
    const ranged=kind.numeric&&(item.min!==''||item.max!=='');
    const unknown=entry.status!=='resolved'||entry.value===null||ranged&&(typeof entry.value!=='number'||!Number.isFinite(entry.value)||entry.context!==item.context);
    if(unknown){if(item.unknown==='exclude')return false;continue;}
    if(item.unknown==='only')return false;
    if(kind.numeric){
      if(item.min!==''&&entry.value<Number(item.min))return false;
      if(item.max!==''&&entry.value>Number(item.max))return false;
    }else if(item.text&&!String(entry.value).toLocaleLowerCase().includes(item.text.toLocaleLowerCase()))return false;
  }
  return true;
}
function clearFilters(){state.filters=Object.create(null);filtersOpen=false;page=0;persist();}
function filterContextLabel(context){
  try{
    const [unit,conditions,load,loadUnit,terms,condition,market,quantity,rule]=JSON.parse(context);
    return [unit,conditions,load!=null?'Навантаження '+load+' '+(loadUnit||''):null,terms,condition,
      market,quantity!=null&&quantity!==1?'Кількість '+quantity:null,rule].filter(Boolean).map(readable).join(' · ')||'Без одиниці та додаткових умов';
  }
  catch(error){return 'Без одиниці та додаткових умов';}
}
function filterPanel(){
  const panel=el('details',undefined,{id:'filters',class:'filters'});
  panel.open=filtersOpen;
  panel.addEventListener('toggle',()=>{if(panel.isConnected)filtersOpen=panel.open;});
  panel.append(el('summary','Фільтри ('+filterCount()+')'));
  const form=el('form',undefined,{class:'filter-form'}),draft=[];
  const keys=[...state.pins,...state.order.filter(key=>!state.pins.includes(key))].filter(key=>filterKinds.has(key));
  for(const key of keys){
    const kind=filterKinds.get(key),item=state.filters[key]||{unknown:'include',min:'',max:'',text:'',context:kind.contexts[0]};
    const row=el('fieldset',undefined,{class:'filter-row'});
    row.append(el('legend',title(key)));
    const inputs={key,kind};
    function control(label,node){const wrap=el('label',undefined,{class:'filter-control'});wrap.append(el('span',label),node);row.append(wrap);return node;}
    if(kind.numeric){
      if(kind.contexts.length>1){
        inputs.context=control('Одиниця та умови',el('select'));
        for(const context of kind.contexts)inputs.context.append(el('option',filterContextLabel(context),{value:context}));
        inputs.context.value=item.context;
        row.append(el('small','З діапазоном інші умови враховуються як невідомі.',{class:'muted'}));
      }else row.append(el('small',filterContextLabel(kind.contexts[0]),{class:'muted'}));
      inputs.min=control('Від (включно)',el('input',undefined,{type:'number',step:'any'}));inputs.min.value=item.min;
      inputs.max=control('До (включно)',el('input',undefined,{type:'number',step:'any'}));inputs.max.value=item.max;
      // Native steppers keep the same DOM nodes until explicit application.
      const validate=()=>inputs.max.setCustomValidity(inputs.min.value!==''&&inputs.max.value!==''&&Number(inputs.min.value)>Number(inputs.max.value)?'Верхня межа має бути не меншою за нижню.':'');
      inputs.min.addEventListener('input',validate);inputs.max.addEventListener('input',validate);
    }else{
      inputs.text=control('Містить текст',el('input',undefined,{type:'search'}));inputs.text.value=item.text;
    }
    inputs.unknown=control('Невідомі / суперечливі',el('select'));
    for(const [value,label]of [['include','Включати'],['exclude','Виключати'],['only','Лише невідомі']])inputs.unknown.append(el('option',label,{value}));
    inputs.unknown.value=item.unknown;draft.push(inputs);form.append(row);
  }
  const actions=el('div',undefined,{class:'controls'});
  actions.append(el('button','Застосувати',{type:'submit'}),button('Скинути фільтри',clearFilters));form.prepend(actions);
  form.addEventListener('submit',event=>{
    event.preventDefault();if(!form.reportValidity())return;
    const filters=Object.create(null);
    for(const inputs of draft){
      const item={unknown:inputs.unknown.value};
      if(inputs.kind.numeric){item.min=filterNumber(inputs.min.value);item.max=filterNumber(inputs.max.value);item.context=inputs.context?.value??inputs.kind.contexts[0];}
      else item.text=inputs.text.value.trim();
      if(filterActive(item))filters[inputs.key]=item;
    }
    state.filters=filters;filtersOpen=false;page=0;persist();
  });
  panel.append(form);return panel;
}
let chooserOpen=false,page=0,showNew=false;
const pageSize=80;
initFilters(saved);
function openDialog(heading,cls=''){
  const dialog=el('dialog',undefined,{class:cls,'aria-label':heading});
  const header=el('header');
  header.append(el('h2',heading),button('Закрити',()=>dialog.close()));
  dialog.append(header);
  dialog.addEventListener('close',()=>dialog.remove());
  dialog.addEventListener('click',e=>{
    if(e.target!==dialog)return;
    const box=dialog.getBoundingClientRect();
    if(e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom)dialog.close();
  });
  app.append(dialog);dialog.showModal();return dialog;
}
function finding(id){
  const o=evidence.get(id);
  return o?.value?.finding||o?.finding||'';
}
function warnings(id){
  const result=[];
  for(const cut of config.exclusions||[])if(cut.id===id)
    result.push(cut.decision_id?'Виключено рішенням '+cut.decision_id:'Поза дозволеними джерелами');
  for(const why of config.comparison_pending?.[id]||[])
    result.push(({origin:'Походження потребує перевірки',possible_duplicate:'Можливий повтор. Звірте модель і версію.',
      budget_currency:'Інша валюта, поза бюджетним порівнянням'})[why]||'Незіставні одиниці або умови вимірів');
  const r=reviewSummary.get(id);
  if(r){
    for(const oid of r.negative)result.push('Негативний відгук: '+finding(oid));
    if(r.related.length)result.push('Відгуки про інші або непідтверджені версії не враховано.');
    if(r.reason==='single-product-no-comparative-support')result.push('Лише одна модель має зіставну оцінку.');
  }
  return [...new Set(result)];
}
function describe(product,container){
  container.append(link(product.name+' · '+product.variant,product.url),el('small',product.id));
  for(const text of warnings(product.id))container.append(el('p',text,{class:'warning'}));
}
function detail(id){
  const p=byId.get(id),dialog=openDialog(p.name+' · '+p.variant);
  if(safeUrl(p.url))dialog.append(link('Сторінка товару ↗',p.url));
  for(const text of warnings(id))dialog.append(el('p',text,{class:'warning'}));
  for(const key of detailKeys){
    const c=cell(id,key),review=key==='review'?reviewSummary.get(id):null;
    if(!fieldMap.has(key)&&!c.obs.length&&!review)continue;
    if(review){
      dialog.append(el('h3','Відгуки'),el('p',fields.filter(f=>f.review_projection).map(f=>title(f.key)+' — '+cell(id,f.key).text).join(' · ')));
      if(review.rating==null)dialog.append(el('p','Немає зіставної оцінки з підтвердженою кількістю відгуків.'));
      for(const oid of review.positive)dialog.append(el('p','Позитивний відгук: '+finding(oid)));
      if(review.exclusions.length)dialog.append(el('small','Записів поза розрахунком: '+review.exclusions.length));
    }else{
      dialog.append(el('h3',key==='review'?'Відгуки':title(key)));
      if(key!=='review')dialog.append(el('p',c.text));
    }
    for(const o of c.obs){
      const status=({verified:'Підтверджено',unchecked:'Не перевірено',inaccessible:'Недоступне',no_result:'Не знайдено',conflicting:'Суперечливо'})[o.status]||'Невідомо';
      const related=o.related_version||o.scope==='related-version'||review?.related.includes(o.id);
      const note=related?' · інша або непідтверджена версія':inactive.has(o.id)?' · поза поточним порівнянням':'';
      const block=el('details');
      const reason=review?.exclusions.find(item=>item.id===o.id)?.reason;
      const text=[readable(o.value),o.unit||o.currency,o.finding,o.conditions,o.market,o.quantity!=null?'Кількість '+o.quantity:null,
        o.seller,o.terms,o.date,reason?'Поза розрахунком: '+reason:null].filter(x=>x!=null&&x!=='').join(' · ');
      block.append(el('summary',status+note+' · '+o.id),el('p',text,{class:'evidence'}));
      const s=sources.get(o.source_id);
      if(s)block.append(link(labels.source,s.location),el('p',s.location),el('p',s.text,{class:'evidence'}),el('small',s.date||''));
      dialog.append(block);
    }
  }
}
function orderedKeys(){return [...state.pins,...state.order.filter(k=>k!=='__model'&&!state.pins.includes(k))];}
function compareSelected(){
  const ids=[...state.selected],dialog=openDialog('Порівняння вибраних ('+ids.length+')','side-by-side');
  const scroll=el('div',undefined,{class:'scroll',tabindex:'0'}),table=el('table'),head=el('thead'),hr=el('tr'),body=el('tbody');
  hr.append(el('th','Характеристика',{scope:'col'}));
  for(const id of ids){
    const th=el('th',undefined,{scope:'col'});describe(byId.get(id),th);
    th.append(button(labels.details,()=>detail(id)));hr.append(th);
  }
  head.append(hr);table.append(head,body);scroll.append(table);
  const note=el('p','Лише позначені моделі. Загальний рейтинг і бали залишаються без змін.',{class:'muted'});
  const summary=el('small','',{role:'status'});
  function draw(only){
    body.replaceChildren();
    for(const key of orderedKeys()){
      const cells=ids.map(id=>cell(id,key));
      if(only&&new Set(cells.map(c=>JSON.stringify([c.text,c.context,c.status,c.value]))).size===1)continue;
      const tr=el('tr');tr.append(el('th',title(key),{scope:'row'}));
      for(const c of cells)tr.append(el('td',c.text,{class:c.status==='resolved'?'':'warning'}));
      body.append(tr);
    }
    summary.textContent=body.rows.length?'Показано характеристик: '+body.rows.length+' із '+fields.length:
      only?'Відмінностей серед цих характеристик немає.':'Немає характеристик для порівняння.';
  }
  dialog.append(note,checkbox('compare-differences',labels.differences,state.differences,draw),summary,scroll);
  draw(state.differences);
}
function download(data,file){
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  const a=el('a','',{href:url,download:file});a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
// Only an explicit, previewed instruction can produce a decision file.
const superseded=new Set((packet.decisions||[]).map(d=>d.predecessor));
const activeChoices=(packet.decisions||[]).filter(d=>d.status==='active'&&!superseded.has(d.id)&&
  d.table_scope&&((d.kind==='selection'&&d.rule==='table-selection')||(d.kind==='buyer_removal'&&d.rule==='table-removal')));
function transfer(rows){
  const dialog=openDialog('Передати вибір агенту');
  const visible=new Set(rows.map(p=>p.id));
  const options=[];
  if(state.selected.length)options.push(['selection','Вибрати для подальшого розгляду'],['buyer_removal','Відсіяти позначені моделі']);
  activeChoices.forEach((d,i)=>options.push(['revoke-'+i,'Відкликати '+(d.kind==='selection'?'вибір':'відсів')+' · '+d.product_ids.length+' шт. · '+d.id]));
  const preview=el('div'),kind=select('choice-kind','Дія',options,options[0][0],draw);
  dialog.append(el('p','Завантаж файл і передай його агенту в чаті. Таблиця сама нічого не надсилає.'),kind,preview);
  function draw(){
    preview.replaceChildren();
    const parent=kind.value.startsWith('revoke-')?activeChoices[Number(kind.value.slice(7))]:null;
    const ids=[...(parent?parent.product_ids:state.selected)];
    if(parent&&(!ids.every(id=>byId.has(id))||JSON.stringify(ids.map(identity))!==JSON.stringify(parent.table_scope.products)
      ||parent.table_scope.project_id!==(packet.task?.view?.project_id??null))){
      preview.append(el('p','Склад або версії змінилися. Уточніть попереднє рішення з агентом.',{class:'warning'}));
      return;
    }
    const outside=ids.filter(id=>!visible.has(id)).length;
    const label=parent?(parent.kind==='selection'?'Відкликати вибір':'Відкликати відсів'):
      kind.value==='selection'?'Вибрати для подальшого розгляду':'Відсіяти позначені моделі';
    const list=el('ol',undefined,{class:'identities'});
    for(const id of ids){
      const p=byId.get(id);
      list.append(el('li',[id,p.brand,p.name,p.variant,p.sku,p.market??packet.task?.market].filter(x=>x!=null&&x!=='').join(' · ')));
    }
    preview.append(el('p',label+' · '+ids.length),list);
    if(outside)preview.append(el('p','Поза поточними фільтрами: '+outside+'. Вони також увійдуть до файла.',{class:'warning'}));
    if(!parent&&kind.value==='selection')preview.append(el('small','Решта моделей залишається в дослідженні.'));
    if(parent)preview.append(el('small','Відкликається весь перелік із попереднього рішення.'));
    const data={version:1,decisions:[{
      id:'choice-'+Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join(''),
      kind:parent?parent.kind:kind.value,buyer_words:label+' · '+ids.join(', '),product_ids:ids,fields:[],
      rule:parent?parent.rule:kind.value==='selection'?'table-selection':'table-removal',
      status:parent?'revoked':'active',predecessor:parent?parent.id:null,
      table_scope:{project_id:packet.task?.view?.project_id??null,products:ids.map(identity)}
    }]};
    const msg=el('small','',{role:'status'});
    preview.append(action('export-choice',parent?'Завантажити відкликання':kind.value==='selection'?'Завантажити вибір':'Завантажити рішення про відсів',()=>{
      download(data,'purchase-choice.json');msg.textContent='Прикріпи файл purchase-choice.json у чаті з агентом.';
    },false,!parent&&kind.value==='buyer_removal'?'caution':'primary'),msg);
  }
  draw();
}
function rowStatus(id){
  const statuses=fields.map(f=>cell(id,f.key).status);
  if(statuses.includes('conflicting'))return 'conflicting';
  if(!statuses.includes('resolved'))return 'unknown';
  return statuses.includes('unknown')||config.comparison_pending?.[id]?.length?'partial':'resolved';
}
function visibleRows(){
  const q=state.query.toLocaleLowerCase(),selected=new Set(state.selected),removed=new Set(state.removed);
  const newIds=new Set(state.newIds);
  let rows=products.filter(p=>!removed.has(p.id)&&(showNew?newIds.has(p.id):
    (!q||[p.brand,p.name,p.variant,p.sku,p.id].join(' ').toLocaleLowerCase().includes(q))&&
    (!state.selectedOnly||selected.has(p.id))&&(!state.status||rowStatus(p.id)===state.status)&&matchesFilters(p.id)));
  rows.sort((a,b)=>{
    for(const sort of state.sort){
      const va=sort.key==='__model'?a.name:cell(a.id,sort.key).value;
      const vb=sort.key==='__model'?b.name:cell(b.id,sort.key).value;
      if(va===vb)continue;
      if(va===null)return 1;
      if(vb===null)return -1;
      const cmp=typeof va==='number'&&typeof vb==='number'?va-vb:String(va).localeCompare(String(vb),undefined,{numeric:true});
      if(cmp)return cmp*sort.direction;
    }
    return 0;
  });
  return rows;
}
function hide(ids){
  const hidden=new Set(ids);
  state.removed=[...new Set([...state.removed,...ids])];
  state.selected=state.selected.filter(id=>!hidden.has(id));
  if(!state.selected.length)state.selectedOnly=false;
  if(showNew&&state.newIds.every(id=>state.removed.includes(id)))showNew=false;
  persist();
}
function selectIds(ids){
  state.selected=[...new Set(ids)];
  if(!state.selected.length)state.selectedOnly=false;
  persist();
}
function render(){
  const active=document.activeElement,focus=active?.id,position=active?.selectionStart;
  const oldScroll=active?.closest('.scroll');
  const offsets=oldScroll&&[oldScroll.scrollLeft,oldScroll.scrollTop];
  const previousFilters=app.querySelector('#filters');
  app.replaceChildren();
  document.getElementById('fallback').hidden=true;
  document.documentElement.dataset.theme=['dark','light'].includes(state.theme)?state.theme:'system';
  const rows=visibleRows(),visible=new Set(rows.map(p=>p.id)),selected=new Set(state.selected);
  const outside=state.selected.filter(id=>!visible.has(id)).length;
  const controls=el('div',undefined,{class:'controls toolbar'});
  const search=el('input',undefined,{id:'search',type:'search','aria-label':labels.search,placeholder:labels.search});
  search.value=state.query;
  search.addEventListener('input',()=>{state.query=search.value;page=0;persist();});
  const status=select('status',labels.status,[['',labels.all],['resolved','Усі дані підтверджено'],['partial','Часткові дані'],
    ['unknown','Без даних'],['conflicting','Суперечливі дані']],state.status,v=>{state.status=v;page=0;persist();});
  const theme=select('theme',labels.theme,[['system','Системна тема'],['light','Світла'],['dark','Темна']],state.theme,v=>{state.theme=v;persist();});
  const diff=checkbox('differences',labels.differences,state.differences,v=>{state.differences=v;persist();});
  const only=checkbox('only-selected','Лише вибрані',state.selectedOnly,v=>{state.selectedOnly=v;page=0;persist();});
  only.firstChild.disabled=!selected.size;
  controls.append(search,status,only,diff,theme,button(labels.download,()=>download(packet,'purchase-packet.json')));
  const tools=el('div',undefined,{class:'panels'});
  // Preserve unapplied ranges, native number steppers and validation across row actions.
  const filters=filtersOpen&&previousFilters?.open&&previousFilters.dataset.order===JSON.stringify(orderedKeys())?previousFilters:filterPanel();
  filters.dataset.order=JSON.stringify(orderedKeys());
  const chooser=el('details',undefined,{id:'columns'});
  chooser.open=chooserOpen;chooser.addEventListener('toggle',()=>{if(chooser.isConnected)chooserOpen=chooser.open;});
  chooser.append(el('summary',labels.columns));
  for(const key of orderedKeys()){
    const line=el('div',undefined,{class:'column'});
    const toggle=checkbox('show-'+key,title(key),!state.hidden.includes(key),v=>{
      state.hidden=v?state.hidden.filter(k=>k!==key):[...state.hidden,key];persist();
    });
    const pinned=state.pins.includes(key);
    line.append(toggle,action('pin-'+key,pinned?labels.unpin:labels.pin,()=>{
      state.pins=pinned?state.pins.filter(k=>k!==key):[...state.pins,key];chooserOpen=true;persist();
    }));
    const order=pinned?state.pins:orderedKeys().filter(k=>!state.pins.includes(k));
    for(const [delta,text]of [[-1,'←'],[1,'→']]){
      const i=order.indexOf(key),j=i+delta;
      const move=action('move-'+delta+'-'+key,text,()=>{
        [order[i],order[j]]=[order[j],order[i]];
        if(!pinned)state.order=['__model',...state.pins,...order];
        chooserOpen=true;persist();
      },j<0||j>=order.length);
      move.setAttribute('aria-label',title(key)+' '+text);line.append(move);
    }
    chooser.append(line);
  }
  if(!showNew){tools.append(filters,chooser);app.append(controls,tools);}
  const fresh=state.newIds.filter(id=>!state.removed.includes(id));
  if(fresh.length){
    const alert=el('div',undefined,{class:'controls notice',role:'status'});
    const n=fresh.filter(id=>!visible.has(id)).length;
    alert.append(el('strong',showNew?'Показано нові моделі без фільтрів':'Нових моделей: '+fresh.length+'. Поза фільтрами: '+n),
      action('show-new',showNew?'Повернутися до фільтрів':'Показати нові',()=>{showNew=!showNew;page=0;persist();}),
      action('dismiss-new','Переглянуто',()=>{state.newIds=[];showNew=false;page=0;persist();}));
    app.append(alert);
  }
  const hiddenCritical=fields.filter(f=>f.critical&&state.hidden.includes(f.key));
  if(hiddenCritical.length)app.append(el('p',labels.critical+': '+hiddenCritical.map(f=>f.label||f.key).join(', '),{class:'warning'}));
  if(storageIssue)app.append(el('p',storageIssue,{role:'status'}));
  let cols=['__model',...orderedKeys().filter(k=>!state.hidden.includes(k))];
  if(state.differences&&rows.length>1)cols=cols.filter(k=>k==='__model'||fieldMap.get(k)?.critical||
    new Set(rows.map(p=>{const c=cell(p.id,k);return JSON.stringify([c.text,c.status,c.context,c.value]);})).size>1);
  const criticalGaps=[];
  for(const f of fields.filter(f=>f.critical))for(const p of rows){
    const c=cell(p.id,f.key);
    if(c.status!=='resolved')criticalGaps.push(p.name+' · '+p.variant+' — '+title(f.key)+' · '+c.text);
  }
  if(criticalGaps.length){
    const d=el('details',undefined,{class:'gaps'});d.open=criticalGaps.length<=3;
    d.append(el('summary','Важливі прогалини ('+criticalGaps.length+')'));
    for(const text of criticalGaps)d.append(el('p',text,{class:'warning'}));
    app.append(d);
  }
  const actions=el('div',undefined,{class:'controls actions'});
  const marked=el('strong','Вибрано: '+selected.size,{id:'marked'});
  const count=el('p',rows.length+' / '+products.length,{role:'status',id:'count'});
  actions.append(marked,action('compare-selected','Порівняти вибрані',compareSelected,selected.size<2,'primary'),
    action('transfer','Передати вибір агенту',()=>transfer(rows),!selected.size&&!activeChoices.length),
    action('clear','Скинути вибір',()=>selectIds([]),!selected.size),
    action('hide-selected','Приховати вибрані',()=>hide(state.selected),!selected.size,'local-hide'),
    action('restore',labels.restore+' ('+state.removed.length+')',()=>{state.removed=[];page=0;persist();},!state.removed.length));
  app.append(actions);
  const info=el('div',undefined,{class:'controls meta'});
  info.append(count,el('small',outside?'Поза фільтрами вибрано: '+outside:labels.local,{class:outside?'warning':'muted'}),el('small',labels.sort));
  app.append(info);
  const scroll=el('div',undefined,{class:'scroll',tabindex:'0','aria-label':'Таблиця порівняння'});
  const table=el('table'),head=el('thead'),hr=el('tr'),body=el('tbody');
  for(const key of cols){
    const th=el('th',undefined,{scope:'col'}),s=state.sort.find(x=>x.key===key);
    if(s)th.setAttribute('aria-sort',s.direction===1?'ascending':'descending');
    if(key==='__model'){
      const all=el('input',undefined,{type:'checkbox',id:'select-all','aria-label':'Вибрати всі результати на всіх сторінках',
        title:'Усі результати за фільтрами ('+rows.length+')'});
      const n=rows.filter(p=>selected.has(p.id)).length;
      all.disabled=!rows.length;all.checked=n>0&&n===rows.length;all.indeterminate=n>0&&n<rows.length;
      all.addEventListener('change',()=>selectIds(all.checked?[...selected,...visible]:state.selected.filter(id=>!visible.has(id))));
      th.append(all);
    }
    th.append(button(title(key)+(s?' '+(s.direction===1?'↑':'↓')+' '+(state.sort.indexOf(s)+1):''),event=>{
      const item={key,direction:s?-s.direction:1};
      state.sort=event.shiftKey?[...state.sort.filter(x=>x.key!==key),item]:[item];page=0;persist();
    },{id:'sort-'+key}));hr.append(th);
  }
  head.append(hr);table.append(head);
  page=Math.min(page,Math.max(0,Math.ceil(rows.length/pageSize)-1));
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
for(const p of current){
  const tr=el('tr');if(selected.has(p.id))tr.className='selected';
  for(const key of cols){
    const td=el(key==='__model'?'th':'td');
    if(key==='__model'){
      td.setAttribute('scope','row');
      const check=el('input',undefined,{type:'checkbox',id:'select-'+p.id,'aria-label':'Вибрати '+p.name+' · '+p.variant});
      check.checked=selected.has(p.id);
      check.addEventListener('change',()=>selectIds(check.checked?[...selected,p.id]:state.selected.filter(x=>x!==p.id)));
      td.append(check);describe(p,td);
      const actions=el('div',undefined,{class:'controls'});
      actions.append(button(labels.details,()=>detail(p.id)),button(labels.hide,()=>hide([p.id]),{id:'hide-'+p.id}));
      td.append(actions);
    }else{
      const c=cell(p.id,key);
      td.append(el('span',c.text,{class:c.status==='resolved'?'':'warning'}));
      if(typeof c.value==='number'&&c.value>=0&&numericMax.get(key)>0){
        const bar=el('div',undefined,{class:'bar','aria-hidden':'true'});
        bar.style.width=(100*c.value/numericMax.get(key))+'%';td.append(bar);
      }
      const pending=c.obs.filter(o=>o.status!=='verified'||inactive.has(o.id));
      if(pending.length)td.append(el('small','Інші свідчення до перевірки: '+pending.length));
    }
    tr.append(td);
  }
  body.append(tr);
}
table.append(body);scroll.append(table);app.append(scroll);
if(!rows.length)app.append(el('p',state.removed.length===products.length?'Усі моделі приховано. Відновіть їх кнопкою над таблицею.':'Немає моделей за поточними умовами. Змініть пошук або фільтри.'));
const paging=el('div',undefined,{class:'controls'});const prev=button(labels.previous,()=>{page--;render();},{id:'prev-page'}),next=button(labels.next,()=>{page++;render();},{id:'next-page'});prev.disabled=page===0;next.disabled=(page+1)*pageSize>=rows.length;paging.append(prev,el('span',(page+1)+' / '+Math.max(1,Math.ceil(rows.length/pageSize))),next);if(rows.length>pageSize)app.append(paging);let left=0;for(let i=0;i<cols.length;i++){if(i>0&&!state.pins.includes(cols[i]))break;const cells=table.querySelectorAll('tr > :nth-child('+(i+1)+')');for(const node of cells){node.classList.add('pinned');node.style.left=left+'px';}left+=hr.children[i].getBoundingClientRect().width;}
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
saveView();
render();
})();
