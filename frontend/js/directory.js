/**
 * directory.js — Membership & Directory Subsystem
 * Fetches and displays club management, filtering, and announcements from Flask Backend API.
 */

const CATEGORY_BADGE = {
  Technical: 'badge-blue',
  Service:   'badge-green',
  Academic:  'badge-amber',
  Cultural:  'badge-neutral',
  Sports:    'badge-red',
};

// Global variable to keep track of fetched clubs & followed club IDs
let globalClubs = [];
let followedClubIds = new Set();

function isNonAdminUser() {
  const cu = window.Auth ? Auth.getCurrentUser() : null;
  return cu && (cu.role || '').toLowerCase() !== 'admin';
}

window.handleToggleFollowDir = async function(ev, clubId, btnEl) {
  ev.preventDefault();
  ev.stopPropagation();
  if (!window.AppState || !AppState.toggleFollowClub) return;
  try {
    const res = await AppState.toggleFollowClub(clubId);
    followedClubIds = new Set(res.followed_club_ids || []);
    if (btnEl) {
      btnEl.className = `btn btn-sm ${res.following ? 'btn-primary' : 'btn-secondary'}`;
      btnEl.title = res.following ? 'Unfollow organization' : 'Follow for notifications';
      btnEl.innerHTML = `<i class="bi ${res.following ? 'bi-bell-fill' : 'bi-bell'}"></i> ${res.following ? 'Following' : 'Follow'}`;
    }
    AppState.showToast(
      res.following ? 'Following Organization' : 'Unfollowed Organization',
      res.following ? 'You will now receive announcements and notifications from this club.' : 'You will no longer receive updates from this club.',
      'info'
    );
  } catch (err) {
    if (window.showAppAlert) showAppAlert(err.message, 'Error', 'error');
  }
};

/* ── Fetch Clubs and Member Counts from Flask Backend ────────── */
async function loadClubsFromBackend() {
  try {
    const [response, countsRes] = await Promise.all([
      fetch('http://localhost:5000/api/clubs'),
      fetch('http://localhost:5000/api/member-counts')
    ]);
    if (window.AppState && AppState.getFollowedClubIds) {
      const fids = await AppState.getFollowedClubIds();
      followedClubIds = new Set(fids);
    }
    
    if (!response.ok) {
      throw new Error('Failed to fetch clubs from backend');
    }
    globalClubs = await response.json();

    // Attach real membership counts from /api/member-counts
    const counts = countsRes.ok ? await countsRes.json() : {};
    globalClubs.forEach(c => { 
      c.member_count = counts[c.id] ?? c.members ?? 0; 
      c.events = c.events ?? 0;
    });
    
    const total = globalClubs.length;
    const active = globalClubs.filter(c => (c.status || 'Active').toLowerCase() === 'active').length;
    const inactive = total - active;

    const totalEl = document.getElementById('badge-total-clubs');
    const activeEl = document.getElementById('badge-active-clubs');
    const inactiveEl = document.getElementById('badge-inactive-clubs');

    if (totalEl) totalEl.textContent = `${total} Total`;
    if (activeEl) activeEl.textContent = `${active} Active`;
    if (inactiveEl) inactiveEl.textContent = `${inactive} Inactive`;

    updateGridCountBadge(globalClubs.length);
    filterClubs(); // Render grid/table once data is loaded
  } catch (error) {
    console.error("Error loading clubs:", error);
    renderGrid([]);
    renderTable([]);
    updateGridCountBadge(0);
  }
}

/* ── Helper to safely update the Grid View count badge ──────── */
function updateGridCountBadge(count) {
  document.querySelectorAll('.tab, button, a').forEach(tab => {
    if (tab.textContent.includes('Grid View')) {
      const badge = tab.querySelector('.badge') || tab.querySelector('span');
      if (badge) {
        badge.textContent = count;
      }
    }
  });
}

/* ── Organization Logo Helper ────────────────────────────────────────── */
function getClubLogoHTML(c, sizeClass = '', inlineStyle = '') {
  const initials = (c.acronym || c.name || 'CO').substring(0, 2).toUpperCase();
  if (c.logo && (c.logo.includes('.') || c.logo.startsWith('data:'))) {
    const src = c.logo.startsWith('data:') ? c.logo : `http://localhost:5000/api/clubs/logo/${encodeURIComponent(c.logo)}`;
    return `<div class="club-logo ${sizeClass}" style="padding:0;overflow:hidden;${inlineStyle}">
      <img src="${src}" alt="${c.name}" style="width:100%;height:100%;object-fit:cover;border-radius:inherit;" onerror="this.style.display='none';this.parentElement.textContent='${initials}';" />
    </div>`;
  }
  return `<div class="club-logo ${sizeClass}" style="${inlineStyle}">${c.logo || initials}</div>`;
}

