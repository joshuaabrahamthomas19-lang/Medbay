import React, { useState } from 'react';
import SectionCard from '../components/common/SectionCard';
import DataTable from '../components/common/DataTable';
import QrScanPanel from '../components/common/QrScanPanel';
import { useEhr } from '../context/EhrContext';

const LaboratoryPage = () => {
  const { state, summaries, updateLabOrderStatus, scanQrForModule, addLabImageReport, submitLabReport } = useEhr();
  const summary = summaries.lab;
  const [mrn, setMrn] = useState(state.patients[0]?.mrn || '');
  const [selectedOrderId, setSelectedOrderId] = useState(state.labOrders[0]?.orderId || '');
  const [resultText, setResultText] = useState('');
  const [notes, setNotes] = useState('');
  const [imageDataUrl, setImageDataUrl] = useState('');
  const [lastScannedQr, setLastScannedQr] = useState('');

  const scannedData = state.scanResultsByModule.lab?.data;
  const scannedAssignedOrderId = scannedData?.labOrder?.orderId || '';
  const scannedMrn = scannedData?.patient?.mrn || '';

  const onImageUpload = (event) => {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      setImageDataUrl(String(reader.result || ''));
    };
    reader.readAsDataURL(file);
  };

  const submitReportToDoctor = (event) => {
    event.preventDefault();
    if (!resultText.trim()) {
      return;
    }

    const orderId = scannedAssignedOrderId || selectedOrderId;
    const order = state.labOrders.find((item) => item.orderId === orderId);
    const reportMrn = scannedMrn || order?.mrn || mrn;

    submitLabReport({
      orderId,
      mrn: reportMrn,
      result: resultText.trim(),
      reportedBy: 'Lab Console'
    });
    if (orderId) {
      updateLabOrderStatus(orderId, 'Reported to Doctor');
    }
    setResultText('');
  };

  return (
    <div className="page-stack">
      <SectionCard title="Laboratory (LIS)" subtitle="Two-module workflow: request handling and QR assignment validation.">
        <div className="kpi-row">
          <div className="kpi-card"><span>Orders Synced</span><strong>{summary.orders_synced}</strong></div>
          <div className="kpi-card"><span>Assigned Requests</span><strong>{state.labOrders.filter((item) => item.source === 'Doctor Assignment').length}</strong></div>
          <div className="kpi-card"><span>Personal Requests</span><strong>{state.labReports.filter((item) => item.requestType === 'PERSONAL').length}</strong></div>
          <div className="kpi-card"><span>Imaging Reports</span><strong>{summary.imaging_reports}</strong></div>
          <div className="kpi-card"><span>Reports Sent to Doctor</span><strong>{summary.report_sent_to_doctor}</strong></div>
        </div>
      </SectionCard>

      <SectionCard title="Module 1: Lab Request & Report Send" subtitle="Handle assigned request or personal request and send scanned report + text.">
        <form className="inline-form" onSubmit={submitReportToDoctor}>
          <select value={selectedOrderId} onChange={(event) => setSelectedOrderId(event.target.value)}>
            <option value="">Personal Lab Request (No Doctor Assignment)</option>
            {state.labOrders.map((order) => (
              <option key={order.orderId} value={order.orderId}>{order.orderId} - {order.patient}</option>
            ))}
          </select>
          <select value={mrn} onChange={(event) => setMrn(event.target.value)}>
            <option value="">Select patient for personal request</option>
            {state.patients.map((patient) => (
              <option key={patient.mrn} value={patient.mrn}>{patient.full_name} ({patient.mrn})</option>
            ))}
          </select>
          <input value={resultText} onChange={(event) => setResultText(event.target.value)} placeholder="Result summary for doctor" />
          <input type="file" accept="image/*" onChange={onImageUpload} />
          <input value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Scan findings notes" />
          <button type="submit" className="action-btn">Send Report</button>
        </form>
        <button
          type="button"
          className="action-btn"
          onClick={(event) => {
            event.preventDefault();
            if (!imageDataUrl || !(scannedMrn || mrn)) {
              return;
            }
            addLabImageReport({ mrn: scannedMrn || mrn, notes: notes || 'Scanned lab image', imageDataUrl });
            setImageDataUrl('');
            setNotes('');
          }}
        >
          Attach Scanned Image
        </button>
        {imageDataUrl ? <img src={imageDataUrl} alt="Lab upload preview" className="lab-image-preview" /> : null}
        <DataTable
          columns={[
            { key: 'orderId', title: 'Order ID' },
            { key: 'patient', title: 'Patient' },
            { key: 'requestType', title: 'Type' },
            { key: 'result', title: 'Result' },
            { key: 'createdAt', title: 'Time', render: (row) => new Date(row.createdAt).toLocaleString() }
          ]}
          rows={state.labReports}
        />
      </SectionCard>

      <SectionCard title="Module 2: QR Assignment Check" subtitle="Scan QR and verify whether doctor assigned this patient. If assigned, send to doctor + patient; otherwise personal request.">
        <QrScanPanel
          moduleLabel="Lab"
          onResolve={(qrId) => {
            setLastScannedQr(qrId);
            scanQrForModule('lab', qrId);
          }}
          scanResult={state.scanResultsByModule.lab}
        />
        {lastScannedQr ? <p className="inline-note">Last scanned QR: {lastScannedQr}</p> : null}
        <p className="inline-note">
          {scannedAssignedOrderId
            ? `Doctor assignment found (${scannedAssignedOrderId}). Sending report updates doctor and patient records.`
            : 'No doctor assignment found for scanned context. Report will be treated as personal lab request.'}
        </p>
      </SectionCard>
    </div>
  );
};

export default LaboratoryPage;
