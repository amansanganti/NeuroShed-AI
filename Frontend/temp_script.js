
const TABS_DB = {
  chatgpt:  {label:'ChatGPT',favicon:'🤖',url:'chatgpt.com',intent:'Browsing',badge:'AI TOOL\nBROWSING',
    intents:{Browsing:91,Coding:42,Meeting:10,Gaming:4},
    decision:'Active AI browsing detected. Allocating stable CPU thread to Chrome renderer. Background tabs throttled.',
    lastAction:'Boosted Chrome renderer priority — ChatGPT response latency reduced by 38%',
    apps:[
      {n:'Chrome (ChatGPT)',f:'🤖',p:'high',cpu:'18%',cpuN:18,ram:'820 MB',st:'Boosted'},
      {n:'Chrome (other tabs)',f:'🌐',p:'low',cpu:'4%',cpuN:4,ram:'1.1 GB',st:'Throttled'},
      {n:'VS Code',f:'💻',p:'med',cpu:'9%',cpuN:9,ram:'900 MB',st:'Normal'},
      {n:'Discord',f:'💬',p:'low',cpu:'3%',cpuN:3,ram:'310 MB',st:'Throttled'},
      {n:'Spotify',f:'🎵',p:'low',cpu:'2%',cpuN:2,ram:'190 MB',st:'Throttled'},
    ],
    preds:['Chrome JS heap may grow — pre-reserve RAM','Idle CPU after AI response — rebalance','Other tabs may reload soon'],
    predPs:['78%','65%','52%'],
    stats:{cpu:38,ram:62,gpu:28,tmp:61}},

  youtube:  {label:'YouTube',favicon:'📺',url:'youtube.com',intent:'Media',badge:'VIDEO\nSTREAMING',
    intents:{Browsing:55,Media:95,Meeting:8,Gaming:15},
    decision:'Video streaming detected. GPU decoder priority raised. Audio thread protected. CPU-heavy tabs paused.',
    lastAction:'GPU decode thread boosted +20% — zero dropped frames in 4K playback',
    apps:[
      {n:'Chrome (YouTube)',f:'📺',p:'high',cpu:'22%',cpuN:22,ram:'950 MB',st:'Boosted'},
      {n:'GPU decoder',f:'🖥️',p:'high',cpu:'35%',cpuN:35,ram:'1.2 GB',st:'Protected'},
      {n:'Chrome (other tabs)',f:'🌐',p:'low',cpu:'3%',cpuN:3,ram:'780 MB',st:'Throttled'},
      {n:'Background apps',f:'⚙️',p:'low',cpu:'2%',cpuN:2,ram:'400 MB',st:'Suspended'},
      {n:'Discord',f:'💬',p:'med',cpu:'5%',cpuN:5,ram:'310 MB',st:'Normal'},
    ],
    preds:['4K buffer may stall — pre-cache','Ad block CPU spike in ~8s','RAM pressure if 2+ HD tabs open'],
    predPs:['82%','71%','60%'],
    stats:{cpu:48,ram:71,gpu:82,tmp:68}},

  zoom:     {label:'Zoom',favicon:'🎥',url:'zoom.us',intent:'Meeting',badge:'MEETING\nACTIVE',
    intents:{Meeting:97,Browsing:22,Coding:15,Gaming:3},
    decision:'Video call in progress. Zoom audio/video thread locked to HIGH. All non-essential processes CPU-capped at 5%.',
    lastAction:'Allocated 800 MHz extra to Zoom audio thread — call latency dropped 55%',
    apps:[
      {n:'Zoom',f:'🎥',p:'high',cpu:'24%',cpuN:24,ram:'960 MB',st:'Protected'},
      {n:'Chrome (Docs)',f:'📄',p:'med',cpu:'10%',cpuN:10,ram:'640 MB',st:'Normal'},
      {n:'Slack',f:'💬',p:'low',cpu:'3%',cpuN:3,ram:'290 MB',st:'Throttled'},
      {n:'Chrome (other)',f:'🌐',p:'low',cpu:'2%',cpuN:2,ram:'580 MB',st:'Throttled'},
      {n:'OneDrive sync',f:'☁️',p:'low',cpu:'1%',cpuN:1,ram:'80 MB',st:'Suspended'},
    ],
    preds:['Screen share likely — buffer extra VRAM','Network spike if recording starts','Mic processing may spike'],
    predPs:['85%','74%','66%'],
    stats:{cpu:44,ram:68,gpu:32,tmp:63}},

  vscode:   {label:'VS Code',favicon:'💻',url:'vscode.dev',intent:'Coding',badge:'CODING\nIDE ACTIVE',
    intents:{Coding:96,Browsing:30,Meeting:12,Gaming:5},
    decision:'IDE session active. Detected unsaved files — LSP thread boosted. Compiler CPU cores pre-allocated. Chrome pinned to low.',
    lastAction:'Pre-reserved 2 GB RAM for Node.js build — prevented 3 OOM pauses',
    apps:[
      {n:'VS Code',f:'💻',p:'high',cpu:'20%',cpuN:20,ram:'1.4 GB',st:'Boosted'},
      {n:'Node.js (dev server)',f:'⚙️',p:'high',cpu:'28%',cpuN:28,ram:'700 MB',st:'Boosted'},
      {n:'Chrome (docs)',f:'🌐',p:'med',cpu:'8%',cpuN:8,ram:'660 MB',st:'Normal'},
      {n:'Terminal',f:'🖥️',p:'med',cpu:'5%',cpuN:5,ram:'120 MB',st:'Normal'},
      {n:'Teams',f:'📞',p:'low',cpu:'2%',cpuN:2,ram:'240 MB',st:'Throttled'},
    ],
    preds:['Build compile spike in ~25s — cores ready','LSP memory may spike on large file','Git push I/O burst expected'],
    predPs:['89%','72%','58%'],
    stats:{cpu:55,ram:74,gpu:18,tmp:65}},

  valorant: {label:'Valorant',favicon:'🎮',url:'playvalorant.com',intent:'Gaming',badge:'GAMING\nHIGH PERF',
    intents:{Gaming:98,Browsing:10,Meeting:5,Coding:3},
    decision:'Game process detected. GPU + CPU fully dedicated to Valorant. All background processes suspended. Zero-Lag recommended.',
    lastAction:'Reduced Chrome CPU usage by 40% — freed 1.2 GHz for Valorant render thread',
    apps:[
      {n:'Valorant',f:'🎮',p:'high',cpu:'42%',cpuN:42,ram:'3.4 GB',st:'Boosted'},
      {n:'GPU (render)',f:'🖥️',p:'high',cpu:'88%',cpuN:88,ram:'4.1 GB',st:'Protected'},
      {n:'Discord (overlay)',f:'💬',p:'med',cpu:'5%',cpuN:5,ram:'380 MB',st:'Normal'},
      {n:'Chrome',f:'🌐',p:'low',cpu:'3%',cpuN:3,ram:'890 MB',st:'Throttled'},
      {n:'Background apps',f:'⚙️',p:'low',cpu:'1%',cpuN:1,ram:'200 MB',st:'Suspended'},
    ],
    preds:['Frame spike on map load in ~10s','RAM pressure if stream starts','CPU temp rising — throttle bg'],
    predPs:['93%','80%','75%'],
    stats:{cpu:72,ram:82,gpu:91,tmp:78}},

  notion:   {label:'Notion',favicon:'📝',url:'notion.so',intent:'Productivity',badge:'PRODUCTIVITY\nDOCS',
    intents:{Browsing:70,Coding:35,Meeting:20,Gaming:5},
    decision:'Document editing session. Stable CPU allocation to Chrome. No heavy background load — maintaining balanced distribution.',
    lastAction:'Balanced resource allocation — no throttling needed in current session',
    apps:[
      {n:'Chrome (Notion)',f:'📝',p:'high',cpu:'14%',cpuN:14,ram:'710 MB',st:'Boosted'},
      {n:'Chrome (other)',f:'🌐',p:'med',cpu:'8%',cpuN:8,ram:'900 MB',st:'Normal'},
      {n:'Slack',f:'💬',p:'med',cpu:'5%',cpuN:5,ram:'290 MB',st:'Normal'},
      {n:'Figma',f:'🎨',p:'med',cpu:'10%',cpuN:10,ram:'680 MB',st:'Normal'},
      {n:'Terminal',f:'🖥️',p:'low',cpu:'2%',cpuN:2,ram:'90 MB',st:'Throttled'},
    ],
    preds:['No critical spikes predicted','Figma may open heavy design file','Slack notification burst possible'],
    predPs:['12%','44%','38%'],
    stats:{cpu:32,ram:55,gpu:14,tmp:57}},
};

