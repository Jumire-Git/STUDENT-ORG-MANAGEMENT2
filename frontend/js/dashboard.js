/**
 * dashboard.js: the live dashboard.
 *
 * Asks the backend (GET /api/dashboard) who is looking and what to show:
 *   layout "admin"  (admin, faculty)                 -> real totals, subsystem cards, activity feed, booking approvals
 *   layout "member" (president, secretary, student)  -> active clubs, upcoming events, today's/next event, my club,
 *                                                       announcements + a mini event list with QR passes
 * Everything is wrapped in one object so nothing here can clash with the other page scripts.
 */
const Dashboard = (() => {
  const API = 'http://localhost:5000';
  const byId = id => document.getElementById(id);
  const num = n => Number(n || 0).toLocaleString();
  const esc = s => String(s ?? '').replace(/[&<>"']/g,
    c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const setText = (id, v) => { const el = byId(id); if (el) el.textContent = v; };
  const icons = () => { };

  function token() { try { return localStorage.getItem('token'); } catch (e) { return null; } }
  function authHeaders(extra = {}) { const t = token(); return t ? { ...extra, Authorization: `Bearer ${t}` } : extra; }
  function toast(title, msg) {
    if (window.AppState && typeof AppState.showToast === 'function') AppState.showToast(title, msg);
    else showAppAlert(`${title}\n${msg}`);
  }

  let data = null;            // last /api/dashboard payload
  let showAllActivity = false;
  let activePass = null;

  /* ── small helpers ─────────────────────────────────────────── */
  function ago(iso) {
    const t = new Date(iso);
    if (isNaN(t)) return '';
    const mins = Math.floor((Date.now() - t.getTime()) / 60000);
    if (mins < 1) return 'Just now';
    if (mins < 60) return `${mins} minute${mins === 1 ? '' : 's'} ago`;
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return `${hrs} hour${hrs === 1 ? '' : 's'} ago`;
    const days = Math.floor(hrs / 24);
    if (days === 1) return 'Yesterday';
    if (days < 7) return `${days} days ago`;
    return t.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
  }

  const ACTIVITY_ICON = {
    booking_approved: 'bi-check-lg', booking_rejected: 'bi-x-lg', booking_requested: 'bi-calendar-plus',
    announcement: 'bi-bell', member_joined: 'bi-person-plus', join_request: 'bi-person-plus',
    event_created: 'bi-ticket-perforated', club_created: 'bi-building'
  };

  /* ── ADMIN / FACULTY layout ────────────────────────────────── */
  function renderActivity(list) {
    const box = byId('activity-timeline');
    if (!box) return;
    if (!list.length) {
      box.innerHTML = `<div style="padding:var(--space-4);font-size:13px;color:var(--color-text-muted);">
        No activity yet. It appears here automatically as people use the platform.</div>`;
      return;
    }
    box.innerHTML = list.map(a => `
      <div class="timeline-item">
        <div class="timeline-dot ${a.kind === 'booking_approved' ? 'done' : ''}">
          <i class="bi ${ACTIVITY_ICON[a.kind] || 'bi-activity'}"></i>
        </div>
        <div class="timeline-content">
          <div class="timeline-title">${esc(a.message)}</div>
          <div class="timeline-time">${esc(a.source)} · ${esc(ago(a.created_at))}</div>
        </div>
      </div>`).join('');
    icons();
  }

  function renderAdmin(d) {
    const s = d.stats, sub = d.subsystems;
    setText('dash-stat-clubs', num(s.active_clubs));
    setText('dash-stat-bookings', num(s.pending_bookings));
    setText('dash-stat-events', num(s.upcoming_events));
    setText('dash-stat-members', num(s.total_members));

    setText('sub-dir-text', `${num(sub.directory.clubs)} clubs · ${num(sub.directory.members)} members`);
    setText('sub-book-text', `${num(sub.booking.pending)} pending · ${num(sub.booking.venues)} venues & equipment`);
    setText('sub-evt-text', `${num(sub.events.upcoming)} upcoming · ${num(sub.events.checkins)} check-ins`);
    [['sub-dir-bar', sub.directory.progress], ['sub-book-bar', sub.booking.progress], ['sub-evt-bar', sub.events.progress]]
      .forEach(([id, pct]) => { const el = byId(id); if (el) el.style.width = `${Math.max(0, Math.min(100, pct))}%`; });

    renderActivity(d.activity);

    // Only admins can approve (bookings.py enforces it), so faculty don't get the approvals card
    const card = byId('dash-approvals');
    if (card) card.style.display = d.can_approve ? '' : 'none';
    if (d.can_approve) loadApprovals();
  }

  async function loadApprovals() {
    const tbody = byId('dashboard-pending-body');
    if (!tbody) return;
    let rows = [];
    try {
      const res = await fetch(`${API}/api/bookings`, { headers: authHeaders() });
      if (res.ok) rows = await res.json();
    } catch (e) { /* leave the table empty */ }
    const pending = rows.filter(b => b.status === 'Pending').slice(0, 5);

    if (!pending.length) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:var(--color-text-muted);padding:var(--space-8);">
        No pending booking approvals. All requests processed.</td></tr>`;
      return;
    }
    tbody.innerHTML = pending.map(b => `
      <tr>
        <td><div style="font-weight:500;">${esc(b.club)}</div>
            <div style="font-size:11px;color:var(--color-text-muted);">${esc(b.requester)}</div></td>
        <td><div style="font-weight:500;">${esc(b.venue)}</div>
            ${b.equipment ? `<div style="font-size:11px;color:var(--color-text-muted);">${esc(b.equipment)}</div>` : ''}</td>
        <td><div>${esc(b.date)}</div><div style="font-size:11px;color:var(--color-text-muted);">${esc(b.time)}</div></td>
        <td>${esc(b.purpose)}</td>
        <td><span class="badge badge-amber"><i class="bi bi-clock"></i> Pending</span></td>
        <td><div style="display:flex;gap:4px;">
          <button type="button" class="btn btn-sm btn-primary" data-dash="decide" data-id="${b.id}" data-status="Approved"><i class="bi bi-check-lg"></i> Approve</button>
          <button type="button" class="btn btn-sm btn-danger" data-dash="decide" data-id="${b.id}" data-status="Rejected"><i class="bi bi-x-lg"></i> Deny</button>
        </div></td>
      </tr>`).join('');
    icons();
  }

  async function decide(id, status) {
    try {
      const res = await fetch(`${API}/api/bookings/${id}/status`, {
        method: 'PUT',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ status })
      });
      const out = await res.json().catch(() => ({}));
      if (!res.ok) { toast('Could not update booking', out.message || out.error || 'Server error'); return; }
      toast(status === 'Approved' ? 'Booking approved' : 'Booking denied', 'The requester has been notified.');
      await refresh();                       // counts, activity feed and the table all update
    } catch (e) {
      toast('Could not reach the server', 'Is the backend running?');
    }
  }

  async function toggleActivity() {
    showAllActivity = !showAllActivity;
    const btn = byId('btn-activity-all');
    if (btn) btn.textContent = showAllActivity ? 'Show less' : 'View all';
    if (!showAllActivity) { renderActivity(data.activity); return; }
    try {
      const res = await fetch(`${API}/api/activity?limit=30`, { headers: authHeaders() });
      if (res.ok) renderActivity(await res.json());
    } catch (e) { /* keep what is shown */ }
  }

  /* ── MEMBER layout ─────────────────────────────────────────── */
  function renderMember(d) {
    setText('m-stat-clubs', num(d.stats.active_clubs));
    setText('m-stat-events', num(d.stats.upcoming_events));

    // Card 3: today's event; otherwise the next one as "date · club"
    const cur = d.current_event, ev = cur.event;
    setText('m-cur-label', cur.state === 'today' ? 'Happening Today' : 'Next Event');
    if (ev) {
      const club = ev.club_acronym || ev.club;
      setText('m-cur-value', ev.name);
      setText('m-cur-delta', cur.state === 'today' ? `Today · ${ev.time} · ${club}` : `${ev.date} · ${club}`);
    } else {
      setText('m-cur-value', 'No events');
      setText('m-cur-delta', 'Nothing scheduled yet');
    }

    // Card 4: one organization at a time
    const c = d.my_club, val = byId('m-club-value'), delta = byId('m-club-delta'), iconBox = byId('m-club-icon');
    if (c.state === 'none') {
      val.textContent = 'No organization yet';
      delta.innerHTML = '<a href="frontend/pages/directory.html" style="color:var(--color-accent);font-weight:500;">Join an organization →</a>';
    } else {
      val.textContent = c.acronym || c.name;
      if (iconBox && c.logo && (c.logo.includes('.') || c.logo.startsWith('data:'))) {
        const src = c.logo.startsWith('data:') ? c.logo : `http://localhost:5000/api/clubs/logo/${encodeURIComponent(c.logo)}`;
        iconBox.innerHTML = `<img src="${src}" alt="${esc(c.name)}" style="width:100%;height:100%;object-fit:cover;border-radius:10px;display:block;" />`;
      }
      val.title = c.name;
      delta.textContent = c.state === 'pending' ? 'Join request pending approval' : (c.role || 'Member');
    }

    renderEventList(d.events);
  }

  function renderEventList(list) {
    const box = byId('member-events-list');
    if (!box) return;
    if (!list.length) {
      box.innerHTML = `<div style="padding:var(--space-8);text-align:center;font-size:13px;color:var(--color-text-muted);">
        No joined events yet. Join an event on the Events page to see your QR pass here.</div>`;
      return;
    }
    box.innerHTML = list.map(e => `
      <div style="display:flex;align-items:center;gap:var(--space-3);padding:var(--space-4) var(--space-5);border-bottom:1px solid var(--color-border);">
        <div style="flex:1;min-width:0;">
          <div style="font-size:13px;font-weight:600;color:var(--color-text-primary);">
            ${esc(e.name)} ${e.is_today ? '<span class="badge badge-green" style="margin-left:4px;">Today</span>' : ''}
          </div>
          <div style="font-size:12px;color:var(--color-text-muted);margin-top:2px;">
            ${esc(e.date)} · ${esc(e.time)}${e.venue ? ' · ' + esc(e.venue) : ''} · ${esc(e.club_acronym || e.club)}
          </div>
        </div>
        <button type="button" class="btn btn-secondary btn-sm" data-dash="pass" data-id="${e.id}"><i class="bi bi-qr-code"></i> QR Pass</button>
      </div>`).join('');
    icons();
  }

  /* ── QR pass (same pass format the scanner reads: EVT-<id>-<CLUB>-<studentId>) ── */
  function openPass(eventId) {
    const ev = data.events.find(e => e.id === eventId);
    if (!ev) return;
    const sid = data.user.student_id;
    if (!sid) { toast('No student ID on file', 'Ask an admin to add your student ID so a pass can be issued.'); return; }
    const club = String(ev.club_acronym || ev.club || 'CLUB').toUpperCase().replace(/[^A-Z0-9]/g, '').substring(0, 8) || 'CLUB';
    const code = `EVT-${ev.id}-${club}-${sid}`;
    activePass = { ev, code };

    setText('qr-attendee-name', data.user.name);
    setText('qr-event-meta', `${ev.name} · ${ev.date}`);
    setText('qr-pass-code', code);

    const box = byId('qrcode-container');
    box.innerHTML = '';
    if (typeof QRCode !== 'undefined') {
      new QRCode(box, { text: code, width: 200, height: 200, colorDark: '#0f172a', colorLight: '#ffffff', correctLevel: QRCode.CorrectLevel.M });
    } else {
      const img = document.createElement('img');
      img.alt = 'QR pass'; img.width = img.height = 200;
      img.src = `${API}/api/qr?text=${encodeURIComponent(code)}`;
      box.appendChild(img);
    }
    byId('modal-qr').classList.add('open');
  }

  function closePass() { byId('modal-qr')?.classList.remove('open'); }

  function downloadPass() {
    if (!activePass) return;
    const node = byId('qrcode-container').querySelector('canvas, img');
    if (!node) return;
    const a = document.createElement('a');
    a.download = `pass-${activePass.code}.png`;
    a.href = node.tagName === 'CANVAS' ? node.toDataURL('image/png') : node.src;
    a.click();
  }

  /* ── page start-up ─────────────────────────────────────────── */
  function applyRoles(role) {
    // honours data-roles="admin,faculty" on dashboard elements (auth.js no longer does this)
    document.querySelectorAll('#dash-admin [data-roles]').forEach(el => {
      const allowed = el.getAttribute('data-roles').split(',').map(s => s.trim().toLowerCase());
      el.style.display = allowed.includes(String(role).toLowerCase()) ? '' : 'none';
    });
  }

  function showError(msg) {
    const box = byId('dash-error');
    if (box) { box.textContent = msg; box.style.display = 'block'; }
  }

  async function refresh() {
    const res = await fetch(`${API}/api/dashboard`, { headers: authHeaders() });
    if (res.status === 401) { try { localStorage.removeItem('token'); } catch (e) {} window.location.href = 'frontend/pages/login.html'; return; }
    if (!res.ok) throw new Error('dashboard request failed');
    data = await res.json();

    const admin = data.layout === 'admin';
    byId('dash-admin').style.display = admin ? '' : 'none';
    byId('dash-member').style.display = admin ? 'none' : '';

    // One announcements card, placed in whichever layout is showing
    const ann = byId('dash-ann-card');
    const slot = byId(admin ? 'dash-ann-admin-slot' : 'dash-ann-member-slot');
    if (ann && slot && ann.parentElement !== slot) { slot.appendChild(ann); ann.style.marginTop = admin ? 'var(--space-6)' : '0'; }

    if (admin) { applyRoles(data.user.role); renderAdmin(data); }
    else {
      setText('welcome-role-desc', "Here's what's happening on campus today.");
      renderMember(data);
    }
    icons();
  }

  async function init() {
    if (!token()) { window.location.href = 'frontend/pages/login.html'; return; }

    // one delegated listener for every button the dashboard draws
    document.addEventListener('click', e => {
      const el = e.target.closest('[data-dash]');
      if (!el) return;
      const kind = el.dataset.dash;
      if (kind === 'decide') decide(Number(el.dataset.id), el.dataset.status);
      else if (kind === 'pass') openPass(Number(el.dataset.id));
      else if (kind === 'close-pass') closePass();
      else if (kind === 'download-pass') downloadPass();
      else if (kind === 'toggle-activity') toggleActivity();
    });
    const modal = byId('modal-qr');
    if (modal) modal.addEventListener('click', e => { if (e.target === modal) closePass(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') closePass(); });

    try { await refresh(); }
    catch (e) { console.error(e); showError('Could not load live dashboard data. Is the backend running on port 5000?'); }
  }

  return { init, refresh };
})();

window.Dashboard = Dashboard;
