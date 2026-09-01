"""Run a generated buyer table's own JavaScript and ask it what the buyer sees.

Two rounds shipped defects in this page -- a filter that answered nothing to the
word printed in its own cell, and a coverage sentence that could not render at
all -- and both survived because nothing in this package ever executed the code.
Reading it did not find them; running it did.

The shim is deliberately small: enough DOM for the page's script to reach the end
and for a probe to interrogate its state afterwards.  It is not a browser, and it
proves nothing about CSS, event wiring or the export path.

Two of its answers are deliberately permissive and a reader should know which.
`getBoundingClientRect()` returns zeros, so any code that places one element
against another runs but is never exercised with real numbers -- a panel drawn
off the bottom of the screen is invisible here.  And `querySelector` invents a
stable element for every selector rather than answering `null`, so a branch that
handles "the control is not on the page" cannot be reached through this harness.
Both were found by audit rather than by the shim, which is the point of writing
them down.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


HARNESS = r"""
const fs=require('fs'), vm=require('vm');
// E6-4. `addEventListener` used to be a no-op, so the click and change paths of
// every buyer-facing control were never executed -- and those are exactly the
// paths two rounds shipped broken. The listeners are now kept and `dispatch()`
// runs them, so a probe can press a button and read what the page did.
const store=new Map();
function makeEl(id){
  const listeners={};
  // R17-5.1 made `classList` real. It was four no-ops, so a probe could not
  // ask whether a panel the page had just opened was open -- and the panel
  // whose visibility the buyer reported broken is exactly a class away.
  // `contains` answering `false` to everything was the sharper half: one
  // branch of the row toggle asks it, and that branch could never be taken.
  const classes=new Set();
  const el={id,value:'',textContent:'',innerHTML:'',className:'',style:{},dataset:{},
    selectionStart:0,hidden:false,checked:false,offsetWidth:220,
    classList:{
      add(name){classes.add(name);el.className=[...classes].join(' ')},
      remove(name){classes.delete(name);el.className=[...classes].join(' ')},
      contains(name){return classes.has(name)},
      toggle(name,force){
        const on=force===undefined?!classes.has(name):!!force;
        if(on)classes.add(name);else classes.delete(name);
        el.className=[...classes].join(' ');
        return on;},
    },
    addEventListener(type,fn){(listeners[type]=listeners[type]||[]).push(fn)},
    removeEventListener(type,fn){
      listeners[type]=(listeners[type]||[]).filter(f=>f!==fn)},
    _listeners:listeners,
    _fire(type,event){
      // A handler that throws is the finding, so it is not swallowed here.
      (listeners[type]||[]).forEach(fn=>fn.call(el,event));
      const inline=el['on'+type];
      if(typeof inline==='function')inline.call(el,event);
    },
    querySelectorAll(){return []},
    // A selector inside an element, answered by a stable stub per selector.
    // It returned `null` to everything, so a page that finds a control and
    // then places something against it could not be exercised at all -- and
    // the panel the buyer reported invisible is placed exactly that way.
    querySelector(selector){
      const key=id+'>>'+String(selector||'');
      if(!store.has(key))store.set(key,makeEl(key));
      return store.get(key);},
    closest(){return null},
    focus(){},setSelectionRange(){},
    getBoundingClientRect(){return {left:0,top:0,bottom:0,right:0}},
    appendChild(){},after(){},remove(){},
    click(){el._fire('click',{target:el,closest(){return null}})},
    getAttribute(){return null},setAttribute(){}};
  Object.defineProperty(el,'nextElementSibling',{get(){return null}});
  return el;
}
// The event a probe hands to a delegated handler. The page's handlers all start
// with `e.target.closest(selector)`, so a synthetic target has to answer it.
function makeEvent(attrs,extra){
  // `closest` has to honour the selector. Every delegated handler on this page
  // begins by asking `e.target.closest('[data-something]')`, and a `closest`
  // that answers yes to everything makes the first branch win every time --
  // which is how a probe can run a handler and still measure nothing.
  const target={dataset:Object.assign({},attrs),value:'',checked:false,
    className:(extra&&extra.className)||'',
    getAttribute(k){return attrs[k.replace(/^data-/,'')]},
    closest(selector){
      const wanted=String(selector||'').match(/\[data-([A-Za-z0-9_-]+)\]/g)||[];
      const classes=String(selector||'').match(/\.[A-Za-z0-9_-]+/g)||[];
      for(const raw of wanted){
        const key=raw.slice(6,-1).replace(/-([a-z])/g,(m,c)=>c.toUpperCase());
        if(!(key in attrs))return null;
      }
      for(const cls of classes){
        if(!String(target.className||'').split(/\s+/).includes(cls.slice(1)))return null;
      }
      if(!wanted.length&&!classes.length)return null;
      return target;
    }};
  Object.assign(target,extra||{});
  return {target,shiftKey:false,preventDefault(){},stopPropagation(){}};
}
const html=fs.readFileSync(process.argv[2],'utf8');
const probe=fs.readFileSync(process.argv[3],'utf8');
function payloadOf(id){
  const m=html.match(new RegExp('<script id="'+id+'" type="application/json">([\\s\\S]*?)</script>'));
  if(!m) throw new Error('no payload '+id);
  return m[1].replace(/<\\\//g,'</');
}
const payloads={'research-purchase-data':payloadOf('research-purchase-data'),
                'research-purchase-labels':payloadOf('research-purchase-labels')};
const documentListeners={};
const document={
  getElementById(id){
    if(payloads[id]!==undefined)return {textContent:payloads[id]};
    if(!store.has(id))store.set(id,makeEl(id));
    return store.get(id);},
  createElement(t){return makeEl(t)},
  // A selector, answered by the element the page would have found: `#id` is
  // the store, and a class selector gets one stable element per class so a
  // page may attach a listener to it. Nothing here lays anything out.
  querySelector(selector){
    const s=String(selector||'');
    if(s.startsWith('#'))return document.getElementById(s.slice(1));
    if(!store.has('sel:'+s))store.set('sel:'+s,makeEl('sel:'+s));
    return store.get('sel:'+s);},
  addEventListener(type,fn){(documentListeners[type]=documentListeners[type]||[]).push(fn)},
  _fire(type,event){(documentListeners[type]||[]).forEach(fn=>fn(event))},
  querySelectorAll(){return []}};
// What a probe uses to press something: `fire('th','click',{vfall:'availability'})`
// finds the element the page registered its handler on and runs it.
function fire(id,type,attrs,extra){
  const el=store.get(id)||document.getElementById(id);
  el._fire(type,makeEvent(attrs,extra));
  return el;
}
const windowListeners={};
const window={scrollY:0,innerWidth:1280,innerHeight:900,
  addEventListener(type,fn){(windowListeners[type]=windowListeners[type]||[]).push(fn)},
  removeEventListener(){},
  _fire(type,event){(windowListeners[type]||[]).forEach(fn=>fn(event))}};
const ctx=vm.createContext({document,console,window,navigator:{},
  fire,makeEvent,
  setTimeout,clearTimeout,Blob:function(){},URL:{createObjectURL:()=>'blob:'},
  JSON,Math,Object,String,Number,Array,Set,Map,Intl,Date,RegExp,Error});
const scripts=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
vm.runInContext(scripts[scripts.length-1][1],ctx,{filename:'buyer-table.js'});
process.stdout.write(String(vm.runInContext(probe,ctx,{filename:'probe.js'})));
"""


def node_available() -> bool:
    return shutil.which("node") is not None


def run_page(page: Path, probe: str) -> dict:
    """Execute `page`'s script, then `probe` in the same context; return its JSON."""
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        (root / "harness.js").write_text(HARNESS, encoding="utf-8")
        (root / "probe.js").write_text(probe, encoding="utf-8")
        result = subprocess.run(
            ["node", str(root / "harness.js"), str(page), str(root / "probe.js")],
            capture_output=True, text=True, timeout=120,
        )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    return json.loads(result.stdout)
