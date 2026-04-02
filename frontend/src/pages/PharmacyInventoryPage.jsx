import React, { useState } from 'react';
import SectionCard from '../components/common/SectionCard';
import DataTable from '../components/common/DataTable';
import QrScanPanel from '../components/common/QrScanPanel';
import { useEhr } from '../context/EhrContext';

const PharmacyInventoryPage = () => {
  const { state, summaries, scanQrForModule, addInventoryItem, updateMedicationRequestStatus, updatePrescriptionDispatch } = useEhr();
  const summary = summaries.pharmacy;
  const stock = state.pharmacyInventory;
  const [newItem, setNewItem] = useState({
    name: '',
    batchNo: '',
    unitPrice: 0,
    dosageValue: 0,
    dosageUnit: 'mg',
    expiryDate: '',
    onHand: 0,
    reorderLevel: 0
  });

  const approvedPrescriptions = state.prescriptions.filter((item) => item.status === 'APPROVED');

  const columns = [
    { key: 'sku', title: 'SKU' },
    { key: 'name', title: 'Medicine' },
    { key: 'batchNo', title: 'Batch' },
    { key: 'unitPrice', title: 'Price', render: (row) => (row.unitPrice ? `₹${Number(row.unitPrice).toFixed(2)}` : '-') },
    { key: 'dosage', title: 'Dosage', render: (row) => (row.dosageValue ? `${row.dosageValue} ${row.dosageUnit}` : '-') },
    { key: 'expiryDate', title: 'Expiry' },
    { key: 'onHand', title: 'On Hand' },
    { key: 'reorderLevel', title: 'Reorder Level' },
    { key: 'risk', title: 'Restock Risk' }
  ];

  const doctorRequestColumns = [
    { key: 'requestId', title: 'Request ID' },
    { key: 'patient', title: 'Patient' },
    { key: 'medicine', title: 'Medicine' },
    { key: 'quantity', title: 'Qty' },
    { key: 'status', title: 'Status' },
    {
      key: 'action',
      title: 'Action',
      render: (row) => (
        <button
          type="button"
          className="action-btn"
          onClick={() => updateMedicationRequestStatus(row.requestId, row.status === 'PENDING' ? 'FULFILLED' : 'PENDING')}
        >
          {row.status === 'PENDING' ? 'Mark Fulfilled' : 'Reopen'}
        </button>
      )
    }
  ];

  const rxColumns = [
    { key: 'id', title: 'Rx ID' },
    {
      key: 'patient',
      title: 'Patient',
      render: (row) => state.patients.find((item) => item.mrn === row.mrn)?.full_name || row.mrn
    },
    {
      key: 'riskLabel',
      title: 'Risk',
      render: (row) => (row.riskLabel || row.modelRisk?.riskLabel || 'safe').toUpperCase()
    },
    {
      key: 'schedule',
      title: 'Medication Plan',
      render: (row) =>
        (row.schedule || [])
          .map((item) => `${item.drug}${item.dosageValue ? ` ${item.dosageValue}${item.dosageUnit || 'mg'}` : ''} ${item.when} ${item.food} ${item.days} day(s)${item.note ? ` | Note: ${item.note}` : ''}`)
          .join('; ')
    },
    {
      key: 'notes',
      title: 'Doctor Note',
      render: (row) => row.notes || '-'
    },
    {
      key: 'delivery',
      title: 'Delivery',
      render: (row) => (row.deliveryMode === 'Room Delivery' ? `Room: ${row.deliveryRoom || '-'}` : 'Direct to Patient')
    },
    {
      key: 'pharmacyStatus',
      title: 'Pharmacy Status',
      render: (row) => row.pharmacyStatus || 'PENDING_DISPATCH'
    },
    {
      key: 'dispatch',
      title: 'Dispatch',
      render: (row) => (
        <button
          type="button"
          className="action-btn"
          onClick={() => updatePrescriptionDispatch(row.id, row.pharmacyStatus === 'DISPATCHED' ? 'PENDING_DISPATCH' : 'DISPATCHED')}
        >
          {row.pharmacyStatus === 'DISPATCHED' ? 'Reopen' : 'Mark Dispatched'}
        </button>
      )
    }
  ];

  const addInventory = (event) => {
    event.preventDefault();
    if (!newItem.name.trim()) {
      return;
    }

    addInventoryItem({
      name: newItem.name.trim(),
      batchNo: newItem.batchNo,
      unitPrice: Number(newItem.unitPrice) || 0,
      dosageValue: Number(newItem.dosageValue) || 0,
      dosageUnit: newItem.dosageUnit,
      expiryDate: newItem.expiryDate,
      onHand: Number(newItem.onHand) || 0,
      reorderLevel: Number(newItem.reorderLevel) || 0
    });

    setNewItem({ name: '', batchNo: '', unitPrice: 0, dosageValue: 0, dosageUnit: 'mg', expiryDate: '', onHand: 0, reorderLevel: 0 });
  };

  return (
    <div className="page-stack">
      <SectionCard
        title="Pharmacy & Inventory"
        subtitle="Real-time stock movement and predictive procurement readiness."
      >
        <div className="kpi-row">
          <div className="kpi-card"><span>Dispenses Today</span><strong>{summary.dispenses_today}</strong></div>
          <div className="kpi-card"><span>Auto-Deduct Events</span><strong>{summary.auto_deduct_events}</strong></div>
          <div className="kpi-card"><span>ML Restock Suggestions</span><strong>{summary.ml_restock_suggestions}</strong></div>
          <div className="kpi-card"><span>Pending Doctor Requests</span><strong>{summary.pending_doctor_requests}</strong></div>
        </div>
      </SectionCard>

      <SectionCard title="Add Inventory" subtitle="Pharmacy can add stock items directly in prototype database.">
        <form className="inline-form" onSubmit={addInventory}>
          <input value={newItem.name} onChange={(event) => setNewItem((prev) => ({ ...prev, name: event.target.value }))} placeholder="Medicine name" />
          <input value={newItem.batchNo} onChange={(event) => setNewItem((prev) => ({ ...prev, batchNo: event.target.value }))} placeholder="Batch No" />
          <input type="number" min="0" value={newItem.unitPrice} onChange={(event) => setNewItem((prev) => ({ ...prev, unitPrice: event.target.value }))} placeholder="Unit Price" />
          <input type="number" min="0" value={newItem.dosageValue} onChange={(event) => setNewItem((prev) => ({ ...prev, dosageValue: event.target.value }))} placeholder="Dosage" />
          <select value={newItem.dosageUnit} onChange={(event) => setNewItem((prev) => ({ ...prev, dosageUnit: event.target.value }))}>
            <option>mg</option>
            <option>g</option>
            <option>ml</option>
          </select>
          <input type="date" value={newItem.expiryDate} onChange={(event) => setNewItem((prev) => ({ ...prev, expiryDate: event.target.value }))} />
          <input type="number" min="0" value={newItem.onHand} onChange={(event) => setNewItem((prev) => ({ ...prev, onHand: event.target.value }))} placeholder="On hand" />
          <input type="number" min="0" value={newItem.reorderLevel} onChange={(event) => setNewItem((prev) => ({ ...prev, reorderLevel: event.target.value }))} placeholder="Reorder level" />
          <button type="submit" className="action-btn">Add Item</button>
        </form>
      </SectionCard>

      <SectionCard title="Doctor Requests" subtitle="Receive and process medicine requests from doctor dashboard.">
        <DataTable columns={doctorRequestColumns} rows={state.doctorMedicationRequests} />
      </SectionCard>

      <SectionCard title="Approved Prescriptions" subtitle="Doctor-approved prescriptions arrive here with model risk and dosage safety details.">
        <DataTable columns={rxColumns} rows={approvedPrescriptions} />
      </SectionCard>
      <SectionCard title="Inventory Risk Monitor" subtitle="Focus list for replenishment planning.">
        <DataTable columns={columns} rows={stock} />
      </SectionCard>

      <SectionCard title="QR Dispense Resolver" subtitle="Scan QR to fetch medication safety context before dispensing.">
        <QrScanPanel
          moduleLabel="Pharmacy"
          onResolve={(qrId) => scanQrForModule('pharmacy', qrId)}
          scanResult={state.scanResultsByModule.pharmacy}
        />
      </SectionCard>
    </div>
  );
};

export default PharmacyInventoryPage;
