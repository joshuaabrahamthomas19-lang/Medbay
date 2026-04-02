import React, { useState } from 'react';
import SectionCard from '../components/common/SectionCard';
import DataTable from '../components/common/DataTable';
import QrScanPanel from '../components/common/QrScanPanel';
import QrTokenCard from '../components/common/QrTokenCard';
import { useEhr } from '../context/EhrContext';

const BillingPage = () => {
  const { state, summaries, scanQrForModule, generateQrToken, addBillingCharge, addBillingPayment, dischargeBill } = useEhr();
  const summary = summaries.billing;
  const [selectedMrn, setSelectedMrn] = useState(state.patients[0]?.mrn || '');
  const [chargeForm, setChargeForm] = useState({ chargeType: 'Consultation', amount: 500, notes: '' });
  const [paymentAmount, setPaymentAmount] = useState('');
  const [lastGeneratedQr, setLastGeneratedQr] = useState('');

  const selectedRecord = state.billingRecords.find((record) => record.mrn === selectedMrn);

  const totalCharge = selectedRecord?.items.reduce((sum, item) => sum + Number(item.amount || 0), 0) || 0;
  const totalPaid = selectedRecord?.payments.reduce((sum, item) => sum + Number(item.amount || 0), 0) || 0;
  const totalDue = Math.max(totalCharge - totalPaid, 0);

  const createBillingQr = () => {
    if (!selectedMrn) {
      return;
    }

    const qrId = generateQrToken({
      sourceModule: 'billing',
      referenceType: 'billing-claim',
      referenceId: selectedRecord?.mrn || selectedMrn,
      mrn: selectedMrn,
      targets: ['lab', 'billing', 'pharmacy']
    });

    setLastGeneratedQr(qrId);
  };

  const addCharge = (event) => {
    event.preventDefault();
    if (!selectedMrn || !chargeForm.amount) {
      return;
    }

    addBillingCharge({
      mrn: selectedMrn,
      chargeType: chargeForm.chargeType,
      amount: Number(chargeForm.amount),
      notes: chargeForm.notes
    });
    setChargeForm((prev) => ({ ...prev, notes: '' }));
  };

  const addPayment = (event) => {
    event.preventDefault();
    if (!selectedMrn || !paymentAmount) {
      return;
    }
    addBillingPayment({ mrn: selectedMrn, amount: Number(paymentAmount) });
    setPaymentAmount('');
  };

  const addFixedCharge = (chargeType) => {
    const amountMap = {
      Consultation: 500,
      Lab: 350,
      Room: 1500,
      'ICU Room': 4500
    };

    addBillingCharge({
      mrn: selectedMrn,
      chargeType,
      amount: amountMap[chargeType],
      notes: `Fixed ${chargeType} charge`
    });
  };

  return (
    <div className="page-stack">
      <SectionCard
        title="Accounts & Billing"
        subtitle="Charge posting, partial payments, due tracking, and discharge final bill generation."
      >
        <div className="kpi-row">
          <div className="kpi-card"><span>Invoices Generated Today</span><strong>{summary.invoices_generated_today}</strong></div>
          <div className="kpi-card"><span>Claims Submission Success</span><strong>{summary.claims_submission_success}</strong></div>
          <div className="kpi-card"><span>Pending Reconciliation</span><strong>{summary.pending_reconciliation}</strong></div>
          <div className="kpi-card"><span>Billing QR Generated</span><strong>{summary.qr_generated}</strong></div>
        </div>
      </SectionCard>

      <SectionCard title="Patient Billing Control" subtitle="Select patient, add charges, receive payment, and close bill at discharge.">
        <div className="inline-form">
          <select value={selectedMrn} onChange={(event) => setSelectedMrn(event.target.value)}>
            <option value="">Select patient</option>
            {state.patients.map((patient) => (
              <option key={patient.mrn} value={patient.mrn}>{patient.full_name} ({patient.mrn})</option>
            ))}
          </select>
          <button type="button" className="action-btn" onClick={() => addFixedCharge('Consultation')} disabled={!selectedMrn}>Add Consultation ₹500</button>
          <button type="button" className="action-btn" onClick={() => addFixedCharge('Lab')} disabled={!selectedMrn}>Add Lab ₹350</button>
          <button type="button" className="action-btn" onClick={() => addFixedCharge('Room')} disabled={!selectedMrn}>Add Room ₹1500</button>
          <button type="button" className="action-btn" onClick={() => addFixedCharge('ICU Room')} disabled={!selectedMrn}>Add ICU ₹4500</button>
        </div>

        <form className="inline-form" onSubmit={addCharge}>
          <select value={chargeForm.chargeType} onChange={(event) => setChargeForm((prev) => ({ ...prev, chargeType: event.target.value }))}>
            <option>Consultation</option>
            <option>Lab</option>
            <option>Room</option>
            <option>ICU Room</option>
            <option>Other</option>
          </select>
          <input type="number" min="0" value={chargeForm.amount} onChange={(event) => setChargeForm((prev) => ({ ...prev, amount: event.target.value }))} placeholder="Amount" />
          <input value={chargeForm.notes} onChange={(event) => setChargeForm((prev) => ({ ...prev, notes: event.target.value }))} placeholder="Notes" />
          <button type="submit" className="action-btn" disabled={!selectedMrn}>Add Custom Charge</button>
        </form>

        <form className="inline-form" onSubmit={addPayment}>
          <input type="number" min="0" value={paymentAmount} onChange={(event) => setPaymentAmount(event.target.value)} placeholder="Payment amount" />
          <button type="submit" className="action-btn" disabled={!selectedMrn}>Record Payment</button>
          <button type="button" className="action-btn danger" disabled={!selectedMrn} onClick={() => dischargeBill(selectedMrn)}>Discharge & Finalize</button>
        </form>

        <div className="kpi-row compact">
          <div className="kpi-card"><span>Total Charge</span><strong>₹{totalCharge.toFixed(2)}</strong></div>
          <div className="kpi-card"><span>Total Paid</span><strong>₹{totalPaid.toFixed(2)}</strong></div>
          <div className="kpi-card"><span>Due</span><strong>₹{totalDue.toFixed(2)}</strong></div>
          <div className="kpi-card"><span>Status</span><strong>{selectedRecord?.status || '-'}</strong></div>
        </div>
      </SectionCard>

      <SectionCard title="Billing Record List" subtitle="All charge/payment records with discharge and due status.">
        <DataTable
          columns={[
            { key: 'mrn', title: 'MRN' },
            { key: 'patient', title: 'Patient' },
            { key: 'status', title: 'Status' },
            { key: 'discharged', title: 'Discharged', render: (row) => (row.discharged ? 'Yes' : 'No') },
            {
              key: 'total',
              title: 'Total / Paid / Due',
              render: (row) => {
                const charges = row.items.reduce((sum, item) => sum + Number(item.amount || 0), 0);
                const paid = row.payments.reduce((sum, item) => sum + Number(item.amount || 0), 0);
                const due = Math.max(charges - paid, 0);
                return `₹${charges.toFixed(2)} / ₹${paid.toFixed(2)} / ₹${due.toFixed(2)}`;
              }
            }
          ]}
          rows={state.billingRecords}
        />
      </SectionCard>

      <SectionCard title="QR Claim Resolver" subtitle="Scan QR to bring linked patient and order details directly into billing.">
        <div className="inline-form">
          <select value={selectedMrn} onChange={(event) => setSelectedMrn(event.target.value)}>
            {state.patients.map((patient) => (
              <option key={patient.mrn} value={patient.mrn}>{patient.full_name} ({patient.mrn})</option>
            ))}
          </select>
          <button type="button" className="action-btn" onClick={createBillingQr}>Generate Billing QR</button>
        </div>
        <QrTokenCard title="Latest Billing QR" token={lastGeneratedQr} payload={{ mrn: selectedMrn, source: 'billing' }} />
        <QrScanPanel
          moduleLabel="Billing"
          onResolve={(qrId) => scanQrForModule('billing', qrId)}
          scanResult={state.scanResultsByModule.billing}
        />
      </SectionCard>
    </div>
  );
};

export default BillingPage;