const EXTRA_TABS = [
  {key:'figma',   label:'Figma',   favicon:'🎨', url:'figma.com'},
  {key:'gmail',   label:'Gmail',   favicon:'📧', url:'gmail.com'},
  {key:'spotify', label:'Spotify', favicon:'🎵', url:'spotify.com'},
  {key:'twitter', label:'Twitter', favicon:'🐦', url:'twitter.com'},
  {key:'github',  label:'GitHub',  favicon:'🐙', url:'github.com'},
  {key:'netflix', label:'Netflix', favicon:'🎬', url:'netflix.com'},
];

let tabs = [
  {key:'chatgpt', id:1},
  {key:'youtube', id:2},
  {key:'zoom',    id:3},
  {key:'vscode',  id:4},
  {key:'valorant',id:5},
  {key:'notion',  id:6},
];
let activeTabId = 1;
let apOn = false;
let zlOn = false;
let apCountdown = 5;
let apTimer = null;
let tickerTimer = null;
let tickerIdx = 0;
let statsTimer = null;
let nextTabId = 7;
let extraIdx = 0;
let backendSnapshot = null;
let optimizationInFlight = false;
let workloadProfile = {priority_apps:[], notes:'', enabled:false, effective_intent:'Browsing'};
let controlState = {zero_lag_enabled:false, focus_mode_enabled:false, live_apply:true, capabilities:{}};
const API_BASE = window.location.origin || 'http://127.0.0.1:5050';

const intentColors = {Browsing:'#00f5c4',Coding:'#7c5cfc',Meeting:'#ffb74c',Gaming:'#ff6b6b',Media:'#378ADD',Productivity:'#5DCAA5'};

function showScreen(el){
  if(!el) return;
  el.classList.remove('hidden');
  el.classList.remove('fade-out');
  requestAnimationFrame(()=>el.classList.add('fade-in'));
}

function hideScreen(el){
  if(!el) return;
  el.classList.remove('fade-in');
  el.classList.add('fade-out');
  setTimeout(()=>{
    el.classList.add('hidden');
    el.classList.remove('fade-out');
  }, 450);
}

function showLoading(){
  const loading = document.getElementById('loading-screen');
  const welcome = document.getElementById('welcome-screen');
  const main = document.getElementById('main-app');
  showScreen(loading);
  hideScreen(welcome);
  hideScreen(main);

  const progressSpan = document.querySelector('.progress-ring span');
  const progressFill = document.querySelector('.progress-fill');
  let progress = 0;
  let step = 0;
  
  // Smooth progress sequence: 0, 15, 30, 45, 60, 75, 90, 98
  const progressSteps = [0, 15, 30, 45, 60, 75, 90, 98];
  const timings = [0, 250, 500, 800, 1100, 1400, 1700, 2100];
  
  if(progressSpan) progressSpan.textContent = '0%';
  if(progressFill) progressFill.style.width = '0%';

  const loaderTimer = setInterval(()=>{
    if(step < progressSteps.length){
      progress = progressSteps[step];
      if(progressSpan) progressSpan.textContent = `${progress}%`;
      if(progressFill) progressFill.style.width = `${progress}%`;
      step++;
    }else{
      clearInterval(loaderTimer);
    }
  }, 250);

  setTimeout(()=>{
    clearInterval(loaderTimer);
    progress = 100;
    if(progressSpan) progressSpan.textContent = '100%';
    if(progressFill) progressFill.style.width = '100%';
    hideScreen(loading);
    setTimeout(()=> showScreen(welcome), 520);
  }, 2400);
}

function goToLogin(){
  const welcome = document.getElementById('welcome-screen');
  const login = document.getElementById('login-screen');
  hideScreen(welcome);
  setTimeout(()=>showScreen(login), 520);
}

function goBackToWelcome(){
  const login = document.getElementById('login-screen');
  const welcome = document.getElementById('welcome-screen');
  hideScreen(login);
  setTimeout(()=>showScreen(welcome), 520);
}

function handleLogin(event){
  event.preventDefault();
  const user = document.getElementById('login-user').value.trim();
  const pass = document.getElementById('login-pass').value;
  const remember = document.getElementById('login-remember').checked;
  const errorEl = document.getElementById('login-error');
  
  // Simple validation - in production use proper backend authentication
  if(!user || !pass){
    errorEl.textContent = '⚠ Please fill in all fields';
    errorEl.classList.add('show');
    return;
  }
  
  if(pass.length < 6){
    errorEl.textContent = '⚠ Password must be at least 6 characters';
    errorEl.classList.add('show');
    return;
  }
  
  // Store remember-me preference
  if(remember){
    localStorage.setItem('neurosched_user', user);
  }else{
    localStorage.removeItem('neurosched_user');
  }
  
  // Proceed to dashboard
  errorEl.classList.remove('show');
  startExperience();
}

function startExperience(){
  const login = document.getElementById('login-screen');
  const main = document.getElementById('main-app');
  hideScreen(login);
  setTimeout(()=>{
    showScreen(main);
    initDashboard();
  }, 520);
}

function initLoginForm(){
  const savedUser = localStorage.getItem('neurosched_user');
  if(savedUser){
    document.getElementById('login-user').value = savedUser;
    document.getElementById('login-pass').focus();
  }
}

