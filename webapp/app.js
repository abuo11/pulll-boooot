const tg = window.Telegram && window.Telegram.WebApp;
if (tg) { tg.ready(); tg.expand(); try { tg.setHeaderColor('#08050f'); tg.setBackgroundColor('#08050f'); } catch (e) {} }

const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = n => Number(n || 0).toLocaleString('en-US').replace(/,/g, ' ');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const haptic = t => { try { tg.HapticFeedback.notificationOccurred(t); } catch (e) {} };

const TABS = [['home', '🏠', 'Bosh'], ['tasks', '📋', 'Vazifalar'], ['wheel', '🎰', 'Omad'],
              ['friends', '👥', "Do'stlar"], ['rating', '🏆', 'Reyting'], ['withdraw', '💸', 'Yechish']];
const S = { me: null, tab: 'home' };
let rot = 0, spinning = false, cdTimer;

const LSID = (() => { try { let v = localStorage.getItem('omad_dev'); if (!v) { v = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + Date.now()); localStorage.setItem('omad_dev', v); } return v; } catch (e) { return ''; } })();
const FP = (() => { const s = [screen.width, screen.height, devicePixelRatio, navigator.hardwareConcurrency, navigator.platform, navigator.language, Intl.DateTimeFormat().resolvedOptions().timeZone].join('|'); let h = 5381; for (const c of s) h = ((h << 5) + h + c.charCodeAt(0)) | 0; return String(h >>> 0); })();
async function api(path, method = 'GET', body) {
  const r = await fetch('/api' + path, {
    method, headers: { 'Content-Type': 'application/json', 'X-Init-Data': (tg && tg.initData) || '', 'X-Lsid': LSID, 'X-Fp': FP },
    body: body ? JSON.stringify(body) : undefined
  });
  let j = {}; try { j = await r.json(); } catch (e) {}
  if (r.status === 403 && j.detail && Array.isArray(j.detail.gate)) {
    showGate(j.detail.gate);
    const g = new Error("Avval kanallarga obuna bo'ling"); g.gate = true; throw g;
  }
  if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : "Ma'lumot noto'g'ri yuborildi");
  return j;
}
function toast(msg) {
  const t = $('#toast'); t.textContent = msg; t.classList.add('show');
  clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove('show'), 2600);
}
function showGate(list) {
  clearInterval(cdTimer); $('#nav').style.display = 'none';
  const v = $('#view');
  v.innerHTML = `<h2>📌 Obuna bo'ling</h2><p class="mute" style="margin-top:-6px">Davom etish uchun quyidagi kanallarga obuna bo'ling, so'ng «Tekshirish» ni bosing.</p>` +
    list.map(c => `<div class="card task"><div class="row"><div class="t">${esc(c.title)}</div></div>
      <div class="acts"><button class="btn sm" data-open="${esc(c.url)}">Kanalga o'tish</button></div></div>`).join('') +
    `<button class="btn gold" id="gchk">✅ Tekshirish</button>`;
  v.querySelectorAll('[data-open]').forEach(b => b.onclick = () => openLink(b.dataset.open));
  $('#gchk').onclick = async e => {
    const b = e.currentTarget; b.disabled = true;
    try {
      const r = await api('/gate');
      if (r.missing.length) { haptic('error'); toast("Hali hammasiga obuna bo'lmagansiz"); showGate(r.missing); }
      else { haptic('success'); $('#nav').style.display = ''; go(S.tab); }
    } catch (err) { toast(err.message); b.disabled = false; }
  };
}
async function load() { S.me = await api('/me'); }
function openLink(url) {
  if (tg && /^https:\/\/t\.me\//.test(url)) tg.openTelegramLink(url); else window.open(url, '_blank');
}
function modal(html) {
  const m = $('#modal'); m.innerHTML = `<div class="pop">${html}</div>`; m.hidden = false;
  m.onclick = e => { if (e.target === m || e.target.dataset.close !== undefined) m.hidden = true; };
}

function startCountdown(iso, el) {
  clearInterval(cdTimer);
  const t = new Date(iso).getTime();
  const tick = () => {
    const left = t - Date.now();
    let x = Math.max(0, Math.floor(left / 1000));
    const d = Math.floor(x / 86400); x %= 86400;
    const h = Math.floor(x / 3600); x %= 3600;
    const m = Math.floor(x / 60), sec = x % 60;
    el.textContent = `${d > 0 ? d + ' kun ' : ''}${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`;
    if (left <= 0) { clearInterval(cdTimer); if (S.tab === 'withdraw') go('withdraw'); }
  };
  tick(); cdTimer = setInterval(tick, 1000);
}

function renderNav() {
  $('#nav').innerHTML = TABS.map(([k, ic, lb]) =>
    `<button class="nav-i ${k === S.tab ? 'on' : ''} ${k === 'wheel' ? 'mid' : ''}" data-tab="${k}" aria-label="${lb}"><span>${ic}</span>${lb}</button>`).join('');
  document.querySelectorAll('.nav-i').forEach(b => b.onclick = () => go(b.dataset.tab));
}
async function go(tab) {
  S.tab = tab; clearInterval(cdTimer); renderNav();
  const v = $('#view'); v.innerHTML = '<div class="skeleton"></div><div class="skeleton"></div>';
  try { await load(); v.innerHTML = await VIEWS[tab](); bind(v); } catch (e) { if (e.gate) return; v.innerHTML = `<div class="card empty">${esc(e.message)}<br><br><button class="btn sm" id="retry">Qayta urinish</button></div>`; $('#retry').onclick = () => go(tab); }
  window.scrollTo(0, 0);
}
function bind(v) {
  v.querySelectorAll('[data-go]').forEach(b => b.onclick = () => go(b.dataset.go));
  if (AFTER[S.tab]) AFTER[S.tab](v);
}

const VIEWS = {
  async rating() {
    const r = await api('/rating'), medal = ['🥇', '🥈', '🥉'];
    const list = (a, pz, unit) => a.length ? a.map((x, i) => `<div class="li"><span>${medal[i] || (i + 1) + '.'} ${esc(x.name)}${x.me ? ' 👈' : ''}</span><span style="text-align:right"><b>${unit(x.v)}</b>${pz[i] ? `<br><small class="warn">🎁 ${fmt(pz[i])} so'm</small>` : ''}</span></div>`).join('') : '<div class="empty">Hali ma\'lumot yo\'q 🌙</div>';
    return `<h2>🏆 Oy reytingi</h2><p class="mute" style="margin-top:-6px">Yechish oynasi ochilganda g'oliblarga sovg'a avtomatik balansga tushadi 🎁</p>
      <div class="card"><b>🎰 Eng ko'p yutganlar</b>${list(r.win, r.prizes.win, v => fmt(v) + " so'm")}</div>
      <div class="card"><b>🤝 Eng ko'p do'st taklif qilganlar</b>${list(r.ref, r.prizes.ref, v => v + ' ta')}</div>
      <button class="btn" data-go="balance">💰 Balans va tarix</button>`;
  },
  async home() {
    const m = S.me, u = m.user;
    return `<section class="hero"><div class="hi">Salom, ${esc(u.name)}</div>
      <div class="bal gold-text">${fmt(u.balance)} <small>so'm</small></div>
      <div class="chips"><span>🎟 ${u.spins} ta aylantirish</span><span>👥 ${m.valid_refs}/${m.settings.required_refs} faol do'st</span></div></section>
      <div class="grid">
        <div class="stat"><b>${u.total_spins}</b><span>Aylantirishlar</span></div>
        <div class="stat"><b>${fmt(u.total_won)}</b><span>Jami yutuq, so'm</span></div>
        <div class="stat"><b>${m.tasks_done}/${m.tasks_total}</b><span>Bajarilgan vazifalar</span></div>
        <div class="stat"><b>${m.total_refs}</b><span>Taklif qilinganlar</span></div></div>
      <div class="card"><div class="row"><b>Pul yechish oynasi</b><span class="${m.window.open ? 'pos' : 'warn'}">${m.window.open ? 'ochiq' : 'yopiq'}</span></div>
        <small>Oyiga bir marta: ${m.window.start_text} — ${m.window.end_text}</small></div>
      <button class="btn gold" id="daily" ${m.settings.daily_spins > 0 ? '' : 'hidden'} ${m.settings.daily_available ? '' : 'disabled'}>${m.settings.daily_available ? `Kunlik bonusni olish (+${m.settings.daily_spins})` : 'Kunlik bonus bugun olingan'}</button>
      <div class="card"><b>🎟 Promokod</b><div class="row" style="margin-top:8px;gap:8px"><input id="pcode" placeholder="KOD" autocapitalize="characters"><button class="btn sm gold" id="pbtn">Qo'llash</button></div></div>
      ${m.proof_url ? '<button class="btn" id="proof">🧾 Isbot kanal</button>' : ''}
      <button class="btn" data-go="wheel">G'ildirakni aylantirish</button>
      <button class="btn" data-go="tasks">Vazifalarni bajarish</button>`;
  },
  async tasks() {
    const list = await api('/tasks');
    if (!list.length) return `<h2>Vazifalar</h2><div class="card empty">Hozircha vazifa yo'q. Keyinroq qayta kiring.</div>`;
    return `<h2>Vazifalar</h2><p class="mute" style="margin-top:-6px">Kanalga obuna bo'ling, so'ng «Tekshirish» ni bosing.</p>
      <div class="card" style="border-color:#e0556a"><b>⚠️ Diqqat:</b> vazifa uchun obuna bo'lib, keyin kanaldan chiqib ketsangiz, olingan aylantirishlaringiz uchun jarima olinadi (hisobingiz manfiyga tushishi mumkin).</div>` + list.map(t => `
      <div class="card task"><div class="row"><div class="t">${esc(t.title)}</div><span class="tag">+${t.spins} aylantirish</span></div>
      ${!t.done ? `<div class="mute" style="font-size:12px;margin-top:6px">Chiqib ketsangiz: −${t.penalty} aylantirish</div>` : ''}
      ${t.penalized ? `<div class="warn" style="margin-top:10px">⚠️ Kanaldan chiqdingiz — jarima: −${t.penalty}</div>` : t.done ? '<div class="done" style="margin-top:10px">✓ Bajarildi</div>' :
        `<div class="acts"><button class="btn sm" data-open="${esc(t.url)}">Kanalga o'tish</button>
         <button class="btn sm gold" data-check="${t.id}">Tekshirish</button></div>`}</div>`).join('');
  },
  async wheel() {
    const m = S.me;
    if (!m.rewards.length) return `<h2>Omad g'ildiragi</h2><div class="card empty">Mukofotlar hali sozlanmagan.</div>`;
    return `<h2 style="text-align:center">Omad g'ildiragi</h2>
      <div class="stage"><div class="pointer"></div><canvas id="wheel" width="640" height="640"></canvas><div class="hub">★</div></div>
      <p class="mute" style="text-align:center;margin:0 0 12px">Qolgan aylantirish: <b id="spinsLeft" class="warn">${m.user.spins}</b></p>
      <button class="btn gold" id="spin" ${m.user.spins < 1 ? 'disabled' : ''}>Aylantirish</button>
      <button class="btn" data-go="tasks">Ko'proq aylantirish olish</button>`;
  },
  async friends() {
    const f = await api('/friends'), pct = Math.min(100, Math.round(f.valid * 100 / Math.max(1, f.required)));
    return `<h2>Do'stlar</h2><div class="card">
      <div class="row"><b>Faol do'stlar</b><b class="warn">${f.valid}/${f.required}</b></div>
      <div class="bar"><i style="width:${pct}%"></i></div>
      <small>Do'st birinchi vazifani bajarsa, faol hisoblanadi. ${f.required} ta faol do'st bo'lganda pul yechish ochiladi.</small>
      <div class="linkbox"><span id="reflink" style="flex:1">${esc(f.link)}</span></div>
      <div class="row"><button class="btn sm" id="copy">Nusxa olish</button><button class="btn sm gold" id="share">Ulashish</button></div></div>
      <div class="card"><b>Taklif qilinganlar (${f.total})</b>
      ${f.list.length ? f.list.map(x => `<div class="li"><span>${esc(x.name)}</span><span class="${x.valid ? 'pos' : 'mute'}">${x.valid ? '✓ faol' : 'kutilmoqda'} · ${x.date}</span></div>`).join('') : '<div class="empty">Hali hech kim yo\'q. Havolani ulashing.</div>'}</div>`;
  },
  async balance() {
    const h = await api('/history'), u = S.me.user;
    const items = [...h.spins.map(x => ({ at: x.at, t: x.amount > 0 ? `Yutuq: ${esc(x.label)}` : 'G\'ildirak: omad chiqmadi', v: x.amount, k: 'pos' })),
      ...h.withdrawals.map(w => ({ at: w.at, t: `Yechish #${w.id} (${statusText(w.status)})`, v: -w.amount, k: 'neg' }))]
      .sort((a, b) => b.at.localeCompare(a.at)).slice(0, 40);
    return `<h2>Balans</h2><section class="hero"><div class="hi">Hisobingizda</div><div class="bal gold-text">${fmt(u.balance)} <small>so'm</small></div>
      <div class="chips"><span>Jami yutuq ${fmt(u.total_won)} so'm</span></div></section>
      <div class="card"><b>Tarix</b>${items.length ? items.map(i => `<div class="li"><span>${i.t}<br><small>${new Date(i.at).toLocaleString('uz-UZ')}</small></span><b class="${i.v > 0 ? 'pos' : i.v < 0 ? 'neg' : 'mute'}">${i.v > 0 ? '+' : ''}${fmt(i.v)}</b></div>`).join('') : '<div class="empty">Hali amallar yo\'q.</div>'}</div>`;
  },
  async withdraw() {
    const m = S.me, st = m.settings, w = m.window, h = await api('/history'), refsOk = m.valid_refs >= st.required_refs;
    const can = refsOk && w.open && !w.used;
    let notice = '';
    if (!w.open) notice = `<div class="lock">🔒 Pul yechish hozir yopiq. U oyiga bir marta ochiladi:<br><b>${w.start_text} — ${w.end_text}</b><br>Ochilishigacha: <b id="cd" class="warn"></b><br><small>Yechib olmaganlar keyingi oynagacha kutadi, balans saqlanadi.</small></div>`;
    else if (w.used) notice = `<div class="lock">✓ Bu oyda so'rov yuborgansiz. Keyingi oynani kuting.</div>`;
    else notice = `<div class="card" style="border-color:var(--ok)">🟢 Yechish oynasi ochiq — <b>${w.end_text}</b> gacha.<br>Yopilishigacha: <b id="cd" class="warn"></b></div>`;
    if (!refsOk) notice += `<div class="lock">🔒 So'rov yuborish uchun <b>${st.required_refs}</b> ta faol do'st kerak. Hozir: <b>${m.valid_refs}</b>.
        <br><button class="btn sm" style="margin-top:10px" data-go="friends">Do'st taklif qilish</button></div>`;
    return `<h2>Pul yechish</h2>${notice}
      <div class="card"><div class="row"><span class="mute">Balans</span><b>${fmt(m.user.balance)} so'm</b></div>
      <div class="row" style="margin-top:6px"><span class="mute">Minimal summa</span><b>${fmt(st.min_withdraw)} so'm</b></div>
      <div class="row" style="margin-top:14px"><label for="amt" style="margin:0">Summa (so'm)</label><button class="btn sm" id="all" type="button" ${can ? '' : 'disabled'}>Hammasi</button></div>
      <input id="amt" inputmode="numeric" placeholder="${fmt(st.min_withdraw)}" style="margin-top:6px" ${can ? '' : 'disabled'}>
      <label for="card">Karta raqami</label><input id="card" inputmode="numeric" placeholder="8600 0000 0000 0000" maxlength="19" ${can ? '' : 'disabled'}>
      <button class="btn gold" id="wd" style="margin-top:16px" ${can ? '' : 'disabled'}>So'rov yuborish</button></div>
      <div class="card"><b>So'rovlarim</b>${h.withdrawals.length ? h.withdrawals.map(x => `<div class="li"><span>#${x.id} · ${x.card}<br><small>${new Date(x.at).toLocaleDateString('uz-UZ')}${x.note ? ' · ' + esc(x.note) : ''}</small></span>
        <span style="text-align:right"><b>${fmt(x.amount)}</b><br><small class="${x.status === 'approved' ? 'pos' : x.status === 'rejected' ? 'neg' : 'warn'}">${statusText(x.status)}</small></span></div>`).join('') : '<div class="empty">So\'rovlar yo\'q.</div>'}</div>`;
  }
};
const statusText = s => ({ pending: 'kutilmoqda', approved: 'tasdiqlandi', rejected: 'rad etildi' }[s] || s);

const AFTER = {
  home(v) {
    const pr = $('#proof', v); if (pr) pr.onclick = () => openLink(S.me.proof_url);
    $('#pbtn', v).onclick = async () => { try { const r = await api('/promo', 'POST', { code: $('#pcode', v).value }); haptic('success'); toast(r.kind === 'spins' ? `🎟 +${r.value} aylantirish!` : `💰 +${fmt(r.value)} so'm!`); go('home'); } catch (e) { haptic('error'); toast(e.message); } };
    const b = $('#daily', v); if (!b) return;
    b.onclick = async () => { b.disabled = true; try { const r = await api('/daily', 'POST'); haptic('success'); toast(`+${r.spins} aylantirish qo'shildi`); go('home'); } catch (e) { toast(e.message); } };
  },
  tasks(v) {
    v.querySelectorAll('[data-open]').forEach(b => b.onclick = () => openLink(b.dataset.open));
    v.querySelectorAll('[data-check]').forEach(b => b.onclick = async () => {
      b.disabled = true; b.textContent = 'Tekshirilmoqda…';
      try { const r = await api(`/tasks/${b.dataset.check}/check`, 'POST'); haptic('success'); toast(`+${r.spins} aylantirish!`); go('tasks'); }
      catch (e) { haptic('error'); toast(e.message); b.disabled = false; b.textContent = 'Tekshirish'; }
    });
  },
  wheel(v) {
    const c = $('#wheel', v); if (!c) return;
    drawWheel(c, S.me.rewards);
    c.style.transition = 'none'; c.style.transform = `rotate(${rot}deg)`; void c.offsetWidth; c.style.transition = '';
    $('#spin', v).onclick = doSpin;
  },
  friends(v) {
    const link = $('#reflink', v).textContent;
    $('#copy', v).onclick = async () => { try { await navigator.clipboard.writeText(link); toast('Havola nusxalandi'); } catch (e) { toast(link); } };
    $('#share', v).onclick = () => openLink(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent("Vazifa bajaring va g'ildirakdan mukofot yuting! 🎰")}`);
  },
  withdraw(v) {
    const card = $('#card', v), amt = $('#amt', v); if (!card) return;
    const cd = $('#cd', v); if (cd) startCountdown(S.me.window.open ? S.me.window.end_iso : S.me.window.start_iso, cd);
    const all = $('#all', v); if (all) all.onclick = () => { amt.value = String(S.me.user.balance); };
    card.oninput = () => { card.value = card.value.replace(/\D/g, '').slice(0, 16).replace(/(.{4})/g, '$1 ').trim(); };
    amt.oninput = () => { amt.value = amt.value.replace(/\D/g, ''); };
    $('#wd', v).onclick = async e => {
      const b = e.target; b.disabled = true;
      try { await api('/withdraw', 'POST', { amount: parseInt(amt.value || '0', 10), card: card.value }); haptic('success'); toast("So'rov yuborildi"); go('withdraw'); }
      catch (err) { haptic('error'); toast(err.message); b.disabled = false; }
    };
  }
};

function drawWheel(c, rewards) {
  const n = rewards.length, ctx = c.getContext('2d'), R = c.width / 2, seg = 2 * Math.PI / n;
  const fills = ['#2b1250', '#12081f', '#4b1f86', '#0d0617'];
  ctx.clearRect(0, 0, c.width, c.height);
  rewards.forEach((r, i) => {
    const a0 = -Math.PI / 2 + i * seg;
    ctx.beginPath(); ctx.moveTo(R, R); ctx.arc(R, R, R - 6, a0, a0 + seg); ctx.closePath();
    ctx.fillStyle = fills[i % fills.length] === fills[0] && n % 4 !== 0 && i === n - 1 ? '#3a1670' : fills[i % fills.length]; ctx.fill();
    ctx.strokeStyle = 'rgba(243,201,105,.55)'; ctx.lineWidth = 2; ctx.stroke();
    ctx.save(); ctx.translate(R, R); ctx.rotate(a0 + seg / 2);
    ctx.textAlign = 'right'; ctx.textBaseline = 'middle'; ctx.fillStyle = r.amount > 0 ? '#f3c969' : '#a99bc4';
    ctx.font = `800 ${n > 8 ? 30 : 36}px Manrope, sans-serif`;
    ctx.fillText(r.label.length > 14 ? r.label.slice(0, 13) + '…' : r.label, R - 42, 0);
    ctx.restore();
  });
  ctx.beginPath(); ctx.arc(R, R, R - 6, 0, 2 * Math.PI); ctx.lineWidth = 6; ctx.strokeStyle = '#f3c969'; ctx.stroke();
}
function spinTo(i, n) {
  const seg = 360 / n, jitter = (Math.random() - .5) * seg * .6, target = -((i + .5) * seg + jitter);
  rot += 360 * 6 + (((target - rot) % 360) + 360) % 360;
  $('#wheel').style.transform = `rotate(${rot}deg)`;
}
async function doSpin() {
  if (spinning) return; spinning = true;
  const b = $('#spin'); b.disabled = true;
  try {
    const r = await api('/spin', 'POST');
    const i = S.me.rewards.findIndex(x => x.id === r.reward.id);
    spinTo(i < 0 ? 0 : i, S.me.rewards.length);
    await sleep(5400);
    S.me.user.spins = r.spins; S.me.user.balance = r.balance;
    $('#spinsLeft').textContent = r.spins;
    haptic(r.reward.amount > 0 ? 'success' : 'warning');
    modal(r.jackpot ? `<div style="font-size:52px">💎🎉💎</div><div class="mute">JACKPOT!!! Siz yutdingiz</div><div class="big gold-text">${fmt(r.reward.amount)} so'm</div><button class="btn gold" data-close>Zo'r!</button>` : r.reward.amount > 0
      ? `<div style="font-size:44px">🎉</div><div class="mute">Tabriklaymiz! Siz yutdingiz</div><div class="big gold-text">${fmt(r.reward.amount)} so'm</div><button class="btn gold" data-close>Zo'r!</button>`
      : `<div style="font-size:44px">😔</div><div class="big">Bu safar omad chiqmadi</div><div class="mute" style="margin-bottom:16px">Yana urinib ko'ring</div><button class="btn gold" data-close>Yopish</button>`);
  } catch (e) { toast(e.message); }
  spinning = false; b.disabled = (S.me.user.spins < 1);
}

renderNav(); go('home');
