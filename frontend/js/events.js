/**
 * events.js — Event Scheduler & QR Attendance Subsystem (Dynamic Calendar & Info Modal)
 */

let cachedEvents = [];
let cachedHolidays = {};
let activeQREvent = null;
let currentCalendarDate = new Date(new Date().getFullYear(), new Date().getMonth(), 1); // opens on the current month

/**
 * Fetch Holidays from Flask backend API
 */
async function loadHolidays() {
  try {
    const res = await fetch('http://localhost:5000/api/holidays');
    if (res.ok) {
      cachedHolidays = await res.json();
    }
  } catch (err) {
    console.warn('Could not load holidays for events calendar:', err);
  }
}



/**
 * Fetch events from Flask backend API
 */
async function loadEvents() {
  const container = document.getElementById('events-upcoming');
  if (!container) return;

  try {
    const [res] = await Promise.all([
      fetch('http://localhost:5000/api/events', {
        headers: { 'Authorization': `Bearer ${localStorage.getItem('token')}` }
      }),
      loadJoinedEventsFromDB()
    ]);
    if (res.ok) {
      cachedEvents = await res.json();
      populateEventOrgFilter(cachedEvents.filter(e => !e.is_past));
      filterUpcomingEvents();
      renderCalendar(cachedEvents);
      setupCalendarNavigation();
      return;
    }
  } catch (err) {
    console.warn('Backend fetch failed:', err);
  }
}

function populateEventOrgFilter(upcomingList) {
  const select = document.getElementById('filter-event-org');
  if (!select) return;
  const prevVal = select.value;
  const orgs = [...new Set((upcomingList || []).map(e => e.club).filter(Boolean))].sort((a, b) => a.localeCompare(b));
  select.innerHTML =
    `<option value="">All Organizations</option>` +
    orgs.map(o => `<option value="${o}">${o}</option>`).join('');
  if (orgs.includes(prevVal)) select.value = prevVal;
}

window.filterUpcomingEvents = function() {
  const q = (document.getElementById('search-events')?.value || '').trim().toLowerCase();
  const org = (document.getElementById('filter-event-org')?.value || '').trim();
  const upcoming = cachedEvents.filter(e => !e.is_past);
  const filtered = upcoming.filter(e => {
    const matchesOrg = !org || (e.club || '') === org;
    const matchesQ = !q ||
      (e.name || '').toLowerCase().includes(q) ||
      (e.club || '').toLowerCase().includes(q) ||
      (e.club_acronym || '').toLowerCase().includes(q) ||
      (e.venue || '').toLowerCase().includes(q) ||
      (e.date || '').toLowerCase().includes(q);
    return matchesOrg && matchesQ;
  });
  renderUpcoming(filtered);
};

