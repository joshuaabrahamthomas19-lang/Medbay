import React, { createContext, useContext, useEffect, useMemo, useReducer } from 'react';
import generatedDrugSafetyData from '../data/drugSafetyGenerated.json';

const EhrContext = createContext(null);

const DEFAULT_AUTH_USERS = [
  { username: 'superadmin', password: 'Admin@123', role: 'superadmin' },
  { username: 'frontdesk', password: 'Front@123', role: 'frontdesk' },
  { username: 'nurse', password: 'Nurse@123', role: 'nurse' },
  { username: 'doctor', password: 'Doctor@123', role: 'doctor' },
  { username: 'lab', password: 'Lab@123', role: 'lab' },
  { username: 'billing', password: 'Billing@123', role: 'billing' },
  { username: 'pharmacist', password: 'Pharma@123', role: 'pharmacist' }
];

const ROLES = ['superadmin', 'frontdesk', 'nurse', 'doctor', 'lab', 'billing', 'pharmacist', 'patient'];

const ROLE_LABELS = {
  superadmin: 'Super Admin',
  frontdesk: 'Front Desk',
  nurse: 'Nurse',
  doctor: 'Doctor',
  lab: 'Lab Technician',
  billing: 'Billing Officer',
  pharmacist: 'Pharmacist',
  patient: 'Patient'
};

const MODULE_ACCESS = {
  '/admin-frontdesk': ['superadmin', 'frontdesk'],
  '/frontdesk-portal': ['superadmin', 'frontdesk'],
  '/nurse-station': ['superadmin', 'nurse'],
  '/doctors-module': ['superadmin', 'doctor'],
  '/laboratory-lis': ['superadmin', 'lab', 'doctor', 'nurse'],
  '/accounts-billing': ['superadmin', 'billing', 'frontdesk'],
  '/pharmacy-inventory': ['superadmin', 'pharmacist', 'doctor', 'nurse'],
  '/patient-portal': ['superadmin', 'patient', 'frontdesk']
};

const whoDddIndex = new Map(
  (generatedDrugSafetyData.who_ddd || [])
    .filter((row) => row && row.atc_name && row.ddd_mg !== null && row.ddd_mg !== undefined && !Number.isNaN(Number(row.ddd_mg)))
    .map((row) => [String(row.atc_name).toLowerCase(), Number(row.ddd_mg)])
);

const FIXED_CHARGES = {
  consultation: 500,
  lab: 350,
  room_normal: 1500,
  room_icu: 4500
};

const interactionIndex = new Map(
  generatedDrugSafetyData.interactions.map((item) => [
    [item.drugA.toLowerCase(), item.drugB.toLowerCase()].sort().join('|'),
    item.level
  ])
);

const drugbankIndex = new Map(
  generatedDrugSafetyData.drugbank.map((item) => [item.name.toLowerCase(), item.description])
);

const knownDrugNames = generatedDrugSafetyData.drugbank.map((item) => item.name.toLowerCase());
const LOCAL_STORAGE_KEY = 'medbay_ehr_state_v3';

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function createRoomInventory() {
  const icuRooms = Array.from({ length: 5 }, (_, index) => ({
    bed: `ICU-${index + 1}`,
    ward: 'ICU',
    status: 'Open',
    patient: '-',
    mrn: '',
    cleaned: true,
    checkedIn: false
  }));

  const normalRooms = Array.from({ length: 30 }, (_, index) => ({
    bed: `NR-${String(index + 1).padStart(2, '0')}`,
    ward: 'Normal Ward',
    status: 'Open',
    patient: '-',
    mrn: '',
    cleaned: true,
    checkedIn: false
  }));

  return [...icuRooms, ...normalRooms];
}

function buildInitialBeds() {
  return createRoomInventory();
}

const initialState = {
  auth: {
    isAuthenticated: false,
    username: '',
    role: '',
    patientMrn: ''
  },
  currentRole: 'superadmin',
  lastUpdatedAt: new Date().toISOString(),
  users: DEFAULT_AUTH_USERS,
  patients: [],
  patientProfiles: {},
  appointments: [],
  doctorAppointmentRequests: [],
  queueItems: [],
  nurseEmarTasks: [],
  vitals: [],
  beds: buildInitialBeds(),
  doctorTemplates: [
    { name: 'General Medicine SOAP' },
    { name: 'Cardiology Follow-up' },
    { name: 'Orthopedic Procedure Note' },
    { name: 'Diabetes Review Template' }
  ],
  careAssignments: [],
  roomRequests: [],
  nurseHandovers: [],
  nurseLabRecords: [],
  nextConsultations: [],
  labOrders: [],
  billingClaims: [],
  billingRecords: [],
  pharmacyInventory: [
    { sku: 'MED-10021', name: 'Paracetamol 500mg', onHand: 84, reorderLevel: 120, risk: 'High' },
    { sku: 'MED-10056', name: 'Metformin 500mg', onHand: 260, reorderLevel: 200, risk: 'Low' },
    { sku: 'MED-10102', name: 'Atorvastatin 10mg', onHand: 98, reorderLevel: 140, risk: 'Medium' }
  ],
  portalActivity: [],
  consultations: [],
  labReports: [],
  prescriptions: [],
  doctorMedicationRequests: [],
  labImagingReports: [],
  qrRegistry: [],
  scanResultsByModule: {
    lab: null,
    billing: null,
    pharmacy: null
  }
};

