/* Scenario-only visual; original packet and buyer decisions remain untouched. */
(()=>{'use strict';
const d=JSON.parse(document.getElementById('comparison-data').textContent),packet=JSON.parse(document.getElementById('packet').textContent),s=d.scenario,p=s.price_field||'price',f=s.minimize;
const names=new Map(packet.products.map(p=>[p.id,p.name+' · '+p.variant]));
const num=v=>new Intl.NumberFormat('uk-UA',{maximumFractionDigits:10}).format(v);
const label=k=>d.labels[k]||k,unit=k=>d.units[k]||((k===p)?'UAH':'');
const rows=d.result.rows.filter(r=>!r.excluded),complete=rows.filter(r=>!r.comparison_pending?.length&&r.values[p]!=null&&r.values[f]!=null),slider=document.getElementById('budget'),control=document.getElementById('budget-control'),out=document.getElementById('budget-value'),finding=document.getElementById('finding'),plot=document.getElementById('plot');
if(packet.task?.view?.fictional_demo)document.getElementById('demo').textContent='Навчальний приклад: сім вигаданих наметів. Це не пропозиції магазинів.';
const missing=rows.filter(r=>Object.values(r.values).some(v=>v==null));
const pending=rows.filter(r=>r.comparison_pending?.includes('origin')).map(r=>names.get(r.id)+' — походження кандидата потребує перевірки; відомі виміри збережено');
for(const row of rows)if(row.possible_duplicate_of)pending.push(row.id+' — можливий повтор '+row.possible_duplicate_of+'. До звірки в рейтингу не враховано.');
document.getElementById('gaps').textContent=(missing.length?'Може змінити висновок: '+missing.map(r=>names.get(r.id)+' — '+Object.keys(r.values).filter(k=>r.values[k]==null).map(k=>label(k)+(r.conflicts.includes(k)?' (суперечливі дані)':' (немає даних)')).join(', ')).join('; '):'')+(pending.length?' '+pending.join('; '):'');
const foreign=rows.filter(r=>r.comparison_pending?.includes('budget_currency'));
if(foreign.length)document.getElementById('gaps').textContent+=' Інша валюта, поза бюджетним порівнянням — '+foreign.map(r=>names.get(r.id)).join(', ')+'.';
if(foreign.length&&!d.result.ranking.length&&!complete.length){control.hidden=true;plot.hidden=true;finding.textContent='Бюджет задано в UAH, а ціни містять іншу валюту. Без погодженого курсу ці пропозиції не можна порівняти з бюджетом. Фактичні ціни та відомі виміри наведено в таблиці.';return;}
if(rows.some(r=>r.comparison_pending?.some(v=>v.startsWith('incomparable_')))){control.hidden=true;plot.hidden=true;finding.textContent='Одиниці або умови вимірів відрізняються. Без узгодженого перерахунку рейтинг не визначено. Фактичні дані наведено в таблиці.';return;}
const scatter=f&&f!==p&&s.budget_uah!=null&&!s.weights;
if(!scatter){control.hidden=true;plot.hidden=true;finding.textContent='Вибір: '+(d.result.ties.length?d.result.ties.map(id=>names.get(id)).join('; '):'немає достатніх даних')+(s.weights?' · узгоджена зважена оцінка':'');return;}
const maxX=Math.max(1,...complete.map(r=>r.values[p]),s.budget_uah),maxY=Math.max(1,...complete.map(r=>r.values[f]));
slider.max=maxX;slider.value=s.budget_uah;
const ns='http://www.w3.org/2000/svg';
function node(tag,attrs,text){const e=document.createElementNS(ns,tag);for(const[k,v]of Object.entries(attrs))e.setAttribute(k,v);if(text!==undefined)e.textContent=text;return e;}
function update(){const b=Number(slider.value);out.textContent=num(b)+' UAH';const ordered=complete.filter(r=>r.values[p]<=b).sort((a,b)=>a.values[f]-b.values[f]||a.values[p]-b.values[p]||a.id.localeCompare(b.id)),pick=ordered[0],ties=pick?ordered.filter(r=>r.values[f]===pick.values[f]):[];const next=pick&&complete.filter(r=>r.values[p]>pick.values[p]&&r.values[f]<pick.values[f]).sort((a,b)=>a.values[p]-b.values[p]||a.values[f]-b.values[f]||a.id.localeCompare(b.id))[0];
finding.textContent=pick?'Вибір: '+ties.map(r=>names.get(r.id)+' — '+num(r.values[p])+' '+unit(p)+', '+num(r.values[f])+' '+unit(f)).join('; ')+(next?'. Наступний виграш: '+names.get(next.id)+' за '+num(next.values[p])+' '+unit(p)+'; +'+num(next.values[p]-pick.values[p])+' '+unit(p)+' за −'+num(pick.values[f]-next.values[f])+' '+unit(f)+'.':'. Подальшого покращення в наборі немає.'):'У цьому бюджеті немає підтвердженого вибору.';
plot.replaceChildren();const svg=node('svg',{viewBox:'0 0 720 290',role:'img','aria-label':label(p)+' та '+label(f)});svg.style.cssText='display:block;width:100%;height:290px;max-width:850px';
const x=v=>75+v/maxX*600,y=v=>235-v/maxY*185;
for(let i=0;i<=4;i++){const xv=maxX*i/4,yv=maxY*i/4;svg.append(node('line',{x1:x(xv),x2:x(xv),y1:50,y2:235,stroke:'currentColor',opacity:'.15'}),node('text',{x:x(xv),y:253,'text-anchor':'middle',fill:'currentColor','font-size':11},num(xv)),node('line',{x1:75,x2:675,y1:y(yv),y2:y(yv),stroke:'currentColor',opacity:'.15'}),node('text',{x:67,y:y(yv)+4,'text-anchor':'end',fill:'currentColor','font-size':11},num(yv)));}
svg.append(node('text',{x:75,y:24,fill:'currentColor','font-size':13},label(f)+' ('+unit(f)+')'),node('text',{x:675,y:280,'text-anchor':'end',fill:'currentColor','font-size':13},label(p)+' ('+unit(p)+')'),node('line',{x1:x(b),x2:x(b),y1:45,y2:235,stroke:'currentColor','stroke-dasharray':'5 4','stroke-width':2}));
for(const r of complete){const selected=ties.some(t=>t.id===r.id),dot=node('circle',{cx:x(r.values[p]),cy:y(r.values[f]),r:selected?8:5,fill:selected?'#e17a12':'currentColor',opacity:r.values[p]<=b?1:.4});dot.append(node('title',{},names.get(r.id)+': '+num(r.values[p])+' '+unit(p)+'; '+num(r.values[f])+' '+unit(f)));svg.append(dot,node('text',{x:x(r.values[p])+10,y:y(r.values[f])-8,fill:'currentColor','font-size':12},r.id));}
plot.append(svg);}
slider.addEventListener('input',update);update();})();