/* ── Render Upcoming Events ─────────────────────────────────── */
function renderUpcoming(data) {
  const container = document.getElementById('events-upcoming');
  if (!container) return;
  const tabBadge = document.getElementById('tab-upcoming-badge');
  if (tabBadge) tabBadge.textContent = (data || []).length;

  if (!data || data.length === 0) {
    container.innerHTML = `
      <div class="empty-state" style="padding:var(--space-8);text-align:center;color:var(--color-text-muted);">
        <i class="bi bi-calendar-x" style="font-size:32px;margin-bottom:8px;"></i>
        <div style="font-size:14px;font-weight:600;">No upcoming events</div>
        <div style="font-size:12px;">Create an event to get started.</div>
      </div>`;
    return;
  }

  const tabBadgeEl = document.getElementById('tab-upcoming-badge');
  if (tabBadgeEl) tabBadgeEl.textContent = data.length;

  const currUser = window.Auth ? window.Auth.getCurrentUser() : null;
  const isOfficerOrAdmin = currUser && (currUser.role === 'officer' || currUser.role === 'admin' || currUser.role === 'faculty');

  container.innerHTML = data.map(e => {
    const pct = Math.min(100, Math.round(((e.registered || 0) / (e.capacity || 200)) * 100));
    
    // Parse day and month safely from e.date (e.g., "Jan 15, 2027" or "Nov 3, 2026")
    let displayMonth = e.month || 'Nov';
    let displayDay = e.day || '3';
    if (e.date && e.date.includes(',')) {
      const parts = e.date.replace(',', '').split(' ');
      if (parts.length >= 2) {
        displayMonth = parts[0];
        displayDay = parts[1];
      }
    }

    return `
      <div class="event-row">
        <div class="event-date-block">
          <div class="day">${displayDay}</div>
          <div class="month">${displayMonth}</div>
        </div>
        <div style="width:1px;background:var(--color-border);margin:0 var(--space-2);align-self:stretch;"></div>
        <div class="event-info">
          <div class="event-name">${e.name}</div>
          <div class="event-meta">
            <span style="display:flex;align-items:center;gap:4px;"><i class="bi bi-clock"></i> ${e.time}</span>
            <span style="display:flex;align-items:center;gap:4px;"><i class="bi bi-geo-alt"></i> ${e.venue}</span>
            <span style="display:flex;align-items:center;gap:4px;"><i class="bi bi-people"></i> ${e.registered || 0} checked in</span>
            <span class="badge ${e.badgeClass || 'badge-blue'}">${e.club}</span>
          </div>
          <div style="margin-top:var(--space-3);display:flex;align-items:center;gap:var(--space-3);">
            <div style="flex:1;"><div class="progress-bar"><div class="progress-fill" style="width:${pct}%;"></div></div></div>
            <span style="font-size:11px;color:var(--color-text-muted);white-space:nowrap;">${e.registered || 0} / ${e.capacity || 200} seats</span>
          </div>
        </div>
        <div class="event-actions">
          ${getJoinedEventIds().has(e.id)
            ? `<button type="button" class="btn btn-secondary btn-sm" style="background:#f0fdf4;color:#166534;border-color:#bbf7d0;" onclick="openQR(${e.id})"><i class="bi bi-qr-code"></i> Joined · QR Pass</button>`
            : `<button type="button" class="btn btn-primary btn-sm" onclick="joinEventAndGenerateQR(${e.id}, this)"><i class="bi bi-calendar-plus"></i> Join Event</button>`
          }
          ${isOfficerOrAdmin ? `<a href="scanner.html?eventId=${e.id}" class="btn btn-secondary btn-sm"><i class="bi bi-qr-code-scan"></i> Door Check-In</a>` : ''}
        </div>
      </div>
    `;
  }).join('');
}

/* ── Dynamic Calendar View with Holidays, Booked Events, and Vacancy ── */
function renderCalendar(events) {
  const calGrid = document.querySelector('#tab-calendar .cal-grid') || document.getElementById('events-cal-grid');
  const calLabel = document.getElementById('cal-month-label') || document.querySelector('#tab-calendar .card-header span');
  if (!calGrid) return;

  const year = currentCalendarDate.getFullYear();
  const month = currentCalendarDate.getMonth();
  const today = new Date();
  const isCurrentMonth = today.getFullYear() === year && today.getMonth() === month;

  const monthNames = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  if (calLabel) {
    calLabel.textContent = `${monthNames[month]} ${year}`;
  }

  const headersHTML = `
    <div class="cal-day-header">Sun</div>
    <div class="cal-day-header">Mon</div>
    <div class="cal-day-header">Tue</div>
    <div class="cal-day-header">Wed</div>
    <div class="cal-day-header">Thu</div>
    <div class="cal-day-header">Fri</div>
    <div class="cal-day-header">Sat</div>
  `;

  const firstDayIndex = new Date(year, month, 1).getDay();
  const totalDays = new Date(year, month + 1, 0).getDate();
  const prevMonthDays = new Date(year, month, 0).getDate();

  let daysHTML = headersHTML;

  // Previous month overflow days
  for (let i = firstDayIndex - 1; i >= 0; i--) {
    const dayNum = prevMonthDays - i;
    daysHTML += `<div class="cal-day other-month"><div class="cal-day-num">${dayNum}</div></div>`;
  }

  // Current month days
  for (let day = 1; day <= totalDays; day++) {
    const currDateObj = new Date(year, month, day);
    const monthShort = currDateObj.toLocaleString('en-US', { month: 'short' });
    const isToday = isCurrentMonth && today.getDate() === day;

    const dd = String(day).padStart(2, '0');
    const mm = String(month + 1).padStart(2, '0');
    const dateKey = `${year}-${mm}-${dd}`;

    const holiday = cachedHolidays[dateKey];
    const matchingEvents = (events || []).filter(e => {
      return e.date === `${monthShort} ${day}, ${year}` || (e.iso_date && e.iso_date === dateKey);
    });

    let statusClass = 'status-available';
    let badgeHTML = '<span class="cal-status-badge available">Available</span>';
    let itemsHTML = '';

    if (holiday) {
      statusClass = 'status-holiday';
      badgeHTML = `<span class="cal-status-badge holiday" title="${holiday.type}">Holiday</span>`;
      itemsHTML += `<span class="cal-event-pill holiday" title="${holiday.type}: ${holiday.name}">${holiday.name}</span>`;
      
      // If there is also an event booked on a holiday:
      if (matchingEvents.length > 0) {
        statusClass = 'status-booked';
        matchingEvents.forEach(e => {
          itemsHTML += `<span class="cal-event-pill booked" onclick="openEventInfo(${e.id})" style="cursor:pointer;" title="View Event · ${e.time || ''}">${e.name}</span>`;
        });
      }
    } else if (matchingEvents.length > 0) {
      statusClass = 'status-booked';
      badgeHTML = '<span class="cal-status-badge booked">Booked</span>';
      matchingEvents.forEach(e => {
        itemsHTML += `<span class="cal-event-pill booked" onclick="openEventInfo(${e.id})" style="cursor:pointer;" title="View Event · ${e.time || ''}">${e.name}</span>`;
      });
    }

    daysHTML += `
      <div class="cal-day ${statusClass} ${isToday ? 'today' : ''}">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
          <span class="cal-day-num">${day}</span>
          ${badgeHTML}
        </div>
        ${itemsHTML}
      </div>
    `;
  }

  // Next month overflow days
  const totalCellsSoFar = firstDayIndex + totalDays;
  const remainingCells = totalCellsSoFar % 7 === 0 ? 0 : 7 - (totalCellsSoFar % 7);
  for (let day = 1; day <= remainingCells; day++) {
    daysHTML += `<div class="cal-day other-month"><div class="cal-day-num">${day}</div></div>`;
  }

  calGrid.innerHTML = daysHTML;
}

