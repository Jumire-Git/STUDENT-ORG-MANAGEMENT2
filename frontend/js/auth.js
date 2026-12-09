/**
 * Authentication helper connecting the frontend to the Flask backend database
 * and automatically synchronizing user sessions and permissions across all pages.
 */
const Auth = {
  async login(email, password) {
    try {
      const res = await fetch('http://localhost:5000/api/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password })
      });
      const data = await res.json();

      if (res.ok && data.token) {
        localStorage.setItem('token', data.token);
        localStorage.setItem('currentUser', JSON.stringify(data.user));
        return { success: true, user: data.user };
      } else {
        return { success: false, message: data.error || 'Invalid email or password.' };
      }
    } catch (err) {
      console.error('Login error:', err);
      return { success: false, message: 'Could not connect to the backend server.' };
    }
  },

  logout() {
    localStorage.removeItem('token');
    localStorage.removeItem('currentUser');
    
    // Handle redirect depending on whether we are in root or /pages/
    const isInsidePages = window.location.pathname.includes('/pages/');
    window.location.href = isInsidePages ? 'login.html' : 'frontend/pages/login.html';
  },

  getCurrentUser() {
    try {
      const stored = localStorage.getItem('currentUser');
      return stored ? JSON.parse(stored) : null;
    } catch {
      return null;
    }
  },

  async fetchCurrentUser() {
    const token = localStorage.getItem('token');
    if (!token) return null;

    try {
      const res = await fetch('http://localhost:5000/api/me', {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) {
        const data = await res.json();
        if (data.user) {
          localStorage.setItem('currentUser', JSON.stringify(data.user));
          return data.user;
        }
      }
    } catch (err) {
      console.error('Session check error:', err);
    }
    return null;
  }
};

window.Auth = Auth;

// ==========================================
// GLOBAL AUTO-SYNC ACROSS ALL PAGES
// ==========================================
document.addEventListener('DOMContentLoaded', async () => {
  // Skip session check if we are on the login page
  if (window.location.pathname.includes('login.html')) return;

  let user = JSON.parse(localStorage.getItem('currentUser'));

  if (window.Auth) {
    const verifiedUser = await Auth.fetchCurrentUser();
    if (verifiedUser) {
      user = verifiedUser;
    }
  }

  if (user) {
    // 1. Update all sidebar user names across any page
    document.querySelectorAll('.auth-user-name, .user-name').forEach(el => {
      el.textContent = user.name;
    });

    // 2. Update all sidebar roles across any page
    document.querySelectorAll('.auth-user-role, .user-role').forEach(el => {
      el.textContent = user.role.charAt(0).toUpperCase() + user.role.slice(1);
    });

    // 3. Update avatar initials across any page
    document.querySelectorAll('.auth-user-avatar').forEach(el => {
      const initials = user.name.split(' ').map(n => n[0]).join('').substring(0, 2).toUpperCase();
      el.textContent = initials;
    });

    // 4. Update dashboard greeting name if present
    const welcomeName = document.getElementById('welcome-user-name');
    if (welcomeName) {
      welcomeName.textContent = user.name.split(' ')[0];
    }

    // 5. Enforce Role-Based Visibility across sidebar, data-roles, and action buttons
    _applyRoleVisibility(user);

    // 6. Wire up navbar profile sign-out dropdown
    _attachUserCardDropdown();

  } else {
    // Not logged in, redirect to login page safely
    const isInsidePages = window.location.pathname.includes('/pages/');
    window.location.href = isInsidePages ? 'login.html' : 'frontend/pages/login.html';
  }
});

// ==========================================
// ROLE-BASED UI VISIBILITY
// ==========================================
function _applyRoleVisibility(user) {
  const role = (user?.role || '').toLowerCase();
  if (!role) return;

  // 1. Hide QR Scanner sidebar link for Student and Faculty
  if (role === 'student' || role === 'faculty') {
    document.querySelectorAll('.sidebar-nav a[href*="scanner.html"]').forEach(el => {
      el.style.display = 'none';
    });
  }

  // 2. Enforce data-roles="..." attributes globally
  document.querySelectorAll('[data-roles]').forEach(el => {
    const allowed = el.dataset.roles.split(',').map(r => r.trim().toLowerCase());
    if (!allowed.includes(role)) {
      el.style.display = 'none';
    }
  });

  // 3. Hide role-restricted action buttons
  if (role === 'student') {
    document.querySelectorAll('.admin-only, .officer-only, #btn-add-club, #btn-create-announcement, #btn-create-event').forEach(el => {
      el.style.display = 'none';
    });
  } else if (role === 'faculty') {
    document.querySelectorAll('.admin-only, .officer-only, #btn-add-club, #btn-create-announcement, #btn-create-event').forEach(el => {
      el.style.display = 'none';
    });
  } else if (role === 'officer') {
    document.querySelectorAll('.admin-only, #btn-add-club').forEach(el => {
      el.style.display = 'none';
    });
  }
}

// ==========================================
// NAVBAR PROFILE SIGN-OUT DROPDOWN
// ==========================================
function _attachUserCardDropdown() {
  const topbarAvatar = document.querySelector('.topbar-right .avatar.auth-user-avatar');
  if (!topbarAvatar) return;

  topbarAvatar.setAttribute('title', 'Account');
  topbarAvatar.setAttribute('role', 'button');
  topbarAvatar.setAttribute('tabindex', '0');

  const topbarRight = topbarAvatar.closest('.topbar-right');
  const user = Auth.getCurrentUser() || {};
  const name = user.name || 'User';
  const email = user.email || '';
  const role = user.role ? user.role.charAt(0).toUpperCase() + user.role.slice(1) : 'Member';

  let dropdown = document.getElementById('navbar-profile-dropdown');
  if (!dropdown) {
    dropdown = document.createElement('div');
    dropdown.id = 'navbar-profile-dropdown';
    dropdown.className = 'navbar-profile-dropdown';
    dropdown.innerHTML = `
      <div class="navbar-profile-header">
        <div class="navbar-profile-name" id="nav-dd-name"></div>
        <div class="navbar-profile-email" id="nav-dd-email"></div>
        <span class="navbar-profile-role" id="nav-dd-role"></span>
      </div>
      <button id="btn-user-logout" type="button" class="navbar-profile-signout">
        <i class="bi bi-box-arrow-right"></i> Sign Out
      </button>
    `;
    if (topbarRight) topbarRight.appendChild(dropdown);
    else document.body.appendChild(dropdown);
  }

  const nameEl = dropdown.querySelector('#nav-dd-name');
  const emailEl = dropdown.querySelector('#nav-dd-email');
  const roleEl = dropdown.querySelector('#nav-dd-role');
  if (nameEl) nameEl.textContent = name;
  if (emailEl) emailEl.textContent = email;
  if (roleEl) roleEl.textContent = role;

  if (!topbarAvatar.dataset.dropdownBound) {
    topbarAvatar.dataset.dropdownBound = 'true';

    topbarAvatar.addEventListener('click', (e) => {
      e.stopPropagation();
      dropdown.classList.toggle('open');
    });

    dropdown.querySelector('#btn-user-logout')?.addEventListener('click', (e) => {
      e.stopPropagation();
      Auth.logout();
    });

    document.addEventListener('click', (e) => {
      if (!dropdown.contains(e.target) && !topbarAvatar.contains(e.target)) {
        dropdown.classList.remove('open');
      }
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') dropdown.classList.remove('open');
    });
  }
}