const premiumPlans = [
  {
    name:'Starter',
    badge:'Basic',
    price:'Free',
    period:'forever',
    desc:'Perfect for personal use',
    features:['5 monitored apps','Basic analytics','Community support','Core optimization'],
    featured:false
  },
  {
    name:'Pro',
    badge:'POPULAR',
    badgeStyle:'hot',
    price:'₹799',
    period:'/month',
    desc:'For power users & professionals',
    features:['Unlimited apps','Advanced AI analytics','Priority support','Advanced optimization','Custom profiles','Export reports'],
    featured:true
  },
  {
    name:'Enterprise',
    badge:'Business',
    price:'₹3,499',
    period:'/month',
    desc:'For teams & organizations',
    features:['Unlimited everything','Team management','API access','Dedicated support','White-label option','SLA guarantee'],
    featured:false
  },
  {
    name:'Lifetime',
    badge:'One-time',
    price:'₹14,999',
    period:'one-time',
    desc:'Permanent access with all features',
    features:['All Pro features','Lifetime updates','Priority support','No subscription required','Family sharing (5 users)'],
    featured:false
  }
];

function renderOffers(){
  const container = document.getElementById('subscription-offers');
  if(!container) return;
  container.innerHTML = premiumPlans.map((plan)=>{
    return `
      <div class="offer-card${plan.featured ? ' featured' : ''}" onclick="selectPlan('${plan.name}')">
        <div class="offer-badge${plan.badgeStyle ? ' '+plan.badgeStyle : ''}">${plan.badge}</div>
        <div class="offer-name">${plan.name}</div>
        <div class="offer-desc">${plan.desc}</div>
        <div class="offer-features">
          ${plan.features.map(f=>`<div class="offer-feature">${f}</div>`).join('')}
        </div>
        <div class="offer-price">
          <span class="amount">${plan.price}</span>
          <span class="period">${plan.period}</span>
        </div>
        <button class="offer-cta">${plan.featured ? 'Subscribe Now' : plan.name === 'Starter' ? 'Start Free' : 'Subscribe'}</button>
      </div>
    `;
  }).join('');
}

function openSubscriptionPage(){
  renderOffers();
  const main = document.getElementById('main-app');
  const sub = document.getElementById('subscription-screen');
  hideScreen(main);
  setTimeout(()=> showScreen(sub), 520);
}

function closeSubscriptionPage(){
  const sub = document.getElementById('subscription-screen');
  const main = document.getElementById('main-app');
  hideScreen(sub);
  setTimeout(()=> showScreen(main), 520);
}

function dismissPremiumBanner(){
  const banner = document.getElementById('premium-banner');
  banner.style.display = 'none';
  localStorage.setItem('neurosched_premium_dismissed', '1');
}

function selectPlan(planName){
  alert(`✓ Selected: ${planName} plan\n\nIn production, this would process the payment.`);
}

function initPremiumOffers(){
  const dismissed = localStorage.getItem('neurosched_premium_dismissed') === '1';
  if(dismissed){
    document.getElementById('premium-banner').style.display = 'none';
  }
  renderOffers();
}

function initDashboard(){
  renderTabBar();
  fullUpdate(false);
  renderWorkloadProfile(workloadProfile);
  startTicker();
  loadWorkloadProfile();
  loadControls();
  initPremiumOffers();
}


function setAutoPilotState(on){
  apOn = !!on;
  const btn = document.getElementById('ap-btn');
  const pill = document.getElementById('ap-pill');
  const dot = document.getElementById('ap-dot');
  const strip = document.getElementById('ap-strip');
  btn.textContent = apOn ? '🤖 AutoPilot ON' : '⏸ AutoPilot OFF';
  btn.className = 'ctrl-btn ' + (apOn ? 'c-primary' : 'c-primary off');
  document.getElementById('ap-sub').textContent = apOn ? 'Dynamically adjusting priorities' : 'All apps at equal priority';
  pill.className = 'pill ' + (apOn ? 'pill-on' : 'pill-off');
  dot.className = 'dot ' + (apOn ? 'dot-on' : 'dot-off');
  document.getElementById('ap-pill-txt').textContent = apOn ? 'AutoPilot active' : 'AutoPilot off';
  strip.className = 'ap-strip' + (apOn ? '' : ' hidden');
  if(apOn){
    startAPLoop();
    startTicker();
  } else {
    stopAPLoop();
    stopTicker();
    backendSnapshot = null;
  }
}

function getActiveData(){
  const tab = tabs.find(t=>t.id===activeTabId);
  return tab ? TABS_DB[tab.key] : null;
}

function renderTabBar(){
  const bar = document.getElementById('tabbar');
  bar.innerHTML = tabs.map(t=>{
    const d = TABS_DB[t.key];
    const isActive = t.id===activeTabId;
    return `<div class="tab-btn${isActive?' active-tab':''}" id="tab-btn-${t.id}" onclick="switchTab(${t.id})">
      <div class="tab-favicon">${d.favicon}</div>
      <span>${d.label}</span>
      ${tabs.length>1?`<span class="tab-close" onclick="closeTab(event,${t.id})">✕</span>`:''}
    </div>`;
  }).join('') + `<button class="add-tab-btn" onclick="addRandomTab()" title="Open new tab">＋</button>`;
  document.getElementById('tab-count-pill').textContent = tabs.length+' demo tabs monitored';
  document.getElementById('tab-section-label').textContent = 'Demo tabs while backend loads';
}

function renderIntentBars(data){
  const list = document.getElementById('intent-list');
  const intents = data.intents;
  list.innerHTML = Object.entries(intents).map(([k,v])=>{
    const col = intentColors[k]||'#888';
    return `<div class="intent-row">
      <div class="intent-label">${k}</div>
      <div class="intent-track"><div class="intent-fill" style="width:${v}%;background:${col}"></div></div>
      <div class="intent-pct" style="color:${col}">${v}%</div>
    </div>`;
  }).join('');
}

function renderPredictions(data){
  document.getElementById('pred-list').innerHTML = data.preds.map((p,i)=>`
    <div class="pred-row">
      <div class="pred-arrow">→</div>
      <div class="pred-txt">${p}</div>
      <div class="pred-prob">${data.predPs[i]}</div>
    </div>`).join('');
}

const TICKER_POOLS = {
  chatgpt:['🔼 Chrome renderer → HIGH','🔽 Background tabs throttled','🔮 AI response RAM pre-reserved','🔽 Spotify CPU capped 3%','🔼 ChatGPT tab protected'],
  youtube:['🔼 GPU decode → HIGH','🔽 Idle tabs suspended','🔮 Buffer pre-fetched for 4K','🔼 Audio thread protected','🔽 CPU tabs throttled'],
  zoom:   ['🔼 Zoom audio thread → HIGH','🔽 OneDrive sync paused','🔮 Screen-share VRAM buffered','🔒 Zoom bandwidth locked','🔽 Non-call tabs suspended'],
  vscode: ['🔼 Node.js build cores reserved','🔽 Teams throttled to 5%','🔮 Compile spike pre-prepared','🔼 LSP thread boosted','🔽 Chrome pinned LOW'],
  valorant:['🔼 Valorant CPU → DEDICATED','🔽 All background tabs → SUSPEND','🔮 Map-load frame spike ready','🔼 GPU render → 100% alloc','🔽 Chrome CPU → 3% cap'],
  notion: ['⚖️ Balanced distribution active','🔽 Terminal throttled gently','🔮 No spikes predicted','📊 Monitoring for load changes','⚖️ Figma RAM pre-warmed'],
};

