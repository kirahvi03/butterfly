'use strict';
const $ = id => document.getElementById(id);
const esc = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (value, digits = 1) => Number(value).toLocaleString('zh-CN', {minimumFractionDigits: digits, maximumFractionDigits: digits});
let catalogue, currentRun, selectedRelation = 'R1', history = [], dirty = false, busy = false, sensitivityResult;
const fields = ['population','shift_minutes','affected_percent','west_windows','east_windows','service_seconds','walking_speed','queue_weight','repetitions','seed'];
const views = {
  sandbox: ['决策沙盘', '在改变之前，看见影响。', '从一次错峰下课，观察人流、排队和不同群体的时间成本。', 'SMALL DECISIONS. BIG CONSEQUENCES.'],
  nexus: ['证据网络', '每一条关系，都可以被追问。', '把方法依据、实现机制和仍需检验的假设放在一起。', 'TRACE THE MECHANISM. QUESTION THE ASSUMPTION.'],
  timeline: ['实验档案', '保留走过的每一种可能。', '参数、模型、种子与结果共同构成一个可追溯的实验。', 'REPRODUCIBLE BY DESIGN.'],
  data: ['观测与验证', '从演示，走向有据可依。', '从匿名聚合观测开始，用独立数据检验模型。', 'REALITY IS THE REFERENCE.']
};

