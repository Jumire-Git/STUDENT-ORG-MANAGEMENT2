/**
 * app-state.js — Global UI Utilities, Live Spotlight Search, Live Notifications,
 * Collapsible Sidebar, Toasts, and Styled Modals for CampusConnect.
 * All data is fetched live from the Flask backend (http://localhost:5000/api).
 */

(function () {
  const API_BASE = 'http://localhost:5000/api';
  const READ_NOTIFS_KEY = 'campusconnect_read_notifs';
  const LIVE_CACHE_KEY = 'campusconnect_live_cache_v1';

  // Clear legacy mock localStorage keys if present
  ['somp_clubs_v1', 'somp_announcements_v1', 'somp_bookings_v1', 'somp_events_v1', 'somp_notifications_v1']
    .forEach(k => { try { localStorage.removeItem(k); } catch (e) {} });

  function getAuthHeaders() {
    const token = localStorage.getItem('token');
    return token ? { Authorization: `Bearer ${token}` } : {};
  }

  async function fetchJson(endpoint) {
    try {
      const res = await fetch(`${API_BASE}${endpoint}`, { headers: getAuthHeaders() });
      if (!res.ok) return [];
      const data = await res.json();
      return Array.isArray(data) ? data : (data.items || data.data || []);
    } catch {
      return [];
    }
  }

  function escHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function pageUrl(subpage) {
    const inPages = window.location.pathname.includes('/pages/');
    if (subpage === 'index.html') return inPages ? '../../index.html' : 'index.html';
    return inPages ? subpage : `frontend/pages/${subpage}`;
  }

  let dbReadNotifIds = new Set();
  function getReadNotifIds() {
    return dbReadNotifIds;
  }

  function saveReadNotifIds(set) {
    dbReadNotifIds = new Set(set);
    fetch(`${API_BASE}/notifications/reads`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
      body: JSON.stringify({ read_ids: [...dbReadNotifIds] }),
    }).catch(() => {});
  }

  // Hydrate live cache synchronously from sessionStorage for 0ms preload across pages
  let liveCache = { clubs: [], events: [], bookings: [], announcements: [], followedClubIds: [], loadedAt: 0 };
  try {
    const cached = JSON.parse(sessionStorage.getItem(LIVE_CACHE_KEY) || 'null');
    if (cached && cached.loadedAt) liveCache = { followedClubIds: [], ...cached };
  } catch (e) {}
  let liveNotifications = [];
  let inFlightRefresh = null;

  async function refreshLiveData(force = false) {
    const now = Date.now();
    if (!force && liveCache.loadedAt && now - liveCache.loadedAt < 30000) {
      return liveCache;
    }
    if (inFlightRefresh) return inFlightRefresh;
    inFlightRefresh = (async () => {
      const [clubs, events, bookings, announcements, followsRes, readsRes] = await Promise.all([
        fetchJson('/clubs'),
        fetchJson('/events'),
        fetchJson('/bookings'),
        fetchJson('/announcements'),
        fetch(`${API_BASE}/follows`, { headers: getAuthHeaders() }).then(r => r.ok ? r.json() : { followed_club_ids: [] }).catch(() => ({ followed_club_ids: [] })),
        fetch(`${API_BASE}/notifications/reads`, { headers: getAuthHeaders() }).then(r => r.ok ? r.json() : { read_ids: [] }).catch(() => ({ read_ids: [] })),
      ]);
      if (Array.isArray(readsRes.read_ids)) dbReadNotifIds = new Set(readsRes.read_ids);
      const followedClubIds = Array.isArray(followsRes.followed_club_ids) ? followsRes.followed_club_ids : [];
      liveCache = { clubs, events, bookings, announcements, followedClubIds, loadedAt: Date.now() };
      try { sessionStorage.setItem(LIVE_CACHE_KEY, JSON.stringify(liveCache)); } catch (e) {}
      inFlightRefresh = null;
      return liveCache;
    })();
    return inFlightRefresh;
  }

  function buildNotificationsFromCache() {
    const { bookings, announcements, events } = liveCache;
    const user = window.Auth ? Auth.getCurrentUser() : null;
    const role = (user?.role || '').toLowerCase();
    const readIds = getReadNotifIds();
    const items = [];

    // 0. Personal Membership Approval notification for approved members
    if (user && user.club_id && user.club_name) {
      const id = `member-approved-${user.id}-${user.club_id}`;
      const joinedDate = user.club_joined_at
        ? new Date(user.club_joined_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
        : new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
      items.push({
        id,
        title: 'Membership Approved!',
        text: `You have been approved and officially joined ${user.club_name}.`,
        time: joinedDate,
        icon: 'bi-person-check',
        unread: !readIds.has(id),
        href: `${pageUrl('club-profile.html')}?id=${user.club_id}`,
      });
    }

    // 1. Live Bookings (Pending prioritized for Admin/Faculty)
    const relevantBookings = (role === 'admin' || role === 'faculty')
      ? [...bookings].sort((a, b) => ((a.status === 'Pending' ? 0 : 1) - (b.status === 'Pending' ? 0 : 1))).slice(0, 4)
      : bookings.slice(0, 2);

    relevantBookings.forEach(b => {
      const id = `bk-${b.id}-${b.status}`;
      items.push({
        id,
        title: b.status === 'Pending' ? 'Pending Booking Request' : `Booking ${b.status}`,
        text: `${b.venue || 'Facility'} — ${b.event_description || b.purpose || 'Booking'} (${b.start_time || b.date || ''})`,
        time: b.status || '',
        icon: 'bi-calendar-check',
        unread: !readIds.has(id),
        href: pageUrl('booking.html'),
      });
    });

    // 2. Live Announcements
    announcements.slice(0, 3).forEach(a => {
      const id = `ann-${a.id}`;
      items.push({
        id,
        title: a.title || 'Campus Announcement',
        text: `${a.club_name || a.author_name || 'Organization'}: ${(a.content || a.message || '').slice(0, 80)}`,
        time: (a.created_at || '').slice(0, 10),
        icon: 'bi-megaphone',
        unread: !readIds.has(id),
        href: pageUrl('index.html'),
      });
    });

    // 3. Live Upcoming Events (filtered to followed clubs + own club for non-admins)
    const allowedClubIds = new Set(liveCache.followedClubIds || []);
    if (user && user.club_id) allowedClubIds.add(Number(user.club_id));
    const filteredEvents = (role === 'admin')
      ? events
      : events.filter(ev => allowedClubIds.has(Number(ev.club_id)));

    filteredEvents.slice(0, 3).forEach(ev => {
      const id = `ev-${ev.id}`;
      items.push({
        id,
        title: ev.title || 'Campus Event',
        text: `${ev.venue || 'Campus'} · ${ev.start_time || ''}`,
        time: ev.club_acronym || 'Event',
        icon: 'bi-ticket-perforated',
        unread: !readIds.has(id),
        href: pageUrl('events.html'),
      });
    });

    liveNotifications = items;
    return items;
  }

  async function buildLiveNotifications(force = false) {
    buildNotificationsFromCache();
    await refreshLiveData(force);
    return buildNotificationsFromCache();
  }

  // Start preloading immediately on script evaluation
  if (!window.location.pathname.includes('login.html')) {
    refreshLiveData(false);
  }

  /* ── AppState Public API ───────────────────────────────────── */
  const AppState = {
    async getFollowedClubIds() {
      await refreshLiveData(false);
      return liveCache.followedClubIds || [];
    },

    async toggleFollowClub(clubId) {
      const res = await fetch(`${API_BASE}/clubs/${clubId}/follow`, {
        method: 'POST',
        headers: getAuthHeaders(),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.message || 'Could not update follow status.');
      liveCache.followedClubIds = data.followed_club_ids || [];
      liveCache.loadedAt = 0; // force fresh announcements/notifications next load
      try { sessionStorage.removeItem(LIVE_CACHE_KEY); } catch (e) {}
      refreshLiveData(true).then(() => {
        buildNotificationsFromCache();
        this.updateNotificationBadge();
      });
      return data;
    },

    showToast(title, message, type = 'info') {
      let container = document.getElementById('global-toast-container');
      if (!container) {
        container = document.createElement('div');
        container.id = 'global-toast-container';
        container.className = 'toast-container';
        document.body.appendChild(container);
      }

      const toast = document.createElement('div');
      toast.className = `toast toast-${type}`;
      const iconName = type === 'success' ? 'bi-check-circle' : type === 'error' ? 'bi-exclamation-circle' : 'bi-info-circle';
      toast.innerHTML = `
        <i class="bi ${iconName} toast-icon"></i>
        <div class="toast-body">
          <div class="toast-title">${escHtml(title)}</div>
          <div class="toast-msg">${escHtml(message)}</div>
        </div>
        <button type="button" class="toast-close" aria-label="Close">&times;</button>
      `;

      container.appendChild(toast);
      const dismiss = () => {
        toast.classList.add('toast-fadeout');
        setTimeout(() => toast.remove(), 200);
      };
      toast.querySelector('.toast-close')?.addEventListener('click', dismiss);
      setTimeout(dismiss, 4000);
    },

    /* ── Live Spotlight Search (Ctrl + K) ────────────────────── */
    initGlobalSearch() {
      const triggerBtn = document.getElementById('btn-search');
      if (triggerBtn) {
        triggerBtn.addEventListener('click', () => this.openSpotlight());
      }
      document.addEventListener('keydown', (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
          e.preventDefault();
          this.openSpotlight();
        }
      });
    },

    async openSpotlight() {
      let modal = document.getElementById('spotlight-modal-overlay');
      if (!modal) {
        modal = document.createElement('div');
        modal.id = 'spotlight-modal-overlay';
        modal.className = 'spotlight-overlay';
        modal.innerHTML = `
          <div class="spotlight-card">
            <div class="spotlight-header">
              <i class="bi bi-search spotlight-search-icon"></i>
              <input type="text" id="spotlight-input" placeholder="Search organizations, bookings, events, or announcements... (Esc to exit)" autocomplete="off" />
              <span class="spotlight-badge">ESC</span>
            </div>
            <div class="spotlight-results" id="spotlight-results">
              <div class="spotlight-empty">Loading live campus data...</div>
            </div>
          </div>
        `;
        document.body.appendChild(modal);

        const input = modal.querySelector('#spotlight-input');
        input.addEventListener('input', (e) => this.renderSpotlightResults(e.target.value));
        modal.addEventListener('click', (e) => {
          if (e.target === modal) this.closeSpotlight();
        });
        document.addEventListener('keydown', (e) => {
          if (e.key === 'Escape' && modal.classList.contains('open')) {
            this.closeSpotlight();
          }
        });
      }

      modal.classList.add('open');
      const input = document.getElementById('spotlight-input');
      if (input) {
        input.value = '';
        setTimeout(() => input.focus(), 50);
      }

      // Render immediately from warm cache, then refresh silently in background
      this.renderSpotlightResults('');
      refreshLiveData(false).then(() => {
        const curInput = document.getElementById('spotlight-input');
        if (curInput && modal.classList.contains('open')) {
          this.renderSpotlightResults(curInput.value);
        }
      });
    },

    closeSpotlight() {
      const modal = document.getElementById('spotlight-modal-overlay');
      if (modal) modal.classList.remove('open');
    },

    renderSpotlightResults(query) {
      const container = document.getElementById('spotlight-results');
      if (!container) return;

      const q = (query || '').trim().toLowerCase();
      if (!q) {
        container.innerHTML = `<div class="spotlight-empty">Type keywords to search across live clubs, events, bookings, and announcements...</div>`;
        return;
      }

      const { clubs, events, bookings, announcements } = liveCache;
      const results = [];

      clubs.forEach(c => {
        if ((c.name || '').toLowerCase().includes(q) || (c.acronym || '').toLowerCase().includes(q) || (c.category || '').toLowerCase().includes(q)) {
          results.push({
            icon: 'bi-people',
            title: `${c.name}${c.acronym ? ` (${c.acronym})` : ''}`,
            sub: c.category || 'Campus Organization',
            href: `${pageUrl('club-profile.html')}?id=${c.id}`,
          });
        }
      });

      events.forEach(ev => {
        if ((ev.title || '').toLowerCase().includes(q) || (ev.venue || '').toLowerCase().includes(q) || (ev.speaker || '').toLowerCase().includes(q)) {
          results.push({
            icon: 'bi-ticket-perforated',
            title: ev.title,
            sub: `${ev.venue || 'Campus'} · ${ev.start_time || ''}`,
            href: pageUrl('events.html'),
          });
        }
      });

      bookings.forEach(b => {
        const desc = b.event_description || b.purpose || '';
        if (desc.toLowerCase().includes(q) || (b.venue || '').toLowerCase().includes(q) || (b.status || '').toLowerCase().includes(q)) {
          results.push({
            icon: 'bi-calendar-check',
            title: `${b.venue || 'Facility'} — ${desc}`,
            sub: `${b.status || ''} · ${b.start_time || ''}`,
            href: pageUrl('booking.html'),
          });
        }
      });

      announcements.forEach(a => {
        if ((a.title || '').toLowerCase().includes(q) || (a.content || '').toLowerCase().includes(q)) {
          results.push({
            icon: 'bi-megaphone',
            title: a.title || 'Announcement',
            sub: a.club_name || 'Campus Announcement',
            href: pageUrl('index.html'),
          });
        }
      });

      if (results.length === 0) {
        container.innerHTML = `<div class="spotlight-empty">No live results found for "${escHtml(query)}".</div>`;
        return;
      }

      container.innerHTML = results.slice(0, 12).map(r => `
        <a href="${r.href}" class="spotlight-item">
          <div class="spotlight-icon-box"><i class="bi ${r.icon}"></i></div>
          <div class="spotlight-info">
            <div class="spotlight-title">${escHtml(r.title)}</div>
            <div class="spotlight-meta">${escHtml(r.sub)}</div>
          </div>
          <i class="bi bi-arrow-right spotlight-arrow"></i>
        </a>
      `).join('');
    },

    /* ── Live Notifications Dropdown ─────────────────────────── */
    initNotifications() {
      const bellBtn = document.getElementById('btn-notifications');
      if (!bellBtn) return;

      bellBtn.style.position = 'relative';
      let badge = bellBtn.querySelector('.notif-badge');
      if (!badge) {
        badge = document.createElement('span');
        badge.className = 'notif-badge';
        bellBtn.appendChild(badge);
      }

      // Load badge count in background
      buildLiveNotifications().then(() => this.updateNotificationBadge());

      bellBtn.addEventListener('click', async (e) => {
        e.stopPropagation();
        let panel = document.getElementById('notif-dropdown-panel');
        if (!panel) {
          panel = document.createElement('div');
          panel.id = 'notif-dropdown-panel';
          panel.className = 'notif-dropdown';
          panel.innerHTML = `
            <div class="notif-header">
              <span class="notif-header-title">Notifications</span>
              <button type="button" class="notif-mark-btn" id="btn-mark-all-read">Mark all read</button>
            </div>
            <div class="notif-list" id="notif-items-list"></div>
          `;
          bellBtn.parentNode.style.position = 'relative';
          bellBtn.parentNode.appendChild(panel);

          panel.querySelector('#btn-mark-all-read')?.addEventListener('click', (ev) => {
            ev.stopPropagation();
            const readIds = getReadNotifIds();
            liveNotifications.forEach(n => { n.unread = false; readIds.add(n.id); });
            saveReadNotifIds(readIds);
            this.renderNotificationsList();
            this.updateNotificationBadge();
          });

          document.addEventListener('click', (ev) => {
            if (!panel.contains(ev.target) && ev.target !== bellBtn && !bellBtn.contains(ev.target)) {
              panel.classList.remove('show');
            }
          });
        }

        const isOpening = !panel.classList.contains('show');
        panel.classList.toggle('show');
        if (isOpening) {
          // Instant render from warm cache (0ms), then silent background refresh
          buildNotificationsFromCache();
          this.renderNotificationsList();
          this.updateNotificationBadge();
          buildLiveNotifications(false).then(() => {
            if (panel.classList.contains('show')) {
              this.renderNotificationsList();
            }
            this.updateNotificationBadge();
          });
        }
      });
    },

    updateNotificationBadge() {
      const unread = liveNotifications.filter(n => n.unread).length;
      const dot = document.querySelector('#btn-notifications .notif-badge');
      if (dot) {
        dot.textContent = unread > 9 ? '9+' : String(unread);
        dot.style.display = unread > 0 ? 'flex' : 'none';
      }
    },

    renderNotificationsList() {
      const container = document.getElementById('notif-items-list');
      if (!container) return;

      if (!liveNotifications.length) {
        container.innerHTML = `<div style="padding:var(--space-6);text-align:center;color:var(--color-text-muted);font-size:12px;">No notifications yet.</div>`;
        return;
      }

      container.innerHTML = liveNotifications.map(n => `
        <a href="${n.href}" class="notif-item ${n.unread ? 'unread' : ''}" style="text-decoration:none;display:flex;">
          <div class="notif-icon-circle ${n.unread ? 'unread-icon' : ''}">
            <i class="bi ${n.icon || 'bi-bell'}" style="font-size:14px;"></i>
          </div>
          <div class="notif-text-area">
            <div class="notif-item-title">${escHtml(n.title)}</div>
            <div class="notif-item-desc">${escHtml(n.text)}</div>
            <div class="notif-item-time">${escHtml(n.time)}</div>
          </div>
        </a>
      `).join('');
    },
  };

  window.AppState = AppState;

  document.addEventListener('DOMContentLoaded', () => {
    AppState.initGlobalSearch();
    AppState.initNotifications();
  });
})();

