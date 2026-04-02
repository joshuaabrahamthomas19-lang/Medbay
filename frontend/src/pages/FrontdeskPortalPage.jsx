import React, { useState } from 'react';
import SectionCard from '../components/common/SectionCard';
import DataTable from '../components/common/DataTable';
import { useEhr } from '../context/EhrContext';

const FrontdeskPortalPage = () => {
  const { state, registerPatient, bookAppointment } = useEhr();
  const [patientForm, setPatientForm] = useState({ full_name: '', sex_at_birth: 'Female', date_of_birth: '', phone: '', username: '', password: '' });
  const [bookingForm, setBookingForm] = useState({ mrn: '', doctorName: '', department: 'General Medicine', time: '' });

  const submitPatient = (event) => {
    event.preventDefault();
    if (!patientForm.full_name || !patientForm.phone) {
      return;
    }
    registerPatient(patientForm);
    setPatientForm({ full_name: '', sex_at_birth: 'Female', date_of_birth: '', phone: '', username: '', password: '' });
  };

  const submitBooking = (event) => {
    event.preventDefault();
    if (!bookingForm.mrn || !bookingForm.doctorName || !bookingForm.time) {
      return;
    }
    bookAppointment(bookingForm);
    setBookingForm((prev) => ({ ...prev, doctorName: '', time: '' }));
  };

  return (
    <div className="page-stack">
      <SectionCard title="Frontdesk Portal" subtitle="Quick registration and booking with doctor assignment.">
        <div className="kpi-row">
          <div className="kpi-card"><span>Total Patients</span><strong>{state.patients.length}</strong></div>
          <div className="kpi-card"><span>Doctor Requests</span><strong>{state.doctorAppointmentRequests.length}</strong></div>
          <div className="kpi-card"><span>Booked Appointments</span><strong>{state.appointments.length}</strong></div>
        </div>
      </SectionCard>

      <SectionCard title="Quick Registration" subtitle="Register patient and optionally create patient login credentials.">
        <form className="inline-form" onSubmit={submitPatient}>
          <input value={patientForm.full_name} onChange={(event) => setPatientForm((prev) => ({ ...prev, full_name: event.target.value }))} placeholder="Patient name" />
          <select value={patientForm.sex_at_birth} onChange={(event) => setPatientForm((prev) => ({ ...prev, sex_at_birth: event.target.value }))}>
            <option>Female</option>
            <option>Male</option>
            <option>Other</option>
          </select>
          <input type="date" value={patientForm.date_of_birth} onChange={(event) => setPatientForm((prev) => ({ ...prev, date_of_birth: event.target.value }))} />
          <input value={patientForm.phone} onChange={(event) => setPatientForm((prev) => ({ ...prev, phone: event.target.value }))} placeholder="Phone" />
          <input value={patientForm.username} onChange={(event) => setPatientForm((prev) => ({ ...prev, username: event.target.value }))} placeholder="Patient username" />
          <input type="password" value={patientForm.password} onChange={(event) => setPatientForm((prev) => ({ ...prev, password: event.target.value }))} placeholder="Patient password" />
          <button type="submit" className="action-btn">Register Patient</button>
        </form>
      </SectionCard>

      <SectionCard title="Book Appointment" subtitle="Book by patient ID to specific doctor and send request to doctor dashboard.">
        <form className="inline-form" onSubmit={submitBooking}>
          <select value={bookingForm.mrn} onChange={(event) => setBookingForm((prev) => ({ ...prev, mrn: event.target.value }))}>
            <option value="">Select patient</option>
            {state.patients.map((patient) => (
              <option key={patient.mrn} value={patient.mrn}>{patient.full_name} ({patient.mrn})</option>
            ))}
          </select>
          <input value={bookingForm.doctorName} onChange={(event) => setBookingForm((prev) => ({ ...prev, doctorName: event.target.value }))} placeholder="Doctor name" />
          <input value={bookingForm.department} onChange={(event) => setBookingForm((prev) => ({ ...prev, department: event.target.value }))} placeholder="Department" />
          <input type="datetime-local" value={bookingForm.time} onChange={(event) => setBookingForm((prev) => ({ ...prev, time: event.target.value }))} />
          <button type="submit" className="action-btn">Send Booking Request</button>
        </form>
      </SectionCard>

      <SectionCard title="Doctor Booking Requests" subtitle="Requests sent from frontdesk to doctor.">
        <DataTable
          columns={[
            { key: 'requestId', title: 'Request ID' },
            { key: 'patient', title: 'Patient' },
            { key: 'doctorName', title: 'Doctor' },
            { key: 'time', title: 'Time' },
            { key: 'status', title: 'Status' }
          ]}
          rows={state.doctorAppointmentRequests}
        />
      </SectionCard>
    </div>
  );
};

export default FrontdeskPortalPage;
