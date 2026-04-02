import React, { useMemo, useState } from 'react';
import SectionCard from '../components/common/SectionCard';
import DataTable from '../components/common/DataTable';
import QrTokenCard from '../components/common/QrTokenCard';
import { useEhr } from '../context/EhrContext';

const PatientPortalPage = () => {
  const { state, summaries, addPatientMedication, addPatientAllergy, addPatientRecord, generateQrToken } = useEhr();
  const summary = summaries.portal;
  const feed = state.portalActivity;

  const defaultMrn = state.auth.role === 'patient' && state.auth.patientMrn ? state.auth.patientMrn : state.patients[0]?.mrn;

  const [selectedMrn, setSelectedMrn] = useState(defaultMrn || '');
  const [medicationInput, setMedicationInput] = useState('');
  const [allergyInput, setAllergyInput] = useState('');
  const [recordInput, setRecordInput] = useState('');
  const [lastGeneratedQr, setLastGeneratedQr] = useState('');

  const profile = useMemo(
    () => state.patientProfiles[selectedMrn] || { allergies: [], medications: [], pastRecords: [] },
    [selectedMrn, state.patientProfiles]
  );

  const allowPatientSelect = state.auth.role !== 'patient';

  const columns = [
    { key: 'patient', title: 'User Segment' },
    { key: 'event', title: 'Portal Event' },
    { key: 'time', title: 'Time' }
  ];

  const profileColumns = [
    { key: 'type', title: 'Record Type' },
    { key: 'value', title: 'Value' }
  ];

  const profileRows = [
    ...profile.allergies.map((item) => ({ type: 'Allergy', value: item })),
    ...profile.medications.map((item) => ({ type: 'Medication', value: item })),
    ...profile.pastRecords.map((item) => ({ type: 'Past Record', value: item }))
  ];

  const approvedRxRows = useMemo(
    () => state.prescriptions.filter((item) => item.mrn === selectedMrn && item.status === 'APPROVED'),
    [selectedMrn, state.prescriptions]
  );

  const imagingRows = useMemo(
    () => state.labImagingReports.filter((item) => item.mrn === selectedMrn),
    [selectedMrn, state.labImagingReports]
  );

  const labReportRows = useMemo(
    () => state.labReports.filter((item) => item.mrn === selectedMrn),
    [selectedMrn, state.labReports]
  );

  const billingRecord = useMemo(
    () => state.billingRecords.find((item) => item.mrn === selectedMrn),
    [selectedMrn, state.billingRecords]
  );

  const addMedication = (event) => {
    event.preventDefault();
    if (!medicationInput.trim() || !selectedMrn) {
      return;
    }
    addPatientMedication(selectedMrn, medicationInput.trim());
    setMedicationInput('');
  };

  const addAllergy = (event) => {
    event.preventDefault();
    if (!allergyInput.trim() || !selectedMrn) {
      return;
    }
    addPatientAllergy(selectedMrn, allergyInput.trim());
    setAllergyInput('');
  };

  const addRecord = (event) => {
    event.preventDefault();
    if (!recordInput.trim() || !selectedMrn) {
      return;
    }
    addPatientRecord(selectedMrn, recordInput.trim());
    setRecordInput('');
  };

  const createPortalQr = () => {
    if (!selectedMrn) {
      return;
    }

    const qrId = generateQrToken({
      sourceModule: 'patient-portal',
      referenceType: 'patient-profile',
      referenceId: selectedMrn,
      mrn: selectedMrn,
      targets: ['lab', 'billing', 'pharmacy']
    });

    setLastGeneratedQr(qrId);
  };

  return (
    <div className="page-stack">
      <SectionCard
        title="Patient Portal"
        subtitle="ABHA-linked access, digital records vault, and patient self-updated medical history."
      >
        <div className="kpi-row">
          <div className="kpi-card"><span>ABHA Linked Accounts</span><strong>{summary.abha_linked_accounts}</strong></div>
          <div className="kpi-card"><span>Vault Documents</span><strong>{summary.vault_documents}</strong></div>
          <div className="kpi-card"><span>Teleconsult Bookings</span><strong>{summary.teleconsult_bookings}</strong></div>
          <div className="kpi-card"><span>Portal QR Generated</span><strong>{summary.qr_generated}</strong></div>
        </div>
      </SectionCard>

      <SectionCard title="Patient Self Records" subtitle="Patients can directly add medications, allergies, and past records.">
        <div className="inline-form">
          <select value={selectedMrn} disabled={!allowPatientSelect} onChange={(event) => setSelectedMrn(event.target.value)}>
            {state.patients.map((patient) => (
              <option key={patient.mrn} value={patient.mrn}>{patient.full_name} ({patient.mrn})</option>
            ))}
          </select>
          <button type="button" className="action-btn" onClick={createPortalQr}>Generate Patient QR</button>
        </div>
        <QrTokenCard title="Latest Patient QR" token={lastGeneratedQr} payload={{ mrn: selectedMrn, source: 'patient-portal' }} />

        <div className="split-grid">
          <form className="inline-form" onSubmit={addMedication}>
            <input
              value={medicationInput}
              onChange={(event) => setMedicationInput(event.target.value)}
              placeholder="Add current medication"
            />
            <button type="submit" className="action-btn">Add Medication</button>
          </form>

          <form className="inline-form" onSubmit={addAllergy}>
            <input
              value={allergyInput}
              onChange={(event) => setAllergyInput(event.target.value)}
              placeholder="Add allergy"
            />
            <button type="submit" className="action-btn">Add Allergy</button>
          </form>

          <form className="inline-form" onSubmit={addRecord}>
            <input
              value={recordInput}
              onChange={(event) => setRecordInput(event.target.value)}
              placeholder="Add past clinical record"
            />
            <button type="submit" className="action-btn">Add Past Record</button>
          </form>
        </div>

        <DataTable columns={profileColumns} rows={profileRows} />
      </SectionCard>

      <SectionCard title="Recent Portal Activity" subtitle="Recent document and appointment actions from mobile/web portal.">
        <DataTable columns={columns} rows={feed} />
      </SectionCard>

      <SectionCard title="Doctor Approved Prescriptions" subtitle="Medication and schedule approved by doctor for nurse/pharmacy/patient visibility.">
        <DataTable
          columns={[
            { key: 'id', title: 'Rx ID' },
            {
              key: 'schedule',
              title: 'Schedule',
              render: (row) =>
                (row.schedule || [])
                  .map((item) => `${item.drug}: ${item.when}, ${item.food}, ${item.days} day(s)`)
                  .join('; ')
            },
            { key: 'approvedBy', title: 'Approved By' },
            { key: 'approvedAt', title: 'Approved At', render: (row) => (row.approvedAt ? new Date(row.approvedAt).toLocaleString() : '-') }
          ]}
          rows={approvedRxRows}
        />
      </SectionCard>

      <SectionCard title="Lab Imaging Reports" subtitle="Lab images sent to doctor and available in patient portal records.">
        <DataTable
          columns={[
            { key: 'reportId', title: 'Report ID' },
            { key: 'notes', title: 'Findings' },
            { key: 'createdAt', title: 'Uploaded', render: (row) => new Date(row.createdAt).toLocaleString() },
            {
              key: 'preview',
              title: 'Image',
              render: (row) => (row.imageDataUrl ? <img src={row.imageDataUrl} alt={row.reportId} className="tiny-image-preview" /> : '-')
            }
          ]}
          rows={imagingRows}
        />
      </SectionCard>

      <SectionCard title="Lab Text Reports" subtitle="Reports returned from lab and finalized in doctor workflow.">
        <DataTable
          columns={[
            { key: 'reportId', title: 'Report ID' },
            { key: 'orderId', title: 'Order ID' },
            { key: 'result', title: 'Result' },
            { key: 'createdAt', title: 'Date', render: (row) => new Date(row.createdAt).toLocaleString() }
          ]}
          rows={labReportRows}
        />
      </SectionCard>

      <SectionCard title="Billing Summary" subtitle="Charges, payments, due amount, and discharge bill status.">
        <DataTable
          columns={[
            { key: 'type', title: 'Charge Type' },
            { key: 'amount', title: 'Amount', render: (row) => `₹${Number(row.amount || 0).toFixed(2)}` },
            { key: 'notes', title: 'Notes' },
            { key: 'createdAt', title: 'Time', render: (row) => new Date(row.createdAt).toLocaleString() }
          ]}
          rows={billingRecord?.items || []}
        />
        <div className="kpi-row compact">
          <div className="kpi-card"><span>Total Charge</span><strong>₹{(billingRecord?.items || []).reduce((sum, item) => sum + Number(item.amount || 0), 0).toFixed(2)}</strong></div>
          <div className="kpi-card"><span>Total Paid</span><strong>₹{(billingRecord?.payments || []).reduce((sum, item) => sum + Number(item.amount || 0), 0).toFixed(2)}</strong></div>
          <div className="kpi-card"><span>Status</span><strong>{billingRecord?.status || '-'}</strong></div>
          <div className="kpi-card"><span>Discharged</span><strong>{billingRecord?.discharged ? 'Yes' : 'No'}</strong></div>
        </div>
      </SectionCard>
    </div>
  );
};

export default PatientPortalPage;