/* ── Collapsible Sidebar Toggle & Persistence ──────────────── */
(function initSidebarToggle() {
  const STORAGE_KEY = 'campusconnect_sidebar_collapsed';

  try {
    if (localStorage.getItem(STORAGE_KEY) === 'true') {
      document.documentElement.classList.add('sidebar-collapsed');
      document.body.classList.add('sidebar-collapsed');
    }
  } catch (e) {}

  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.sidebar-nav .nav-item').forEach((item) => {
      if (!item.getAttribute('title')) {
        const label = item.textContent.trim();
        if (label) item.setAttribute('title', label);
      }
    });

    const toggleBtn = document.getElementById('btn-sidebar-toggle');
    if (toggleBtn) {
      toggleBtn.addEventListener('click', () => {
        const collapsed = !document.documentElement.classList.contains('sidebar-collapsed');
        document.documentElement.classList.toggle('sidebar-collapsed', collapsed);
        document.body.classList.toggle('sidebar-collapsed', collapsed);
        try {
          localStorage.setItem(STORAGE_KEY, String(collapsed));
        } catch (e) {}
      });
    }
  });
})();

/* ── Global Styled Message & Confirm Modals ────────────────── */
(function initGlobalDialogModals() {
  function escHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/\n/g, '<br>');
  }

  function showAppAlert(message, title = 'Notice', type = 'info') {
    return new Promise((resolve) => {
      const existing = document.getElementById('global-dialog-modal');
      if (existing) existing.remove();

      const iconClass =
        type === 'error' ? 'bi-exclamation-circle' :
        type === 'success' ? 'bi-check-circle' :
        'bi-info-circle';
      const iconColor =
        type === 'error' ? 'var(--color-danger)' :
        type === 'success' ? 'var(--color-success)' :
        'var(--color-accent)';

      const overlay = document.createElement('div');
      overlay.id = 'global-dialog-modal';
      overlay.className = 'modal-overlay open';
      overlay.style.zIndex = '10000';
      overlay.innerHTML = `
        <div class="modal" style="max-width:420px;width:92%;">
          <div class="modal-header">
            <span class="modal-title" style="display:flex;align-items:center;gap:8px;">
              <i class="bi ${iconClass}" style="color:${iconColor};font-size:18px;"></i>
              <span>${escHtml(title)}</span>
            </span>
            <button type="button" class="icon-btn" id="global-dialog-close" aria-label="Close">
              <i class="bi bi-x-lg"></i>
            </button>
          </div>
          <div class="modal-body" style="font-size:13.5px;color:var(--color-text-secondary);line-height:1.6;">
            ${escHtml(message)}
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-primary" id="global-dialog-ok">OK</button>
          </div>
        </div>
      `;
      document.body.appendChild(overlay);

      const close = () => {
        overlay.remove();
        document.removeEventListener('keydown', onKey);
        resolve();
      };
      const onKey = (e) => { if (e.key === 'Escape' || e.key === 'Enter') close(); };
      document.addEventListener('keydown', onKey);
      overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });
      overlay.querySelector('#global-dialog-close').addEventListener('click', close);
      overlay.querySelector('#global-dialog-ok').addEventListener('click', close);
      overlay.querySelector('#global-dialog-ok').focus();
    });
  }

  function showAppConfirm(message, title = 'Confirm Action') {
    return new Promise((resolve) => {
      const existing = document.getElementById('global-dialog-modal');
      if (existing) existing.remove();

      const overlay = document.createElement('div');
      overlay.id = 'global-dialog-modal';
      overlay.className = 'modal-overlay open';
      overlay.style.zIndex = '10000';
      overlay.innerHTML = `
        <div class="modal" style="max-width:420px;width:92%;">
          <div class="modal-header">
            <span class="modal-title" style="display:flex;align-items:center;gap:8px;">
              <i class="bi bi-exclamation-circle" style="color:var(--color-warning);font-size:18px;"></i>
              <span>${escHtml(title)}</span>
            </span>
            <button type="button" class="icon-btn" id="global-dialog-close" aria-label="Close">
              <i class="bi bi-x-lg"></i>
            </button>
          </div>
          <div class="modal-body" style="font-size:13.5px;color:var(--color-text-secondary);line-height:1.6;">
            ${escHtml(message)}
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" id="global-dialog-cancel">Cancel</button>
            <button type="button" class="btn btn-primary" id="global-dialog-ok">Confirm</button>
          </div>
        </div>
      `;
      document.body.appendChild(overlay);

      const finish = (val) => {
        overlay.remove();
        document.removeEventListener('keydown', onKey);
        resolve(val);
      };
      const onKey = (e) => { if (e.key === 'Escape') finish(false); };
      document.addEventListener('keydown', onKey);
      overlay.addEventListener('click', (e) => { if (e.target === overlay) finish(false); });
      overlay.querySelector('#global-dialog-close').addEventListener('click', () => finish(false));
      overlay.querySelector('#global-dialog-cancel').addEventListener('click', () => finish(false));
      overlay.querySelector('#global-dialog-ok').addEventListener('click', () => finish(true));
      overlay.querySelector('#global-dialog-ok').focus();
    });
  }

  window.showAppAlert = showAppAlert;
  window.showAppConfirm = showAppConfirm;
  if (window.AppState) {
    window.AppState.showAlertModal = showAppAlert;
    window.AppState.showConfirmModal = showAppConfirm;
  }
})();

// Close any open row action dropdowns on outside click
document.addEventListener('click', () => {
  document.querySelectorAll('.row-action-dropdown.open').forEach(el => el.classList.remove('open'));
});
