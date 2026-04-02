import React, { useMemo, useState } from 'react';
import SectionCard from '../components/common/SectionCard';
import DataTable from '../components/common/DataTable';
import { useEhr } from '../context/EhrContext';

const AdminFrontDeskPage = () => {
  const { state, summaries, registerPatient, checkInAppointment, addSystemUser } = useEhr();
  const [formData, setFormData] = useState({ full_name: '', sex_at_birth: 'Female', date_of_birth: '', phone: '', username: '', password: '' });
  const [staffForm, setStaffForm] = useState({ role: 'doctor', fullName: '', username: '', password: '' });

  const { patients, appointments, queueItems } = state;

  const queueColumns = [
    { key: 'token', title: 'Queue Token' },
    { key: 'patient', title: 'Patient' },
    { key: 'type', title: 'Visit Type' },
    { key: 'eta', title: 'ETA' },
    { key: 'status', title: 'Status' }
  ];

  const patientColumns = [
    { key: 'mrn', title: 'MRN' },
    { key: 'full_name', title: 'Patient Name' },
    { key: 'sex_at_birth', title: 'Sex' },
    { key: 'date_of_birth', title: 'DOB' },
    { key: 'phone', title: 'Phone' }
  ];

  const appointmentColumns = [
    { key: 'queue_token', title: 'Token' },
    { key: 'provider_name', title: 'Provider' },
    { key: 'department', title: 'Department' },
    { key: 'appointment_start', title: 'Start Time' },
    { key: 'status', title: 'Status' },
    {
      key: 'action',
      title: 'Action',
      render: (row) => (
        <button
          className="action-btn"
          type="button"
          disabled={row.status === 'CHECKED_IN'}
          onClick={() => checkInAppointment(row.queue_token)}
        >
          {row.status === 'CHECKED_IN' ? 'Checked-In' : 'Check-In'}
        </button>
      )
    }
  ];

  const checkedInCount = useMemo(
    () => summaries.admin.checkedInCount,
    [summaries.admin.checkedInCount]
  );

  const confirmedCount = useMemo(
    () => summaries.admin.confirmedCount,
    [summaries.admin.confirmedCount]
  );

  const onSubmit = (event) => {
    event.preventDefault();
    if (!formData.full_name || !formData.phone || !formData.date_of_birth) {
      return;
    }
    registerPatient(formData);
    setFormData({ full_name: '', sex_at_birth: 'Female', date_of_birth: '', phone: '', username: '', password: '' });
  };

  const addStaffAccount = (event) => {
    event.preventDefault();
    if (!staffForm.username || !staffForm.password || !staffForm.role) {
      return;
    }

    addSystemUser({
      username: staffForm.username,
      password: staffForm.password,
      role: staffForm.role,
      displayName: staffForm.fullName
    });

    setStaffForm({ role: 'doctor', fullName: '', username: '', password: '' });
  };

  return (
    <div className="page-stack">
      <SectionCard
        title="Admin / Front Desk"
        subtitle="Smart scheduling, digital intake checkpoints, and live queue monitoring."
      >
        <div className="kpi-row">
          <div className="kpi-card"><span>Check-ins</span><strong>{checkedInCount}</strong></div>
          <div className="kpi-card"><span>Appointments Confirmed</span><strong>{confirmedCount}</strong></div>
          <div className="kpi-card"><span>Registered Patients</span><strong>{patients.length}</strong></div>
          <div className="kpi-card"><span>Staff Accounts</span><strong>{summaries.admin.total_staff_accounts}</strong></div>
        </div>
        <p className="inline-note">New registration and check-in here updates Nurse, Doctor, Billing, and Portal dashboards instantly.</p>
      </SectionCard>

      <SectionCard title="Quick Registration" subtitle="Prototype local database entry form (no external API).">
        <form className="inline-form" onSubmit={onSubmit}>
          <input
            value={formData.full_name}
            onChange={(event) => setFormData((prev) => ({ ...prev, full_name: event.target.value }))}
            placeholder="Patient full name"
          />
          <select
            value={formData.sex_at_birth}
            onChange={(event) => setFormData((prev) => ({ ...prev, sex_at_birth: event.target.value }))}
          >
            <option>Female</option>
            <option>Male</option>
            <option>Other</option>
          </select>
          <input
            type="date"
            value={formData.date_of_birth}
            onChange={(event) => setFormData((prev) => ({ ...prev, date_of_birth: event.target.value }))}
          />
          <input
            value={formData.phone}
            onChange={(event) => setFormData((prev) => ({ ...prev, phone: event.target.value }))}
            placeholder="Phone"
          />
          <input
            value={formData.username}
            onChange={(event) => setFormData((prev) => ({ ...prev, username: event.target.value }))}
            placeholder="Patient login username"
          />
          <input
            value={formData.password}
            type="password"
            onChange={(event) => setFormData((prev) => ({ ...prev, password: event.target.value }))}
            placeholder="Patient login password"
          />
          <button className="action-btn" type="submit">Register</button>
        </form>
      </SectionCard>

      <SectionCard title="Staff & User Provisioning" subtitle="Admin can add doctors, nurses, lab workers, and issue login credentials.">
        <form className="inline-form" onSubmit={addStaffAccount}>
          <select value={staffForm.role} onChange={(event) => setStaffForm((prev) => ({ ...prev, role: event.target.value }))}>
            <option value="doctor">Doctor</option>
            <option value="nurse">Nurse</option>
            <option value="lab">Lab Technician</option>
            <option value="billing">Billing Officer</option>
            <option value="pharmacist">Pharmacist</option>
            <option value="frontdesk">Front Desk</option>
            <option value="patient">Patient</option>
          </select>
          <input value={staffForm.fullName} onChange={(event) => setStaffForm((prev) => ({ ...prev, fullName: event.target.value }))} placeholder="Name" />
          <input value={staffForm.username} onChange={(event) => setStaffForm((prev) => ({ ...prev, username: event.target.value }))} placeholder="Login username" />
          <input type="password" value={staffForm.password} onChange={(event) => setStaffForm((prev) => ({ ...prev, password: event.target.value }))} placeholder="Login password" />
          <button className="action-btn" type="submit">Create Account</button>
        </form>
        <DataTable
          columns={[
            { key: 'username', title: 'Username' },
            { key: 'role', title: 'Role' },
            { key: 'displayName', title: 'Name' },
            { key: 'patientMrn', title: 'Linked MRN' }
          ]}
          rows={state.users}
        />
      </SectionCard>

      <SectionCard title="Live Queue Board" subtitle="Token-level tracking for consultation flow.">
        <DataTable columns={queueColumns} rows={queueItems} />
      </SectionCard>

      <SectionCard title="Patient Registry" subtitle="Live patient master data from backend registry.">
        <DataTable columns={patientColumns} rows={patients} />
      </SectionCard>

      <SectionCard title="Scheduled Appointments" subtitle="Upcoming and active appointment slots.">
        <DataTable columns={appointmentColumns} rows={appointments} />
      </SectionCard>
    </div>
  );
};

export default AdminFrontDeskPage;