function getTickerPool(){
  const tab = tabs.find(t=>t.id===activeTabId);
  return tab ? (TICKER_POOLS[tab.key]||TICKER_POOLS.notion) : TICKER_POOLS.notion;
}

function startTicker(){
  if(tickerTimer) clearInterval(tickerTimer);
  if(backendSnapshot) return;
  tickerIdx=0;
  const pool = getTickerPool();
  document.getElementById('ticker-line').textContent = '↻ '+pool[0];
  tickerTimer = setInterval(()=>{
    if(backendSnapshot) return;
    tickerIdx = (tickerIdx+1)%pool.length;
    document.getElementById('ticker-line').textContent = '↻ '+getTickerPool()[tickerIdx];
  },2800);
}

function stopTicker(){
  if(tickerTimer) clearInterval(tickerTimer);
  document.getElementById('ticker-line').textContent = '⏸ AutoPilot paused — manual control';
}

function renderAppTable(data, animate){
  const apps = apOn ? data.apps : data.apps.map(a=>({...a,p:'med',st:'Manual'}));
  document.getElementById('app-tbody').innerHTML = apps.map(a=>{
    const p = a.p; const st = apOn?a.st:'Manual';
    const flash = animate ? (p==='high'?' pop':p==='low'?' dim':'') : '';
    const stCls = st==='Boosted'?'s-boost':st==='Protected'?'s-prot':st==='Throttled'||st==='Suspended'?'s-thro':'s-norm';
    const cpuCls = st==='Boosted'?'cpu-boost':st==='Throttled'||st==='Suspended'?'cpu-thro':'';
    const apTag = apOn?'<span class="ap-tag show">🤖</span>':'';
    return `<tr class="${flash}">
      <td><div class="app-name-cell"><div class="app-favicon">${a.f}</div>${a.n}${apTag}</div></td>
      <td><span class="priority-pill ${p==='high'?'p-high':p==='med'?'p-med':'p-low'}">${p==='high'?'High':p==='med'?'Medium':'Low'}</span></td>
      <td class="cpu-txt ${cpuCls}">${apOn?a.cpu:'—'}</td>
      <td class="cpu-txt">${a.ram}</td>
      <td style="text-align:right"><span class="${stCls} status-txt">${apOn?st:'—'}</span></td>
    </tr>`;
  }).join('');
}

function escapeHtml(value){
  return String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
}

function renderBackendTable(snapshot){
  const rows = snapshot.grouped_apps || snapshot.apps || snapshot.processes || [];
  document.getElementById('app-tbody').innerHTML = rows.map((proc)=>{
    const isHigh = proc.focus || proc.level === 'high' || proc.priority === 'High';
    const isLow = proc.level === 'low' || proc.priority === 'Low';
    const priorityText = proc.priority || (isHigh ? 'High' : isLow ? 'Low' : 'Normal');
    const statusText = proc.feature || proc.status || (proc.changed ? 'Updated' : (proc.reason === 'access_denied' ? 'Admin needed' : 'Observed'));
    return `<tr class="${isHigh?'pop':isLow?'dim':''}">
      <td><div class="app-name-cell"><div class="app-favicon">${isHigh?'⚡':isLow?'🌙':'🧩'}</div>${escapeHtml(proc.name)}${proc.process_count?` <span class="ap-tag show">${proc.process_count}p</span>`:''}</div></td>
      <td><span class="priority-pill ${isHigh?'p-high':isLow?'p-low':'p-med'}">${priorityText}</span></td>
      <td class="cpu-txt ${isHigh?'cpu-boost':isLow?'cpu-thro':''}">${escapeHtml(proc.intent || String(proc.pid || '—'))}</td>
      <td class="cpu-txt">${proc.memory_mb} MB</td>
      <td style="text-align:right"><span class="status-txt ${isHigh?'s-boost':proc.reason==='access_denied'?'s-prot':'s-norm'}">${statusText}</span></td>
    </tr>`;
  }).join('');
}

function renderBackendIntent(snapshot){
  const scores = snapshot.scores || {};
  const list = document.getElementById('intent-list');
  const entries = Object.entries(scores);
  if(!entries.length){
    list.innerHTML = '<div class="intent-row"><div class="intent-label">Idle</div><div class="intent-track"><div class="intent-fill" style="width:100%;background:#00f5c4"></div></div><div class="intent-pct" style="color:#00f5c4">100%</div></div>';
    return;
  }
  list.innerHTML = entries.map(([k,v])=>{
    const col = intentColors[k]||'#888';
    return `<div class="intent-row">
      <div class="intent-label">${escapeHtml(k)}</div>
      <div class="intent-track"><div class="intent-fill" style="width:${v}%;background:${col}"></div></div>
      <div class="intent-pct" style="color:${col}">${v}%</div>
    </div>`;
  }).join('');
}

function renderBackendPredictions(snapshot){
  const actions = snapshot.actions || [];
  const top = snapshot.top_processes || [];
  const rows = [];
  if(actions.length){
    rows.push(...actions.slice(0,3).map((action, index)=>({text: action, prob: index===0?'LIVE':'OS'})));
  }else{
    rows.push(...top.slice(0,3).map((proc)=>({text: `${proc.name} using ${proc.cpu_percent}% CPU`, prob: 'OBS'})));
  }
  document.getElementById('pred-list').innerHTML = rows.map((item)=>`
    <div class="pred-row">
      <div class="pred-arrow">→</div>
      <div class="pred-txt">${escapeHtml(item.text)}</div>
      <div class="pred-prob">${item.prob}</div>
    </div>`).join('');
}

function updateBackendStats(snapshot){
  const sys = snapshot.system || {};
  const cpu = Math.round(sys.cpu_total || 0);
  const ram = Math.round(sys.ram_percent || 0);
  const gpu = Math.round(sys.gpu_percent || 0);
  const temp = sys.cpu_temp === 'N/A' ? 0 : Math.round(Number(sys.cpu_temp || 0));
  document.getElementById('sv-cpu').textContent = cpu+'%';
  document.getElementById('sb-cpu').style.width = cpu+'%';
  document.getElementById('sv-ram').textContent = ram+'%';
  document.getElementById('sb-ram').style.width = ram+'%';
  document.getElementById('sv-gpu').textContent = gpu+'%';
  document.getElementById('sb-gpu').style.width = gpu+'%';
  document.getElementById('sv-tmp').textContent = sys.cpu_temp === 'N/A' ? 'N/A' : temp+'°C';
  document.getElementById('sb-tmp').style.width = (sys.cpu_temp === 'N/A' ? 8 : Math.min(temp, 99))+'%';
  renderTrendGraph(sys.history || []);
}

