"""Self-contained HTML templates for the AI Job Agent password gate and dashboard."""

from html import escape


def render_login_html(error_msg: str = "") -> str:
    err = (
        f'<div style="background:#fee2e2;color:#991b1b;padding:10px 12px;border-radius:8px;'
        f'font-size:13px;margin-bottom:14px;">{escape(error_msg)}</div>'
        if error_msg
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI Engineer Job Agent — Sign In</title>
<style>
  body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
       background:#0f172a;font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;}}
  .card{{width:100%;max-width:380px;background:#fff;border-radius:14px;padding:28px;
         box-shadow:0 20px 50px rgba(0,0,0,0.35);}}
  h1{{margin:0 0 6px;font-size:20px;color:#0f172a;}}
  p{{margin:0 0 18px;font-size:13px;color:#64748b;}}
  input{{width:100%;box-sizing:border-box;padding:11px 12px;border:1px solid #cbd5e1;
         border-radius:8px;font-size:14px;margin-bottom:14px;}}
  button{{width:100%;padding:11px;border:0;border-radius:8px;background:#2563eb;color:#fff;
          font-size:14px;font-weight:600;cursor:pointer;}}
  button:hover{{background:#1d4ed8;}}
</style>
</head>
<body>
  <form class="card" method="post" action="/login">
    <h1>AI Engineer Job Agent</h1>
    <p>Enter your dashboard password to view daily jobs and customize digest timing.</p>
    {err}
    <input type="password" name="password" placeholder="Dashboard password" required autofocus>
    <button type="submit">Unlock Dashboard</button>
  </form>
</body>
</html>"""


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI Engineer Job Agent — Control Center</title>
<style>
  :root{--bg:#f1f5f9;--card:#ffffff;--ink:#0f172a;--muted:#64748b;--line:#e2e8f0;
        --green:#16a34a;--blue:#2563eb;--indigo:#4f46e5;--amber:#d97706;}
  *{box-sizing:border-box;}
  body{margin:0;background:var(--bg);color:var(--ink);
       font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;}
  .topbar{background:#0f172a;color:#fff;padding:14px 22px;display:flex;flex-wrap:wrap;
          align-items:center;justify-content:space-between;gap:12px;}
  .brand{font-size:18px;font-weight:700;}
  .sub{font-size:12px;color:#94a3b8;margin-top:2px;}
  .actions{display:flex;flex-wrap:wrap;gap:8px;align-items:center;}
  button,a.btn{border:0;border-radius:8px;padding:8px 14px;font-size:13px;font-weight:600;
               cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:6px;}
  .btn-primary{background:#2563eb;color:#fff;} .btn-primary:hover{background:#1d4ed8;}
  .btn-green{background:#16a34a;color:#fff;} .btn-green:hover{background:#15803d;}
  .btn-ghost{background:#1e293b;color:#e2e8f0;border:1px solid #334155;}
  .btn-light{background:#f8fafc;color:#0f172a;border:1px solid var(--line);}
  .wrap{max-width:1120px;margin:20px auto;padding:0 16px 48px;}
  .health-row{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px;}
  .pill{padding:4px 10px;border-radius:999px;font-size:12px;font-weight:600;background:#e2e8f0;color:#334155;}
  .pill.ok{background:#dcfce7;color:#166534;} .pill.warn{background:#fef3c7;color:#92400e;}
  .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px;margin-bottom:18px;}
  .kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;}
  .kpi .num{font-size:24px;font-weight:800;}
  .kpi .lbl{font-size:11px;color:var(--muted);font-weight:700;text-transform:uppercase;margin-top:4px;}
  .toolbar{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;margin-bottom:14px;}
  .tabs{display:flex;flex-wrap:wrap;gap:6px;}
  .tab{padding:8px 14px;border-radius:8px;background:#e2e8f0;color:#334155;
       font-size:13px;font-weight:600;border:0;cursor:pointer;}
  .tab.active{background:#0f172a;color:#fff;}
  select,input[type=text],input[type=number],input[type=time],input[type=email],textarea{
    padding:8px 10px;border:1px solid #cbd5e1;border-radius:8px;font-size:13px;font-family:inherit;background:#fff;
  }
  .card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:12px;}
  .badge{display:inline-block;padding:3px 9px;border-radius:999px;font-size:12px;font-weight:700;}
  .b-high{background:#dcfce7;color:#166534;} .b-mid{background:#dbeafe;color:#1e40af;}
  .b-low{background:#f1f5f9;color:#475569;}
  .blurb{background:#f8fafc;border-left:3px solid #2563eb;padding:10px 12px;
         border-radius:4px;margin:10px 0;font-size:13px;}
  .settings-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px;}
  .field label{display:block;font-size:12px;font-weight:700;color:#334155;margin-bottom:5px;}
  .field input:not([type=checkbox]),.field select,.field textarea{width:100%;}
  .check-row{display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600;margin:8px 0;}
  .toast{position:fixed;bottom:18px;right:18px;background:#0f172a;color:#fff;padding:10px 16px;
         border-radius:10px;font-size:13px;display:none;z-index:50;box-shadow:0 10px 25px rgba(0,0,0,.25);}
  pre.draft-preview{white-space:pre-wrap;background:#f8fafc;padding:10px;
                    border-radius:8px;border:1px solid var(--line);font-size:12px;}
</style>
</head>
<body>
<div class="topbar">
  <div>
    <div class="brand">AI Engineer Job Agent</div>
    <div class="sub" id="clockLine">Loading status...</div>
  </div>
  <div class="actions">
    <select id="runModeSelect" title="Window">
      <option value="24h">Rolling 24h</option>
      <option value="ist_day">Strict IST Today</option>
    </select>
    <label style="font-size:12px;display:flex;align-items:center;gap:4px;color:#cbd5e1;">
      <input type="checkbox" id="dryRunCheck"> Dry Run
    </label>
    <button class="btn-primary" id="runNowBtn" onclick="triggerRun()">Run Now</button>
    <button class="btn-green" id="resendBtn" onclick="resendDigest()">Resend Digest Email</button>
    <form method="post" action="/logout" style="margin:0;">
      <button class="btn-ghost" type="submit">Logout</button>
    </form>
  </div>
</div>

<div class="wrap">
  <div class="health-row" id="healthRow"></div>
  <div id="runAlert" style="display:none;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;
    padding:10px 14px;border-radius:10px;font-size:13px;margin-bottom:14px;"></div>

  <div class="kpis" id="kpiRow"></div>

  <div class="toolbar">
    <div class="tabs">
      <button class="tab active" data-tab="draft" onclick="switchTab('draft')">Gmail Drafts</button>
      <button class="tab" data-tab="post_link" onclick="switchTab('post_link')">Google Forms &amp; Links</button>
      <button class="tab" data-tab="ats_link" onclick="switchTab('ats_link')">ATS Startups</button>
      <button class="tab" data-tab="skipped" onclick="switchTab('skipped')">Skipped</button>
      <button class="tab" data-tab="digest" onclick="switchTab('digest')">Email Preview</button>
      <button class="tab" data-tab="settings" onclick="switchTab('settings')">Customize &amp; Schedule</button>
    </div>
    <div>
      <select id="runSelect" onchange="loadDashboard(this.value)"></select>
    </div>
  </div>

  <div id="mainContent">Loading dashboard...</div>
</div>
<div class="toast" id="toast"></div>

<script>
let STATE = null;
let ACTIVE_TAB = 'draft';

function showToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.style.display = 'block';
  setTimeout(() => { el.style.display = 'none'; }, 3500);
}

function el(tag, attrs, text) {
  const node = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (k === 'class') node.className = v;
      else if (k === 'style') node.setAttribute('style', v);
      else node.setAttribute(k, v);
    }
  }
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function switchTab(tab) {
  ACTIVE_TAB = tab;
  document.querySelectorAll('.tab').forEach(b => {
    b.classList.toggle('active', b.dataset.tab === tab);
  });
  renderContent();
}

async function loadDashboard(runId) {
  const url = runId ? `/api/dashboard?run_id=${encodeURIComponent(runId)}` : '/api/dashboard';
  const res = await fetch(url);
  if (res.status === 401) { window.location.href = '/login'; return; }
  STATE = await res.json();
  renderHeaderAndKpis();
  renderContent();
}

function renderHeaderAndKpis() {
  const s = STATE.settings;
  document.getElementById('clockLine').textContent =
    `IST Now: ${STATE.now_ist} | Auto-Run: ${s.schedule_enabled ? s.schedule_time_ist + ' IST (1x/day)' : 'Paused'}`;
  document.getElementById('runModeSelect').value = s.today_mode || '24h';

  const hr = document.getElementById('healthRow');
  hr.innerHTML = '';
  const checks = [
    ['Postgres Persistent DB', STATE.integrations.postgres],
    ['Gmail OAuth Ready', STATE.integrations.gmail],
    ['Groq LLM Ready', STATE.integrations.groq],
    ['Apify Feed Posts Ready', STATE.integrations.apify],
    ['Resume PDF Ready', STATE.integrations.resume],
  ];
  for (const [label, ok] of checks) {
    hr.appendChild(el('span', {class: `pill ${ok ? 'ok' : 'warn'}`}, `${ok ? 'OK' : 'Missing'}: ${label}`));
  }

  const sel = document.getElementById('runSelect');
  sel.innerHTML = '';
  if (!STATE.runs.length) {
    sel.appendChild(el('option', {value: ''}, 'No runs yet'));
  } else {
    for (const r of STATE.runs) {
      const badge = r.status && r.status !== 'completed' ? ` [${r.status}]` : '';
      const opt = el('option', {value: r.run_id},
        `${r.date_ist} (${r.trigger_kind})${badge} — ${r.stats.drafts||0} drafts, ${r.stats.career_links||0} links`);
      if (STATE.current_run && r.run_id === STATE.current_run.run_id) opt.selected = true;
      sel.appendChild(opt);
    }
  }

  const alertBox = document.getElementById('runAlert');
  const errTxt = STATE.current_run && STATE.current_run.error_text;
  if (errTxt) {
    alertBox.textContent = errTxt;
    alertBox.style.display = 'block';
  } else {
    alertBox.style.display = 'none';
  }

  const st = (STATE.current_run && STATE.current_run.stats) || {};
  const counts = [
    ['Gmail Drafts', st.drafts || 0, '#16a34a'],
    ['Forms & Links', st.post_links || 0, '#2563eb'],
    ['ATS Startups', st.ats_links || 0, '#4f46e5'],
    ['Skipped', st.skipped || 0, '#64748b'],
    ['Scraped Total', st.scraped || 0, '#0f172a'],
    ['Stage-1 Passed', st.prefiltered || 0, '#0f172a'],
  ];
  const kr = document.getElementById('kpiRow');
  kr.innerHTML = '';
  for (const [lbl, num, col] of counts) {
    const k = el('div', {class: 'kpi'});
    k.appendChild(el('div', {class: 'num', style: `color:${col}`}, num));
    k.appendChild(el('div', {class: 'lbl'}, lbl));
    kr.appendChild(k);
  }
}

function copyText(txt) {
  navigator.clipboard.writeText(txt).then(() => showToast('Copied to clipboard!'));
}

function renderItems(category) {
  const wrap = document.getElementById('mainContent');
  wrap.innerHTML = '';
  const items = (STATE.items || []).filter(i => i.category === category);
  if (!items.length) {
    wrap.appendChild(el('div', {class: 'card'}, 'No items in this section for the selected run.'));
    return;
  }
  for (const it of items) {
    const card = el('div', {class: 'card'});
    const top = el('div', {style: 'display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:6px;'});
    const bCls = it.fit_score >= 8 ? 'b-high' : (it.fit_score >= 7 ? 'b-mid' : 'b-low');
    top.appendChild(el('span', {class: `badge ${bCls}`}, `${it.fit_score}/10`));
    top.appendChild(el('span', {class: 'pill'}, it.source));
    if (it.location) top.appendChild(el('span', {style: 'font-size:12px;color:#64748b;'}, it.location));
    if (it.draft_created) top.appendChild(el('span', {class: 'pill ok'}, 'Draft in Gmail'));
    card.appendChild(top);

    card.appendChild(el('div', {style: 'font-size:16px;font-weight:700;margin-bottom:6px;'},
      `${it.title}${it.company ? ' — ' + it.company : ''}`));

    if (it.target_email) {
      card.appendChild(el('div', {style: 'font-size:13px;margin-bottom:4px;'},
        `To: ${it.target_email} | Subject: ${it.draft_subject}`));
    }
    card.appendChild(el('div', {style: 'font-size:13px;color:#334155;'}, `Reason: ${it.reason}`));

    if (it.career_form_blurb && category !== 'draft' && category !== 'skipped') {
      const blurb = el('div', {class: 'blurb'});
      blurb.textContent = `Copy-Paste Answer: ${it.career_form_blurb}`;
      card.appendChild(blurb);
    }
    if (it.draft_body) {
      const pre = el('pre', {class: 'draft-preview'}, it.draft_body);
      card.appendChild(pre);
    }

    const row = el('div', {style: 'display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;'});
    if (it.apply_url) {
      row.appendChild(el('a', {href: it.apply_url, target: '_blank', rel: 'noopener', class: 'btn btn-primary'},
        category === 'post_link' ? 'Open Form / Apply' : 'Open Apply Link'));
    }
    if (it.url && it.url !== it.apply_url) {
      row.appendChild(
        el('a', {href: it.url, target: '_blank', rel: 'noopener', class: 'btn btn-light'}, 'Original Post')
      );
    }
    if (it.career_form_blurb && category !== 'skipped') {
      const cb = el('button', {class: 'btn-light'}, 'Copy Answer');
      cb.onclick = () => copyText(it.career_form_blurb);
      row.appendChild(cb);
    }
    if (it.draft_body) {
      const db = el('button', {class: 'btn-light'}, 'Copy Email Body');
      db.onclick = () => copyText(it.draft_body);
      row.appendChild(db);
    }
    card.appendChild(row);
    wrap.appendChild(card);
  }
}

function esc(v) {
  return String(v == null ? '' : v)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function renderSettings() {
  const s = STATE.settings;
  const bc = s.boards_config || {};
  const wrap = document.getElementById('mainContent');
  wrap.innerHTML = '';
  const card = el('div', {class: 'card'});
  card.innerHTML = `
    <h2 style="margin-top:0;font-size:17px;">Customize Schedule, Filters &amp; Sources</h2>
    <div class="settings-grid">
      <div class="field">
        <label>Daily Auto-Run &amp; Digest Time (IST)</label>
        <input type="time" id="s_time" value="${esc(s.schedule_time_ist)}">
        <div class="check-row">
          <input type="checkbox" id="s_sched_on" ${s.schedule_enabled ? 'checked' : ''}> Enable Daily Scheduled Run
        </div>
        <div class="check-row">
          <input type="checkbox" id="s_send_email" ${s.send_digest_email ? 'checked' : ''}> Email Morning Digest Auto
        </div>
      </div>
      <div class="field">
        <label>Digest Recipient Email</label>
        <input type="email" id="s_recipient" value="${esc(s.digest_recipient || '')}">
        <label style="margin-top:10px;">Freshness Window</label>
        <select id="s_mode">
          <option value="24h" ${s.today_mode === '24h' ? 'selected' : ''}>Rolling 24 Hours (Recommended)</option>
          <option value="ist_day" ${s.today_mode === 'ist_day' ? 'selected' : ''}>Strict IST Calendar Day</option>
        </select>
      </div>
      <div class="field">
        <label>Minimum Fit Score (0–10)</label>
        <input type="number" id="s_score" min="0" max="10" value="${Number(s.min_fit_score)}">
        <label style="margin-top:10px;">Max Required YOE</label>
        <input type="number" id="s_yoe" min="0" max="10" value="${Number(s.max_required_years)}">
      </div>
      <div class="field">
        <label>Apify Max Posts / Query (Free Quota Guard)</label>
        <input type="number" id="s_apify_max" min="1" max="50" value="${Number(s.apify_max_posts)}">
        <label style="margin-top:10px;">Max Gmail Drafts / Run</label>
        <input type="number" id="s_max_drafts" min="1" max="100" value="${Number(s.max_drafts_per_run)}">
      </div>
    </div>
    <div style="margin:14px 0;display:flex;flex-wrap:wrap;gap:18px;">
      <label class="check-row">
        <input type="checkbox" id="s_ats" ${s.enable_free_ats_boards ? 'checked' : ''}> Free ATS Boards
      </label>
      <label class="check-row">
        <input type="checkbox" id="s_rem" ${s.enable_remote_apis ? 'checked' : ''}> Remote APIs
      </label>
      <label class="check-row">
        <input type="checkbox" id="s_li_jobs" ${s.enable_linkedin_public_jobs ? 'checked' : ''}> LinkedIn Public Jobs
      </label>
    </div>
    <div class="settings-grid">
      <div class="field">
        <label>LinkedIn Post Queries (1 per line)</label>
        <textarea id="s_post_q" rows="6">${esc((bc.linkedin_post_queries || []).join('\\n'))}</textarea>
      </div>
      <div class="field">
        <label>Greenhouse Slugs (comma-separated)</label>
        <textarea id="s_gh" rows="3">${esc((bc.greenhouse_boards || []).join(', '))}</textarea>
        <label style="margin-top:8px;">Ashby Slugs (comma-separated)</label>
        <textarea id="s_ash" rows="2">${esc((bc.ashby_boards || []).join(', '))}</textarea>
        <label style="margin-top:8px;">Lever Slugs (comma-separated)</label>
        <input type="text" id="s_lv" value="${esc((bc.lever_boards || []).join(', '))}">
      </div>
    </div>
    <div style="margin-top:16px;">
      <button class="btn-primary" onclick="saveSettings()">Save Settings to Database</button>
    </div>
    <hr style="border:0;border-top:1px solid #e2e8f0;margin:20px 0;">
    <div class="field">
      <label>Resume PDF (Stored in Persistent Database for Gmail Drafts)</label>
      <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
        <input type="file" id="resumeFile" accept="application/pdf,.pdf" style="max-width:320px;">
        <button class="btn-green" onclick="uploadResume()">Upload Resume PDF</button>
      </div>
    </div>
  `;
  wrap.appendChild(card);
}

async function uploadResume() {
  const inp = document.getElementById('resumeFile');
  if (!inp.files || !inp.files[0]) { showToast('Pick a PDF file first.'); return; }
  const file = inp.files[0];
  const reader = new FileReader();
  reader.onload = async () => {
    const b64 = String(reader.result || '').split(',')[1] || '';
    const res = await fetch('/api/upload-resume', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({filename: file.name, content_b64: b64}),
    });
    const data = await res.json();
    if (!res.ok) { showToast(data.detail || 'Resume upload failed'); return; }
    showToast(`Saved ${data.filename} to database!`);
    await loadDashboard();
  };
  reader.readAsDataURL(file);
}

function splitLines(v) { return v.split(/\\r?\\n/).map(s => s.trim()).filter(Boolean); }
function splitCsv(v) { return v.split(',').map(s => s.trim()).filter(Boolean); }

async function saveSettings() {
  const oldBc = (STATE.settings && STATE.settings.boards_config) || {};
  const payload = {
    schedule_time_ist: document.getElementById('s_time').value,
    schedule_enabled: document.getElementById('s_sched_on').checked,
    send_digest_email: document.getElementById('s_send_email').checked,
    digest_recipient: document.getElementById('s_recipient').value.trim(),
    today_mode: document.getElementById('s_mode').value,
    min_fit_score: parseInt(document.getElementById('s_score').value, 10),
    max_required_years: parseInt(document.getElementById('s_yoe').value, 10),
    apify_max_posts: parseInt(document.getElementById('s_apify_max').value, 10),
    max_drafts_per_run: parseInt(document.getElementById('s_max_drafts').value, 10),
    enable_free_ats_boards: document.getElementById('s_ats').checked,
    enable_remote_apis: document.getElementById('s_rem').checked,
    enable_linkedin_public_jobs: document.getElementById('s_li_jobs').checked,
    boards_config: {
      greenhouse_boards: splitCsv(document.getElementById('s_gh').value),
      lever_boards: splitCsv(document.getElementById('s_lv').value),
      ashby_boards: splitCsv(document.getElementById('s_ash').value),
      linkedin_post_queries: splitLines(document.getElementById('s_post_q').value),
      linkedin_job_queries: oldBc.linkedin_job_queries || [],
    }
  };
  const res = await fetch('/api/settings', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload),
  });
  if (!res.ok) { showToast('Error saving settings'); return; }
  showToast('Settings saved!');
  await loadDashboard();
}

async function triggerRun() {
  const btn = document.getElementById('runNowBtn');
  btn.disabled = true;
  const startedAt = Date.now();
  btn.textContent = 'Running... 0s';
  try {
    const res = await fetch('/api/run-now', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        today_mode: document.getElementById('runModeSelect').value,
        dry_run: document.getElementById('dryRunCheck').checked,
      }),
    });
    const data = await res.json();
    if (!res.ok) { showToast(data.detail || 'Run failed'); return; }
    while (true) {
      await new Promise(r => setTimeout(r, 2500));
      const sec = Math.round((Date.now() - startedAt) / 1000);
      btn.textContent = `Running... ${sec}s`;
      const stRes = await fetch('/api/run-status');
      if (!stRes.ok) continue;
      const st = await stRes.json();
      if (!st.running) {
        if (st.last_error) { showToast(`Error: ${st.last_error}`); break; }
        const lr = st.latest_run;
        const stats = (lr && lr.stats) || {};
        showToast(`Done: ${stats.drafts || 0} drafts, ${stats.career_links || 0} links`);
        await loadDashboard(lr ? lr.run_id : undefined);
        break;
      }
    }
  } finally {
    btn.disabled = false; btn.textContent = 'Run Now';
  }
}

async function resendDigest() {
  const runId = document.getElementById('runSelect').value;
  const res = await fetch('/api/resend-digest', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({run_id: runId || null}),
  });
  const data = await res.json();
  if (!res.ok) { showToast(data.detail || 'Could not send digest'); return; }
  showToast(`Digest sent to ${data.recipient}!`);
}

function renderContent() {
  if (!STATE) return;
  if (ACTIVE_TAB === 'settings') { renderSettings(); return; }
  if (ACTIVE_TAB === 'digest') {
    const wrap = document.getElementById('mainContent');
    wrap.innerHTML = '';
    const htmlStr = STATE.current_run && STATE.current_run.digest_html;
    if (!htmlStr) {
      wrap.appendChild(el('div', {class: 'card'}, 'No digest preview saved for this run yet.'));
      return;
    }
    const frame = el('iframe', {
      style: 'width:100%;min-height:700px;border:1px solid #e2e8f0;border-radius:12px;background:#fff;'
    });
    frame.srcdoc = htmlStr;
    wrap.appendChild(frame);
    return;
  }
  renderItems(ACTIVE_TAB);
}

loadDashboard();
</script>
</body>
</html>"""