/* ── Render Club Grid ────────────────────────────────────────── */
function renderGrid(data) {
  const container = document.getElementById('club-grid');
  if (!container) return;
  if (!data || data.length === 0) {
    container.innerHTML = `
      <div class="empty-state" style="grid-column:1/-1;">
        <i class="bi bi-search"></i>
        <div class="empty-state-title">No organizations found</div>
        <div class="empty-state-text">Try a different search term or category.</div>
      </div>`;
    return;
  }
  container.innerHTML = data.map(c => {
    const status = (c.status || 'Active').trim();
    const isActive = status.toLowerCase() === 'active';
    return `
      <div class="club-card" onclick="window.location.href='club-profile.html?id=${c.id}'" style="cursor:pointer;">
        <div class="club-card-head">
          ${getClubLogoHTML(c)}
          <div class="club-meta">
            <div class="club-name">${c.name}</div>
            <div class="club-type">${c.contact_email || 'Organization'}</div>
          </div>
        </div>
        <div class="club-desc">${c.description || 'No description provided.'}</div>
        <div style="font-size:12px;color:var(--color-text-secondary);display:flex;align-items:center;gap:6px;">
          <i class="bi bi-award" style="font-size:13px;color:#f59e0b;"></i>
          <span>President: <strong style="color:var(--color-text-primary);">${c.president || c.president_name || 'Unassigned'}</strong></span>
        </div>
        <div class="club-stats">
          <div class="club-stat"><div class="club-stat-val">${c.member_count ?? 0}</div><div class="club-stat-lbl">Members</div></div>
          <div class="club-stat"><div class="club-stat-val">${c.events ?? 0}</div><div class="club-stat-lbl">Events</div></div>
          <div class="club-stat" style="margin-left:auto;display:flex;align-items:center;gap:6px;">
            ${isNonAdminUser() ? `
              <button type="button" class="btn btn-sm ${followedClubIds.has(c.id) ? 'btn-primary' : 'btn-secondary'}"
                onclick="handleToggleFollowDir(event, ${c.id}, this)"
                title="${followedClubIds.has(c.id) ? 'Unfollow organization' : 'Follow for notifications'}">
                <i class="bi ${followedClubIds.has(c.id) ? 'bi-bell-fill' : 'bi-bell'}"></i>
                ${followedClubIds.has(c.id) ? 'Following' : 'Follow'}
              </button>
            ` : `<span class="badge ${isActive ? 'badge-green' : 'badge-red'}">${status}</span>`}
          </div>
        </div>
      </div>
    `;
  }).join('');
}

/* ── Render Club Table ───────────────────────────────────────── */
function renderTable(data) {
  const tbody = document.getElementById('club-table-body');
  if (!tbody) return;
  if (!data || data.length === 0) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;padding:var(--space-6);color:var(--color-text-muted);">No organizations found.</td></tr>`;
    return;
  }
  tbody.innerHTML = data.map(c => `
    <tr onclick="window.location.href='club-profile.html?id=${c.id}'" style="cursor: pointer;" title="Click to view club profile">
      <td>
        <div style="display:flex;align-items:center;gap:var(--space-3);">
          ${getClubLogoHTML(c, '', 'width:32px;height:32px;font-size:12px;flex-shrink:0;')}
          <div>
            <div style="font-weight:500;">${c.name}</div>
            <div style="font-size:11px;color:var(--color-text-muted);">${c.contact_email || ''}</div>
          </div>
        </div>
      </td>
      <td><span class="badge badge-blue">${c.category || 'Technical'}</span></td>
      <td><span style="font-weight:500;">${c.president || c.president_name || 'Unassigned'}</span></td>
      <td>${c.member_count ?? 0}</td>
      <td><span class="badge ${((c.status || 'Active').toLowerCase() === 'active') ? 'badge-green' : 'badge-red'}">${c.status || 'Active'}</span></td>
    </tr>
  `).join('');
}

/* ── Filter Logic ────────────────────────────────────────────── */
function clearCollegeFilters() {
  document.querySelectorAll('.college-checkbox').forEach(cb => { cb.checked = false; });
  filterClubs();
}
window.clearCollegeFilters = clearCollegeFilters;