function withTimestamp(state) {
  return { ...state, lastUpdatedAt: new Date().toISOString() };
}

function findPatientByMrn(state, mrn) {
  return state.patients.find((patient) => patient.mrn === mrn);
}

function findPatientName(state, mrn) {
  return findPatientByMrn(state, mrn)?.full_name || 'Unknown';
}

function createQrId() {
  return `QR-${Math.random().toString(36).slice(2, 6).toUpperCase()}${Date.now().toString().slice(-4)}`;
}

function createUniqueId(prefix) {
  return `${prefix}-${Date.now().toString().slice(-6)}${Math.random().toString(36).slice(2, 4).toUpperCase()}`;
}

function upsertBillingCharge(records, mrn, patientName, chargeType, amount, notes = '') {
  const charge = {
    chargeId: createUniqueId('CHG'),
    type: chargeType,
    amount,
    notes,
    createdAt: new Date().toISOString()
  };

  const existing = records.find((item) => item.mrn === mrn);
  if (!existing) {
    return [
      {
        mrn,
        patient: patientName,
        items: [charge],
        payments: [],
        discharged: false,
        status: 'DUE'
      },
      ...records
    ];
  }

  return records.map((record) =>
    record.mrn === mrn
      ? {
          ...record,
          items: [charge, ...record.items]
        }
      : record
  );
}

function extractDrugEntriesFromTranscript(transcript) {
  const source = String(transcript || '');
  const normalized = source.toLowerCase();
  const found = [];
  const foundSet = new Set();

  const addEntry = (entry) => {
    const cleaned = String(entry || '').trim().replace(/^[-•*]\s*/, '').replace(/[;,]$/, '').trim();
    if (!cleaned) {
      return;
    }
    const dedupeKey = cleaned.toLowerCase();
    if (foundSet.has(dedupeKey)) {
      return;
    }
    found.push(cleaned);
    foundSet.add(dedupeKey);
  };

  const lines = source.split(/\r?\n/);
  let inMedicineSection = false;

  lines.forEach((rawLine) => {
    const line = String(rawLine || '').trim();
    if (!line) {
      return;
    }

    const lowerLine = line.toLowerCase();
    if (lowerLine.includes('medicines with dose') || lowerLine.includes('medications with dose')) {
      inMedicineSection = true;
      return;
    }

    if (inMedicineSection && /^(\*\*.*\*\*|symptoms:|diagnosis|recommended tests|safety cautions)/i.test(line)) {
      inMedicineSection = false;
      return;
    }

    if (!inMedicineSection) {
      return;
    }

    if (!/^[-•*]/.test(line)) {
      return;
    }

    const noBullet = line.replace(/^[-•*]\s*/, '').trim();
    if (!noBullet || /^not mentioned in audio$/i.test(noBullet)) {
      return;
    }

    const medicineText = noBullet.split('(')[0].trim();
    const doseMatch = medicineText.match(/^(.+?)(?:\s*[:,-]\s*|\s+)(\d+(?:\.\d+)?)\s*(mg|g|mcg|ml|l)\b/i);
    if (doseMatch) {
      const medName = doseMatch[1].trim();
      const medDose = doseMatch[2];
      const medUnit = (doseMatch[3] || 'mg').toLowerCase();
      addEntry(`${medName} ${medDose}${medUnit}`);
      return;
    }

    const simpleName = medicineText.split(':')[0].trim();
    if (simpleName) {
      addEntry(simpleName);
    }
  });

  knownDrugNames.forEach((drugName) => {
    const regex = new RegExp(`\\b${escapeRegExp(drugName)}\\b`, 'i');
    if (!regex.test(normalized)) {
      return;
    }

    const doseRegex = new RegExp(`\\b${escapeRegExp(drugName)}\\b\\s*(\\d+(?:\\.\\d+)?)\\s*mg`, 'i');
    const match = normalized.match(doseRegex);
    const normalizedEntry = match ? `${drugName} ${match[1]}mg` : drugName;
    addEntry(normalizedEntry);
  });

  return found;
}

function getInitialState() {
  if (typeof window === 'undefined') {
    return initialState;
  }

  try {
    const raw = window.localStorage.getItem(LOCAL_STORAGE_KEY);
    if (!raw) {
      return initialState;
    }
    const parsed = JSON.parse(raw);
    return {
      ...initialState,
      ...parsed,
      users: Array.isArray(parsed.users) && parsed.users.length ? parsed.users : initialState.users,
      auth: initialState.auth,
      currentRole: initialState.currentRole
    };
  } catch {
    return initialState;
  }
}

function normalizeDrugEntry(entry) {
  const trimmed = entry.trim();
  const match = trimmed.match(/^(.*?)(\d+(?:\.\d+)?)\s*(mg|g|mcg|ml|l)/i);
  if (!match) {
    return { raw: trimmed, name: trimmed, normalized: trimmed.toLowerCase(), doseMg: null };
  }

  const name = match[1].trim().replace(/[-,]$/, '');
  const value = Number(match[2]);
  const unit = String(match[3] || 'mg').toLowerCase();

  let doseMg = null;
  if (unit === 'mg') {
    doseMg = value;
  } else if (unit === 'g') {
    doseMg = value * 1000;
  } else if (unit === 'mcg') {
    doseMg = value * 0.001;
  }

  return { raw: trimmed, name, normalized: name.toLowerCase(), doseMg };
}

