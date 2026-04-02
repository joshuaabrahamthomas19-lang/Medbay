export const modules = [
  {
    path: '/frontdesk-portal',
    label: 'Frontdesk Portal',
    description: 'Quick patient registration and doctor-slot booking requests.',
    stats: [
      { label: 'Registrations', value: '0' },
      { label: 'Bookings', value: '0' },
      { label: 'Doctor Requests', value: '0' }
    ]
  },
  {
    path: '/admin-frontdesk',
    label: 'Admin / Front Desk',
    description: 'Smart scheduling, digital intake, and queue management.',
    stats: [
      { label: 'Today Appointments', value: '134' },
      { label: 'Avg Wait Time', value: '12 min' },
      { label: 'No-Show Risk Alerts', value: '8' }
    ]
  },
  {
    path: '/nurse-station',
    label: 'Nurse Station',
    description: 'eMAR, vitals tracking, and bed occupancy control.',
    stats: [
      { label: 'Pending eMAR Tasks', value: '21' },
      { label: 'Vitals Due', value: '16' },
      { label: 'Beds Occupied', value: '78%' }
    ]
  },
  {
    path: '/doctors-module',
    label: "Doctor's Module",
    description: 'Clinical notes, specialty templates, and safe e-prescribing.',
    stats: [
      { label: 'Open Encounters', value: '27' },
      { label: 'Draft Notes', value: '9' },
      { label: 'Interaction Alerts', value: '4' }
    ]
  },
  {
    path: '/laboratory-lis',
    label: 'Laboratory (LIS)',
    description: 'Bidirectional test ordering and automated report routing.',
    stats: [
      { label: 'Pending Orders', value: '44' },
      { label: 'Turnaround Time', value: '2.1 hrs' },
      { label: 'Critical Flags', value: '3' }
    ]
  },
  {
    path: '/accounts-billing',
    label: 'Accounts & Billing',
    description: 'Pre-verification, GST billing, and claims lifecycle.',
    stats: [
      { label: 'Claims In Progress', value: '58' },
      { label: 'Today Collections', value: '₹4.8L' },
      { label: 'Denial Risk Cases', value: '6' }
    ]
  },
  {
    path: '/pharmacy-inventory',
    label: 'Pharmacy & Inventory',
    description: 'Auto stock deduction and predictive restocking signals.',
    stats: [
      { label: 'Low Stock SKUs', value: '19' },
      { label: 'Expiry Warnings', value: '11' },
      { label: 'Auto-Reorder Ready', value: '7' }
    ]
  },
  {
    path: '/patient-portal',
    label: 'Patient Portal',
    description: 'Document vault and ABHA-linked records access.',
    stats: [
      { label: 'Active Users', value: '3,482' },
      { label: 'Vault Uploads Today', value: '264' },
      { label: 'ABHA Sync Jobs', value: '42' }
    ]
  }
];

export const queueData = [
  { token: 'A-103', patient: 'Ritika Mehta', type: 'General OPD', eta: '09:45 AM', status: 'Checked-In' },
  { token: 'A-104', patient: 'Mohit Goyal', type: 'Cardiology', eta: '09:55 AM', status: 'In Queue' },
  { token: 'A-105', patient: 'Anvi Shah', type: 'Pediatrics', eta: '10:05 AM', status: 'In Queue' }
];

export const nurseMar = [
  { patient: 'Sohan Nair', bed: 'B-14', medicine: 'Piperacillin', due: '10:00', priority: 'High' },
  { patient: 'Aayushi Roy', bed: 'B-09', medicine: 'Insulin', due: '10:15', priority: 'High' },
  { patient: 'Farhan Ali', bed: 'B-22', medicine: 'Pantoprazole', due: '10:30', priority: 'Routine' }
];

export const visitTemplates = [
  'General Medicine SOAP',
  'Cardiology Follow-up',
  'Orthopedic Procedure Note',
  'Diabetes Review Template'
];

export const labOrders = [
  { orderId: 'LIS-3012', patient: 'Rahul Singh', test: 'CBC + ESR', source: 'OPD', status: 'In Progress' },
  { orderId: 'LIS-3013', patient: 'Mina Jacob', test: 'LFT', source: 'IPD', status: 'Collected' },
  { orderId: 'LIS-3014', patient: 'Tara Verma', test: 'Thyroid Panel', source: 'OPD', status: 'Ready for Validation' }
];

export const billingClaims = [
  { claimId: 'CLM-9921', payer: 'AB-PMJAY', patient: 'Om Khurana', amount: '₹31,200', stage: 'Pre-Auth' },
  { claimId: 'CLM-9922', payer: 'Star Health', patient: 'Nisha Kapoor', amount: '₹12,980', stage: 'Submitted' },
  { claimId: 'CLM-9923', payer: 'MediAssist', patient: 'Rajan Iyer', amount: '₹8,400', stage: 'Query Raised' }
];

export const pharmacyStock = [
  { sku: 'MED-10021', name: 'Amoxicillin 500mg', onHand: 84, reorderLevel: 120, risk: 'High' },
  { sku: 'MED-10056', name: 'Metformin 500mg', onHand: 260, reorderLevel: 200, risk: 'Low' },
  { sku: 'MED-10102', name: 'Atorvastatin 10mg', onHand: 98, reorderLevel: 140, risk: 'Medium' }
];

export const portalFeed = [
  { patient: 'ABHA Linked User', event: 'Uploaded MRI Report', time: '08:21 AM' },
  { patient: 'ABHA Linked User', event: 'Downloaded Discharge Summary', time: '08:45 AM' },
  { patient: 'ABHA Linked User', event: 'Booked Teleconsult Appointment', time: '09:10 AM' }
];
