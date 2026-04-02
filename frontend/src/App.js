import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import AppLayout from './components/layout/AppLayout';
import AdminFrontDeskPage from './pages/AdminFrontDeskPage';
import NurseStationPage from './pages/NurseStationPage';
import DoctorsModulePage from './pages/DoctorsModulePage';
import LaboratoryPage from './pages/LaboratoryPage';
import BillingPage from './pages/BillingPage';
import PharmacyInventoryPage from './pages/PharmacyInventoryPage';
import PatientPortalPage from './pages/PatientPortalPage';
import OverviewPage from './pages/OverviewPage';
import FrontdeskPortalPage from './pages/FrontdeskPortalPage';
import { EhrProvider } from './context/EhrContext';
import { useEhr } from './context/EhrContext';
import LoginPage from './pages/LoginPage';
import './App.css';

function AppRoutes() {
  const { state } = useEhr();

  if (!state.auth.isAuthenticated) {
    return <LoginPage />;
  }

  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<AppLayout />}>
          <Route index element={<OverviewPage />} />
          <Route path="frontdesk-portal" element={<FrontdeskPortalPage />} />
          <Route path="admin-frontdesk" element={<AdminFrontDeskPage />} />
          <Route path="nurse-station" element={<NurseStationPage />} />
          <Route path="doctors-module" element={<DoctorsModulePage />} />
          <Route path="laboratory-lis" element={<LaboratoryPage />} />
          <Route path="accounts-billing" element={<BillingPage />} />
          <Route path="pharmacy-inventory" element={<PharmacyInventoryPage />} />
          <Route path="patient-portal" element={<PatientPortalPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

function App() {
  return (
    <EhrProvider>
      <AppRoutes />
    </EhrProvider>
  );
}

export default App;