function renderTrendGraph(history){
  const width = 320;
  const height = 88;
  const pad = 6;
  const graphHeight = height - pad * 2;
  const toPoints = (values)=>{
    if(!values.length){
      return `0,${height - pad} ${width},${height - pad}`;
    }
    return values.map((value, index)=>{
      const x = values.length === 1 ? width : (index / (values.length - 1)) * width;
      const y = height - pad - ((Math.max(0, Math.min(100, Number(value) || 0)) / 100) * graphHeight);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(' ');
  };

  const cpu = history.map((item)=>item.cpu_total || 0);
  const ram = history.map((item)=>item.ram_percent || 0);
  const gpu = history.map((item)=>item.gpu_percent || 0);
  document.getElementById('trend-cpu').setAttribute('points', toPoints(cpu));
  document.getElementById('trend-ram').setAttribute('points', toPoints(ram));
  document.getElementById('trend-gpu').setAttribute('points', toPoints(gpu));
  document.getElementById('trend-meta').textContent = history.length
    ? `CPU ${Math.round(cpu[cpu.length - 1] || 0)}% · RAM ${Math.round(ram[ram.length - 1] || 0)}% · GPU ${Math.round(gpu[gpu.length - 1] || 0)}%`
    : 'Waiting for backend trend data';
}

function updateActiveWindow(data){
  document.getElementById('aw-favicon').textContent = data.favicon||'🌐';
  document.getElementById('aw-title').textContent = data.label+' — '+data.url.split('.')[0].charAt(0).toUpperCase()+data.url.split('.')[0].slice(1);
  document.getElementById('aw-sub').textContent = 'Active window · '+data.intent+' intent detected';
  document.getElementById('aw-badge').textContent = data.badge;
  document.getElementById('decision-text').textContent = data.decision;
  document.getElementById('last-action-text').innerHTML = '<strong>'+data.lastAction.split('—')[0].trim()+'</strong>'+(data.lastAction.includes('—')?' — '+data.lastAction.split('—')[1].trim():'');
}

function updateBackendUI(snapshot){
  updateHeroRefresh();
  backendSnapshot = snapshot;
  workloadProfile = snapshot.workload_profile || workloadProfile;
  controlState = snapshot.controls || controlState;
  renderBackendIntent(snapshot);
  renderBackendPredictions(snapshot);
  updateBackendStats(snapshot);
  renderBackendAppBar(snapshot);
  syncControls(snapshot);
  document.getElementById('aw-favicon').textContent = '🖥️';
  document.getElementById('aw-title').textContent = snapshot.active_app || 'Unknown active app';
  document.getElementById('aw-sub').textContent = workloadProfile.enabled && snapshot.detected_intent && snapshot.detected_intent !== snapshot.intent
    ? `${snapshot.platform} · detected ${snapshot.detected_intent} but using custom ${snapshot.intent} priority plan`
    : `${snapshot.platform} · ${snapshot.intent || 'Unknown'} detected · ${snapshot.confidence || 0}% confidence`;
  document.getElementById('aw-badge').textContent = `${String(snapshot.intent || 'REAL').toUpperCase()}\n${snapshot.mode === 'apply' ? 'LIVE' : 'DRY RUN'}`;
  const focusState = controlState.focus_mode_enabled ? ' Focus Mode is active.' : ' Focus Mode is off.';
  document.getElementById('decision-text').textContent = snapshot.requires_admin
    ? 'Real engine is running live. Some actions applied, but elevated privileges are still needed for priority boosts or Linux cgroup limits.'
    : workloadProfile.enabled
      ? `Real engine cycle #${snapshot.cycle || 0} completed. Your saved workload plan is shaping priorities, with ${snapshot.intent || 'Unknown'} used as the active optimization profile.${focusState}`
      : `Real engine cycle #${snapshot.cycle || 0} completed. Intent ${snapshot.intent || 'Unknown'} was detected and matching scheduler rules were applied.${focusState}`;
  const lastAction = (snapshot.actions && snapshot.actions[0]) || `Mode: ${snapshot.mode || 'observe'}`;
  document.getElementById('last-action-text').innerHTML =
    '<strong>'+escapeHtml(snapshot.active_app || 'Unknown')+'</strong> — '+
    escapeHtml(lastAction);
  document.getElementById('ticker-line').textContent =
    '↻ Intent: '+(snapshot.intent || 'Unknown')+' · active app: '+(snapshot.active_app || 'Unknown')+' · app groups: '+(snapshot.grouped_count || snapshot.app_count || snapshot.count || 0);
  document.getElementById('ap-table-note').textContent = 'Real engine data from /optimize · '+(snapshot.dry_run ? 'dry-run mode' : 'live apply mode')+(controlState.focus_mode_enabled ? ' · focus mode active' : '');
  document.getElementById('tab-count-pill').textContent = (snapshot.grouped_count || snapshot.app_count || snapshot.count || 0)+' app groups monitored';
  renderBackendTable(snapshot);
  renderWorkloadProfile(workloadProfile);
  renderVerification(snapshot);
}

function showBackendError(message){
  backendSnapshot = null;
  document.getElementById('ap-table-note').textContent = 'Backend offline — showing demo data until Flask starts';
  document.getElementById('ticker-line').textContent = '⚠ '+message;
  document.getElementById('tab-section-label').textContent = 'Demo tabs while backend is unavailable';
}

function renderBackendAppBar(snapshot){
  const groups = snapshot.grouped_apps || [];
  const active = String(snapshot.active_app || '').toLowerCase();
  const bar = document.getElementById('tabbar');
  document.getElementById('tab-section-label').textContent = 'Observed app groups from the real backend';

  if(!groups.length){
    bar.innerHTML = '<div class="tab-btn active-tab"><div class="tab-favicon">🖥️</div><span>No app groups detected</span></div>';
    return;
  }

  bar.innerHTML = groups.slice(0, 10).map((group)=>{
    const name = String(group.name || 'Unknown');
    const isActive = active.includes(name.toLowerCase()) || group.focus;
    const icon = isActive ? '⚡' : '🧩';
    const status = group.status || (isActive ? 'Active' : 'Observed');
    return `<div class="tab-btn${isActive?' active-tab':''}" title="${escapeHtml(name)}">
      <div class="tab-favicon">${icon}</div>
      <span>${escapeHtml(name)}</span>
      <span class="tab-close" style="cursor:default">${escapeHtml(status)}</span>
    </div>`;
  }).join('');
}

function syncControls(snapshot){
  const controls = snapshot.controls || controlState || {};
  const capabilities = snapshot.capabilities || controls.capabilities || {};
  const zeroLagOn = !!controls.zero_lag_enabled;
  const focusModeOn = !!controls.focus_mode_enabled;
  zlOn = zeroLagOn;
  controlState = {...controlState, ...controls, capabilities};

  const btn = document.getElementById('zl-btn');
  const sub = document.getElementById('zl-sub');
  btn.textContent = zeroLagOn ? '⚡ Zero-Lag ACTIVE' : '⚡ Zero-Lag Mode';
  btn.className = 'ctrl-btn ' + (zeroLagOn ? 'c-danger active-z' : 'c-danger');

  if(capabilities.zero_lag_suspend){
    sub.textContent = zeroLagOn
      ? 'Selected background processes may be suspended during live cycles'
      : 'Can suspend selected background processes during live cycles';
  }else if(capabilities.platform === 'Darwin'){
    sub.textContent = 'Platform limits remain: tab-level control is not available';
  }else{
    sub.textContent = 'Live zero-lag suspend is unavailable on this platform';
  }

  const focusBtn = document.getElementById('focus-btn');
  const focusSub = document.getElementById('focus-sub');
  focusBtn.textContent = focusModeOn ? '🎯 Focus Mode ACTIVE' : '🎯 Focus Mode';
  focusBtn.className = 'ctrl-btn ' + (focusModeOn ? 'c-purple active-focus' : 'c-purple');
  if(capabilities.focus_mode){
    const mac = capabilities.platform === 'Darwin' && capabilities.darwin_taskpolicy;
    focusSub.textContent = focusModeOn
      ? (capabilities.memory_limits || capabilities.cpu_isolation
        ? (mac
          ? 'Foreground boosted. Background throttled with nice + taskpolicy; RAM soft-cap via taskpolicy when root allows.'
          : 'Foreground apps are boosted. Background distractions can also get RAM/CPU caps.')
        : (mac
          ? 'Foreground boosted; background throttled (nice + macOS taskpolicy).'
          : 'Foreground apps are boosted and background distractions are throttled. RAM/CPU caps remain Linux-only.'))
      : (mac
        ? 'Boost active work; macOS uses renice + taskpolicy for real background throttling when privileges allow.'
        : 'Boost active work, throttle distractions, and use Linux-only RAM/CPU caps when available');
  }else{
    focusSub.textContent = 'Focus Mode is unavailable on this platform';
  }

  const liveOn = controls.live_apply !== false && controls.dry_run !== true;
  const liveBtn = document.getElementById('live-btn');
  const liveSub = document.getElementById('live-sub');
  if(liveBtn && liveSub){
    liveBtn.textContent = liveOn ? '🖥️ Live OS ON' : '🖥️ Simulation only';
    liveBtn.className = 'ctrl-btn ' + (liveOn ? 'c-primary' : 'c-neutral');
    liveSub.textContent = liveOn
      ? 'Optimizer changes real process priority & throttling (use sudo / Admin for full effect).'
      : 'Dry-run: no OS calls. Enable to apply real renice / taskpolicy / affinity / cgroups.';
  }
}

async function toggleLiveApply(){
  const liveOn = controlState.live_apply !== false && controlState.dry_run !== true;
  try{
    const res = await fetch(API_BASE + '/controls', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({live_apply: !liveOn})
    });
    const data = await res.json().catch(()=>({}));
    if(res.status === 403 && data.error === 'consent_required'){
      sessionStorage.removeItem('neurosched_consent_dismissed');
      openConsentModal();
      document.getElementById('live-sub').textContent = 'Approve “Allow system optimization” first, then enable live OS apply.';
      return;
    }
    if(!res.ok) throw new Error('Controls update failed with ' + res.status);
    controlState = data;
    syncControls({controls:data, capabilities:data.capabilities || {}});
    syncConsentUi(data);
    if(apOn){
      runOptimization();
    }
  }catch(err){
    document.getElementById('live-sub').textContent = 'Could not toggle live mode — backend unavailable.';
  }
}

function renderWorkloadProfile(profile){
  const normalized = profile || {priority_apps:[], enabled:false, effective_intent:'Browsing'};
  const apps = normalized.priority_apps || [];
  const input = document.getElementById('profile-input');
  const status = document.getElementById('profile-status');
  const chipRow = document.getElementById('profile-chip-row');
  const intentChip = document.getElementById('profile-effective-intent');

  if(document.activeElement !== input){
    input.value = apps.join(', ');
  }

  intentChip.textContent = normalized.enabled
    ? 'Plan intent: ' + (normalized.effective_intent || 'Custom')
    : 'Auto intent';

  if(!apps.length){
    status.textContent = 'No custom priority plan saved. Auto-detected intent rules are active.';
    chipRow.innerHTML = '';
    return;
  }

  status.textContent = 'Saved plan active. Earlier entries get more CPU priority, and the first intent-like entry can override auto detection.';
  chipRow.innerHTML = apps.map((item, index)=>`<div class="profile-chip">#${index + 1} ${escapeHtml(item)}</div>`).join('');
}

function renderVerification(snapshot){
  const verification = snapshot.verification || {};
  const details = snapshot.action_details || [];
  const capabilities = snapshot.capabilities || {};
  const feedback = snapshot.feedback || {};
  const modeEl = document.getElementById('verify-mode');
  const copyEl = document.getElementById('verify-copy');
  const ruleEl = document.getElementById('verify-rule');
  const bodyEl = document.getElementById('verify-tbody');

  document.getElementById('verify-applied').textContent = String(verification.verified_changes || 0);
  document.getElementById('verify-dry-count').textContent = String(verification.dry_run_changes || 0);
  document.getElementById('verify-warn').textContent = String(verification.warnings || 0);

  modeEl.className = 'verify-mode ' + (verification.is_live ? 'verify-live' : 'verify-dry');
  modeEl.textContent = verification.is_live
    ? (verification.proof_ready
      ? (verification.partial_live ? 'Partial live proof' : 'Live apply proof')
      : 'Live apply attempt')
    : 'Dry-run proof';

  copyEl.textContent = verification.is_live
    ? (verification.proof_ready
      ? (verification.partial_live
        ? 'The system is applying real OS changes now. Some rows were applied live, while others still need elevated privileges or platform support.'
        : 'The system is attempting real OS process changes now. Applied rows below prove live priority changes, suspend/resume actions, or Linux cgroup limits.')
      : 'The system is in live mode, but this cycle did not complete any verified OS changes. Check warning rows for permission or platform limits.')
    : 'Detection is live, but this cycle stayed in dry-run. Use admin/root privileges for priority boosts and Linux cgroup limits. Tab-level browser control is not implemented.';

  if(feedback.summary){
    copyEl.textContent += ' ' + feedback.summary;
  }

  ruleEl.textContent = 'Matched rule: ' + (verification.top_rule || 'none yet') + (capabilities.memory_limits ? ' · Linux RAM caps available' : ' · no per-process RAM caps on this platform') + (capabilities.cpu_isolation ? ' · Linux CPU caps available' : ' · no CPU cgroup caps on this platform') + ' · adaptive throttle level ' + String(feedback.adaptive_aggression || 0);

  if(!details.length){
    bodyEl.innerHTML = '<tr><td colspan="5" class="cpu-txt">No priority changes were needed in the last cycle.</td></tr>';
    return;
  }

  bodyEl.innerHTML = details.slice(0, 8).map((item)=>{
    const status = item.status || 'observed';
    const badgeClass = status === 'applied' ? 'vb-live' : status === 'dry_run' ? 'vb-dry' : 'vb-warn';
    const badgeLabel = status === 'applied' ? 'Applied' : status === 'dry_run' ? 'Dry-run' : 'Warning';
    const before = item.from_priority ?? 'n/a';
    const after = item.to_priority ?? (item.target_limit_mb ? `${item.target_limit_mb}MB` : 'n/a');
    const requested = item.requested_level || (item.target_limit_mb ? 'ram limit' : 'rule');
    return `<tr>
      <td>${escapeHtml(item.name || 'unknown')}<div class="ctrl-sub" style="text-align:left;margin-top:4px">pid ${escapeHtml(item.pid || 'n/a')}</div></td>
      <td>${escapeHtml(requested)}</td>
      <td>${escapeHtml(before)}</td>
      <td>${escapeHtml(after)}</td>
      <td><span class="verify-badge ${badgeClass}">${badgeLabel}</span><div class="ctrl-sub" style="text-align:left;margin-top:4px">${escapeHtml(item.reason || item.message || '')}</div></td>
    </tr>`;
  }).join('');
}

async function loadWorkloadProfile(){
  try{
    const res = await fetch(API_BASE + '/profile');
    if(!res.ok) throw new Error('Profile endpoint returned ' + res.status);
    const data = await res.json();
    workloadProfile = data;
    renderWorkloadProfile(data);
  }catch(err){
    document.getElementById('profile-status').textContent = 'Priority planner will appear when the backend is available.';
  }
}

function syncConsentUi(ctrl){
  const pill = document.getElementById('consent-pill');
  const sub = document.getElementById('perm-sub');
  if(!pill) return;
  const skip = !!ctrl.skip_consent_env_active;
  const stale = !!ctrl.consent_stale;
  const ok = !!ctrl.optimization_consent && !stale;
  const required = !!ctrl.consent_required;
  if(skip){
    pill.classList.add('hidden');
    if(sub) sub.textContent = 'NEUROSCHED_SKIP_CONSENT is on — automation mode (not for end users).';
    return;
  }
  if(!required){
    pill.classList.add('hidden');
    if(sub) sub.textContent = 'Consent checks disabled in this build.';
    return;
  }
  if(stale){
    sessionStorage.removeItem('neurosched_consent_dismissed');
  }
  if(!ok){
    pill.classList.remove('hidden');
    document.getElementById('consent-pill-txt').textContent = stale ? 'Consent outdated · review' : 'Consent required · review';
    pill.onclick = ()=> openConsentModal();
    if(sub) sub.textContent = 'Approve once before enabling live OS apply, or revoke access anytime.';
    const dismissed = sessionStorage.getItem('neurosched_consent_dismissed') === '1';
    if(!dismissed && (stale || !ctrl.optimization_consent)){
      openConsentModal();
    }
  }else{
    pill.classList.remove('hidden');
    document.getElementById('consent-pill-txt').textContent = 'Optimization approved ✓';
    pill.onclick = ()=> openConsentModal();
    if(sub) sub.textContent = 'Tap to re-read risks or revoke optimization consent.';
  }
}

async function openConsentModal(){
  const modal = document.getElementById('consent-modal');
  modal.classList.add('show');
  modal.setAttribute('aria-hidden','false');
  try{
    const r = await fetch(API_BASE + '/permissions');
    const p = await r.json();
    document.getElementById('consent-risk-text').textContent = p.risk_summary || 'No risk summary returned.';
    const t = p.distribution_trust || {};
    document.getElementById('consent-trust-note').textContent = [t.code_signing, t.privilege_escalation].filter(Boolean).join('\n\n');
  }catch(_){
    document.getElementById('consent-risk-text').textContent = 'Could not load permissions from the backend. Is the server running?';
  }
}

function hideConsentModal(){
  document.getElementById('consent-modal').classList.remove('show');
  document.getElementById('consent-modal').setAttribute('aria-hidden','true');
}

function closeConsentModal(){
  hideConsentModal();
  sessionStorage.setItem('neurosched_consent_dismissed','1');
}

async function submitOptimizationConsent(){
  const ack = document.getElementById('consent-ack').checked;
  if(!ack){
    alert('Please check the box to confirm you understand the risks.');
    return;
  }
  try{
    const res = await fetch(API_BASE + '/permissions', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ optimization_consent: true, acknowledge_risks: true, app_build: 'dashboard' })
    });
    const data = await res.json().catch(()=>({}));
    if(!res.ok){
      alert(data.error || ('Consent save failed: ' + res.status));
      return;
    }
    sessionStorage.removeItem('neurosched_consent_dismissed');
    document.getElementById('consent-ack').checked = false;
    hideConsentModal();
    await loadControls();
  }catch(err){
    alert('Could not save consent — backend offline?');
  }
}

