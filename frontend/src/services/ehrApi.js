const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000';

function normalizeApiBaseUrl(rawUrl) {
  const trimmed = String(rawUrl || '').trim();
  if (!trimmed) {
    return DEFAULT_API_BASE_URL;
  }
  return trimmed.replace(/\/+$/, '');
}

function buildApiUrl(path) {
  const normalizedPath = `/${String(path || '').trim().replace(/^\/+/, '')}`;
  const baseUrl = normalizeApiBaseUrl(process.env.REACT_APP_API_BASE_URL || DEFAULT_API_BASE_URL);
  return `${baseUrl}${normalizedPath}`;
}

async function fetchJson(path) {
  const url = buildApiUrl(path);
  let response;
  try {
    response = await fetch(url);
  } catch (error) {
    throw new Error(`Unable to reach backend at ${url}. Start backend server or set REACT_APP_API_BASE_URL.`);
  }
  if (!response.ok) {
    throw new Error(`Request failed: ${response.status}`);
  }
  return response.json();
}

async function postJson(path, payload) {
  const url = buildApiUrl(path);
  let response;
  try {
    response = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(payload)
    });
  } catch (error) {
    throw new Error(`Unable to reach backend at ${url}. Start backend server or set REACT_APP_API_BASE_URL.`);
  }

  if (!response.ok) {
    throw new Error(`Request failed: ${response.status}`);
  }

  return response.json();
}

export async function fetchPatients() {
  return fetchJson('/patients');
}

export async function fetchAppointments() {
  return fetchJson('/appointments');
}

export async function fetchQueueBoard() {
  return fetchJson('/queue');
}

export async function fetchNurseEmar() {
  return fetchJson('/nurse/emar');
}

export async function fetchNurseVitals() {
  return fetchJson('/nurse/vitals');
}

export async function fetchNurseBeds() {
  return fetchJson('/nurse/beds');
}

export async function fetchNurseSummary() {
  return fetchJson('/nurse/summary');
}

export async function fetchDoctorSummary() {
  return fetchJson('/doctor/summary');
}

export async function fetchDoctorTemplates() {
  return fetchJson('/doctor/templates');
}

export async function fetchLabSummary() {
  return fetchJson('/lab/summary');
}

export async function fetchLabOrders() {
  return fetchJson('/lab/orders');
}

export async function fetchBillingSummary() {
  return fetchJson('/billing/summary');
}

export async function fetchBillingClaims() {
  return fetchJson('/billing/claims');
}

export async function fetchPharmacySummary() {
  return fetchJson('/pharmacy/summary');
}

export async function fetchPharmacyInventory() {
  return fetchJson('/pharmacy/inventory');
}

export async function fetchPortalSummary() {
  return fetchJson('/portal/summary');
}

export async function fetchPortalActivity() {
  return fetchJson('/portal/activity');
}

export async function fetchOverviewModules() {
  return fetchJson('/overview/modules');
}

export async function scanDrugInteractions(drugs) {
  return postJson('/scan', { drugs });
}

export async function fetchModelMedicines() {
  try {
    const response = await fetchJson('/ml/medicines');
    return {
      ...response,
      offline: false,
      error: ''
    };
  } catch (error) {
    return {
      medicines: [],
      offline: true,
      error: String(error?.message || '')
    };
  }
}