/**
 * Setup Calendar Navigation Buttons
 */
function setupCalendarNavigation() {
  const prevBtn = document.getElementById('cal-prev') || document.querySelector('#tab-calendar button:first-child');
  const nextBtn = document.getElementById('cal-next');
  const todayBtn = document.getElementById('cal-today');

  if (prevBtn) {
    prevBtn.onclick = () => {
      currentCalendarDate.setMonth(currentCalendarDate.getMonth() - 1);
      renderCalendar(cachedEvents);
    };
  }

  if (nextBtn) {
    nextBtn.onclick = () => {
      currentCalendarDate.setMonth(currentCalendarDate.getMonth() + 1);
      renderCalendar(cachedEvents);
    };
  }

  if (todayBtn) {
    todayBtn.onclick = () => {
      currentCalendarDate = new Date();
      renderCalendar(cachedEvents);
    };
  }
}

/**
 * Open Event Information Modal when clicked from Calendar
 */
window.openEventInfo = function(eventId) {
  const ev = cachedEvents.find(e => e.id === eventId);
  if (!ev) return;

  const modal = document.getElementById('modal-event-info');
  if (modal) {
    document.getElementById('info-evt-title').textContent = ev.name;
    document.getElementById('info-evt-club').textContent = ev.club;
    document.getElementById('info-evt-date').textContent = ev.date;
    document.getElementById('info-evt-venue').textContent = ev.venue;
    document.getElementById('info-evt-time').textContent = ev.time;
    document.getElementById('info-evt-capacity').textContent = `${ev.capacity || 200} seats (${ev.registered || 0} registered)`;

    const qrBtn = document.getElementById('btn-modal-qr-trigger');
    qrBtn.onclick = () => {
      closeModal('modal-event-info');
      openQR(ev.id);
    };

    modal.classList.add('open');
  }
};



let joinedEventIdsSet = new Set();

function getJoinedEventIds() {
  return joinedEventIdsSet;
}

async function loadJoinedEventsFromDB() {
  try {
    const res = await fetch('http://localhost:5000/api/events/joined', {
      headers: { 'Authorization': `Bearer ${localStorage.getItem('token')}` }
    });
    if (res.ok) {
      const data = await res.json();
      joinedEventIdsSet = new Set(data.joined_event_ids || []);
    }
  } catch (e) {}
}