async function revokeOptimizationConsent(){
  if(!confirm('Revoke optimization consent and force simulation mode? Live priority changes will stop.')) return;
  try{
    const res = await fetch(API_BASE + '/permissions', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ revoke: true })
    });
    if(!res.ok) throw new Error(String(res.status));
    sessionStorage.removeItem('neurosched_consent_dismissed');
    await loadControls();
    if(apOn) runOptimization();
  }catch(_){
    alert('Could not revoke consent.');
  }
}

async function loadControls(){
  try{
    const res = await fetch(API_BASE + '/controls');
    if(!res.ok) throw new Error('Controls endpoint returned ' + res.status);
    const data = await res.json();
    controlState = data;
    syncControls({controls:data, capabilities:data.capabilities || {}});
    syncConsentUi(data);
  }catch(err){
    document.getElementById('zl-sub').textContent = 'Backend control state unavailable';
  }
}

async function saveWorkloadProfile(){
  const raw = document.getElementById('profile-input').value || '';
  const priorityApps = raw.split(/[\n,]+/).map(item=>item.trim()).filter(Boolean);

  try{
    const res = await fetch(API_BASE + '/profile', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({priority_apps: priorityApps})
    });
    if(!res.ok) throw new Error('Profile save failed with ' + res.status);
    const data = await res.json();
    workloadProfile = data;
    renderWorkloadProfile(data);
    document.getElementById('profile-status').textContent = priorityApps.length
      ? 'Priority plan saved. The next optimization cycle will use this order.'
      : 'Priority plan cleared. Auto-detected intent rules are active.';
    if(apOn){
      runOptimization();
    }
  }catch(err){
    document.getElementById('profile-status').textContent = 'Could not save the priority plan because the backend is unavailable.';
  }
}