function findWhoDailyLimitMg(drugName) {
  const normalized = String(drugName || '').toLowerCase().trim();
  if (!normalized) {
    return null;
  }

  if (whoDddIndex.has(normalized)) {
    return whoDddIndex.get(normalized);
  }

  for (const [atcName, limit] of whoDddIndex.entries()) {
    if (atcName.includes(normalized) || normalized.includes(atcName)) {
      return limit;
    }
  }

  return null;
}

function analyzePrescriptionList(inputDrugs) {
  const parsed = inputDrugs.filter(Boolean).map((drug) => normalizeDrugEntry(drug));
  const overdose_alerts = parsed
    .map((item) => ({ ...item, whoLimitMg: findWhoDailyLimitMg(item.normalized) }))
    .filter((item) => item.doseMg && item.whoLimitMg && item.doseMg > item.whoLimitMg)
    .map((item) => ({ drug: item.name, limit: `${item.whoLimitMg} mg/day`, current: `${item.doseMg} mg/day` }));

  const interactions = [];
  for (let i = 0; i < parsed.length; i += 1) {
    for (let j = i + 1; j < parsed.length; j += 1) {
      const pairKey = [parsed[i].normalized, parsed[j].normalized].sort().join('|');
      const level = interactionIndex.get(pairKey);
      if (level) {
        interactions.push({
          drug_a: parsed[i].name,
          drug_b: parsed[j].name,
          level,
          description: `${level} interaction found in local DDInter dataset.`
        });
      }
    }
  }

  const drug_profiles = parsed.map((item) => ({
    name: item.name,
    description: drugbankIndex.get(item.normalized) || 'No local DrugBank synopsis available in the extracted subset.'
  }));

  return { overdose_alerts, interactions, drug_profiles, parsed_drugs: parsed.map((item) => item.name) };
}

function getRoleModules(role) {
  const allowed = new Set();
  Object.entries(MODULE_ACCESS).forEach(([path, roles]) => {
    if (roles.includes(role)) {
      allowed.add(path);
    }
  });
  return allowed;
}

function buildScanPayload(state, qrEntry, targetModule) {
  if (!qrEntry) {
    return { error: 'QR token not found in local registry.' };
  }

  if (!qrEntry.targets.includes(targetModule)) {
    return { error: `This QR is not mapped for ${targetModule.toUpperCase()} module.` };
  }

  const patient = findPatientByMrn(state, qrEntry.mrn);
  const patientProfile = state.patientProfiles[qrEntry.mrn] || { allergies: [], medications: [], pastRecords: [] };

  if (qrEntry.referenceType === 'lab-assignment') {
    const assignment = state.careAssignments.find((item) => item.assignmentId === qrEntry.referenceId);
    const labOrder = state.labOrders.find((item) => item.orderId === assignment?.labOrderId);
    const billing = state.billingClaims.find((item) => item.claimId === assignment?.claimId);

    return {
      data: {
        qrId: qrEntry.qrId,
        targetModule,
        patient,
        allergies: patientProfile.allergies,
        currentMedication: patientProfile.medications,
        assignment,
        labOrder,
        billing
      }
    };
  }

  if (qrEntry.referenceType === 'billing-claim') {
    const claim = state.billingClaims.find((item) => item.claimId === qrEntry.referenceId);
    return {
      data: {
        qrId: qrEntry.qrId,
        targetModule,
        patient,
        claim,
        allergies: patientProfile.allergies,
        medications: patientProfile.medications
      }
    };
  }

  if (qrEntry.referenceType === 'patient-profile') {
    const approvedPrescription = state.prescriptions.filter((item) => item.mrn === qrEntry.mrn && item.status === 'APPROVED');
    return {
      data: {
        qrId: qrEntry.qrId,
        targetModule,
        patient,
        profile: patientProfile,
        prescriptions: approvedPrescription,
        metadata: qrEntry
      }
    };
  }

  return {
    data: {
      qrId: qrEntry.qrId,
      targetModule,
      patient,
      profile: patientProfile,
      metadata: qrEntry
    }
  };
}

