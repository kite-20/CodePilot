// DOM-level regression for every original-order trace. Read-only; no model, Docker or task submission.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const base='http://127.0.0.1:8765/';
const sources={model:'模型选择',singleton_rule:'唯一剩余项规则',fixed_first:'固定首项规则'};
const verdict=value=>value==null?'未运行':value?'通过':'失败';

async function inspect(page,i){
  return page.evaluate(i=>{
    const one=s=>document.querySelector(s);
    const text=s=>one(s)?.textContent||'';
    const many=s=>Array.from(document.querySelectorAll(s),x=>x.textContent);
    const click=s=>one(s).click();
    click(`[data-step="${i}"]`);
    const state={current:one('.step.current').dataset.step,badge:text('.headline .pill'),
      note:text('.stepNote').trim(),evidence:text('.evidence p'),mode:one('.diffSelect').value,
      options:many('.diffSelect option'),tags:many('.option .tag'),revised:text('.values div:last-child b'),
      table:many('.proof tbody td:not(:first-child)'),metrics:!!one('.metrics'),
      added:many('.added code'),removed:many('.removed code')};
    click('.problem');
    state.dialog=many('dialog tbody tr td:last-child');
    click('[data-act=close]');
    click('[data-tab=events]');state.events=many('.event').length;
    click('[data-tab=budget]');state.calls=many('.trace').length;
    click('[data-tab=menu]');state.tags=many('.option .tag');
    return state;
  },i);
}

