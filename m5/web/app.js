'use strict';
const $ = s => document.querySelector(s);
const page=$('#page'), side=$('#side'), modal=$('#modal');
const esc = x => String(x ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths={
 history:'M3 11a9 9 0 1 1 2.6 7.4 M3 5v6h6 M12 7v5l3 2',
 chart:'M4 3v17h17M9 15v-4m5 4V5m5 10V8',run:'M7 4l13 8-13 8z',stop:'M6 5v14M17 5v14',
 code:'M8 6l-6 6 6 6m8-12 6 6-6 6m-2-15-4 18', box:'M12 2 3 7v10l9 5 9-5V7zM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6',
 tick:'M5 12l4.5 4.5L19 7',x:'M6 6l12 12M18 6 6 18',dot:'M12 5v8m0 4v.1',
 list:'M9 6h12M9 12h12M9 18h12M3 6h1m-1 6h1m-1 6h1',
 down:'M6 9l6 6 6-6',right:'M9 6l6 6-6 6',left:'M15 6l-6 6 6 6',
 arrow:'M4 12h16m-6-6 6 6-6 6', cpu:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
 time:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5l3 2',
 stack:'M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5',
 bolt:'M14 2 4 14h7l-1 8 10-12h-7l1-8Z',
 shield:'M12 2 4 5v6c0 5 3 9 8 11 5-2 8-6 8-11V5zM8.5 12l2.5 2.5 4.5-5',
 branch:'M6 8v8m0-4h7a5 5 0 0 0 5-5M9 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM9 19a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM21 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z',
 file:'M6 2h8l5 5v15H5V2h1Zm7 0v6h6M9 13h6m-6 4h4',
 expand:'M4 9V4h5m6 0h5v5m0 6v5h-5M9 20H4v-5',
 copy:'M9 8h11v13H9zM5 16H3V3h12v2',
 info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v6m0-10v.2',
 signal:'M4 18v-2m5 2v-6m5 6V8m5 10V4',
 flask:'M8 3h8m-6 0v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8',
 edit:'M4 16 17 3l4 4L8 20l-5 1zM14 6l4 4',
 keyboard:'M2 5h20v14H2zM6 9h.1m4 0h.1m4 0h.1m4 0h.1M6 12h.1m4 0h.1m4 0h.1m4 0h.1M8 15h8',
 monitor:'M2 4h20v13H2zM9 21h6m-3-4v4',
 menu:'M3 6h18M3 12h18M3 18h18',
 java:'M4 11h13c0 5-1 8-6 8H9c-4 0-5-3-5-8Zm13 1h2a2 2 0 0 1 0 4h-3M4 22h14M9 8c-4-3 4-3 0-6m5 6c-3-2 3-2 0-5',
};
function ic(name,size=16){return `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="${paths[name]}"/></svg>`;}
const arms={A:'固定首项',B:'单角色',C:'规格探测',D:'双角色反例'};
const states={success:'修复成功',failed:'修复失败',unknown:'结果未知',stopped:'未完成',active:'执行中',MISSING:'缺少记录'};
const labels={CREATED:'任务创建',LOCATING:'定位入口',LOCATED:'定位完成',PROPOSING:'准备提案',CALLING:'预占模型调用',PROPOSED:'记录候选',VALIDATED:'补丁已校验',BASELINING:'复现原始故障',READY:'基线就绪',VERIFYING:'隔离验证',VERIFIED:'保存验证结果',FEEDBACK:'反馈入账',RETRY:'安排下一步',SUCCEEDED:'验收通过',FAILED:'执行结束',UNCERTAIN:'调用结果未知',STALE:'版本失效',INTERRUPTED:'中断'};
const reason={both_suites_passed:'两组测试均通过',verified_counterexample:'公开反例仍未通过',public_failed:'公开测试失败',regression_failed:'独立回归未通过',model_outcome_unknown:'未确认模型响应，不自动重发',timeout:'操作超时',budget_exhausted:'执行预算耗尽',environment_error:'隔离环境异常',abstained:'模型弃权',empty_menu:'没有剩余候选',version_invalid:'版本失效',format_error:'模型输出格式无效',model_unavailable:'模型服务不可用'};
const sources={fixed_first:'固定首项规则',singleton_rule:'唯一剩余项规则',model:'模型选择',empty_menu:'空集弃权'};
const label=(status,prefix='')=>`<span class="pill ${status}">${mark(status)}${prefix}${states[status]||'未运行'}</span>`;
const mark=s=>`<i class="mark ${s}" title="${states[s]||'未运行'}" aria-label="${states[s]||'未运行'}">${ic(s==='success'?'tick':s==='failed'?'x':s==='unknown'?'dot':s==='active'?'time':'right',12)}</i>`;
const seconds=n=>(n/1000).toFixed(2)+' s';
let index,task='workshop',arm='C',d,tab='menu',view='history',step=4,diffMode='auto',preview=null,query='',timer,playing=false,epoch=0,filter='all',poll,ready=0,live=null,liveArm='C',liveName='workshop',message='',pending=false,submission;
async function api(path,body){
 const res=await fetch('/api/'+path,body?{method:'POST',headers:{'Content-Type':'application/json','X-CodePilot':index.nonce},body:JSON.stringify(body)}:{});
 const data=await res.json(); if(!res.ok)throw Error(data.error); return data;
}
function head(){
 $('#head').innerHTML=`<button class="mobile icon" data-act="drawer" aria-label="选择任务">${ic('menu',21)}</button><button class="brand" data-act="home"><img src="/logo.svg" alt="">CodePilot</button><nav>${[['history','history','历史回放'],['compare','chart','实验对照'],['live','run','实时运行']].map(([id,i,title])=>`<button data-view="${id}" class="${view===id?'on':''}">${ic(i,17)}${title}</button>`).join('')}</nav><span class="local">${ic('monitor')} 本地工作台</span><button class="icon keys" data-act="help" title="键盘快捷键" aria-label="键盘快捷键">${ic('keyboard',20)}</button>`;
}
function rail(){
 side.innerHTML=`<div class="railTitle"><b>历史任务</b><span>${index.total}</span><button class="icon mobile" data-act="drawer" aria-label="关闭列表">${ic('x')}</button></div><label class="search">${ic('search',17)}<input id="find" placeholder="搜索任务" aria-label="搜索任务" value="${esc(query)}"><kbd>/</kbd></label><div id="items"></div><div class="archiveTag">${ic('box',18)}<div>实验归档 <b>M4.4</b><small>原始顺序 · 只读</small></div></div>`;
 items();
}
function items(){
 const matches=r=>(r.title+' '+r.name).toLowerCase().includes(query.trim().toLowerCase());
 $('#items').innerHTML=[index.rows.slice(0,4),index.rows.slice(4)].map((group,i)=>{
 const list=group.filter(matches);if(!list.length)return '';
 return `<div class="sectionName">${i?'其他任务':'演示精选'}</div>`+list.map(r=>{
 const a=r.name===task?arm:r.name==='orchard'?'B':r.name==='workshop'?'C':arm;
 return `<button data-task="${r.name}" data-pick="${a}" class="row ${r.name===task?'chosen':''}"><span>${r.title}<small>${r.name} · ${a}</small></span>${mark(r.status[a])}</button>`;
 }).join('');}).join('')||'<p class="muted pad">未找到匹配任务</p>';
}
function armPicker(){return `<div class="switch arms" aria-label="修复策略">${Object.entries(arms).map(([a,title])=>`<button data-arm="${a}" class="${arm===a?'sel':''}" title="${a} · ${title}">${a}<span>${title}</span></button>`).join('')}</div>`;}
function pause(){clearInterval(timer);playing=false;}
function reset(){pause();preview=null;diffMode='auto';step=4;tab='menu';}
async function openHistory(name=task,a=arm){
 const scroll=$('#items')?.scrollTop||0;const seq=++epoch;clearTimeout(poll);reset();view='history';task=name;arm=a;d=null;document.body.className='history';head();rail();$('#items').scrollTop=scroll;$('#items .chosen')?.scrollIntoView({block:'nearest'});
 try {const data=await api(`history/${name}/${a}`); if(seq!==epoch)return;d=data;render();}
 catch(e){if(seq===epoch)page.innerHTML=`${armPicker()}<section class="panel pad">${esc(e.message)} 切换策略或检查归档摘要。</section>`;}
}
function progress(){
 const p=d.proposals;
 const steps=[['search','故障定位',d.graph.length],['branch','首轮提案',p[0]?.number],['flask','反例验证',p[0]?.original!=null],['edit','补丁修订',p[1]?.patched],['shield','验收结论',true]];
 return `<div class="progress"><div class="steps">${steps.map(([icon,title,exists],i)=>`<button class="step ${step===i?'current':step>i?'past':''} ${exists?'':'absent'}" data-step="${i}"><i>${ic(icon,16)}</i><span>${title}</span></button>`).join('<em></em>')}</div><button class="primary" aria-label="回放或暂停" data-act="play">${ic(playing?'stop':'run',15)}${playing?'暂停':step===4?'重新回放':'继续回放'}</button></div>`;
}
function highlight(s){
 return s.split(/(\b(?:final|class|public|static|private|boolean|return|int|if|else|for|String|true|false|new|void)\b|\b[A-Z]\w*\b|\b\d+\b|\b\w+(?=\()|&&|\|\||!=|==|!)/g).map((word,i)=>{
 if(!(i%2))return esc(word);
 let color=/^(boolean|int|String|void)$/.test(word)?'blue':/^[A-Z]/.test(word)?'gold':/^(true|false|\d+)$/.test(word)?'num':/^(class|final|public|static|private|return|if|else|for|new)$/.test(word)?'pink':/^\w/.test(word)?'fn':'op';
 return `<span class="${color}">${esc(word)}</span>`;
 }).join('');
}
function patchText(n){const src=d.files[n.file];return src.slice(0,n.start)+n.after+src.slice(n.end);}
// A stored revision is not necessarily visible yet. Live checkpoints never predict the next step.
function frame(){
 const [first,second]=d.proposals;
 const finished=view==='live'||step===4;
 const open=view==='live'&&d.status==='active';
 const hasRevision=Boolean(second?.number&&second.patched);
 const revision=hasRevision&&(view==='live'||step>=3)?second:null;
 let revisionText;
 if(revision)revisionText=`改选 #${revision.number} · ${sources[revision.source]}。`;
 else if(hasRevision)revisionText='后续修订待回放。';
 else if(open)revisionText=d.recoverable?'任务中断，等待恢复。':'任务进行中，修订尚未确认。';
 else if(d.status==='unknown')revisionText='响应未确认，未记录修订。';
 else revisionText='没有后续修订。';
 return {first,revision,hasRevision,revisionText,open,finished};
}
function editor(){
 const {first:a,revision:b}=frame(), hasPatch=step>0&&a?.patched, revised=Boolean(b);
 const choose=n=>d.nodes[n-1];
 let mode=preview?'preview':diffMode!=='auto'?diffMode:step===0||!hasPatch?'original':step<3||!revised?'first':'revision';
 const current=choose(preview||(mode==='revision'||mode==='final'?b?.number:step>0?a?.number:null))||d.nodes[0];
 if(!current)return '<div class="panel pad">暂无已绑定的源文件。</div>';
 const file=current.file, base=d.files[file], prev=choose(a?.number);
 const from=mode==='revision'&&prev.file===file?patchText(prev):base;
 const to=mode==='original'?base:patchText(current);
 const lines=from.trimEnd().split('\n');const updated=to.trimEnd().split('\n');
 const row=(line,n,sign='',cls='')=>`<div class="line ${cls}"><span>${n}</span><b>${sign}</b><code>${highlight(line)}</code></div>`;
 const body=updated.map((s,i)=>s===lines[i]?row(s,i+1,'',i+1===current.line?'focusLine':''):row(lines[i],i+1,'−','removed')+row(s,i+1,'+','added')).join('');
 const opts={original:'原始源码',...(hasPatch?{first:'原版 → 首轮'}:{}),...(revised?{revision:'首轮 → 修订',final:'原版 → 修订'}:{}),...(preview?{preview:'候选预览 #'+preview}:{})};
 return `<section class="editor"><div class="edHead"><span class="filename">${ic('java',18)}${esc(file)}</span><span class="lineTag">L${current.line}</span><label class="diffPick"><select class="diffSelect" aria-label="选择对比版本">${Object.entries(opts).map(([k,v])=>`<option value="${k}" ${mode===k?'selected':''}>${v}</option>`).join('')}</select>${ic('down',14)}</label><button class="icon" data-act="expand" title="放大代码" aria-label="放大代码">${ic('expand')}</button></div><div class="codeArea">${body}</div><div class="edFoot">${ic('branch',14)}<span>${esc(current.method)}</span><b>${mode==='preview'?'仅预览 · 不执行':mode==='original'?'Java 21':'<strong>+1</strong> <em>−1</em>'}</b></div></section>`;
}
function tabs(){
 const {first,revision,finished}=frame();
 const visible=step===0?[]:[first,revision];
 const tabsList=[['menu','候选补丁',d.nodes.length],['graph','调用链',d.graph.length],['events','执行轨迹',finished?d.events.length:null],['budget','预算',null]];
 let value='';
 if(tab==='menu'){
 value=d.nodes.map((n,i)=>{
  const hit=visible.findIndex(a=>a?.number===i+1),a=visible[hit];
  const tone=step<2||(hit===1&&!finished)?'':a?.excluded.length?'failed':a?.original===true&&a?.regression===true?'success':a?.original===false||a?.regression===false?'failed':'';
  return `<button data-preview="${i+1}" class="option ${preview===i+1?'preview':''}" title="预览候选 #${i+1} · ${n.node_id.slice(0,10)}"><b>#${i+1}</b><code>${esc(n.after)}</code><span class="tag ${tone}">${a?(hit?'修订':'首轮')+' · '+(a.source==='singleton_rule'?'规则':a.source==='fixed_first'?'固定':a.excluded.length&&step>=2?'模型 · 排除':'模型'):step<4?'候选':'未选择'}</span>${ic('right',14)}</button>`;
 }).join('')||empty('没有已绑定候选');
 }else if(tab==='graph'){
 value=`<div class="details"><h4>公开业务条件</h4>${esc(d.problem)}<h4>原始失败</h4><code>${esc(d.failure)}</code><h4>静态调用关系 · 非运行时观测</h4>${d.graph.map(e=>`<div class="trace"><code>${esc(e.caller)} : ${e.line} ${ic('arrow',14)} ${esc(e.callee)}</code><code>${esc(e.expression)}</code></div>`).join('')||'未定位'}</div>`;
 }else if(!finished){
 value=empty('完整执行轨迹和预算在「验收结论」中查看。');
 }else if(tab==='events'){
 value=`<div class="details">${d.events.map((e,i)=>`<div class="event"><small>${String(i+1).padStart(2,'0')}</small><b>${labels[e.state]||esc(e.state)}</b><code>${esc(e.event)}</code><time>${seconds(e.ms)}</time></div>`).join('')}</div>`;
 }else value=budget();
 return `<section class="panel explorer"><div class="tabs">${tabsList.map(([k,l,n])=>`<button data-tab="${k}" class="${tab===k?'on':''}">${l}${n==null?'':`<small>${n}</small>`}</button>`).join('')}</div>${value}</section>`;
}
const empty=s=>`<div class="empty">${esc(s)}</div>`;
function budget(){
 const u=d.usage;
 return `<div class="details"><div class="budget"><span>任务用时<b>${seconds(d.elapsed)} / ${d.limits.seconds} s</b></span><span>生成请求<b>${u.calls} / ${d.limits.calls}</b></span><span>Token 记账<b>${u.charged_tokens} / ${d.limits.tokens}</b></span></div>单操作 ${d.limits.operation} s · 最多 2 份补丁${d.model?' · '+esc(d.model):' · 不调用模型'}${d.calls.map(c=>`<div class="trace"><b>${c.role==='counter'?'反例角色':'提案角色'} · ${c.received?'已响应':'结果未知'}</b><code>输入 ${c.input_tokens??'未知'} / 输出 ${c.output_tokens??'未知'} Token · ${c.elapsed_ms==null?'用时未知':seconds(c.elapsed_ms)}</code></div>`).join('')}${u.unknown_calls?'<p>未确认调用按保守预占记账，不代表实际用量。</p>':''}<small>任务 ID · ${esc(d.id)}</small></div>`;
}
function resultCell(value,waiting='未运行'){return value==null?`<td class="muted">${waiting}</td>`:`<td class="${value?'success':'failed'}">${mark(value?'success':'failed')}${value?'通过':'失败'}</td>`;}
function tests(){
 const {first:a,revision:b,finished,hasRevision,open}=frame();
 const wait=open?'待确认':'未运行';
 return `<section class="panel proof"><h3>${ic('shield',19)}双测验收<span class="soft">Docker</span></h3><table><thead><tr><th>验证项</th><th>首轮</th><th>修订后</th></tr></thead><tbody>${[['compile','Java 编译'],['original','公开测试'],['regression','独立回归']].map(([k,l])=>`<tr><td>${l}</td>${resultCell(a?.[k],wait)}${resultCell(finished?b?.[k]:null,hasRevision&&!finished?'待回放':wait)}</tr>`).join('')}</tbody></table></section>`;
}
function example(){
 const {first:a,revision:b,revisionText,finished,open}=frame();
 const wrong=a?.observations.find(o=>o.mismatch);
 const sample=wrong||a?.observations[0];
 const later=finished&&sample&&b?.observations.find(o=>String(o.args)===String(sample.args));
 const method=d.graph.find(g=>g.public)?.callee.split('(')[0]||'';
 const publicInput=d.graph.find(g=>g.public)?.expression;
 const trigger=a?.original===false;
 const show=sample&&!trigger;
 const input=show?`${method} · [${sample.args.join(', ')}]`:publicInput;
 const mismatch=finished&&b?.observations.find(o=>o.mismatch);
 const source=trigger||!show?'公开用例':d.arm==='C'?'确定性规格':d.arm==='D'?'反例角色':'公开用例';
 let note;
 if(d.status==='unknown')note='请求已预占，未确认响应。没有可用的候选选择或验收结果，不自动重发。';
 else if(trigger)note='首轮未通过公开测试。'+revisionText;
 else if(wrong){
  note=`首轮 #${a.number} 与规格不符${a.excluded.length?'，已排除':''}。`;
  if(d.name==='workshop'&&String(wrong.args)==='false,true,true'&&wrong.expected===true&&wrong.actual==='false'){
   note='受邀的非会员在有空位时被首轮补丁拒绝。';
  }
  if(mismatch)note+=`修订后仍有反例：(${mismatch.args.join(', ')})。`;
  else if(later&&!later.mismatch)note+=`修订 #${b.number} 通过该反例。`;
  else note+=revisionText;
 }else if(open)note=revisionText;
 else if(d.reason==='regression_failed')note='公开检查未发现可用于修订的错误，独立回归未通过。回归内容不反馈给模型。';
 else if(!a?.patched)note='暂无已验证的候选补丁。';
 else note=sample?'公开探测未发现不符。':'没有实测反例，展示原始公开调用。';
 return `<section class="panel evidence"><h3>${ic('flask',19)}${trigger?'公开失败':wrong?'反例证据':!show?'公开证据':'公开探测'}<span class="soft">${source}</span></h3>
 ${input?`<div class="args"><code>${esc(input)}</code></div>`:''}
 ${show?`<div class="values"><div>规格预期<b>${esc(sample.expected)}</b></div><div>首轮实际<b class="${wrong?'failed':'success'}">${esc(sample.actual)}</b></div><div>修订实际<b class="${later?later.mismatch?'failed':'success':'muted'}">${esc(later?.actual??'—')}</b></div></div>`:''}
 <p>${esc(note)}</p><button data-act="probes" class="link">${d.valid+d.rejected?'查看探测样本 · '+d.valid+' 条有效':'查看公开条件'} ${ic('right',14)}</button></section>`;
}
function showProbes(){
 const {first:a,revision:b,finished}=frame();
 if(step<2)return dialog('公开条件',`<div class="details"><p>${esc(d.problem)}</p><h4>原始公开故障</h4><code>${esc(d.failure)}</code></div>`);
 dialog('公开条件与探测样本',`<div class="details"><p>${esc(d.problem)}</p><h4>原始公开故障</h4><code>${esc(d.failure)}</code><h4>预期核验 · 有效 ${d.valid} / 拒绝 ${d.rejected}</h4>${a?.observations.length?`<table><thead><tr><th>实参</th><th>预期</th><th>首轮</th><th>修订</th></tr></thead><tbody>${a.observations.map((s,i)=>`<tr><td><code>${esc(s.args.join(', '))}</code></td><td>${esc(s.expected)}</td><td class="${s.mismatch?'failed':'success'}">${esc(s.actual)}</td><td>${esc(finished?b?.observations[i]?.actual??'—':'—')}</td></tr>`).join('')}</tbody></table>`:empty('没有候选的实测样本记录')}<p>只展示经公开规格核验的数据。独立回归只展示验收结果，不参与反馈。</p></div>`);
}
function explain(){
 const {first:a,revisionText,finished}=frame();
 const note=step===0?'公开用例触发断言，定位到下方调用链中的生产方法。':step===1?(a?.number?`候选 #${a.number} · ${sources[a.source]}。仅记录了选择，没有模型推理文本。`:'没有已确认的提案。'):step===2?(a?.original==null?'没有首轮验证记录。':a.failure==='verified_counterexample'?'公开用例通过，但已核验的反例发现错误。':a.original?'公开用例通过，独立回归结果不作为修订依据。':'公开测试失败。'):step===3?revisionText:(d.recoverable?'任务已中断，等待手动恢复。':reason[d.reason]||labels[d.state]||d.state);
 const line=d.problem.split('。')[0]+'。';
 return `<div class="heading"><div class="headline"><h1>${d.title}</h1>${d.recoverable?'<span class="pill stopped">等待恢复</span>':label(d.status,finished?'':'最终结果 · ')}<span class="mono slug">${d.name}</span></div>${view==='history'?armPicker():`<span class="liveBadge">实时任务 · ${d.arm} ${arms[d.arm]}</span>`}</div>
 <button data-act="probes" class="problem" title="查看完整公开条件">${esc(line.startsWith(d.title+'：')?line.slice(d.title.length+1):line)} ${ic('info',14)}</button>
 ${view==='history'?progress():''}
 ${step!==4||d.status!=='success'?`<div class="stepNote">${ic('info')} ${esc(note)}</div>`:''}`;
}
function stageEvidence(){
 const a=d.proposals[0],node=d.nodes[a?.number-1];
 if(step>=2)return example()+tests();
 const frame=d.graph.find(e=>e.public);
 const original=`<section class="panel pad"><h3>${ic('search',19)}原始故障</h3><div class="args"><code>${esc(frame?.expression||'未记录调用')}</code></div><p><code>${esc(d.failure)}</code></p><button class="link" data-act="probes">公开业务条件 ${ic('right',14)}</button></section>`;
 const choice=`<section class="panel pad"><h3>${ic('branch',19)}候选来源</h3><p>Java AST 枚举 · ${d.nodes.length} 个受限编辑</p>${node?`<p>${sources[a.source]} · 原编号 #${a.number}</p><div class="args"><code>${esc(node.before)} → ${esc(node.after)}</code></div>`:empty('没有已确认的选择')}</section>`;
 const location=`<section class="panel pad"><h3>${ic('code',19)}定位结果</h3><p>${esc(d.nodes[0]?.file||'无记录')} · ${d.graph.length} 条静态调用边</p><code>${esc(d.nodes[0]?.method)}</code></section>`;
 return step===0?original+location:choice+original;
}
function render(){
 if(!d)return;
 const metrics=`<button class="metrics" data-act="cost">${ic('cpu')} ${esc(d.model||'确定性规则')}<i></i>${ic('bolt')} ${d.usage.calls} 次调用<i></i>${ic('stack')} ${d.usage.unknown_calls?'未知 · 预占 ':''}${d.usage.charged_tokens} Token<i></i>${ic('time')} ${seconds(d.elapsed)} ${ic('right',14)}</button>`;
 page.innerHTML=`<div class="workspace">${view==='live'?'<button class="link back" data-act="back">← 返回实时运行</button>':''}
 <div class="eyebrow">${ic(view==='history'?'history':'run',15)} ${view==='history'?'历史回放':'实时运行'} ${ic('right',13)} <span>${view==='history'?'M4.4 · 原序实验':'独立任务'}</span></div>
 ${explain()}<div class="grid"><div class="left">${editor()}${tabs()}</div><div class="right">${stageEvidence()}</div></div>${frame().finished?metrics:''}</div>`;
}
function dialog(title,html){modal.innerHTML=`<div class="modalHead"><h3>${title}</h3><button class="icon" data-act="close" aria-label="关闭">${ic('x',19)}</button></div>${html}`;modal.showModal();}
function go(i){step=i;preview=null;diffMode='auto';tab=i===0?'graph':'menu';render();}
function play(){
 if(playing){pause();render();return;}
 playing=true;go(step===4?0:step);
 timer=setInterval(()=>{if(step>=3)pause();go(Math.min(step+1,4));},3400);
}
function switchView(v){
 if(v==='history')return openHistory();
 ++epoch;reset();clearTimeout(poll);d=null;view=v;document.body.className=v;head();
 if(v==='compare')compare();else refreshLive();
}
function compare(){
 const c=index.coverage;
 const groups=[['all','全部'],['new','新增留出'],['old','历史题']];
 page.innerHTML=`<div class="workspace wide"><div class="eyebrow">${ic('chart')} M4.4 · 历史回放</div><h1>实验对照</h1><p class="intro">同一候选菜单与独立双测，按 ${index.total} 道原序任务计分。仅限内部样例，不代表通用修复率。</p>
 <div class="cards">${Object.entries(index.stats).map(([k,r])=>`<section class="panel stat ${k==='C'?'featured':''}"><h3><b>${k}</b>${arms[k]}${k==='C'?'<span class="soft">默认</span>':''}</h3><strong>${r.missing?'—':r.passed}<small> / ${index.total}</small></strong><div class="blocks">${index.rows.map(row=>`<i class="${row.status[k]}" title="${row.title} · ${states[row.status[k]]}"></i>`).join('')}</div><p>新增留出 <b>${r.missing?'—':r.new} / ${index.new}</b></p><p>模型调用 <b>${r.calls} 次</b></p><p>Token 记账 <b>${r.charged_tokens}</b></p><p>累计任务时间 <b>${seconds(r.elapsed)}</b></p><p>响应未知 <b>${r.unknown_calls} 次</b></p>${r.missing?`<p class="failed">归档缺失 ${r.missing} 项，无法完整计分</p>`:''}</section>`).join('')}</div>
 <div class="footnote">${ic('info')}<span>每任务上限 3 次生成、7,500 Token、150 秒。未知调用按 2,304 Token 预占，实际用量未知。轮换未计入主结果：共 ${c.planned} 个计划单元，${c.sealed} 个终态，缺 ${c.missing.length} 个轮换。</span></div>
 <section class="panel matrix"><div class="matrixHead"><h3>逐题验收</h3><div class="switch">${groups.map(([k,l])=>`<button data-filter="${k}" class="${filter===k?'sel':''}">${l}</button>`).join('')}</div></div>
 <table><thead><tr><th>任务</th>${Object.keys(arms).map(k=>`<th>${k}</th>`).join('')}</tr></thead><tbody>${index.rows.filter(r=>filter==='all'||r.new===(filter==='new')).map(r=>`<tr><td>${r.title}<small>${r.name}</small></td>${Object.keys(arms).map(k=>`<td><button data-task="${r.name}" data-pick="${k}" title="查看 ${r.title} · ${k}">${mark(r.status[k])}<span>${states[r.status[k]]}</span></button></td>`).join('')}</tr>`).join('')}</tbody></table></section><p class="muted">缺失轮换：${esc(c.missing.join(' · '))}</p></div>`;
}
async function refreshLive(tid='',detail=false){
 const seq=++epoch;clearTimeout(poll);
 if(!live)page.innerHTML='<div class="workspace">正在读取实时账本…</div>';
 try{const result=await api('live'+(tid?'/'+tid:'')); if(view!=='live'||seq!==epoch)return;live=result;
 if(detail&&live){d=live;render();}else livePanel();
 if(live?.running)poll=setTimeout(()=>refreshLive(live.id,detail),1400);
 }catch(e){if(view==='live'&&seq===epoch){ready=0;message=e.message;live=null;livePanel();}}
}
function livePanel(){
 const active=live?.running, resume=live?.recoverable, ok=ready>Date.now(), locked=pending||active;
 page.innerHTML=`<div class="workspace liveWrap"><div class="eyebrow">${ic('run')} 实时运行 · 本机</div><h1>运行修复任务</h1><p class="intro">仅运行已审核的自建 Java 样例。使用独立账本，不写入历史实验。</p>
 <div class="liveGrid"><section class="panel pad"><h3>${ic('code',20)}任务配置</h3><label>功能样例<select id="liveName" ${locked||resume?'disabled':''}>${index.rows.map(r=>`<option value="${r.name}" ${(resume||active?live.name:liveName)===r.name?'selected':''}>${r.title} · ${r.name}</option>`).join('')}</select></label>
 <h4>修复策略</h4>${['C','D'].map(k=>`<button class="policy ${(resume||active?live.arm:liveArm)===k?'selected':''}" data-policy="${k}" ${locked||resume?'disabled':''}><b>${k} · ${arms[k]}</b><span>${k==='C'?'默认 · 单提案角色与确定性边界样本':'可选 · 同一模型独立提出反例'}</span></button>`).join('')}
 <div class="actions"><button class="secondary" data-act="check" ${locked?'disabled':''}>${pending?'请稍候…':'检查环境'}</button><button class="primary" data-act="start" ${!ok||locked?'disabled':''}>${ic('run')} ${active?'执行中':resume?'恢复原任务':'启动修复'}</button></div><p class="${ok?'success':'muted'}">${esc(message||'运行前请先检查本地服务。检查不会调用模型生成或运行补丁。')}</p></section>
 <div><section class="panel pad"><h3>${ic('shield',20)}执行边界</h3><p>本机 Ollama · qwen2:1.5b</p><p>Docker 断网隔离 · 固定镜像</p><p>3 次调用 · 7,500 Token · 150 秒</p><p>可用磁盘至少 5 GiB</p></section>
 <section class="panel pad"><h3>${ic('history',20)}最近实时任务</h3>${live?`<p>${live.title} · ${live.arm} ${live.recoverable?'<span class="pill stopped">等待恢复</span>':label(live.status)}</p><code>${esc(live.id)}</code><p>${live.worker_error?'工作进程停止。':''}${live.recoverable?'等待手动恢复 · ':''}${labels[live.state]||esc(live.state)} · ${seconds(live.elapsed)}</p><button class="link" data-act="liveDetail">查看实时轨迹 ${ic('right')}</button>`:empty('暂无实时任务。历史回放不会出现在这里。')}</section></div></div></div>`;
}
async function submit(check){
 if(pending||live?.running)return;
 if(!check&&Date.now()>=ready){ready=0;message='环境检查已过期，请重新检查。';livePanel();return;}
 pending=true;livePanel();
 try{
 if(check){await api('check',{});ready=Date.now()+60000;message='检查通过，60 秒内可启动。';setTimeout(()=>{if(view==='live'&&!d&&ready&&Date.now()>=ready){ready=0;message='检查已过期，请重新检查。';livePanel();}},60100);}
 else {ready=0;submission??=crypto.randomUUID().replaceAll('-','');const result=live?.recoverable?await api('resume',{id:live.id}):await api('start',{task:liveName,arm:liveArm,request:submission});submission=null;message='任务已提交，结果以实时账本为准。';if(view==='live')await refreshLive(result.id);}
 }catch(e){ready=0;message=e.message;}
 finally{pending=false;if(view==='live'&&!d)livePanel();}
}
const actions={home:()=>openHistory('workshop','C'),drawer:()=>document.body.classList.toggle('drawer'),play,close:()=>modal.close(),
 expand:()=>dialog('代码对比',editor()),probes:showProbes,cost:()=>dialog('资源预算',budget()),
 help:()=>dialog('回放快捷键','<div class="details"><p><kbd>/</kbd> 搜索历史任务</p><p><kbd>←</kbd> <kbd>→</kbd> 前后切换步骤</p><p><kbd>空格</kbd> 播放或暂停</p><p><kbd>Esc</kbd> 关闭浮层</p></div>'),
 check:()=>submit(true),start:()=>submit(false),liveDetail:()=>refreshLive(live.id,true),back:()=>{d=null;refreshLive();}};
document.addEventListener('click',e=>{
 const btn=e.target.closest('button'); if(!btn){if(e.target===modal)modal.close();return;}
 const a=btn.dataset;
 if(a.act!=='play'&&playing){pause();render();}
 if(a.act==='drawer'&&view!=='history')return switchView('history');
 if(a.act)return actions[a.act]?.();
 if(a.view){window.scrollTo(0,0);return switchView(a.view);}
 if(a.task){query='';openHistory(a.task,a.pick);window.scrollTo(0,0);return;}
 if(a.arm)return openHistory(task,a.arm);
 if(a.step)return go(Number(a.step));
 if(a.tab){tab=a.tab;preview=null;render();}
 if(a.preview){preview=preview===+a.preview?null:+a.preview;render();$('.editor').scrollIntoView({block:'nearest'});}
 if(a.filter){filter=a.filter;compare();}
 if(a.policy){liveArm=a.policy;submission=null;livePanel();}
});
document.addEventListener('input',e=>{if(e.target.id==='find'){query=e.target.value;items();}});
document.addEventListener('change',e=>{
 if(e.target.id==='liveName'){liveName=e.target.value;submission=null;}
 if(e.target.classList.contains('diffSelect')){pause();diffMode=e.target.value;preview=null;render();if(modal.open)modal.querySelector('.editor').outerHTML=editor();}
});
document.addEventListener('keydown',e=>{
 if(modal.open||view!=='history'||!d||e.altKey||e.ctrlKey||e.metaKey)return;
 if(e.key==='Escape'){document.body.classList.remove('drawer');e.target.blur();return;}
 if(['INPUT','SELECT'].includes(e.target.tagName))return;
 if(e.key==='/'){e.preventDefault();document.body.classList.add('drawer');$('#find').focus();}
 if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();pause();go(Math.min(4,Math.max(0,step+(e.key==='ArrowRight'?1:-1))));}
 if(e.code==='Space'&&e.target.tagName!=='BUTTON'){e.preventDefault();play();}
});
api('index').then(data=>{index=data;openHistory();}).catch(()=>{page.innerHTML=empty('归档索引不可用，请检查 M4.4 实验文件。');});
