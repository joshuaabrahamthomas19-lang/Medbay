import React, { useMemo } from 'react';
import { Link } from 'react-router-dom';
import SectionCard from '../components/common/SectionCard';
import DataTable from '../components/common/DataTable';
import { modules } from '../data/moduleData';
import { useEhr } from '../context/EhrContext';

const OverviewPage = () => {
  const { summaries, allowedModulePaths, state, roleLabels } = useEhr();

  const liveModules = useMemo(() => {
    const statsByPath = {
      '/admin-frontdesk': [
        { label: 'Checked-in', value: summaries.admin.checkedInCount },
        { label: 'Confirmed', value: summaries.admin.confirmedCount },
        { label: 'Patients', value: summaries.admin.registeredPatients }
      ],
      '/nurse-station': [
        { label: 'eMAR Due', value: summaries.nurse.emar_due },
        { label: 'Vitals Alerts', value: summaries.nurse.vitals_alerts },
        { label: 'Open Beds', value: summaries.nurse.open_beds }
      ],
      '/doctors-module': [
        { label: 'Consultations', value: summaries.doctor.consultations_in_progress },
        { label: 'Unsigned Notes', value: summaries.doctor.unsigned_notes },
        { label: 'Rx Alerts', value: summaries.doctor.high_risk_rx_alerts }
      ],
      '/laboratory-lis': [
        { label: 'Orders Synced', value: summaries.lab.orders_synced },
        { label: 'Auto Routed', value: summaries.lab.auto_routed_reports },
        { label: 'Escalations', value: summaries.lab.critical_escalations }
      ],
      '/accounts-billing': [
        { label: 'Invoices', value: summaries.billing.invoices_generated_today },
        { label: 'Claim Success', value: summaries.billing.claims_submission_success },
        { label: 'Pending', value: summaries.billing.pending_reconciliation }
      ],
      '/pharmacy-inventory': [
        { label: 'Dispenses', value: summaries.pharmacy.dispenses_today },
        { label: 'Auto Deduct', value: summaries.pharmacy.auto_deduct_events },
        { label: 'Restock Risks', value: summaries.pharmacy.ml_restock_suggestions }
      ],
      '/patient-portal': [
        { label: 'ABHA Accounts', value: summaries.portal.abha_linked_accounts },
        { label: 'Vault Docs', value: summaries.portal.vault_documents },
        { label: 'Teleconsult', value: summaries.portal.teleconsult_bookings }
      ]
    };

    return modules
      .filter((module) => allowedModulePaths.has(module.path))
      .map((module) => ({ ...module, stats: statsByPath[module.path] || module.stats }));
  }, [allowedModulePaths, summaries]);

  return (
    <div className="page-stack">
      <SectionCard
        title="Platform Overview"
        subtitle="Role-based live dashboards with a single local EHR data source and instant cross-module updates."
      >
        <p className="inline-note">Logged in as {state.auth.username} ({roleLabels[state.currentRole]}). Data updates are synchronized in-memory for all modules.</p>
        <div className="module-grid">
          {liveModules.map((module) => (
            <div key={module.path} className="module-tile">
              <h4>{module.label}</h4>
              <p>{module.description}</p>
              <ul>
                {module.stats.map((stat) => (
                  <li key={stat.label}>
                    <span>{stat.label}</span>
                    <strong>{stat.value}</strong>
                  </li>
                ))}
              </ul>
              <Link className="module-link" to={module.path}>
                Open Module
              </Link>
            </div>
          ))}
        </div>
      </SectionCard>

      <SectionCard title="Unified QR Registry" subtitle="Unique tokens generated only from Billing or Patient Portal and shared across Lab/Billing/Pharmacy scanners.">
        <DataTable
          columns={[
            { key: 'qrId', title: 'QR ID' },
            { key: 'mrn', title: 'MRN' },
            { key: 'referenceType', title: 'Type' },
            { key: 'referenceId', title: 'Reference' },
            { key: 'createdAt', title: 'Created', render: (row) => new Date(row.createdAt).toLocaleString() }
          ]}
          rows={state.qrRegistry}
        />
      </SectionCard>
    </div>
  );
};

export default OverviewPage;
