// Optional UI acceptance: uses an existing local Chrome and Playwright; no installation or live start.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const base='http://127.0.0.1:8765/';
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--disable-gpu']});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  const errors=[],external=[],posts=[];
  await page.route('**/*',route=>{
   const r=route.request();
   if(!r.url().startsWith(base)){external.push(r.url());return route.abort();}
   if(r.method()==='POST'){posts.push(r.url());return route.abort();}
   return route.continue();
  });
  page.on('pageerror',e=>errors.push(e.message));
  page.setDefaultTimeout(4000);
  const click=async sel=>page.locator(sel).first().click();
  const text=async sel=>page.locator(sel).first().innerText();
  const widthOK=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  const wait=async title=>page.locator('h1',{hasText:title}).waitFor();
  await page.goto(base);await wait('手工坊报名');
  assert.match(await text('.evidence'),/非会员/);
  assert.match(await text('.added'),/\(member \|\| invited\) && seats/);
  assert.match(await text('.removed'),/member && \(invited && seats\)/);
  await page.screenshot({path:'.codepilot/m5-desktop.png'});
  await click('[data-act=play]');await page.locator('.current[data-step="0"]').waitFor();
  await click('[data-act=play]');await click('[data-step="1"]');assert.match(await text('.added'),/member &&/);
  await click('[data-step="2"]');await click('[data-act=probes].link');assert.equal(await page.locator('dialog tbody tr').count(),3);await page.keyboard.press('Escape');
  await click('[data-step="3"]');await page.keyboard.press('ArrowRight');
  await click('[data-act=expand]');await page.locator('dialog select').selectOption('original');assert.equal(await page.locator('dialog .added').count(),0);await page.keyboard.press('Escape');
  await click('[data-tab=events]');assert.equal(await page.locator('.event').count(),21);
  await click('[data-tab=budget]');assert.match(await text('.details'),/536/);
  await click('[data-arm=D]');await page.locator('.headline .pill.failed').waitFor();assert.match(await text('.evidence'),/回归/);
  await click('[data-arm=C]');await page.locator('.headline .pill.success').waitFor();
  await click('[data-task=studio]');await wait('摄影棚');assert.match(await text('.evidence'),/23/);
  await page.locator('#find').fill('deposit');assert.equal(await page.locator('.row').count(),1);await click('[data-task=deposit]');await wait('器材');assert.equal(await page.locator('.option').count(),8);
  await click('[data-preview="8"]');assert.match(await text('.edFoot'),/仅预览/);
  await click('[data-task=orchard]');await wait('果园');assert.match(await text('.headline'),/结果未知/);assert.equal(await page.locator('td.muted').count(),6);
  await click('[data-view=compare]');assert.deepEqual(await page.locator('.stat strong').allTextContents(),['8 / 15','8 / 15','12 / 15','11 / 15']);
  await click('[data-filter=new]');assert.equal(await page.locator('tbody tr').count(),4);await page.screenshot({path:'.codepilot/m5-compare.png'});
  await click('[data-view=live]');await wait('运行修复');assert(await page.locator('[data-act=start]').isDisabled());assert.match(await text('.policy.selected'),/规格探测/);
  await click('[data-policy=D]');assert.match(await text('.policy.selected'),/双角色/);
  await page.reload();await wait('手工坊报名');
  for(const [width,height] of [[1280,768],[1024,768],[768,900],[390,844],[360,800]]){
   await page.setViewportSize({width,height});await widthOK();
   if(width===390||width===1280)await page.screenshot({path:`.codepilot/m5-${width}.png`,fullPage:true});
  }
  await click('[data-act=drawer]');await click('[data-task=festival]');await wait('节目单');await click('[data-tab=graph]');assert.match(await text('.details'),/Stage.runtime/);await widthOK();
  await click('[data-view=compare]');await widthOK();await click('[data-view=live]');await wait('运行修复');await widthOK();
  assert.deepEqual(errors,[]);assert.deepEqual(external,[]);assert.deepEqual(posts,[]);
  console.log('PASS · Chrome',browser.version(),'· replay, timeline, editor, evidence, search, four cases, stats, disabled live, 5 viewport sizes · 0 external requests / POST / JS errors');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
