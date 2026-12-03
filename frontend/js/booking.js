/**
 * booking.js — Resource & Facility Booking Subsystem (Dynamic Calendar & Real-Time Sync)
 */

const STATUS_BADGE = {
  Pending:  'badge-amber',
  Approved: 'badge-green',
  Denied:   'badge-red',
  Rejected: 'badge-red',
};

const STATUS_ICON = {
  Pending:  'bi-clock',
  Approved: 'bi-check-circle',
  Denied:   'bi-x-circle',
  Rejected: 'bi-x-circle',
};

let currentStatusFilter = 'All';
let cachedBookings = [];
let cachedVenues = [];
let cachedHolidays = {};
let currentUser = null;

// Calendar navigation state (defaults to January 2027)
let currentCalendarDate = new Date(2027, 0, 1); 

function getAuthHeaders(includeContentType = false) {
  const token = localStorage.getItem('token');
  const headers = {};
  if (token && token !== 'null' && token !== 'undefined') {
    headers['Authorization'] = `Bearer ${token}`;
  }
  if (includeContentType) {
    headers['Content-Type'] = 'application/json';
  }
  return headers;
}

/**
 * Get active user session directly from auth.js local storage sync
 */
function getActiveUser() {
  try {
    const raw = localStorage.getItem('currentUser');
    if (raw) {
      return JSON.parse(raw);
    }
  } catch (err) {
    console.error('Error parsing currentUser from localStorage:', err);
  }
  return null;
}

/**
 * Enforce role access control strictly using auth session data
 */
function enforceRoleAccess() {
  currentUser = getActiveUser();
  const isAdmin = currentUser && (currentUser.role || '').toLowerCase() === 'admin';
  // All users can submit new booking requests, view all booked slots on the calendar,
  // and see their own booking requests ("My Requests" for non-admins, "All Requests" for Admins).
  document.querySelectorAll('button, a').forEach(el => {
    if (el.textContent.includes('New Booking Request')) {
      el.style.display = '';
    }
    if (el.textContent.includes('All Requests') || el.textContent.includes('My Requests')) {
      el.style.display = '';
      if (!isAdmin) {
        const badge = el.querySelector('.tab-count-all, .tab-count');
        const countHtml = badge ? badge.outerHTML : '';
        el.innerHTML = `<i class="bi bi-list-check"></i> My Requests ${countHtml}`;
      }
    }
  });
  const requestsPanel = document.getElementById('tab-requests');
  if (requestsPanel) requestsPanel.style.display = '';
}

/**
 * Fetch Venues from Backend and Render Cards
 */