function reducer(state, action) {
  switch (action.type) {
    case 'SET_AUTH':
      return withTimestamp({
        ...state,
        auth: action.payload,
        currentRole: action.payload.role || state.currentRole
      });

    case 'LOGOUT':
      return withTimestamp({
        ...state,
        auth: { isAuthenticated: false, username: '', role: '', patientMrn: '' },
        currentRole: 'superadmin'
      });

    case 'SET_ROLE':
      return { ...state, currentRole: action.payload };

    case 'ADD_SYSTEM_USER': {
      const exists = state.users.some((user) => user.username.toLowerCase() === action.payload.username.toLowerCase());
      if (exists) {
        return state;
      }

      return withTimestamp({
        ...state,
        users: [...state.users, action.payload]
      });
    }

    case 'REGISTER_PATIENT': {
      const nextId = state.patients.length + 1001;
      const mrn = `MRN-${nextId}`;
      const { username, password, ...patientPayload } = action.payload;
      const patient = { ...patientPayload, mrn };

      return withTimestamp({
        ...state,
        patients: [...state.patients, patient],
        patientProfiles: {
          ...state.patientProfiles,
          [mrn]: { allergies: [], medications: [], pastRecords: [] }
        },
        users: username && password
          ? [
              ...state.users,
              {
                username,
                password,
                role: 'patient',
                patientMrn: mrn
              }
            ]
          : state.users,
        portalActivity: [
          { patient: patient.full_name, event: 'Registered from front desk kiosk', time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) },
          ...state.portalActivity
        ]
      });
    }

    case 'BOOK_APPOINTMENT': {
      const patientName = findPatientName(state, action.payload.mrn);
      const token = `A-${state.appointments.length + 106}`;
      const requestId = createUniqueId('DRQ');

      return withTimestamp({
        ...state,
        appointments: [
          {
            queue_token: token,
            mrn: action.payload.mrn,
            provider_name: action.payload.doctorName,
            department: action.payload.department || 'General Medicine',
            appointment_start: action.payload.time,
            status: 'BOOKED'
          },
          ...state.appointments
        ],
        doctorAppointmentRequests: [
          {
            requestId,
            mrn: action.payload.mrn,
            patient: patientName,
            doctorName: action.payload.doctorName,
            time: action.payload.time,
            status: 'PENDING_DOCTOR'
          },
          ...state.doctorAppointmentRequests
        ],
        queueItems: [
          { token, patient: patientName, type: action.payload.department || 'General OPD', eta: action.payload.time, status: 'In Queue' },
          ...state.queueItems
        ],
        portalActivity: [
          {
            patient: patientName,
            event: `Appointment booked with ${action.payload.doctorName} at ${action.payload.time}`,
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          },
          ...state.portalActivity
        ]
      });
    }

    case 'CHECKIN_APPOINTMENT':
      return withTimestamp({
        ...state,
        appointments: state.appointments.map((appointment) =>
          appointment.queue_token === action.payload ? { ...appointment, status: 'CHECKED_IN' } : appointment
        ),
        queueItems: state.queueItems.map((item) =>
          item.token === action.payload ? { ...item, status: 'Waiting for consultation' } : item
        )
      });

    case 'COMPLETE_EMAR': {
      const task = state.nurseEmarTasks.find((item) => item.id === action.payload);
      if (!task) {
        return state;
      }

      return withTimestamp({
        ...state,
        nurseEmarTasks: state.nurseEmarTasks.map((item) =>
          item.id === action.payload ? { ...item, status: 'Completed', priority: 'Done' } : item
        ),
        pharmacyInventory: state.pharmacyInventory.map((item) => {
          const medicineName = item.name.toLowerCase();
          const administered = task.medicine.toLowerCase();
          if (!medicineName.includes(administered)) {
            return item;
          }
          const onHand = Math.max(item.onHand - 1, 0);
          const risk = onHand <= item.reorderLevel * 0.7 ? 'High' : onHand <= item.reorderLevel ? 'Medium' : 'Low';
          return { ...item, onHand, risk };
        })
      });
    }

    case 'ADD_CONSULTATION':
      {
        const patientName = findPatientName(state, action.payload.mrn);
        return withTimestamp({
          ...state,
          consultations: [action.payload, ...state.consultations],
          billingRecords: upsertBillingCharge(
            state.billingRecords,
            action.payload.mrn,
            patientName,
            'Consultation',
            FIXED_CHARGES.consultation,
            'Fixed consultation charge'
          ),
          portalActivity: [
            {
              patient: patientName,
              event: 'Consultation summary updated',
              time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
            },
            ...state.portalActivity
          ]
        });
      }

    case 'ASSIGN_TO_LAB': {
      const assignmentId = `ASN-${Date.now().toString().slice(-6)}`;
      const labOrderId = `LIS-${Date.now().toString().slice(-5)}`;
      const claimId = `CLM-${Date.now().toString().slice(-5)}`;
      const patientName = findPatientName(state, action.payload.mrn);
      const profile = state.patientProfiles[action.payload.mrn] || { allergies: [], medications: [], pastRecords: [] };

      const assignment = {
        assignmentId,
        mrn: action.payload.mrn,
        patient: patientName,
        doctor: action.payload.doctor,
        test: action.payload.test,
        priority: action.payload.priority,
        notes: action.payload.notes,
        status: 'Assigned',
        assignedAt: new Date().toISOString(),
        labOrderId,
        claimId
      };

      return withTimestamp({
        ...state,
        careAssignments: [assignment, ...state.careAssignments],
        billingRecords: upsertBillingCharge(
          state.billingRecords,
          action.payload.mrn,
          patientName,
          'Lab',
          FIXED_CHARGES.lab,
          `Lab request ${action.payload.test}`
        ),
        roomRequests: action.payload.requiresAdmission
          ? [
              {
                requestId: createUniqueId('RQR'),
                mrn: action.payload.mrn,
                patient: patientName,
                requestedBy: action.payload.doctor,
                recommendedWard: action.payload.recommendedWard || 'Normal Ward',
                status: 'PENDING'
              },
              ...state.roomRequests
            ]
          : state.roomRequests,
        nurseHandovers: [
          {
            handoverId: `NHO-${Date.now().toString().slice(-6)}`,
            mrn: action.payload.mrn,
            patient: patientName,
            allergies: profile.allergies.join(', ') || '-',
            medications: profile.medications.join(', ') || '-',
            test: action.payload.test,
            priority: action.payload.priority,
            notes: action.payload.notes,
            assignedBy: action.payload.doctor
          },
          ...state.nurseHandovers
        ],
        labOrders: [
          {
            orderId: labOrderId,
            patient: patientName,
            test: action.payload.test,
            source: 'Doctor Assignment',
            status: 'Assigned',
            assignedBy: action.payload.doctor,
            mrn: action.payload.mrn
          },
          ...state.labOrders
        ],
        billingClaims: [
          {
            claimId,
            payer: 'Self Pay',
            patient: patientName,
            amount: '₹2,450',
            stage: 'Pending Invoice',
            linkedMrn: action.payload.mrn
          },
          ...state.billingClaims
        ],
        portalActivity: [
          {
            patient: patientName,
            event: `Doctor assigned ${action.payload.test} for lab and billing processing`,
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          },
          ...state.portalActivity
        ]
      });
    }

    case 'ADD_PRESCRIPTION':
      return withTimestamp({
        ...state,
        prescriptions: [
          {
            ...action.payload,
            status: 'PENDING_APPROVAL',
            approvedBy: '',
            approvedAt: ''
          },
          ...state.prescriptions
        ]
      });

    case 'APPROVE_PRESCRIPTION': {
      const prescription = state.prescriptions.find((item) => item.id === action.payload.id);
      if (!prescription) {
        return state;
      }

      return withTimestamp({
        ...state,
        prescriptions: state.prescriptions.map((item) =>
          item.id === action.payload.id
            ? {
                ...item,
                status: 'APPROVED',
                approvedBy: action.payload.doctor,
                approvedAt: new Date().toISOString(),
                pharmacyStatus: 'PENDING_DISPATCH'
              }
            : item
        ),
        portalActivity: [
          {
            patient: findPatientName(state, prescription.mrn),
            event: `Prescription approved by ${action.payload.doctor}`,
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          },
          ...state.portalActivity
        ]
      });
    }

    case 'UPDATE_PRESCRIPTION_DISPATCH':
      return withTimestamp({
        ...state,
        prescriptions: state.prescriptions.map((item) =>
          item.id === action.payload.id ? { ...item, pharmacyStatus: action.payload.status } : item
        )
      });

    case 'ALLOCATE_ROOM': {
      const patient = findPatientByMrn(state, action.payload.mrn);
      const targetBed = state.beds.find((bed) => bed.bed === action.payload.bed);
      if (!targetBed) {
        return state;
      }

      const occupiedByOther = targetBed.status === 'Occupied' && targetBed.mrn && targetBed.mrn !== action.payload.mrn;
      if (occupiedByOther) {
        return state;
      }

      const updatedBeds = state.beds.map((bed) => {
        if (bed.mrn === action.payload.mrn && bed.bed !== action.payload.bed) {
          return {
            ...bed,
            status: 'Open',
            patient: '-',
            mrn: '',
            checkedIn: false
          };
        }

        if (bed.bed !== action.payload.bed) {
          return bed;
        }
        return {
          ...bed,
          status: 'Occupied',
          patient: patient?.full_name || '-',
          mrn: action.payload.mrn,
          checkedIn: action.payload.checkedIn,
          cleaned: action.payload.cleaned
        };
      });

      return withTimestamp({
        ...state,
        beds: updatedBeds,
        billingRecords: upsertBillingCharge(
          state.billingRecords,
          action.payload.mrn,
          patient?.full_name || 'Unknown',
          targetBed.ward === 'ICU' ? 'ICU Room' : 'Room',
          targetBed.ward === 'ICU' ? FIXED_CHARGES.room_icu : FIXED_CHARGES.room_normal,
          `Room allocation ${action.payload.bed}`
        ),
        roomRequests: state.roomRequests.map((request) =>
          request.mrn === action.payload.mrn && request.status === 'PENDING'
            ? { ...request, status: `ALLOCATED-${action.payload.bed}` }
            : request
        ),
        queueItems: state.queueItems.map((item) =>
          item.patient === patient?.full_name
            ? { ...item, status: action.payload.checkedIn ? 'Checked In to Ward' : item.status }
            : item
        )
      });
    }

    case 'ADD_ROOM_REQUEST':
      return withTimestamp({
        ...state,
        roomRequests: [
          {
            requestId: createUniqueId('RQR'),
            status: 'PENDING',
            ...action.payload
          },
          ...state.roomRequests
        ]
      });

    case 'TOGGLE_CLEANING_STATUS':
      return withTimestamp({
        ...state,
        beds: state.beds.map((bed) =>
          bed.bed === action.payload ? { ...bed, cleaned: !bed.cleaned } : bed
        )
      });

    case 'ADD_NURSE_LAB_RECORD':
      return withTimestamp({
        ...state,
        nurseLabRecords: [
          {
            id: createUniqueId('NLR'),
            ...action.payload,
            createdAt: new Date().toISOString()
          },
          ...state.nurseLabRecords
        ]
      });

    case 'SET_NEXT_CONSULTATION':
      return withTimestamp({
        ...state,
        nextConsultations: [
          {
            id: createUniqueId('NCX'),
            ...action.payload,
            createdAt: new Date().toISOString()
          },
          ...state.nextConsultations
        ],
        portalActivity: [
          {
            patient: findPatientName(state, action.payload.mrn),
            event: `Next consultation set with ${action.payload.doctorName} on ${action.payload.date}`,
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          },
          ...state.portalActivity
        ]
      });

    case 'ADD_INVENTORY_ITEM':
      return withTimestamp({
        ...state,
        pharmacyInventory: [
          {
            sku: createUniqueId('MED'),
            ...action.payload,
            risk:
              action.payload.onHand <= action.payload.reorderLevel
                ? 'High'
                : action.payload.onHand <= action.payload.reorderLevel * 1.2
                  ? 'Medium'
                  : 'Low'
          },
          ...state.pharmacyInventory
        ]
      });

    case 'CREATE_MEDICATION_REQUEST':
      return withTimestamp({
        ...state,
        doctorMedicationRequests: [
          {
            requestId: createUniqueId('DMR'),
            status: 'PENDING',
            createdAt: new Date().toISOString(),
            ...action.payload
          },
          ...state.doctorMedicationRequests
        ]
      });

    case 'UPDATE_MEDICATION_REQUEST_STATUS':
      return withTimestamp({
        ...state,
        doctorMedicationRequests: state.doctorMedicationRequests.map((item) =>
          item.requestId === action.payload.requestId ? { ...item, status: action.payload.status } : item
        )
      });

    case 'ADD_LAB_IMAGE_REPORT': {
      const patientName = findPatientName(state, action.payload.mrn);

      return withTimestamp({
        ...state,
        labImagingReports: [
          {
            reportId: createUniqueId('LIMG'),
            createdAt: new Date().toISOString(),
            status: 'SENT_TO_DOCTOR',
            patient: patientName,
            ...action.payload
          },
          ...state.labImagingReports
        ],
        portalActivity: [
          {
            patient: patientName,
            event: 'Lab image report uploaded and sent to doctor',
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          },
          ...state.portalActivity
        ]
      });
    }

    case 'SUBMIT_LAB_REPORT': {
      const order = state.labOrders.find((item) => item.orderId === action.payload.orderId);
      const patientName = findPatientName(state, action.payload.mrn || order?.mrn);
      const isAssigned = Boolean(order);
      const reportId = createUniqueId('LREP');

      return withTimestamp({
        ...state,
        labReports: [
          {
            reportId,
            createdAt: new Date().toISOString(),
            patient: patientName,
            requestType: isAssigned ? 'ASSIGNED' : 'PERSONAL',
            ...action.payload
          },
          ...state.labReports
        ],
        labOrders: state.labOrders.map((item) =>
          item.orderId === action.payload.orderId ? { ...item, status: 'Reported to Doctor', reportId } : item
        ),
        portalActivity: [
          {
            patient: patientName,
            event: isAssigned
              ? `Lab report submitted for ${action.payload.orderId} and sent to doctor`
              : 'Personal lab request report uploaded to patient record',
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          },
          ...state.portalActivity
        ]
      });
    }

    case 'ADD_BILLING_CHARGE': {
      const record = state.billingRecords.find((item) => item.mrn === action.payload.mrn);
      const nextItem = {
        chargeId: createUniqueId('CHG'),
        type: action.payload.chargeType,
        amount: Number(action.payload.amount) || 0,
        notes: action.payload.notes || '',
        createdAt: new Date().toISOString()
      };

      if (!record) {
        return withTimestamp({
          ...state,
          billingRecords: [
            {
              mrn: action.payload.mrn,
              patient: findPatientName(state, action.payload.mrn),
              items: [nextItem],
              payments: [],
              discharged: false,
              status: 'DUE'
            },
            ...state.billingRecords
          ]
        });
      }

      return withTimestamp({
        ...state,
        billingRecords: state.billingRecords.map((item) =>
          item.mrn === action.payload.mrn
            ? {
                ...item,
                items: [nextItem, ...item.items]
              }
            : item
        )
      });
    }

    case 'ADD_BILLING_PAYMENT':
      return withTimestamp({
        ...state,
        billingRecords: state.billingRecords.map((item) => {
          if (item.mrn !== action.payload.mrn) {
            return item;
          }

          const payment = {
            paymentId: createUniqueId('PAY'),
            amount: Number(action.payload.amount) || 0,
            createdAt: new Date().toISOString()
          };

          const totalCharge = item.items.reduce((sum, charge) => sum + Number(charge.amount || 0), 0);
          const totalPaid = [...item.payments, payment].reduce((sum, paid) => sum + Number(paid.amount || 0), 0);

          return {
            ...item,
            payments: [payment, ...item.payments],
            status: totalPaid >= totalCharge ? 'PAID' : 'DUE'
          };
        })
      });

    case 'DISCHARGE_BILL':
      return withTimestamp({
        ...state,
        billingRecords: state.billingRecords.map((item) =>
          item.mrn === action.payload
            ? {
                ...item,
                discharged: true
              }
            : item
        ),
        portalActivity: [
          {
            patient: findPatientName(state, action.payload),
            event: 'Discharge initiated with final bill summary',
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          },
          ...state.portalActivity
        ]
      });

    case 'GENERATE_QR': {
      const qrId = action.payload.qrId || createQrId();
      return withTimestamp({
        ...state,
        qrRegistry: [
          {
            qrId,
            mrn: action.payload.mrn,
            referenceType: action.payload.referenceType,
            referenceId: action.payload.referenceId,
            targets: action.payload.targets,
            sourceModule: action.payload.sourceModule,
            createdAt: new Date().toISOString()
          },
          ...state.qrRegistry
        ]
      });
    }

    case 'UPDATE_LAB_ORDER_STATUS':
      return withTimestamp({
        ...state,
        labOrders: state.labOrders.map((order) =>
          order.orderId === action.payload.orderId ? { ...order, status: action.payload.status } : order
        )
      });

    case 'ADD_PATIENT_MEDICATION': {
      const profile = state.patientProfiles[action.payload.mrn] || { allergies: [], medications: [], pastRecords: [] };
      return withTimestamp({
        ...state,
        patientProfiles: {
          ...state.patientProfiles,
          [action.payload.mrn]: {
            ...profile,
            medications: [action.payload.medication, ...profile.medications]
          }
        },
        portalActivity: [
          {
            patient: findPatientName(state, action.payload.mrn),
            event: 'Patient updated medication list',
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          },
          ...state.portalActivity
        ]
      });
    }

    case 'ADD_PATIENT_ALLERGY': {
      const profile = state.patientProfiles[action.payload.mrn] || { allergies: [], medications: [], pastRecords: [] };
      return withTimestamp({
        ...state,
        patientProfiles: {
          ...state.patientProfiles,
          [action.payload.mrn]: {
            ...profile,
            allergies: [action.payload.allergy, ...profile.allergies]
          }
        },
        portalActivity: [
          {
            patient: findPatientName(state, action.payload.mrn),
            event: 'Patient added allergy record',
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          },
          ...state.portalActivity
        ]
      });
    }

    case 'ADD_PATIENT_RECORD': {
      const profile = state.patientProfiles[action.payload.mrn] || { allergies: [], medications: [], pastRecords: [] };
      return withTimestamp({
        ...state,
        patientProfiles: {
          ...state.patientProfiles,
          [action.payload.mrn]: {
            ...profile,
            pastRecords: [action.payload.record, ...profile.pastRecords]
          }
        },
        portalActivity: [
          {
            patient: findPatientName(state, action.payload.mrn),
            event: 'Patient uploaded past clinical record',
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          },
          ...state.portalActivity
        ]
      });
    }

    case 'SCAN_QR': {
      const qrEntry = state.qrRegistry.find((entry) => entry.qrId === action.payload.qrId);
      const result = buildScanPayload(state, qrEntry, action.payload.targetModule);

      return withTimestamp({
        ...state,
        scanResultsByModule: {
          ...state.scanResultsByModule,
          [action.payload.targetModule]: result
        }
      });
    }

    default:
      return state;
  }
}