function clearWorkloadProfile(){
  document.getElementById('profile-input').value = '';
  saveWorkloadProfile();
}

function updateStats(data, jitter){
  const j = jitter ? (Math.random()*8-4) : 0;
  const s = data.stats;
  const set = (id,bar,val)=>{
    const v = Math.max(5,Math.min(99,Math.round(val+j)));
    document.getElementById(id).textContent = id.includes('tmp') ? v+'°C' : v+'%';
    document.getElementById(bar).style.width = v+'%';
  };
  set('sv-cpu','sb-cpu',s.cpu);
  set('sv-ram','sb-ram',s.ram);
  set('sv-gpu','sb-gpu',s.gpu);
  set('sv-tmp','sb-tmp',s.tmp);
}

function updateHeroRefresh(){
  const el = document.getElementById('hero-refresh');
  if(el){
    el.textContent = new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit'});
  }
}

function fullUpdate(animate){
  updateHeroRefresh();
  if(backendSnapshot){
    updateBackendUI(backendSnapshot);
    return;
  }
  const data = getActiveData();
  if(!data) return;
  renderIntentBars(data);
  renderPredictions(data);
  updateActiveWindow(data);
  renderAppTable(data, animate);
  updateStats(data, false);
}

function switchTab(id){
  activeTabId = id;
  renderTabBar();
  fullUpdate(apOn);
  if(apOn) startTicker(); else stopTicker();
  resetAPCountdown();
}