async function loadVenues() {
  const venuesGrid = document.getElementById('venues-only-grid');
  const equipGrid = document.getElementById('equipment-only-grid');
  if (!venuesGrid && !equipGrid) return;

  try {
    const res = await fetch('http://localhost:5000/api/venues', {
      headers: getAuthHeaders()
    });
    if (res.ok) {
      cachedVenues = await res.json();

      // Update Total Venues Stat Card dynamically
      const venuesStatEl = document.getElementById('stat-total-venues');
      if (venuesStatEl) venuesStatEl.textContent = cachedVenues.length;

      currentUser = getActiveUser();
      const isAdmin = currentUser && (currentUser.role || '').toLowerCase() === 'admin';

      const renderCard = (v) => {
        const isAvail = (v.availability || 'Available').toLowerCase() === 'available';
        const isEquip = (v.type || '').toLowerCase() === 'equipment';
        return `
          <div class="venue-card">
            <div class="venue-card-img" style="position:relative;">
              <i class="bi ${isEquip ? 'bi-projector' : v.type === 'Space' ? 'bi-map' : 'bi-easel'}"></i>
              ${isAdmin ? `
                <button type="button" class="icon-btn" title="Edit ${v.name}" onclick="openVenueModal(${v.id})"
                  style="position:absolute;top:8px;right:8px;background:rgba(255,255,255,0.92);box-shadow:0 1px 4px rgba(0,0,0,0.12);">
                  <i class="bi bi-pencil"></i>
                </button>
              ` : ''}
            </div>
            <div class="venue-card-body">
              <div class="venue-name">${v.name}</div>
              <div class="venue-meta">
                <i class="bi ${isEquip ? 'bi-box-seam' : 'bi-people'}"></i> ${isEquip ? 'Units' : 'Cap.'} ${v.capacity || 'N/A'} &nbsp;&nbsp;
                <span class="badge ${isAvail ? 'badge-green' : 'badge-red'}" style="margin-left:auto;">${isAvail ? 'Available' : 'Unavailable'}</span>
              </div>
            </div>
          </div>
        `;
      };

      const onlyVenues = cachedVenues.filter(v => (v.type || '').toLowerCase() !== 'equipment');
      const onlyEquip  = cachedVenues.filter(v => (v.type || '').toLowerCase() === 'equipment');

      if (venuesGrid) {
        venuesGrid.innerHTML = onlyVenues.length
          ? onlyVenues.map(renderCard).join('')
          : `<div style="grid-column:1/-1;color:var(--color-text-muted);font-size:13px;">No campus venues yet.</div>`;
      }
      if (equipGrid) {
        equipGrid.innerHTML = onlyEquip.length
          ? onlyEquip.map(renderCard).join('')
          : `<div style="grid-column:1/-1;color:var(--color-text-muted);font-size:13px;">No equipment items yet.</div>`;
      }

      // Sync New Booking Request dropdown with Available venues & equipment
      const venueSelect = document.getElementById('select-booking-venue');
      if (venueSelect) {
        const availVenues = onlyVenues.filter(v => (v.availability || 'Available').toLowerCase() === 'available');
        const availEquip  = onlyEquip.filter(v => (v.availability || 'Available').toLowerCase() === 'available');
        venueSelect.innerHTML = `
          <optgroup label="Campus Venues">
            ${availVenues.map(v => `<option value="${v.name}" data-type="${v.type}">${v.name} (Cap. ${v.capacity})</option>`).join('')}
          </optgroup>
          <optgroup label="Equipment">
            ${availEquip.map(v => `<option value="${v.name}" data-type="Equipment">${v.name} (${v.capacity} units)</option>`).join('')}
          </optgroup>
        `;
        toggleAdditionalEquipmentField();
        if (!venueSelect.dataset.equipToggleBound) {
          venueSelect.dataset.equipToggleBound = 'true';
          venueSelect.addEventListener('change', toggleAdditionalEquipmentField);
        }
      }

      // Disable booking for today and past dates (min = tomorrow)
      setMinBookingDateTomorrow();
    }
  } catch (err) {
    console.error('Error loading venues:', err);
  }
}