export const EhrProvider = ({ children }) => {
  const [state, dispatch] = useReducer(reducer, undefined, getInitialState);

  useEffect(() => {
    if (typeof window === 'undefined') {
      return;
    }
    window.localStorage.setItem(LOCAL_STORAGE_KEY, JSON.stringify(state));
  }, [state]);

  const summaries = useMemo(() => {
    const checkedIn = state.appointments.filter((item) => item.status === 'CHECKED_IN').length;
    const confirmed = state.appointments.filter((item) => item.status !== 'CANCELLED').length;
    const emarDue = state.nurseEmarTasks.filter((item) => item.status !== 'Completed').length;
    const vitalsAlerts = state.vitals.filter((item) => item.severity !== 'Normal').length;
    const openBeds = state.beds.filter((item) => item.status === 'Open').length;
    const approvedRx = state.prescriptions.filter((item) => item.status === 'APPROVED');
    const highRiskRx = approvedRx.filter((item) => item.interactions.some((interaction) => interaction.level === 'Major')).length;
    const totalDue = state.billingRecords.reduce((sum, record) => {
      const charges = record.items.reduce((sub, item) => sub + Number(item.amount || 0), 0);
      const paid = record.payments.reduce((sub, item) => sub + Number(item.amount || 0), 0);
      return sum + Math.max(charges - paid, 0);
    }, 0);

    return {
      admin: {
        checkedInCount: checkedIn,
        confirmedCount: confirmed,
        registeredPatients: state.patients.length,
        total_staff_accounts: state.users.filter((item) => item.role !== 'patient').length
      },
      nurse: {
        emar_due: emarDue,
        vitals_alerts: vitalsAlerts,
        open_beds: openBeds,
        pending_handover: state.nurseHandovers.length,
        room_cleaning_pending: state.beds.filter((item) => !item.cleaned).length,
        room_requests: state.roomRequests.filter((item) => item.status === 'PENDING').length
      },
      doctor: {
        consultations_in_progress: state.queueItems.filter((item) => item.status === 'In Consultation').length,
        unsigned_notes: state.consultations.length,
        high_risk_rx_alerts: highRiskRx,
        lab_assignments: state.careAssignments.length,
        pending_prescription_approval: state.prescriptions.filter((item) => item.status === 'PENDING_APPROVAL').length,
        lab_reports_inbox: state.labReports.length
      },
      lab: {
        orders_synced: state.labOrders.length,
        auto_routed_reports: Math.max(state.labOrders.length - 1, 0),
        critical_escalations: state.vitals.filter((item) => item.severity === 'High').length,
        imaging_reports: state.labImagingReports.length,
        report_sent_to_doctor: state.labReports.length
      },
      billing: {
        invoices_generated_today: state.billingRecords.length,
        claims_submission_success: '91%',
        pending_reconciliation: `₹${totalDue.toFixed(2)}`,
        qr_generated: state.qrRegistry.filter((item) => item.sourceModule === 'billing').length
      },
      pharmacy: {
        dispenses_today: approvedRx.length + state.nurseEmarTasks.filter((item) => item.status === 'Completed').length,
        auto_deduct_events: approvedRx.length,
        ml_restock_suggestions: state.pharmacyInventory.filter((item) => item.onHand <= item.reorderLevel).length,
        pending_doctor_requests: state.doctorMedicationRequests.filter((item) => item.status === 'PENDING').length
      },
      portal: {
        abha_linked_accounts: String(state.patients.length),
        vault_documents: String(state.consultations.length + Object.values(state.patientProfiles).reduce((count, profile) => count + profile.pastRecords.length, 0)),
        teleconsult_bookings: state.portalActivity.filter((item) => item.event.toLowerCase().includes('teleconsult')).length,
        qr_generated: state.qrRegistry.filter((item) => item.sourceModule === 'patient-portal').length
      }
    };
  }, [state]);

  const value = useMemo(
    () => ({
      state,
      authUsers: state.users,
      roleOptions: ROLES.map((role) => ({ value: role, label: ROLE_LABELS[role] })),
      roleLabels: ROLE_LABELS,
      allowedModulePaths: getRoleModules(state.currentRole),
      summaries,
      login: (username, password) => {
        const user = state.users.find((item) => item.username === username && item.password === password);
        if (!user) {
          return { ok: false, message: 'Invalid username or password.' };
        }

        dispatch({
          type: 'SET_AUTH',
          payload: {
            isAuthenticated: true,
            username: user.username,
            role: user.role,
            patientMrn: user.patientMrn || ''
          }
        });

        return { ok: true };
      },
      logout: () => dispatch({ type: 'LOGOUT' }),
      addSystemUser: (payload) => dispatch({ type: 'ADD_SYSTEM_USER', payload }),
      setRole: (role) => {
        if (state.auth.role === 'superadmin') {
          dispatch({ type: 'SET_ROLE', payload: role });
        }
      },
      registerPatient: (patient) => dispatch({ type: 'REGISTER_PATIENT', payload: patient }),
      bookAppointment: (payload) => dispatch({ type: 'BOOK_APPOINTMENT', payload }),
      checkInAppointment: (token) => dispatch({ type: 'CHECKIN_APPOINTMENT', payload: token }),
      completeEmarTask: (id) => dispatch({ type: 'COMPLETE_EMAR', payload: id }),
      addConsultation: (payload) => dispatch({ type: 'ADD_CONSULTATION', payload }),
      addPrescription: (payload) => dispatch({ type: 'ADD_PRESCRIPTION', payload }),
      approvePrescription: (id, doctor) => dispatch({ type: 'APPROVE_PRESCRIPTION', payload: { id, doctor } }),
      updatePrescriptionDispatch: (id, status) => dispatch({ type: 'UPDATE_PRESCRIPTION_DISPATCH', payload: { id, status } }),
      assignPatientToLab: (payload) => dispatch({ type: 'ASSIGN_TO_LAB', payload }),
      addRoomRequest: (payload) => dispatch({ type: 'ADD_ROOM_REQUEST', payload }),
      allocateRoom: (payload) => dispatch({ type: 'ALLOCATE_ROOM', payload }),
      toggleCleaningStatus: (bed) => dispatch({ type: 'TOGGLE_CLEANING_STATUS', payload: bed }),
      addNurseLabRecord: (payload) => dispatch({ type: 'ADD_NURSE_LAB_RECORD', payload }),
      setNextConsultation: (payload) => dispatch({ type: 'SET_NEXT_CONSULTATION', payload }),
      updateLabOrderStatus: (orderId, status) => dispatch({ type: 'UPDATE_LAB_ORDER_STATUS', payload: { orderId, status } }),
      submitLabReport: (payload) => dispatch({ type: 'SUBMIT_LAB_REPORT', payload }),
      addBillingCharge: (payload) => dispatch({ type: 'ADD_BILLING_CHARGE', payload }),
      addBillingPayment: (payload) => dispatch({ type: 'ADD_BILLING_PAYMENT', payload }),
      dischargeBill: (mrn) => dispatch({ type: 'DISCHARGE_BILL', payload: mrn }),
      addLabImageReport: (payload) => dispatch({ type: 'ADD_LAB_IMAGE_REPORT', payload }),
      addInventoryItem: (payload) => dispatch({ type: 'ADD_INVENTORY_ITEM', payload }),
      createMedicationRequest: (payload) => dispatch({ type: 'CREATE_MEDICATION_REQUEST', payload }),
      updateMedicationRequestStatus: (requestId, status) => dispatch({ type: 'UPDATE_MEDICATION_REQUEST_STATUS', payload: { requestId, status } }),
      addPatientMedication: (mrn, medication) => dispatch({ type: 'ADD_PATIENT_MEDICATION', payload: { mrn, medication } }),
      addPatientAllergy: (mrn, allergy) => dispatch({ type: 'ADD_PATIENT_ALLERGY', payload: { mrn, allergy } }),
      addPatientRecord: (mrn, record) => dispatch({ type: 'ADD_PATIENT_RECORD', payload: { mrn, record } }),
      scanQrForModule: (targetModule, qrId) => dispatch({ type: 'SCAN_QR', payload: { targetModule, qrId } }),
      generateQrToken: (payload) => {
        const createdQrId = createQrId();
        dispatch({
          type: 'GENERATE_QR',
          payload: {
            ...payload,
            qrId: createdQrId
          }
        });
        return createdQrId;
      },
      analyzePrescription: (drugs) => analyzePrescriptionList(drugs),
      analyzePrescriptionFromVoice: (transcript) => analyzePrescriptionList(extractDrugEntriesFromTranscript(transcript))
    }),
    [state, summaries]
  );

  return <EhrContext.Provider value={value}>{children}</EhrContext.Provider>;
};

export function useEhr() {
  const value = useContext(EhrContext);
  if (!value) {
    throw new Error('useEhr must be used inside EhrProvider');
  }
  return value;
}