function filterClubs() {
  const q   = (document.getElementById('search-clubs')?.value || '').toLowerCase();
  const cat = (document.getElementById('filter-type')?.value || '');

  // Show college checkboxes only when Academic is selected
  const collegeBar = document.getElementById('college-filter-bar');
  const isAcademicSelected = cat.toLowerCase() === 'academic';
  if (collegeBar) {
    collegeBar.style.display = isAcademicSelected ? 'flex' : 'none';
  }
  const selectedColleges = isAcademicSelected
    ? Array.from(document.querySelectorAll('.college-checkbox:checked')).map(cb => cb.value.toLowerCase())
    : [];

  const filtered = globalClubs.filter(c => {
    const pres = (c.president || c.president_name || '').toLowerCase();
    const name = (c.name || '').toLowerCase();
    const desc = (c.description || '').toLowerCase();
    const matchesQuery = !q || name.includes(q) || desc.includes(q) || pres.includes(q);
    const matchesCat = !cat || cat === 'All' || cat === 'All Categories' || (c.category && c.category.toLowerCase() === cat.toLowerCase());
    const matchesCollege = selectedColleges.length === 0 || (c.college && selectedColleges.includes(c.college.toLowerCase()));
    return matchesQuery && matchesCat && matchesCollege;
  });
  
  renderGrid(filtered);
  renderTable(filtered);

  // Update total badge
  const countEl = document.getElementById('stat-total-clubs');
  if (countEl) countEl.textContent = globalClubs.length;
}

/* ── Handle Add Organization Form Submission ─────────────────────────── */
/* ── Auth Header Helper ──────────────────────────────────────── */
function withAuth(extra = {}) {
  let token = null;
  try { token = localStorage.getItem('token'); } catch (e) { /* storage unavailable */ }
  return token ? { ...extra, Authorization: `Bearer ${token}` } : extra;
}

/* ── Handle Add Organization Modal Submission ────────────────────────── */
function setupAddClubForm() {
  const saveBtn = document.getElementById('btn-save-club');
  if (!saveBtn) return;

  saveBtn.addEventListener('click', async () => {
    const name = (document.getElementById('input-club-name')?.value || '').trim();
    const category = document.getElementById('select-club-cat')?.value || 'Technical';
    const description = (document.getElementById('input-club-desc')?.value || '').trim();
    const president = (document.getElementById('input-club-pres')?.value || '').trim();
    const acronym = name.substring(0, 4).toUpperCase();
    
    if (!name) {
      showAppAlert('Club name is required.');
      return;
    }

    const newClub = {
      name,
      acronym,
      category,
      description,
      contact_email: `${acronym.toLowerCase()}@qcu.edu.ph`,
      president
    };

    try {
      const response = await fetch('http://localhost:5000/api/clubs', {
        method: 'POST',
        headers: withAuth({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(newClub)
      });

      if (response.ok) {
        // Close modal and reset fields
        const modal = document.getElementById('modal-add-club');
        if (modal) modal.classList.remove('open');
        
        const nameInput = document.getElementById('input-club-name');
        if (nameInput) nameInput.value = '';
        const descInput = document.getElementById('input-club-desc');
        if (descInput) descInput.value = '';
        const presInput = document.getElementById('input-club-pres');
        if (presInput) presInput.value = '';

        loadClubsFromBackend(); // Instantly refresh grid, table, and counts!
      } else {
        const data = await response.json().catch(() => ({}));
        showAppAlert(data.message || 'Failed to add club.');
      }
    } catch (error) {
      console.error('Error adding club:', error);
      showAppAlert('Could not connect to backend server.');
    }
  });
}

/* ── Form Modal Handlers ─────────────────────────────────────── */
function setupDirectoryForms() {
  // Search input live listener
  const searchInput = document.getElementById('search-clubs');
  if (searchInput) {
    searchInput.addEventListener('input', filterClubs);
  }
  const filterCat = document.getElementById('filter-type');
  if (filterCat) {
    filterCat.addEventListener('change', filterClubs);
  }
  setupAddClubForm();
}

/* ── Init ────────────────────────────────________________────── */
document.addEventListener('DOMContentLoaded', () => {
  loadClubsFromBackend();
  setupDirectoryForms();
  if (typeof setupAnnouncementForm === 'function') {
    setupAnnouncementForm(1);
  }
});