function getTomorrowIso() {
  const t = new Date();
  t.setDate(t.getDate() + 1);
  const y = t.getFullYear();
  const m = String(t.getMonth() + 1).padStart(2, '0');
  const d = String(t.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function setMinBookingDateTomorrow() {
  const dateInput = document.getElementById('input-booking-date');
  if (dateInput) {
    dateInput.min = getTomorrowIso();
  }
}

function toggleAdditionalEquipmentField() {
  const venueSelect = document.getElementById('select-booking-venue');
  const equipGroup = document.getElementById('booking-additional-equip-group');
  const equipInput = document.getElementById('input-booking-equip');
  if (!venueSelect || !equipGroup) return;
  const selectedOpt = venueSelect.options[venueSelect.selectedIndex];
  const isEquip = selectedOpt && (selectedOpt.dataset.type || '').toLowerCase() === 'equipment';
  equipGroup.style.display = isEquip ? 'none' : '';
  if (isEquip && equipInput) equipInput.value = '';
}

window.openVenueModal = function(venueId = null) {
  const titleEl = document.getElementById('modal-venue-title');
  const idEl = document.getElementById('venue-edit-id');
  const nameEl = document.getElementById('input-venue-name');
  const typeEl = document.getElementById('select-venue-type');
  const capEl = document.getElementById('input-venue-capacity');
  const availEl = document.getElementById('select-venue-availability');

  if (venueId) {
    const v = cachedVenues.find(x => x.id === venueId);
    if (!v) return;
    if (titleEl) titleEl.textContent = 'Edit Venue / Equipment';
    if (idEl) idEl.value = v.id;
    if (nameEl) nameEl.value = v.name || '';
    if (typeEl) typeEl.value = v.type || 'Room';
    if (capEl) capEl.value = v.capacity || 1;
    if (availEl) availEl.value = v.availability || 'Available';
  } else {
    if (titleEl) titleEl.textContent = 'Add Venue / Equipment';
    if (idEl) idEl.value = '';
    if (nameEl) nameEl.value = '';
    if (typeEl) typeEl.value = 'Room';
    if (capEl) capEl.value = 50;
    if (availEl) availEl.value = 'Available';
  }
  if (typeof openModal === 'function') openModal('modal-venue');
};

window.saveVenueForm = async function() {
  const id = document.getElementById('venue-edit-id')?.value;
  const name = (document.getElementById('input-venue-name')?.value || '').trim();
  const type = document.getElementById('select-venue-type')?.value || 'Room';
  const capacity = parseInt(document.getElementById('input-venue-capacity')?.value || '1', 10);
  const availability = document.getElementById('select-venue-availability')?.value || 'Available';

  if (!name) {
    showAppAlert('Please enter a name for the venue or equipment.');
    return;
  }

  const url = id ? `http://localhost:5000/api/venues/${id}` : 'http://localhost:5000/api/venues';
  const method = id ? 'PUT' : 'POST';

  try {
    const res = await fetch(url, {
      method,
      headers: getAuthHeaders(true),
      body: JSON.stringify({ name, type, capacity, availability }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showAppAlert(data.error || data.message || 'Could not save venue/equipment.', 'Error', 'error');
      return;
    }
    if (typeof closeModal === 'function') closeModal('modal-venue');
    if (window.AppState) AppState.showToast('Saved', data.message || 'Venue/Equipment saved!', 'success');
    await loadVenues();
  } catch (err) {
    showAppAlert('Network error while saving venue/equipment.', 'Error', 'error');
  }
};

async function loadHolidays() {
  try {
    const res = await fetch('http://localhost:5000/api/holidays', {
      headers: getAuthHeaders()
    });
    if (res.ok) {
      cachedHolidays = await res.json();
    }
  } catch (err) {
    console.error('Error loading holidays:', err);
  }
}

/**
 * Fully Dynamic Calendar Grid Renderer maintaining exact design and dimensions
 */
function renderCalendar(bookings) {
  const calGrid = document.querySelector('.cal-grid');
  const calLabel = document.getElementById('cal-label');
  const venueFilterSelect = document.getElementById('cal-venue-filter');
  if (!calGrid) return;

  const year = currentCalendarDate.getFullYear();
  const month = currentCalendarDate.getMonth(); // 0-11
  const selectedVenue = venueFilterSelect ? venueFilterSelect.value : 'all';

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

  // Previous month spillover days
  for (let i = firstDayIndex - 1; i >= 0; i--) {
    const dayNum = prevMonthDays - i;
    daysHTML += `<div class="cal-day other-month"><div class="cal-day-num">${dayNum}</div></div>`;
  }

  let relevantBookings = bookings;
  if (selectedVenue && selectedVenue !== 'all') {
    relevantBookings = bookings.filter(b => b.venue === selectedVenue);
  }

  // Current month days
  for (let day = 1; day <= totalDays; day++) {
    const currDateObj = new Date(year, month, day);
    const monthShort = currDateObj.toLocaleString('en-US', { month: 'short' });
    const mm = String(month + 1).padStart(2, '0');
    const dd = String(day).padStart(2, '0');
    const dateKey = `${year}-${mm}-${dd}`;

    const holiday = cachedHolidays[dateKey];
    const dayBookings = relevantBookings.filter(b => {
      return b.date.includes(`${monthShort} ${day},`) || b.date === `${monthShort} ${day}, ${year}`;
    });

    const approvedBooking = dayBookings.find(b => b.status === 'Approved');
    const pendingBooking = dayBookings.find(b => b.status === 'Pending');

    let statusClass = 'status-available';
    let badgeHTML = '<span class="cal-status-badge available">Available</span>';
    let eventPillHTML = '';

    if (holiday) {
      statusClass = 'status-holiday';
      badgeHTML = `<span class="cal-status-badge" style="background:#dbeafe;color:#1e40af;" title="${holiday.type}">Holiday</span>`;
      eventPillHTML = `<span class="cal-event-pill" style="background:#dbeafe;color:#1e40af;font-size:10px;" title="${holiday.name}">${holiday.name}</span>`;
    } else if (approvedBooking) {
      statusClass = 'status-booked';
      badgeHTML = '<span class="cal-status-badge booked">Booked</span>';
      eventPillHTML = `<span class="cal-event-pill booked" onclick="openBookingInfo(${approvedBooking.id})" style="cursor:pointer;" title="View details">${approvedBooking.club} · ${approvedBooking.venue}</span>`;
    } else if (pendingBooking) {
      statusClass = 'status-pending';
      badgeHTML = '<span class="cal-status-badge pending">Pending</span>';
      eventPillHTML = `<span class="cal-event-pill pending" onclick="openBookingInfo(${pendingBooking.id})" style="cursor:pointer;" title="View details">${pendingBooking.club} · ${pendingBooking.venue}</span>`;
    }

    daysHTML += `
      <div class="cal-day ${statusClass}">
        <div class="cal-day-num">${day}</div>
        ${badgeHTML}
        ${eventPillHTML}
      </div>
    `;
  }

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
  const prevBtn = document.getElementById('cal-prev');
  const nextBtn = document.getElementById('cal-next');
  const todayBtn = document.getElementById('cal-today');

  if (prevBtn) {
    prevBtn.onclick = () => {
      currentCalendarDate.setMonth(currentCalendarDate.getMonth() - 1);
      renderCalendar(cachedBookings);
    };
  }

  if (nextBtn) {
    nextBtn.onclick = () => {
      currentCalendarDate.setMonth(currentCalendarDate.getMonth() + 1);
      renderCalendar(cachedBookings);
    };
  }

  if (todayBtn) {
    todayBtn.onclick = () => {
      currentCalendarDate = new Date(); // Syncs to today's real-time date
      renderCalendar(cachedBookings);
    };
  }
}

/**
 * Fetch Bookings and Render Table + Calendar in Real Time
 */
async function renderBookings(filterStatus = currentStatusFilter) {
  currentStatusFilter = filterStatus;
  const tbody = document.getElementById('bookings-table-body');
  if (!tbody) return;

  try {
    const res = await fetch('http://localhost:5000/api/bookings', {
      headers: getAuthHeaders()
    });
    if (res.ok) {
      cachedBookings = await res.json();
    }
  } catch (err) {
    console.error('Error loading bookings:', err);
    cachedBookings = [];
  }

  renderCalendar(cachedBookings);

  const data = filterStatus === 'All' ? cachedBookings : cachedBookings.filter(b => b.status === filterStatus);

  const pendingCount = cachedBookings.filter(b => b.status === 'Pending').length;
  const approvedCount = cachedBookings.filter(b => b.status === 'Approved').length;
  const deniedCount = cachedBookings.filter(b => b.status === 'Denied' || b.status === 'Rejected').length;

  // ── UPDATE STAT CARDS DYNAMICALLY ──
  const venuesStatEl = document.getElementById('stat-total-venues');
  if (venuesStatEl) venuesStatEl.textContent = cachedVenues.length || 8;

  const pendingStatEl = document.getElementById('stat-pending-count');
  if (pendingStatEl) pendingStatEl.textContent = pendingCount;

  const approvedStatEl = document.getElementById('stat-approved-count');
  if (approvedStatEl) approvedStatEl.textContent = approvedCount;

  const deniedStatEl = document.getElementById('stat-denied-count');
  if (deniedStatEl) deniedStatEl.textContent = deniedCount;
  // ────────────────────────────────────

  const _cuCount = getActiveUser();
  const _isAdminCount = _cuCount && (_cuCount.role || '').toLowerCase() === 'admin';
  const _scopedBookings = _isAdminCount
    ? cachedBookings
    : cachedBookings.filter(b => _cuCount && Number(b.user_id) === Number(_cuCount.id));

  document.querySelectorAll('.tab-count-pending').forEach(el => el.textContent = _scopedBookings.filter(b => b.status === 'Pending').length);
  document.querySelectorAll('.tab-count-approved').forEach(el => el.textContent = _scopedBookings.filter(b => b.status === 'Approved').length);
  document.querySelectorAll('.tab-count-denied').forEach(el => el.textContent = _scopedBookings.filter(b => b.status === 'Rejected' || b.status === 'Denied').length);
  document.querySelectorAll('.tab-count-all, .tab-count').forEach(el => el.textContent = _scopedBookings.length);
  
  if (data.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:var(--color-text-muted);padding:var(--space-8);">No bookings found for "${filterStatus}".</td></tr>`;
    return;
  }

  currentUser = getActiveUser();
  const role = currentUser && currentUser.role ? currentUser.role.toLowerCase() : 'admin';
  const isAdmin = role === 'admin';

  // Non-admins see only their own requests in the My Requests table (Calendar still shows all booked slots)
  const visibleData = isAdmin
    ? data
    : data.filter(b => currentUser && Number(b.user_id) === Number(currentUser.id));

  if (visibleData.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:var(--color-text-muted);padding:var(--space-8);">${isAdmin ? `No bookings found for "${filterStatus}".` : 'You have not submitted any booking requests yet.'}</td></tr>`;
    return;
  }

  // Always show Pending approvals at the top
  const sortedData = [...visibleData].sort((a, b) => {
    const aPending = (a.status || '').toLowerCase() === 'pending' ? 0 : 1;
    const bPending = (b.status || '').toLowerCase() === 'pending' ? 0 : 1;
    return aPending - bPending;
  });

  tbody.innerHTML = sortedData.map((b) => `
    <tr>
      <td style="color:var(--color-text-muted);font-size:12px;font-family:monospace;">${b.ref}</td>
      <td>
        <div style="font-weight:500;">${b.club}</div>
        <div style="font-size:11px;color:var(--color-text-muted);">${b.requester}</div>
      </td>
      <td>
        <div style="font-weight:500;">${b.venue}</div>
        ${b.equipment ? `<div style="font-size:11px;color:var(--color-text-muted);">${b.equipment}</div>` : ''}
      </td>
      <td>
        <div>${b.date}</div>
        <div style="font-size:11px;color:var(--color-text-muted);">${b.time}</div>
      </td>
      <td>${b.purpose}</td>
      <td>
        <span class="badge ${STATUS_BADGE[b.status] || 'badge-neutral'}">
          <i class="bi ${STATUS_ICON[b.status] || 'bi-info-circle'}"></i> ${b.status}
        </span>
      </td>
      <td>
        <div style="display:flex;gap:6px;align-items:center;">
          <button type="button" class="action-icon-btn action-icon-view" onclick="viewBookingDetails(${b.id})" title="View Details" aria-label="View Details">
            <i class="bi bi-eye"></i>
          </button>
          ${isAdmin && b.status === 'Pending' ? `
            <button type="button" class="action-icon-btn action-icon-approve" onclick="updateBookingStatus(${b.id}, 'Approved')" title="Approve Request" aria-label="Approve Request">
              <i class="bi bi-check-lg"></i>
            </button>
            <button type="button" class="action-icon-btn action-icon-reject" onclick="updateBookingStatus(${b.id}, 'Rejected')" title="Reject Request" aria-label="Reject Request">
              <i class="bi bi-x-lg"></i>
            </button>
          ` : ''}
        </div>
      </td>
    </tr>
  `).join('');

};

/**
 * Admin Action: Approve or Reject Booking
 */
window.updateBookingStatus = async function(id, status) {
  try {
    const res = await fetch(`http://localhost:5000/api/bookings/${id}/status`, {
      method: 'PUT',
      headers: getAuthHeaders(true),
      body: JSON.stringify({ status })
    });
    if (res.ok) {
      renderBookings();
      showAppAlert(`Booking request has been successfully ${status === 'Approved' ? 'approved' : 'rejected'}`);
    } else {
      showAppAlert('Failed to update booking status.');
    }
  } catch (err) {
    console.error('Error updating status:', err);
    showAppAlert('Network error while updating status.');
  }
};

window.viewBookingDetails = function(bookingIdOrRef) {
  let b = null;
  if (typeof bookingIdOrRef === 'number') {
    b = cachedBookings.find(x => x.id === bookingIdOrRef);
  } else {
    b = cachedBookings.find(x => x.ref === bookingIdOrRef || `#BK-0${x.id + 40}` === bookingIdOrRef);
  }
  
  if (b) {
    openBookingInfo(b.id);
  }
};

/**
 * Setup form submit handlers
 */
function setupBookingForm() {
  currentUser = getActiveUser();
  // All logged-in users can submit booking requests

  const bookingDateInput = document.getElementById('input-booking-date');
  if (bookingDateInput) {
    bookingDateInput.addEventListener('change', () => {
      const selectedDate = bookingDateInput.value;
      if (selectedDate && cachedHolidays && cachedHolidays[selectedDate]) {
        const holiday = cachedHolidays[selectedDate];
        showAppAlert(`You cannot book on a holiday (${holiday.name}). Please select another date.`, 'Holiday Unavailable', 'error');
        bookingDateInput.value = '';
      }
    });
  }

  let submitBtn = document.getElementById('btn-submit-booking');
  if (!submitBtn) {
    const buttons = document.querySelectorAll('.modal button, button');
    submitBtn = Array.from(buttons).find(b => b.textContent.includes('Submit'));
  }

  if (submitBtn) {
    submitBtn.addEventListener('click', async (e) => {
      e.preventDefault();

      const clubSelect = document.getElementById('select-booking-club') || document.querySelector('select');
      const venueSelect = document.getElementById('select-booking-venue') || document.querySelectorAll('select')[1];
      const dateInput = document.getElementById('input-booking-date') || document.querySelector('input[type="date"]');
      const startInput = document.getElementById('input-booking-start');
      const endInput = document.getElementById('input-booking-end');
      const purposeInput = document.getElementById('input-booking-purpose') || document.querySelector('textarea');
      const equipInput = document.getElementById('input-booking-equip');

      const venue = venueSelect ? venueSelect.value : '';
      const dateVal = dateInput ? dateInput.value : '';
      const purpose = purposeInput ? purposeInput.value.trim() : '';

      if (!dateVal || !purpose) {
        showAppAlert('Please fill out the booking date and purpose.');
        return;
      }

      // Disallow booking for today and past dates
      if (dateVal < getTomorrowIso()) {
        showAppAlert('Bookings must be scheduled at least 1 day in advance (today and past dates are disabled).', 'Invalid Date', 'error');
        return;
      }

      // Disallow booking on holidays
      if (cachedHolidays && cachedHolidays[dateVal]) {
        const holiday = cachedHolidays[dateVal];
        showAppAlert(`You cannot book on a holiday (${holiday.name}). Please select another date.`, 'Holiday Unavailable', 'error');
        return;
      }

      let formattedDate = dateVal;
      try {
        const d = new Date(dateVal);
        if (!isNaN(d.getTime())) {
          formattedDate = d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
        }
      } catch (err) {
        console.warn('Date parsing fallback used:', err);
      }

      currentUser = getActiveUser();
      const payload = {
        club: clubSelect ? clubSelect.value : 'CSSG',
        venue: venue,
        date: formattedDate,
        startTime: startInput ? startInput.value : '1:00 PM',
        endTime: endInput ? endInput.value : '5:00 PM',
        purpose: purpose,
        equipment: equipInput ? equipInput.value.trim() : '',
        userId: currentUser ? currentUser.id : 1
      };

      try {
        const res = await fetch('http://localhost:5000/api/bookings', {
          method: 'POST',
          headers: getAuthHeaders(true),
          body: JSON.stringify(payload)
        });

        const result = await res.json();

        if (res.ok) {
          if (purposeInput) purposeInput.value = '';
          if (equipInput) equipInput.value = '';
          
          if (typeof closeModal === 'function') {
            closeModal('modal-booking');
          } else {
            const modal = document.getElementById('modal-booking');
            if (modal) modal.style.display = 'none';
          }

          renderBookings();
          showAppAlert('Your booking request has been queued and routed to Admin for approval. Please wait for an email confirmation before it appears on the availability calendar.');
        } else {
          showAppAlert('Failed to submit booking: ' + (result.error || 'Unknown error'));
        }
      } catch (err) {
        console.error('Error submitting booking:', err);
        showAppAlert('Network error while submitting booking.');
      }
    });
  }
}

/**
 * Open Centered CSS Modal for Booking / Calendar Event Details
 */
window.openBookingInfo = function(bookingId) {
  const b = cachedBookings.find(x => x.id === bookingId);
  if (!b) return;

  document.getElementById('info-bk-title').textContent = b.purpose || 'Reservation Details';
  document.getElementById('info-bk-club').textContent = b.club || 'Campus Organization';
  document.getElementById('info-bk-ref').textContent = b.ref || `#BK-0${b.id + 40}`;
  document.getElementById('info-bk-venue').textContent = b.venue || '—';
  document.getElementById('info-bk-datetime').textContent = `${b.date} (${b.time})`;
  document.getElementById('info-bk-purpose').textContent = b.purpose || 'N/A';
  document.getElementById('info-bk-equip').textContent = b.equipment || 'Standard Setup';

  const statusEl = document.getElementById('info-bk-status');
  if (statusEl) {
    statusEl.textContent = b.status;
    statusEl.className = `badge ${STATUS_BADGE[b.status] || 'badge-neutral'}`;
  }

  const modal = document.getElementById('modal-booking-info');
  if (modal) {
    modal.classList.add('open');
  }
};

/**
 * Load Clubs Dynamically into Booking Dropdown
 */
async function loadClubsIntoBookingDropdown() {
  const selectEl = document.getElementById('select-booking-club');
  if (!selectEl) return;

  try {
    const res = await fetch('http://localhost:5000/api/clubs');
    if (res.ok) {
      const clubs = await res.json();
      clubs.sort((a, b) => a.name.localeCompare(b.name));

      let cu = getActiveUser();
      if (cu && cu.club_id === undefined && window.Auth && Auth.fetchCurrentUser) {
        const fresh = await Auth.fetchCurrentUser();
        if (fresh) cu = fresh;
      }
      const isAdmin = cu && (cu.role || '').toLowerCase() === 'admin';
      const userClubName = cu?.club_name || '';
      const userClubId = cu?.club_id ? Number(cu.club_id) : null;
      const matchedClub = clubs.find(c =>
        (userClubId && Number(c.id) === userClubId) ||
        (userClubName && c.name.toLowerCase() === userClubName.toLowerCase())
      );

      if (isAdmin) {
        selectEl.innerHTML =
          `<option value="No Organization">No Organization</option>` +
          clubs.map(c => `<option value="${c.name}">${c.name}</option>`).join('');
        selectEl.value = matchedClub ? matchedClub.name : 'No Organization';
      } else {
        const options = [];
        if (matchedClub) {
          options.push(`<option value="${matchedClub.name}">${matchedClub.name}</option>`);
        }
        options.push(`<option value="No Organization">No Organization</option>`);
        selectEl.innerHTML = options.join('');
        selectEl.value = matchedClub ? matchedClub.name : 'No Organization';
      }
    }
  } catch (err) {
    console.error('Failed to load clubs for booking dropdown:', err);
  }
}
window.loadClubsIntoBookingDropdown = loadClubsIntoBookingDropdown;

/* ── Init ────────────────────────────────────── */
document.addEventListener('DOMContentLoaded', async () => {
  enforceRoleAccess();
  await loadHolidays();
  loadVenues();
  setupCalendarNavigation();
  loadClubsIntoBookingDropdown();
  
  const venueFilterSelect = document.getElementById('cal-venue-filter');
  if (venueFilterSelect) {
    venueFilterSelect.onchange = () => renderBookings(currentStatusFilter);
  }

  renderBookings();
  setupBookingForm();
});