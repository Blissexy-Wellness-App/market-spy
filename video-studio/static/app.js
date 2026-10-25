const platforms = ['抖音','小红书','视频号','B站','TikTok','YouTube','Instagram'];
const statuses = ['选题','脚本','拍摄','剪辑','已发布'];
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = n => new Intl.NumberFormat('zh-CN').format(n || 0);
let videos = [], toastTimer, loadFailed = false, csrf = '';
const form = $('#video-form'), metricForm = $('#metrics-form');
const field = name => form.elements.namedItem(name);
const mf = name => metricForm.elements.namedItem(name);
function toast(message) { $('#toast').textContent = message; $('#toast').hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => $('#toast').hidden = true, 5000); }
async function api(path, method='GET', data) {
  const r = await fetch(path, {method, headers: {'Content-Type':'application/json', 'X-CSRF-Token':csrf}, ...(data ? {body:JSON.stringify(data)} : {})});
  if (r.status === 401) { location.replace('/login'); throw new Error('登录已过期，请重新登录'); }
  const result = await r.json();
  if (!r.ok) throw new Error(result.error || '请求失败');
  return result;
}
function latest(v) { return v.metrics.at(-1) || {views:0,likes:0,comments:0,shares:0,saves:0}; }
function interactions(m) { return m.likes + m.comments + m.shares + m.saves; }
async function refresh() {
  try { videos = await api('/api/videos'); loadFailed = false; render(); }
  catch (error) { loadFailed = true; $('#videos').innerHTML = '<div class="empty"><h3>内容加载失败</h3><p>请确认服务正在运行，再刷新页面。</p><button class="primary" id="retry-load">重试</button></div>'; toast(error.message); }
}
function render() {
  const totalViews = videos.reduce((s,v) => s + latest(v).views,0);
  const totalInteractions = videos.reduce((s,v) => s + interactions(latest(v)),0);
  const stats = [['内容项目',videos.length,'所有视频与创作选题','◈'],['制作中',videos.filter(v => v.status !== '已发布').length,'从灵感到成片','◷'],['累计播放',totalViews,'各视频最新累计数据之和','↗'],['累计互动',totalInteractions,'点赞 · 评论 · 分享 · 收藏','♡']];
  $('#stats').innerHTML = stats.map(([label,value,description,icon]) => `<article class="stat"><div class="stat-label">${label}<span class="stat-icon">${icon}</span></div><strong class="stat-number">${num(value)}</strong><small>${description}</small></article>`).join('');
  const query = $('#search').value.trim().toLowerCase();
  const list = videos.filter(v => (!query || `${v.title} ${v.audience}`.toLowerCase().includes(query)) && (!$('#platform-filter').value || v.platform === $('#platform-filter').value) && (!$('#status-filter').value || v.status === $('#status-filter').value));
  $('#project-count').textContent = list.length;
  $('#videos').innerHTML = list.length ? list.map(v => `<article class="card"><div class="card-art"><span class="art-word">${['Idea','Create','Action','Edit','On air'][statuses.indexOf(v.status)]}</span><span class="platform">${esc(v.platform)}</span></div><div class="card-body"><span class="badge">${esc(v.status)}</span><h3>${esc(v.title)}</h3><p>${esc(v.audience || '还没有填写目标受众')}</p><div class="card-meta"><span>${v.publish_date ? esc(v.publish_date) : '待安排发布日期'}</span><span>↗ ${num(latest(v).views)} 播放</span></div></div><div class="card-actions"><button data-edit="${v.id}">编辑脚本 ↗</button><button data-metrics="${v.id}">记录数据</button></div></article>`).join('') : `<div class="empty"><div class="empty-icon">✳</div><h3>${videos.length ? '没有找到匹配的内容' : '你的下一条好视频，从这里开始'}</h3><p>${videos.length ? '试试其他关键词或筛选条件。' : '建立第一个选题，写下灵感，再一步步完成创作。'}</p>${videos.length ? '' : '<button class="primary" id="first-video">＋ 创建第一个视频</button>'}</div>`;
  const published = videos.filter(v => v.status === '已发布' || v.metrics.length);
  $('#analytics').innerHTML = published.length ? published.map(v => {const m = latest(v); const rate = m.views ? (interactions(m)/m.views*100).toFixed(2)+'%' : '—'; return `<tr><td><button class="text-button" data-edit="${v.id}">${esc(v.title)}</button></td><td>${esc(v.platform)}</td><td>${m.date || '待录入'}</td><td>${num(m.views)}</td><td>${num(interactions(m))}</td><td>${rate}</td></tr>`;}).join('') : '<tr><td colspan="6">暂无发布数据。先新建视频，再录入流量快照。</td></tr>';
}
function openEditor(id) {
  if (loadFailed) return toast('请先重新加载内容');
  const video = videos.find(v => v.id === id);
  form.reset();
  for (const name of ['id','updated_at','title','platform','status','publish_date','audience','hook','script','notes','url']) field(name).value = video?.[name] ?? (name === 'platform' ? platforms[0] : name === 'status' ? statuses[0] : '');
  $('#editor-title').textContent = video ? '编辑视频' : '新建视频';
  $('#delete-video').hidden = !video;
  $('#history').hidden = !video;
  $('#history').open = false;
  $('#revisions').innerHTML = video?.revisions.map((r,i) => `<div class="revision"><strong>${esc(new Date(r.created_at).toLocaleString())}</strong><pre>${esc(r.hook)}\n\n${esc(r.script)}</pre><button type="button" class="text-button" data-restore="${i}">使用这个版本</button></div>`).join('') || '';
  $('#editor').showModal();
}
function localDate() {const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;}
function fillMetrics() {
  const v = videos.find(v => v.id === Number(mf('id').value));
  const m = v.metrics.find(m => m.date === mf('date').value);
  for (const key of ['views','likes','comments','shares','saves']) mf(key).value = m?.[key] ?? 0;
}
function openMetrics(id) {
  const v = videos.find(v => v.id === id);
  metricForm.reset(); mf('id').value = id; mf('date').value = localDate();
  $('#metrics-title').textContent = v.title;
  $('#metric-history').innerHTML = v.metrics.length ? [...v.metrics].reverse().map(m => `<div class="metric-row"><button type="button" class="text-button" data-date="${m.date}">${m.date}</button><span>${num(m.views)} 播放 · ${num(interactions(m))} 互动</span></div>`).join('') : '<p class="muted">尚无快照，保存后可在这里查看和修改。</p>';
  fillMetrics(); $('#metrics-dialog').showModal();
}
document.addEventListener('click', event => {
  const button = event.target.closest('button'); if (!button) return;
  if (button.id === 'new-video' || button.id === 'first-video') openEditor();
  if (button.id === 'retry-load') refresh();
  if (button.dataset.close) $('#'+button.dataset.close).close();
  if (button.dataset.edit) openEditor(Number(button.dataset.edit));
  if (button.dataset.metrics) openMetrics(Number(button.dataset.metrics));
  if (button.dataset.date) { mf('date').value = button.dataset.date; fillMetrics(); }
  if (button.dataset.restore !== undefined) {
    if (!confirm('使用历史版本替换当前未保存的开场和脚本？')) return;
    const r = videos.find(v => v.id === Number(field('id').value)).revisions[Number(button.dataset.restore)];
    field('hook').value = r.hook; field('script').value = r.script;
    toast('已填入历史脚本，点击保存后生效');
  }
  if (button.dataset.view) {
    const analytics = button.dataset.view === 'analytics';
    $('#projects-view').hidden = analytics; $('#analytics-view').hidden = !analytics;
    $('#page-title').textContent = analytics ? '让每次发布，都带来新发现。' : '让每个好想法，成为好视频。';
    $('#page-subtitle').textContent = analytics ? '记录表现、观察变化，把数据变成下一次创作的灵感。' : '把选题、脚本与数据放在一起，让创作有序发生。';
    document.querySelectorAll('.nav').forEach(n => n.classList.toggle('active',n === button));
  }
});
form.addEventListener('submit', async event => {
  event.preventDefault(); const button = form.querySelector('[type=submit]'); button.disabled = true;
  try {const data = Object.fromEntries(new FormData(form)); const id = data.id; delete data.id; await api('/api/videos'+(id ? '/'+id : ''),id ? 'PUT' : 'POST',data); $('#editor').close(); await refresh(); toast('视频已保存');}
  catch(error) {toast(error.message);} finally {button.disabled = false;}
});
metricForm.addEventListener('submit', async event => {
  event.preventDefault(); const button = metricForm.querySelector('[type=submit]'); button.disabled = true;
  try {const data = Object.fromEntries(new FormData(metricForm)); for (const key of ['views','likes','comments','shares','saves']) data[key] = Number(data[key]); await api(`/api/videos/${data.id}/metrics`,'POST',data); $('#metrics-dialog').close(); await refresh(); toast('流量快照已保存');}
  catch(error) {toast(error.message);} finally {button.disabled = false;}
});
$('#delete-video').addEventListener('click', async () => {
  if (!confirm('删除此视频及其脚本历史、数据快照？此操作无法撤销。')) return;
  try {await api('/api/videos/'+field('id').value,'DELETE'); $('#editor').close(); await refresh(); toast('视频已删除');} catch(error) {toast(error.message);}
});
$('#insert-template').addEventListener('click', () => {
  if (field('script').value && !confirm('用分镜模板替换当前脚本？')) return;
  field('script').value = '【00–03s｜开场】\n画面：\n旁白：\n字幕：\n\n【03–15s｜共鸣 / 痛点】\n画面：\n旁白：\n字幕：\n\n【15–40s｜核心内容】\n画面：\n旁白：\n字幕：\n\n【40–60s｜总结 / 行动引导】\n画面：\n旁白：\n字幕：\n\n【制作清单】\n场景 / 道具：\n背景音乐：\n封面 / 标题：';
});
for (const [selector,values] of [['[name=platform]',platforms],['#platform-filter',platforms],['[name=status]',statuses],['#status-filter',statuses]]) $(selector).insertAdjacentHTML('beforeend',values.map(v => `<option>${v}</option>`).join(''));
$('#search').addEventListener('input',render);
$('#platform-filter').addEventListener('change',render);
$('#status-filter').addEventListener('change',render);
mf('date').addEventListener('change',fillMetrics);
$('#logout').addEventListener('click', async () => {
  if (!confirm('退出登录？未保存的修改不会保留。')) return;
  try { await api('/api/logout','POST',{}); location.replace('/login'); } catch(error) { toast(error.message); }
});
(async () => {
  try { csrf = (await api('/api/session')).csrf; await refresh(); }
  catch(error) { toast(error.message); }
})();