function closeTab(e,id){
  e.stopPropagation();
  if(tabs.length<=1) return;
  tabs = tabs.filter(t=>t.id!==id);
  if(activeTabId===id) activeTabId = tabs[0].id;
  renderTabBar();
  fullUpdate(apOn);
}

function addRandomTab(){
  if(backendSnapshot){
    alert('Backend is live. The app bar now shows real observed app groups, so demo tabs are disabled.');
    return;
  }
  const available = EXTRA_TABS.filter(e=>!tabs.find(t=>t.key===e.key));
  if(available.length===0){alert('All available tabs are already open!');return;}
  const pick = available[Math.floor(Math.random()*available.length)];
  if(!TABS_DB[pick.key]){
    TABS_DB[pick.key] = {
      label:pick.label, favicon:pick.favicon, url:pick.url, intent:'Browsing', badge:'BROWSING\nINACTIVE',
      intents:{Browsing:70,Coding:20,Meeting:10,Gaming:5},
      decision:'New tab detected. Monitoring resource usage. Low priority assigned until activity increases.',
      lastAction:'Assigned LOW priority — minimal resource allocation for new tab',
      apps:[
        {n:'Chrome ('+pick.label+')',f:pick.favicon,p:'med',cpu:'8%',cpuN:8,ram:'600 MB',st:'Normal'},
        {n:'Chrome (other)',f:'🌐',p:'low',cpu:'4%',cpuN:4,ram:'900 MB',st:'Throttled'},
        {n:'Background apps',f:'⚙️',p:'low',cpu:'2%',cpuN:2,ram:'300 MB',st:'Throttled'},
        {n:'System services',f:'🖥️',p:'med',cpu:'5%',cpuN:5,ram:'200 MB',st:'Normal'},
        {n:'Antivirus',f:'🛡️',p:'low',cpu:'1%',cpuN:1,ram:'150 MB',st:'Suspended'},
      ],
      preds:['Activity may increase soon','No critical events predicted','RAM stable'],
      predPs:['45%','18%','10%'],
      stats:{cpu:28,ram:52,gpu:12,tmp:56}
    };
  }
  tabs.push({key:pick.key, id:nextTabId++});
  renderTabBar();
}

function resetAPCountdown(){
  apCountdown=3;
  if(document.getElementById('strip-n')) document.getElementById('strip-n').textContent=3;
}

async function runOptimization(){
  if(optimizationInFlight) return;
  optimizationInFlight = true;
  try{
    const res = await fetch(API_BASE + '/optimize');
    if(!res.ok) throw new Error('Optimize endpoint returned '+res.status);
    const data = await res.json();
    console.log('Active App:', data.active_app);
    updateBackendUI(data);
  }catch(err){
    showBackendError('Waiting for backend at ' + API_BASE);
    fullUpdate(false);
  }finally{
    optimizationInFlight = false;
  }
}

function startAPLoop(){
  if(apTimer) clearInterval(apTimer);
  apCountdown=3;
  apTimer = setInterval(()=>{
    apCountdown--;
    const el = document.getElementById('strip-n');
    if(el) el.textContent=apCountdown;
    if(apCountdown<=0){
      apCountdown=3;
      if(apOn){
        runOptimization();
      }else{
        fullUpdate(true);
      }
    }
  },1000);
}

function stopAPLoop(){
  if(apTimer) clearInterval(apTimer);
  apTimer=null;
}

function toggleAP(){
  setAutoPilotState(!apOn);
  if(apOn){
    runOptimization();
  }
  fullUpdate(apOn);
}

async function toggleZL(){
  const nextState = !zlOn;
  try{
    const res = await fetch(API_BASE + '/controls', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({zero_lag_enabled: nextState})
    });
    if(!res.ok) throw new Error('Controls update failed with ' + res.status);
    const data = await res.json();
    controlState = data;
    syncControls({controls:data, capabilities:data.capabilities || {}});
    if(apOn){
      runOptimization();
    }
  }catch(err){
    document.getElementById('zl-sub').textContent = 'Could not update zero-lag mode because the backend is unavailable.';
  }
}

async function toggleFocusMode(){
  const nextState = !controlState.focus_mode_enabled;
  try{
    const res = await fetch(API_BASE + '/controls', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({focus_mode_enabled: nextState})
    });
    if(!res.ok) throw new Error('Controls update failed with ' + res.status);
    const data = await res.json();
    controlState = data;
    syncControls({controls:data, capabilities:data.capabilities || {}});
    if(apOn){
      runOptimization();
    }
  }catch(err){
    document.getElementById('focus-sub').textContent = 'Could not update Focus Mode because the backend is unavailable.';
  }
}

function showPrivacy(){
  alert('Privacy Report\n\n✓ No cloud processing\n✓ No personal files/messages accessed\n✓ Data collected: tab titles + CPU/RAM usage only\n✓ All data is temporary — auto-deleted after session\n✓ ML inference runs 100% on-device\n✓ Disable at any time');
}

function animateLoadingProgress(){
  const statuses = [
    'Calibrating Systems',
    'Scanning Active Windows',
    'Analyzing User Intent',
    'Loading Dashboard'
  ];
  const tips = [
    'Detecting active applications and user behavior patterns...',
    'Mapping CPU and memory allocation priorities...',
    'Analyzing gaming, coding, and browsing patterns...',
    'Preparing AI-powered optimization engine...'
  ];
  let stage = 0;
  const progressFill = document.querySelector('.progress-fill');
  const progressSpan = document.querySelector('.progress-ring span');
  
  const updateProgress = (percent)=>{
    if(progressFill) progressFill.style.width = percent + '%';
    if(progressSpan) progressSpan.textContent = percent + '%';
  };
  
  const loadingInterval = setInterval(()=>{
    if(stage<statuses.length){
      const statusEl = document.getElementById('status-text');
      const tipsEl = document.getElementById('tips-text');
      if(statusEl) statusEl.textContent = statuses[stage];
      if(tipsEl) tipsEl.textContent = tips[stage];
      for(let i=1;i<=4;i++){
        const dot = document.getElementById('dot-'+i);
        if(dot) dot.classList.toggle('active', i<=stage+1);
      }
      const progressPercent = Math.round((stage+1)*24);
      updateProgress(progressPercent);
      stage++;
    }else{
      clearInterval(loadingInterval);
    }
  }, 600);
}

setInterval(()=>{
  if(backendSnapshot) return;
  const d=getActiveData();
  if(d) updateStats(d,true);
},1800);

showLoading();
setTimeout(animateLoadingProgress, 300);
setTimeout(initLoginForm, 500);