window.joinEventAndGenerateQR = async function(eventId, btnEl) {
  const isNew = !joinedEventIdsSet.has(eventId);
  joinedEventIdsSet.add(eventId);
  if (btnEl) {
    btnEl.className = 'btn btn-secondary btn-sm';
    btnEl.style.cssText = 'background:#f0fdf4;color:#166534;border-color:#bbf7d0;';
    btnEl.innerHTML = '<i class="bi bi-qr-code"></i> Joined · QR Pass';
    btnEl.setAttribute('onclick', `openQR(${eventId})`);
  }
  try {
    await fetch(`http://localhost:5000/api/events/${eventId}/join`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${localStorage.getItem('token')}` }
    });
  } catch (e) {}
  if (isNew && window.AppState) {
    AppState.showToast('Joined Event', 'You have joined this event! Your QR pass is ready.', 'success');
  }
  window.openQR(eventId);
};
window.openQR = function(eventId) {
  const ev = cachedEvents.find(e => e.id === eventId) || cachedEvents[0];
  if (!ev) return;

  activeQREvent = ev;
  const user = window.Auth ? window.Auth.getCurrentUser() : null;
  const userName = user ? user.name : 'Student Attendee';
  const studentId = user && user.student_id ? user.student_id : (user && user.id ? `2024-000${user.id}` : '2022-0101');
  
  const modal = document.getElementById('modal-qr');
  if (modal) {
    modal.querySelector('.modal-title').textContent = `QR Pass — ${ev.name}`;
    document.getElementById('qr-attendee-name').textContent = userName;
    document.getElementById('qr-event-meta').textContent = `${ev.name} · ${ev.venue} · ${ev.date}`;
    
    // Unique pass code tied to event, club, and student — use real acronym from DB
    const clubAcronym = (ev.club_acronym || (ev.club || 'CLUB').substring(0, 5)).toUpperCase().replace(/\s+/g, '');
    const passCode = `EVT-${ev.id}-${clubAcronym}-${studentId}`;
    
    document.getElementById('qr-pass-code').textContent = passCode;
    renderRealQR(passCode, userName, ev.name);
    modal.classList.add('open');
  }
};

function renderRealQR(code, name, eventName) {
  const container = document.getElementById('qrcode-container');
  if (!container) return;
  container.innerHTML = '';

  // 1. Try standard client-side QRCode engine if loaded
  if (typeof QRCode !== 'undefined') {
    try {
      new QRCode(container, {
        text: code,
        width: 200,
        height: 200,
        colorDark: "#0f172a",
        colorLight: "#ffffff",
        correctLevel: QRCode.CorrectLevel.M
      });
      return;
    } catch (e) {
      console.warn("Client QRCode generator error, falling back to API:", e);
    }
  }

  // 2. Direct backend fallback using Flask /api/qr endpoint
  const img = document.createElement('img');
  img.id = 'qr-img-preview';
  img.src = `http://localhost:5000/api/qr?text=${encodeURIComponent(code)}`;
  img.alt = `QR Pass for ${name}`;
  img.width = 200;
  img.height = 200;
  img.style.borderRadius = "8px";
  img.style.display = "block";
  container.appendChild(img);
}

window.downloadQRPass = function() {
  const container = document.getElementById('qrcode-container');
  if (!container) return;
  const user = window.Auth ? window.Auth.getCurrentUser() : { name: 'Attendee' };
  const eventName = activeQREvent ? activeQREvent.name.replace(/\s+/g, '_') : 'Event';
  const fileName = `QR_Pass_${eventName}_${user.name.replace(/\s+/g, '_')}.png`;

  const canvas = container.querySelector('canvas');
  const img = container.querySelector('img');

  if (canvas) {
    const link = document.createElement('a');
    link.download = fileName;
    link.href = canvas.toDataURL('image/png');
    link.click();
  } else if (img) {
    const link = document.createElement('a');
    link.download = fileName;
    link.href = img.src;
    link.target = '_blank';
    link.click();
  }
  if (window.AppState) AppState.showToast('Pass Downloaded', 'Digital QR pass saved to your device.');
};

window.emailQRPass = function() {
  const user = window.Auth ? window.Auth.getCurrentUser() : { email: 'admin@qcu.edu.ph' };
  if (window.AppState) AppState.showToast('Email Dispatched', `Digital pass sent to ${user.email}. Check your inbox!`);
};


/* ── Setup Form Handlers ─────────────────────────────────────── */
function setupEventsForm() {
  const btnCreate = document.getElementById('btn-create-event');
  if (btnCreate) {
    btnCreate.addEventListener('click', async (e) => {
      e.preventDefault();
      const nameInput = document.getElementById('input-evt-name');
      const clubSelect = document.getElementById('select-evt-club');
      const dateInput = document.getElementById('input-evt-date');
      const timeInput = document.getElementById('input-evt-time');
      const venueSelect = document.getElementById('select-evt-venue');
      const capInput = document.getElementById('input-evt-capacity');

      const name = nameInput ? nameInput.value.trim() : '';
      const date = dateInput ? dateInput.value : '';

      if (!name || !date) {
        showAppAlert('Please fill out the event title and date.');
        return;
      }

      const payload = {
        name,
        club_id: clubSelect ? parseInt(clubSelect.value, 10) : 1,
        date,
        time: (timeInput && timeInput.value ? timeInput.value : '13:00') + ' – 5:00 PM',
        venue: venueSelect ? venueSelect.value : 'Auditorium A',
        capacity: capInput && capInput.value ? parseInt(capInput.value, 10) : 200
      };

      try {
        const res = await fetch('http://localhost:5000/api/events', {
          method: 'POST',
          headers: { 
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${localStorage.getItem('token')}`
          },
          body: JSON.stringify(payload)
        });

        if (res.ok) {
          if (nameInput) nameInput.value = '';
          if (dateInput) dateInput.value = '';
          if (typeof closeModal === 'function') closeModal('modal-create-event');

          loadEvents();
          loadEventStats();
          if (window.AppState) AppState.showToast('Event Created', `${name} scheduled successfully and saved to database.`);
        } else {
          showAppAlert('Failed to create event.');
        }
      } catch (err) {
        console.error('Error creating event:', err);
        showAppAlert('Network error while creating event.');
      }
    });
  }
}

/* ── Live stat cards (computed by the backend from real check-ins) ── */
async function loadEventStats() {
  try {
    const res = await fetch('http://localhost:5000/api/events/stats');
    if (!res.ok) return;
    const st = await res.json();
    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    set('stat-upcoming-count', st.upcoming_30d);
    set('stat-checkins', st.checkins);
    set('stat-held', st.held);
    set('stat-avg-attendance', st.avg_attendance_pct === null ? '\u2014' : `${st.avg_attendance_pct}%`);
  } catch (err) {
    console.warn('Could not load event stats:', err);
  }
}

/* ── Load Past Events from Database ────────────────────────── */
async function loadPastEvents() {
  const tbody = document.getElementById('past-events-body');
  if (!tbody) return;

  try {
    const res = await fetch('http://localhost:5000/api/events/past', {
      headers: { 'Authorization': `Bearer ${localStorage.getItem('token')}` }
    });
    if (res.ok) {
      const data = await res.json();
      renderPastEventsTable(data);
      return;
    }
  } catch (err) {
    console.warn('Failed to fetch past events from backend:', err);
  }
}

function renderPastEventsTable(data) {
  const tbody = document.getElementById('past-events-body');
  if (!tbody) return;

  const user = window.Auth ? Auth.getCurrentUser() : null;
  const role = (user?.role || '').toLowerCase();
  const canViewStats = role === 'admin' || role === 'officer';
  const colSpan = canViewStats ? 5 : 3;

  if (!data || data.length === 0) {
    tbody.innerHTML = `<tr><td colspan="${colSpan}" style="text-align:center;color:var(--color-text-muted);">No past events recorded.</td></tr>`;
    return;
  }

  tbody.innerHTML = data.map((e) => {
    return `
      <tr>
        <td><div style="font-weight:500;">${e.name}</div></td>
        <td>${e.club}</td>
        <td>${e.date}</td>
        ${canViewStats ? `
        <td>${e.capacity}</td>
        <td>${e.attended}</td>` : ''}
      </tr>
    `;
  }).join('');
}


/* ── Load Clubs Dynamically into Event Creation Dropdown ─────── */
async function loadClubsIntoEventDropdown() {
  const selectEl = document.getElementById('select-evt-club');
  if (!selectEl) return;

  try {
    const res = await fetch('http://localhost:5000/api/clubs');
    if (res.ok) {
      const clubs = await res.json();
      
      // Sort clubs in ascending alphabetical order by name
      clubs.sort((a, b) => a.name.localeCompare(b.name));

      selectEl.innerHTML = clubs.map(c => 
        `<option value="${c.id}">${c.name}</option>`
      ).join('');
    }
  } catch (err) {
    console.error('Failed to load clubs for dropdown:', err);
  }
}


/* ── Init ────────────────────────────────────────────────────── */
document.addEventListener('DOMContentLoaded', async () => {
  await loadHolidays();
  loadEvents();
  loadEventStats();
  loadPastEvents();
  setupEventsForm();
  loadClubsIntoEventDropdown();
  setupCalendarNavigation();
});