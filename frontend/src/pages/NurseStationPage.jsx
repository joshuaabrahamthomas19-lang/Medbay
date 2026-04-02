import React, { useMemo, useState } from 'react';
import SectionCard from '../components/common/SectionCard';
import DataTable from '../components/common/DataTable';
import { useEhr } from '../context/EhrContext';

const NurseStationPage = () => {
  const { state, summaries, completeEmarTask, allocateRoom, toggleCleaningStatus, addNurseLabRecord, setNextConsultation } = useEhr();
  const emarTasks = state.nurseEmarTasks;
  const vitals = state.vitals;
  const beds = state.beds;
  const roomRequests = state.roomRequests;
  const handovers = state.nurseHandovers;
  const summary = summaries.nurse;
  const [selectedMrn, setSelectedMrn] = useState(state.roomRequests[0]?.mrn || state.patients[0]?.mrn || '');
  const [roomForm, setRoomForm] = useState({ bed: state.beds[0]?.bed || '', cleaned: true, checkedIn: true });
  const [labRecord, setLabRecord] = useState('');
  const [nextConsultForm, setNextConsultForm] = useState({ doctorName: 'Dr. Live Console', date: '' });

  const selectedPatient = useMemo(() => state.patients.find((item) => item.mrn === selectedMrn), [selectedMrn, state.patients]);
  const selectedDoctorRequests = useMemo(
    () => state.roomRequests.filter((request) => request.mrn === selectedMrn),
    [selectedMrn, state.roomRequests]
  );
  const selectedRoomRequest = useMemo(
    () => state.roomRequests.find((request) => request.mrn === selectedMrn && request.status === 'PENDING'),
    [selectedMrn, state.roomRequests]
  );

  const availableBeds = useMemo(() => {
    const requestedWard = selectedRoomRequest?.recommendedWard;
    return state.beds.filter((bed) => {
      const samePatient = bed.mrn === selectedMrn;
      const isOpen = bed.status === 'Open';
      const wardMatches = requestedWard === 'ICU'
        ? bed.ward === 'ICU'
        : requestedWard === 'Normal Ward'
          ? bed.ward === 'Normal Ward'
          : true;
      return (samePatient || isOpen) && wardMatches;
    });
  }, [selectedMrn, selectedRoomRequest, state.beds]);

  const emarColumns = [
    { key: 'patient', title: 'Patient' },
    { key: 'bed', title: 'Bed' },
    { key: 'medicine', title: 'Medication' },
    { key: 'due', title: 'Due Time' },
    { key: 'priority', title: 'Priority' },
    {
      key: 'action',
      title: 'Action',
      render: (row) => (
        <button
          className="action-btn"
          type="button"
          disabled={row.status === 'Completed'}
          onClick={() => completeEmarTask(row.id)}
        >
          {row.status === 'Completed' ? 'Done' : 'Mark Done'}
        </button>
      )
    }
  ];

  const vitalsColumns = [
    { key: 'patient', title: 'Patient' },
    { key: 'bed', title: 'Bed' },
    { key: 'metric', title: 'Metric' },
    { key: 'value', title: 'Latest Value' },
    { key: 'next_due', title: 'Next Due' },
    { key: 'severity', title: 'Severity' }
  ];

  const bedColumns = [
    { key: 'bed', title: 'Bed' },
    { key: 'ward', title: 'Ward' },
    { key: 'status', title: 'Status' },
    { key: 'patient', title: 'Patient' },
    {
      key: 'cleaned',
      title: 'Cleaning',
      render: (row) => (
        <button type="button" className="action-btn" onClick={() => toggleCleaningStatus(row.bed)}>
          {row.cleaned ? 'Done' : 'Pending'}
        </button>
      )
    }
  ];

  const handoverColumns = [
    { key: 'handoverId', title: 'Handover ID' },
    { key: 'patient', title: 'Patient' },
    { key: 'allergies', title: 'Allergies' },
    { key: 'medications', title: 'Current Medications' },
    { key: 'test', title: 'Assigned Lab Test' },
    { key: 'priority', title: 'Priority' },
    { key: 'assignedBy', title: 'Doctor' }
  ];

  const labRecordRows = state.nurseLabRecords.filter((item) => item.mrn === selectedMrn);
  const nextConsultRows = state.nextConsultations.filter((item) => item.mrn === selectedMrn);

  const allocatePatientRoom = (event) => {
    event.preventDefault();
    if (!selectedMrn || !roomForm.bed) {
      return;
    }

    allocateRoom({
      mrn: selectedMrn,
      bed: roomForm.bed,
      cleaned: roomForm.cleaned,
      checkedIn: roomForm.checkedIn
    });
  };

  const submitLabRecord = (event) => {
    event.preventDefault();
    if (!selectedMrn || !labRecord.trim()) {
      return;
    }

    addNurseLabRecord({
      mrn: selectedMrn,
      patient: selectedPatient?.full_name || selectedMrn,
      note: labRecord.trim(),
      createdBy: 'Nurse Console'
    });
    setLabRecord('');
  };

  const scheduleNextConsultation = (event) => {
    event.preventDefault();
    if (!selectedMrn || !nextConsultForm.date || !nextConsultForm.doctorName) {
      return;
    }

    setNextConsultation({
      mrn: selectedMrn,
      doctorName: nextConsultForm.doctorName,
      date: nextConsultForm.date
    });
  };

  return (
    <div className="page-stack">
      <SectionCard
        title="Nurse Station"
        subtitle="Medication rounds, vitals reminders, and bed availability at a glance."
      >
        <div className="kpi-row">
          <div className="kpi-card"><span>eMAR Due in 30m</span><strong>{summary.emar_due}</strong></div>
          <div className="kpi-card"><span>Vitals Alerts</span><strong>{summary.vitals_alerts}</strong></div>
          <div className="kpi-card"><span>Open Beds</span><strong>{summary.open_beds}</strong></div>
          <div className="kpi-card"><span>Pending Doctor Handovers</span><strong>{summary.pending_handover}</strong></div>
          <div className="kpi-card"><span>Cleaning Pending</span><strong>{summary.room_cleaning_pending}</strong></div>
          <div className="kpi-card"><span>Room Requests</span><strong>{summary.room_requests}</strong></div>
        </div>
        <p className="inline-note">Completing eMAR tasks auto-updates the Pharmacy inventory dashboard.</p>
      </SectionCard>

      <SectionCard title="Doctor Admission Requests" subtitle="Room allocation requests received from doctor for in-hospital stay.">
        <DataTable
          columns={[
            { key: 'requestId', title: 'Request ID' },
            { key: 'patient', title: 'Patient' },
            { key: 'recommendedWard', title: 'Recommended Ward' },
            { key: 'requestedBy', title: 'Requested By' },
            { key: 'status', title: 'Status' }
          ]}
          rows={roomRequests}
        />
      </SectionCard>

      <SectionCard title="Nurse Patient Control" subtitle="Allocate room, track check-in, and review full chart details.">
        <div className="inline-form">
          <select value={selectedMrn} onChange={(event) => setSelectedMrn(event.target.value)}>
            {state.patients
              .filter((patient) => state.roomRequests.some((request) => request.mrn === patient.mrn && request.status === 'PENDING') || patient.mrn === selectedMrn)
              .map((patient) => (
              <option key={patient.mrn} value={patient.mrn}>{patient.full_name} ({patient.mrn})</option>
              ))}
          </select>
        </div>
        {selectedRoomRequest ? <p className="inline-note">Requested ward: {selectedRoomRequest.recommendedWard}</p> : <p className="inline-note">No active admission request for this patient.</p>}
        <DataTable
          columns={[
            { key: 'requestId', title: 'Doctor Request ID' },
            { key: 'recommendedWard', title: 'Requested Ward' },
            { key: 'requestedBy', title: 'Requested By' },
            { key: 'status', title: 'Status' }
          ]}
          rows={selectedDoctorRequests}
        />
        <form className="inline-form" onSubmit={allocatePatientRoom}>
          <select value={roomForm.bed} onChange={(event) => setRoomForm((prev) => ({ ...prev, bed: event.target.value }))}>
            <option value="">Select room</option>
            {availableBeds.map((bed) => (
              <option key={bed.bed} value={bed.bed}>{bed.bed} ({bed.ward})</option>
            ))}
          </select>
          <select value={roomForm.checkedIn ? 'yes' : 'no'} onChange={(event) => setRoomForm((prev) => ({ ...prev, checkedIn: event.target.value === 'yes' }))}>
            <option value="yes">Checked In</option>
            <option value="no">Not Checked In</option>
          </select>
          <select value={roomForm.cleaned ? 'yes' : 'no'} onChange={(event) => setRoomForm((prev) => ({ ...prev, cleaned: event.target.value === 'yes' }))}>
            <option value="yes">Cleaning Done</option>
            <option value="no">Cleaning Pending</option>
          </select>
          <button type="submit" className="action-btn" disabled={!selectedRoomRequest || !roomForm.bed}>Allocate Room</button>
        </form>
      </SectionCard>

      <SectionCard title="Doctor Assignment Handovers" subtitle="Complete assignment context including allergies and medication history.">
        <DataTable columns={handoverColumns} rows={handovers} />
      </SectionCard>

      <SectionCard title="Medication Administration Queue" subtitle="Prioritized medication administration tasks.">
        <DataTable columns={emarColumns} rows={emarTasks} />
      </SectionCard>

      <SectionCard title="Vitals Alerts" subtitle="Upcoming and abnormal vitals observations requiring nursing action.">
        <DataTable columns={vitalsColumns} rows={vitals} />
      </SectionCard>

      <SectionCard title="Bed Status" subtitle="Current occupancy and bed allocation snapshot.">
        <DataTable columns={bedColumns} rows={beds} />
      </SectionCard>

      <SectionCard title="Nurse Lab Records" subtitle="Nurse can add lab-related notes and send for next consultation planning.">
        <form className="inline-form" onSubmit={submitLabRecord}>
          <input value={labRecord} onChange={(event) => setLabRecord(event.target.value)} placeholder="Add lab observation / sample note" />
          <button type="submit" className="action-btn">Add Lab Record</button>
        </form>
        <DataTable columns={[{ key: 'createdAt', title: 'Time', render: (row) => new Date(row.createdAt).toLocaleString() }, { key: 'note', title: 'Record' }]} rows={labRecordRows} />
      </SectionCard>

      <SectionCard title="Doctor Consultation Notes" subtitle="Nurse can review finalized consultation context for care execution.">
        <DataTable
          columns={[
            { key: 'createdAt', title: 'Time', render: (row) => new Date(row.createdAt).toLocaleString() },
            { key: 'summary', title: 'Summary' }
          ]}
          rows={state.consultations.filter((item) => item.mrn === selectedMrn)}
        />
      </SectionCard>

      <SectionCard title="Next Consultation" subtitle="Schedule next consultation for a specific doctor.">
        <form className="inline-form" onSubmit={scheduleNextConsultation}>
          <input value={nextConsultForm.doctorName} onChange={(event) => setNextConsultForm((prev) => ({ ...prev, doctorName: event.target.value }))} placeholder="Doctor name" />
          <input type="datetime-local" value={nextConsultForm.date} onChange={(event) => setNextConsultForm((prev) => ({ ...prev, date: event.target.value }))} />
          <button type="submit" className="action-btn">Set Next Consultation</button>
        </form>
        <DataTable columns={[{ key: 'doctorName', title: 'Doctor' }, { key: 'date', title: 'Date/Time' }]} rows={nextConsultRows} />
      </SectionCard>
    </div>
  );
};

export default NurseStationPage;