async function api(path, payload) {
  const response = await fetch('/api/' + path, payload === undefined ? {} : {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || '请求失败');
  return data;
}
function status(message, error = false) {
  $('global-status').textContent = message;
  $('global-status').classList.toggle('error', error);
}
function navigate() {
  let view = location.hash.slice(1) || 'sandbox';
  if (!views[view]) view = 'sandbox';
  for (const key of Object.keys(views)) $('view-' + key).hidden = key !== view;
  document.querySelectorAll('nav a').forEach(link => {
    if (link.dataset.view === view) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  });
  const [crumb, title, description, eyebrow] = views[view];
  $('breadcrumb').textContent = crumb; $('page-title').textContent = title;
  $('page-description').textContent = description; $('eyebrow').textContent = eyebrow;
}
window.addEventListener('hashchange', navigate);
function readConfig() {return Object.fromEntries(fields.map(key => [key, Number($(key).value)]));}
function setConfig(config) {
  for (const key of fields) $(key).value = config[key];
  updateLabels();
}
function updateLabels() {
  const shift = Number($('shift_minutes').value);
  $('shift_minutes-value').textContent = (shift > 0 ? '+' : '') + shift + ' min';
  $('affected_percent-value').textContent = $('affected_percent').value + '%';
}
function markDirty() {
  dirty = true; updateLabels();
  status(currentRun ? '参数已改变。下方仍为已保存实验的结果，运行后才会更新。' : '参数已设置，运行即可生成实验。');
}
fields.forEach(key => $(key).addEventListener('input', markDirty));
function setBusy(value) {
  busy = value;
  for (const id of ['run-button','new-scenario','sensitivity-button','refresh-history','import-observations']) $(id).disabled = value;
  $('controls').querySelectorAll('input').forEach(input => input.disabled = value);
  document.querySelectorAll('[data-load-run]').forEach(button => button.disabled = value);
  $('run-button').textContent = value ? '实验计算中…' : '运行并保存实验';
}

async function run(event) {
  event?.preventDefault();
  if (busy || !$('controls').reportValidity()) return;
  const payload = {name:$('scenario-name').value, config:readConfig()};
  if (currentRun) payload.scenario_id = currentRun.scenario_id;
  setBusy(true); status('正在使用相同种子计算基线与方案，完成后自动保存…');
  try {
    currentRun = await api('runs', payload);
    dirty = false; sensitivityResult = null;
    $('scenario-name').readOnly = true;
    renderResults(); await refreshHistory();
    status(`实验已保存 · 版本 ${currentRun.version} · ${currentRun.config.repetitions} 组配对重复 · 演示模型，未实测验证`);
  } catch (error) {status(error.message, true);}
  finally {setBusy(false);}
}
$('controls').addEventListener('submit', run);
$('new-scenario').addEventListener('click', () => {
  if (busy || !catalogue) return;
  currentRun = null; sensitivityResult = null; dirty = false;
  $('scenario-name').readOnly = false; $('scenario-name').value = '新的校园午间实验';
  setConfig(catalogue.defaults);
  $('metric-cards').replaceChildren(); $('queue-chart').replaceChildren();
  $('chart-table').replaceChildren(); $('group-results').replaceChildren();
  $('export-json').disabled = true; $('export-csv').disabled = true;
  $('sensitivity-results').innerHTML = '<p class="helper">保存实验后可进行敏感性扫描。</p>';
  $('run-label').textContent = '将创建新的实验档案。'; $('result-meta').textContent = '等待新实验';
  renderMap(); location.hash = 'sandbox'; status('新实验已准备，调整参数后运行。');
  $('scenario-name').focus();
});

function renderResults() {
  const metrics = [
    ['mean_wait','平均排队时间','min',1], ['p95_wait','P95 排队时间','min',1],
    ['peak_in_transit','同时在途峰值','人',0], ['over_budget_percent','时间预算超支','%',1]
  ];
  $('metric-cards').innerHTML = metrics.map(([key, label, unit, digits]) => {
    const m = currentRun.summary[key];
    const sign = m.delta > 0 ? '+' : '';
    return `<article class="metric"><div class="metric-name">${label}</div><div class="metric-value">${fmt(m.scenario,digits)}<small>${unit}</small></div><div class="metric-meta"><span class="delta ${m.delta>0?'increase':''}">${sign}${fmt(m.delta,digits)}${unit === '%'?' 个百分点':' '+unit}</span>基线 ${fmt(m.baseline,digits)}<br>重复实验 P05–P95：${fmt(m.scenario_p05,digits)}–${fmt(m.scenario_p95,digits)}</div></article>`;
  }).join('');
  $('run-label').textContent = `已保存版本 ${currentRun.version}；再次运行会追加版本。更换实验名请点“新建实验”。`;
  $('result-meta').textContent = `${currentRun.model_version} · ${currentRun.data_version} · SEED ${currentRun.config.seed} · V${currentRun.version}`;
  $('group-results').innerHTML = `<div class="table-scroll"><table><thead><tr><th>群体 / 平均人数</th><th>排队 min<br><small>基线 / 方案</small></th><th>预算超支 %<br><small>基线 / 方案</small></th></tr></thead><tbody>${currentRun.groups.map(g => `<tr><td>${esc(g.label)}<br><small>${fmt(g.scenario.count,0)} 人</small></td><td>${fmt(g.baseline.mean_wait)} / <span class="amber-text">${fmt(g.scenario.mean_wait)}</span></td><td>${fmt(g.baseline.over_budget_percent)} / ${fmt(g.scenario.over_budget_percent)}</td></tr>`).join('')}</tbody></table></div>`;
  $('export-json').disabled = false; $('export-csv').disabled = false;
  $('sensitivity-results').innerHTML = '<p class="helper">对当前已保存实验进行 ±20% 单因素扫描。区间反映随机重复差异，不是现实预测区间。</p>';
  renderChart(); renderMap();
}
function clock(minute) {
  const total = 11 * 60 + Math.round(minute);
  return String(Math.floor(total / 60)).padStart(2,'0') + ':' + String(total % 60).padStart(2,'0');
}
function renderMap() {
  if (!catalogue) return;
  const nodes = currentRun?.model_snapshot?.nodes || catalogue.nodes;
  const edges = currentRun?.model_snapshot?.edges || catalogue.edges;
  const lookup = Object.fromEntries(nodes.map(n => [n.id,n]));
  const minute = Number($('map-time').value);
  $('map-clock').textContent = clock(minute);
  const trips = currentRun?.scenario.sample_trips || [];
  const flowLookup = new Map((currentRun?.scenario.edge_flows || []).map(e => [[e.a,e.b].sort().join(':'),e.traversals]));
  let content = '<text x="38" y="40" fill="#a5b6aa" font-size="12" font-family="Consolas,monospace">SYNTHETIC CAMPUS / LUNCH MOBILITY</text><path d="M760 58v38m-8-28 8-10 8 10" fill="none" stroke="#a5b6aa"/><text x="755" y="48" fill="#a5b6aa" font-size="12">N</text>';
  for (const edge of edges) {
    const a = lookup[edge.a], b = lookup[edge.b];
    const count = flowLookup.get([edge.a,edge.b].sort().join(':')) || 0;
    content += `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#2e4437" stroke-width="${Math.min(18,6+count/35)}" ${edge.accessible?'':'stroke-dasharray="6 7"'}/><line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#708669" stroke-opacity=".4" stroke-width="1"/><title>${esc(edge.a+' / '+edge.b)}：${edge.length_m} 米，${count} 次通行</title>`;
  }
  for (const node of nodes) {
    if (node.kind === 'junction') {
      content += `<circle cx="${node.x}" cy="${node.y}" r="5" fill="#91aa82"/><text x="${node.x}" y="${node.y+23}" text-anchor="middle" fill="#a5b6aa" font-size="12">${esc(node.name)}</text>`;
    } else {
      const canteen = node.kind === 'canteen';
      content += `<rect x="${node.x-48}" y="${node.y-28}" width="96" height="56" rx="3" fill="${canteen?'#3f3823':'#223b2b'}" stroke="${canteen?'#bd965a':'#789773'}"/><text x="${node.x}" y="${node.y-3}" text-anchor="middle" fill="#e3ede4" font-size="15">${esc(node.name)}</text><text x="${node.x}" y="${node.y+16}" text-anchor="middle" fill="${canteen?'#f2bc70':'#b5d8ae'}" font-size="11" font-family="Consolas,monospace">${esc(node.id)} / ${canteen?'DINING':'TEACHING'}</text>`;
    }
  }
  for (const trip of trips) {
    if (trip.start <= minute && minute < trip.end) {
      const a = lookup[trip.a], b = lookup[trip.b];
      const p = (minute-trip.start)/(trip.end-trip.start);
      content += `<circle cx="${a.x+(b.x-a.x)*p}" cy="${a.y+(b.y-a.y)*p}" r="3.6" fill="#f2bc70" stroke="#0c1714" stroke-width="1"/>`;
    }
  }
  $('campus-map').innerHTML = content;
}
$('map-time').addEventListener('input', renderMap);

function renderChart() {
  const base = currentRun.baseline.timeline, scenario = currentRun.scenario.timeline;
  const xmax = Math.max(base.at(-1).minute, scenario.at(-1).minute);
  const ymax = Math.max(10, ...base.map(r=>r.queue), ...scenario.map(r=>r.queue));
  const x = v => 45 + v/xmax*600, y = v => 220 - v/ymax*180;
  const poly = data => data.map(r=>`${x(r.minute)},${y(r.queue)}`).join(' ');
  let svg = '<svg viewBox="0 0 680 270" role="img" aria-label="基线与方案排队人数随时间的变化，详细数据见下方表格">';
  for (let i=0;i<4;i++) {
    const value = ymax*i/3;
    svg += `<line x1="45" x2="645" y1="${y(value)}" y2="${y(value)}" stroke="#2c4138"/><text x="35" y="${y(value)+4}" text-anchor="end" fill="#a5b6aa" font-size="12">${fmt(value,0)}</text>`;
  }
  for (let t=0;t<=xmax;t+=30) svg += `<text x="${x(t)}" y="247" text-anchor="middle" fill="#a5b6aa" font-size="12">${clock(t)}</text>`;
  svg += `<text x="45" y="20" fill="#a5b6aa" font-size="12">等待人数 / 人</text><polyline points="${poly(base)}" fill="none" stroke="#b5d8ae" stroke-width="2" stroke-dasharray="6 4"/><polyline points="${poly(scenario)}" fill="none" stroke="#f2bc70" stroke-width="2.5"/></svg>`;
  $('queue-chart').innerHTML = svg;
  const times = [...new Set([...base.map(r=>r.minute), ...scenario.map(r=>r.minute)])].sort((a,b)=>a-b);
  $('chart-table').innerHTML = `<table><thead><tr><th>时间</th><th>基线等待人数</th><th>方案等待人数</th></tr></thead><tbody>${times.map(t=>`<tr><td>${clock(t)}</td><td>${base.find(r=>r.minute===t)?.queue || 0}</td><td>${scenario.find(r=>r.minute===t)?.queue || 0}</td></tr>`).join('')}</tbody></table>`;
}

function renderNexus() {
  $('relations').innerHTML = catalogue.relations.map(r=>`<button class="relation ${selectedRelation===r.id?'selected':''}" data-relation="${r.id}" aria-pressed="${selectedRelation===r.id}">${esc(r.source)} / ${esc(r.target)}<small>${r.id} · ${r.status==='implemented'?'已实现，未实测验证':'演示假设，待验证'}</small></button>`).join('');
  const r = catalogue.relations.find(r=>r.id===selectedRelation);
  const objections = catalogue.objections.filter(o=>o.relation_id===r.id);
  $('relation-detail').innerHTML = `<p class="eyebrow">${r.id} / TRACEABILITY</p><h2>${esc(r.source)} 与 ${esc(r.target)}</h2><p class="relation-mechanism">${esc(r.mechanism)}</p><h3>适用边界与反例入口</h3><p class="helper">${esc(r.limitation)}</p><h3 style="margin-top:24px">关联依据</h3>${r.evidence_ids.map(id=>{const e=catalogue.evidence.find(e=>e.id===id);return `<p class="helper">${esc(id)} · ${esc(e.title)}</p>`;}).join('')}<form id="objection-form"><h3 style="margin-top:24px">提交一条质疑</h3><label for="perspective">从谁的视角出发？</label><select id="perspective"><option value="student">学生</option><option value="staff">食堂员工</option><option value="teacher">教师</option><option value="accessibility">无障碍需求群体</option><option value="admin">管理者</option></select><label for="objection-content">遗漏了什么？哪些条件下关系不成立？</label><textarea id="objection-content" maxlength="1500" required placeholder="例如：并非所有学生都能在出发前知道食堂排队情况。"></textarea><button class="secondary" type="submit" style="margin-top:12px">保存待审质疑</button><p class="helper">质疑记录不会自动修改仿真机制。</p></form><div style="margin-top:24px"><h3>待审记录 · ${objections.length}</h3>${objections.map(o=>`<div class="objection">${esc(o.content)}<small>${esc(o.perspective)} · ${esc(o.status)}</small></div>`).join('') || '<p class="helper">还没有质疑记录。</p>'}</div>`;
  $('evidence-list').innerHTML = catalogue.evidence.map(e=>`<article class="evidence-item"><span class="pill">${esc(e.id)} / ${e.kind==='assumption'?'假设':e.kind==='method'?'方法文献':'参考项目'}</span><h3>${e.url?`<a href="${esc(e.url)}" target="_blank" rel="noreferrer">${esc(e.title)}</a>`:esc(e.title)}</h3><p class="helper">${esc(e.read_status)}<br>${esc(e.note)}</p></article>`).join('');
  $('objection-form').addEventListener('submit', async event=>{
    event.preventDefault();
    const button = event.target.querySelector('button'); button.disabled = true;
    try {
      await api('objections',{relation_id:r.id,perspective:$('perspective').value,content:$('objection-content').value});
      catalogue = await api('catalogue'); renderNexus(); status('质疑已记录为待审，仿真机制未改变。');
    } catch(error) {status(error.message,true); button.disabled=false;}
  });
}
$('relations').addEventListener('click',event=>{
  const button=event.target.closest('[data-relation]');
  if (button) {selectedRelation=button.dataset.relation; renderNexus();}
});
async function refreshHistory() {
  history = await api('runs');
  $('history-list').innerHTML = history.map(r=>`<article class="history-item"><div><h3>${esc(r.name)} <span class="pill">V${r.version_number}</span></h3><p>${esc(r.created_at)} · SEED ${r.config.seed} · ${r.config.repetitions} 次重复<br>课程平移 ${r.config.shift_minutes} min · 西苑 ${r.config.west_windows} / 东苑 ${r.config.east_windows} 窗口 · ${esc(r.model_version_id)}</p></div><button class="secondary" data-load-run="${r.id}">读取实验</button></article>`).join('') || '<p class="helper">还没有保存的实验。</p>';
}
$('refresh-history').addEventListener('click',()=>refreshHistory().catch(error=>status(error.message,true)));
$('history-list').addEventListener('click',async event=>{
  const button=event.target.closest('[data-load-run]');
  if (!button || busy) return;
  button.disabled=true;
  try {
    currentRun=await api('runs/'+button.dataset.loadRun);
    setConfig(currentRun.config); dirty=false; sensitivityResult=null;
    $('scenario-name').value=history.find(r=>r.id===currentRun.id).name; $('scenario-name').readOnly=true;
    renderResults(); location.hash='sandbox';
    status('已读取保存的原始实验。修改参数后运行将创建新版本。');
  } catch(error) {status(error.message,true);}
  finally {button.disabled=false;}
});
function download(name,content,type) {
  const url=URL.createObjectURL(new Blob([content],{type}));
  const link=document.createElement('a'); link.href=url; link.download=name; link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
$('export-json').addEventListener('click',async()=>{
  if (!currentRun) return;
  try {const full=await api('runs/'+currentRun.id); download('butterfly-'+full.id+'.json',JSON.stringify(full,null,2),'application/json');}
  catch(error) {status(error.message,true);}
});
$('export-csv').addEventListener('click',()=>{
  if (!currentRun) return;
  const rows=['metric,baseline,scenario,delta,scenario_p05,scenario_p95,delta_p05,delta_p95'];
  for (const [key,value] of Object.entries(currentRun.summary)) rows.push([key,...['baseline','scenario','delta','scenario_p05','scenario_p95','delta_p05','delta_p95'].map(k=>value[k])].join(','));
  download('butterfly-metrics-'+currentRun.id+'.csv','\ufeff'+rows.join('\r\n'),'text/csv;charset=utf-8');
});
$('sensitivity-button').addEventListener('click',async()=>{
  if (!currentRun) return status('先运行并保存一个实验。',true);
  if (dirty) return status('参数尚未保存，请先运行实验，再做敏感性扫描。',true);
  setBusy(true); status('正在对已保存实验做配对单因素扫描…');
  try {
    sensitivityResult=await api('sensitivity',{run_id:currentRun.id,parameter:$('sensitivity-parameter').value});
    const rows=sensitivityResult.results;
    $('sensitivity-results').innerHTML=`<div class="table-scroll"><table><thead><tr><th>参数值</th><th>基线等待 min</th><th>方案等待 min</th><th>等待变化 min</th><th>变化 P05–P95</th></tr></thead><tbody>${rows.map(r=>`<tr><td>${fmt(r.value,2)}</td><td>${fmt(r.summary.mean_wait.baseline)}</td><td>${fmt(r.summary.mean_wait.scenario)}</td><td>${fmt(r.summary.mean_wait.delta)}</td><td>${fmt(r.summary.mean_wait.delta_p05)}–${fmt(r.summary.mean_wait.delta_p95)}</td></tr>`).join('')}</tbody></table></div><p class="helper">${esc(sensitivityResult.note)} 分位数只描述随机重复实验，不代表现实有效性。</p><button id="export-sensitivity" class="secondary" style="margin-top:16px">导出扫描 JSON</button>`;
    $('export-sensitivity').addEventListener('click',()=>download('butterfly-sensitivity.json',JSON.stringify(sensitivityResult,null,2),'application/json'));
    status('敏感性扫描完成，可导出保留。该扫描尚未存入实验档案。');
  } catch(error) {status(error.message,true);}
  finally {setBusy(false);}
});
function renderValidation() {
  $('validation-counts').innerHTML=`<div><strong>${catalogue.observations.calibration || 0}</strong><span>校准集观测</span></div><div><strong>${catalogue.observations.validation || 0}</strong><span>独立验证集观测</span></div>`;
}
$('download-template').addEventListener('click',()=>download('observations_template.csv','\ufeffobserved_at,facility_id,metric,value,unit,source,split\r\n','text/csv;charset=utf-8'));
$('import-observations').addEventListener('click',async()=>{
  const file=$('observation-file').files[0];
  if (!file) {$('import-status').textContent='请先选择已填写的 CSV 文件。';return;}
  if (file.size>1_500_000) {$('import-status').textContent='文件超过 1.5 MB，请拆分后导入。';return;}
  $('import-observations').disabled=true;
  try {
    const result=await api('observations',{csv:await file.text()});
    catalogue=await api('catalogue');renderValidation();
    $('import-status').textContent=`已导入 ${result.row_count} 条观测。数据仅入库，尚未用于拟合或现实验证。`;
    $('observation-file').value='';
  } catch(error) {$('import-status').textContent=error.message;}
  finally {$('import-observations').disabled=false;}
});

async function boot() {
  navigate();
  try {
    catalogue=await api('catalogue');setConfig(catalogue.defaults);
    renderMap();renderNexus();renderValidation();await refreshHistory();
    if (history.length) {
      currentRun=await api('runs/'+history[0].id);setConfig(currentRun.config);
      $('scenario-name').value=history[0].name;$('scenario-name').readOnly=true;renderResults();
      status('已载入最近保存的实验 · 所有结果均为未校准的合成校园实验');
    } else await run();
  } catch(error) {status('初始化失败：'+error.message,true);}
}
boot();