function verify(cell,i,ui){
  const [a,b]=cell.proposals;
  assert.equal(ui.current,String(i));
  assert.equal(ui.badge.startsWith('最终结果'),i!==4);
  assert(ui.badge.endsWith({success:'修复成功',failed:'修复失败',unknown:'结果未知'}[cell.status]));
  assert.equal(ui.metrics,i===4);
  assert.equal(ui.events,i===4?cell.events.length:0);
  assert.equal(ui.calls,i===4?cell.calls.length:0);
  const showFirst=i>=1&&a.patched,showSecond=i>=3&&!!b;
  assert.equal(ui.mode,showSecond?'revision':showFirst?'first':'original');
  assert.equal(ui.options.includes('首轮 → 修订'),showSecond);
  assert.equal(ui.options.includes('原版 → 修订'),showSecond);
  assert.equal(ui.options.includes('原版 → 首轮'),showFirst);
  if(showFirst){
    const node=cell.nodes[(showSecond?b:a).number-1];
    const src=cell.files[node.file];
    const edit=n=>src.slice(0,n.start)+n.after+src.slice(n.end);
    const left=(showSecond?edit(cell.nodes[a.number-1]):src).split('\n');
    const right=edit(node).split('\n');
    assert.deepEqual(ui.removed,left.filter((x,j)=>x!==right[j]));
    assert.deepEqual(ui.added,right.filter((x,j)=>x!==left[j]));
    assert.match(ui.tags[a.number-1],a.source==='fixed_first'?/首轮 · 固定/:/首轮 · 模型/);
  }else assert.deepEqual(ui.added,[]);
  if(i===1&&a.number)assert(ui.note.includes(sources[a.source]));
  if(!showSecond){
    assert(!ui.tags.some(x=>x.startsWith('修订')));
    assert.doesNotMatch(ui.evidence+ui.note,/改选 #|唯一剩余项规则|修订 #/);
  }else{
    const rule=b.source==='singleton_rule';
    assert.equal(ui.tags[b.number-1],rule?'修订 · 规则':'修订 · 模型');
    if(i===3)assert.equal(ui.note,`改选 #${b.number} · ${sources[b.source]}。`);
    if(rule)assert.doesNotMatch(ui.note+ui.evidence,/模型/);
  }
  if(i<4){
    assert(ui.dialog.every(x=>x==='—'));
    assert(['','—'].includes(ui.revised));
  }else assert.deepEqual(ui.dialog,a.observations.map((_,j)=>b?.observations[j]?.actual??'—'));
  if(i<2){assert.deepEqual(ui.table,[]);assert.deepEqual(ui.dialog,[]);return;}
  assert.deepEqual(ui.table,['compile','original','regression'].flatMap(k=>[
    verdict(a[k]),i<4&&b?'待回放':verdict(b?.[k])
  ]));
  if(cell.status==='unknown'){
    assert.match(ui.evidence,/未确认响应/);assert(!ui.table.some(x=>x!=='未运行'));
  }else if(b){
    assert.doesNotMatch(ui.evidence+ui.note,/没有后续修订|没有执行修订/);
    if(i===2)assert.match(ui.evidence,/后续修订待回放/);
    if(i>=3&&a.failure==='public_failed')assert(ui.evidence.includes(`改选 #${b.number} · ${sources[b.source]}`));
  }else if(i===3)assert.equal(ui.note,'没有后续修订。');
}

async function run(){
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--disable-gpu']});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    const errors=[],blocked=[],affected=[];
    let previews=0,steps=0,rules=0,unknown=0,without=0,cells=0,requests=0;
    await page.route('**/*',r=>{
      const req=r.request();requests++;
      if(!req.url().startsWith(base)||req.method()!=='GET'||req.url().includes('/api/live')){
        blocked.push(req.url());return r.abort();
      }
      return r.continue();
    });
    page.on('pageerror',e=>errors.push(e.message));
    page.setDefaultTimeout(5000);
    await page.goto(base);await page.waitForSelector('.editor');
    const index=await (await page.request.get(base+'api/index')).json();
    assert.equal(index.rows.length,15);
    for(const {name} of index.rows){
      await page.click(`[data-task="${name}"]`);
      await page.locator(`.slug:text-is("${name}")`).waitFor();
      for(const arm of 'ABCD'){
        const response=page.waitForResponse(base+`api/history/${name}/${arm}`);
        await page.click(`[data-arm=${arm}]`);
        const cell=await (await response).json();
        await page.locator(`[data-arm=${arm}].sel`).waitFor();
        assert.deepEqual([cell.name,cell.arm,cell.mode],[name,arm,'archive']);
        const [a,b]=cell.proposals;
        if(b&&a.failure==='public_failed')affected.push(name+'.'+arm);
        if(b?.source==='singleton_rule')rules++;
        if(cell.status==='unknown')unknown++;else if(!b)without++;
        for(let i=0;i<5;i++){
          try{verify(cell,i,await inspect(page,i));}catch(e){console.error(name,arm,'step',i+1);throw e;}
          if(name==='deposit'&&arm==='C'&&(i===2||i===3))await page.screenshot({path:`.codepilot/deposit-fixed-${i+1}.png`});
          steps++;
        }
        const before=requests;
        const checked=await page.evaluate(()=>{
          const read=()=>document.querySelector('.proof').innerText;
          const proof=read(), count=document.querySelectorAll('.option').length;
          for(let j=1;j<=count;j++){
            document.querySelector(`[data-preview="${j}"]`).click();
            if(!document.querySelector('.edFoot').textContent.includes('仅预览 · 不执行')||read()!==proof)throw Error('preview changed validation');
          }
          return count;
        });
        assert.equal(requests,before);assert.equal(checked,cell.nodes.length);previews+=checked;
        // Backward navigation must clear both a preview and the already-revealed revision.
        verify(cell,2,await inspect(page,2));cells++;
      }
    }
    assert.deepEqual(affected.sort(),['courier','deposit','festival'].flatMap(n=>['B','C','D'].map(a=>n+'.'+a)));
    assert.deepEqual([cells,steps,rules,without,unknown],[60,300,7,42,1]);
    assert.equal(previews,176);
    // UI-only simulation of a nonterminal checkpoint. The request is intercepted in Chrome,
    // not submitted to the runner. Never count this as an additional live execution.
    const pending=await (await page.request.get(base+'api/history/deposit/C')).json();
    pending.proposals=pending.proposals.slice(0,1);
    Object.assign(pending,{mode:'live',status:'active',state:'FEEDBACK',reason:null,running:true});
    await page.route(base+'api/live',route=>route.fulfill({json:pending}));
    await page.route(base+'api/live/'+pending.id,route=>route.fulfill({json:pending}));
    await page.click('[data-view=live]');await page.click('[data-act=liveDetail]');
    const open=await page.locator('.evidence p').innerText();
    assert.match(open,/任务进行中/);assert.doesNotMatch(open,/没有后续修订|待回放|改选/);
    assert.deepEqual(await page.locator('.proof tbody td:last-child').allTextContents(),Array(3).fill('待确认'));
    await page.click('[data-view=history]');
    assert.deepEqual(errors,[]);assert.deepEqual(blocked,[]);
    console.log(JSON.stringify({browser:browser.version(),cells,steps,affected,ruleRevisions:rules,withoutRevision:without,unknown,previews,backward:cells,simulatedLiveCheckpoint:true,errors,blocked}));
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
