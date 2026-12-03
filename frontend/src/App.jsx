import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './auth/AuthContext';
import { ProtectedRoute } from './auth/ProtectedRoute';
import { NavBar } from './components/NavBar';
import { PixelFooter } from './components/PixelFooter';
import { AlertsProvider } from './context/AlertsContext';
import { Alerts } from './pages/Alerts';
import { Login } from './pages/Login';
import { Home } from './pages/Home';
import { RequisitionsList } from './pages/RequisitionsList';
import { RequisitionNew } from './pages/RequisitionNew';
import { RequisitionEdit } from './pages/RequisitionEdit';
import { RequisitionDetail } from './pages/RequisitionDetail';

function AppLayout({ children }) {
  return (
    <div className="app-layout">
      <NavBar />
      <div className="app-main">{children}</div>
      <PixelFooter />
    </div>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AlertsProvider>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route
              path="/"
              element={
                <AppLayout>
                  <Home />
                </AppLayout>
              }
            />
            <Route
              path="/dashboard"
              element={
                <ProtectedRoute>
                  <Navigate to="/" replace />
                </ProtectedRoute>
              }
            />
            <Route
              path="/requisitions"
              element={
                <ProtectedRoute>
                  <AppLayout>
                    <RequisitionsList />
                  </AppLayout>
                </ProtectedRoute>
              }
            />
            <Route
              path="/alerts"
              element={
                <ProtectedRoute>
                  <AppLayout>
                    <Alerts />
                  </AppLayout>
                </ProtectedRoute>
              }
            />
            <Route
              path="/requisitions/new"
              element={
                <ProtectedRoute>
                  <AppLayout>
                    <RequisitionNew />
                  </AppLayout>
                </ProtectedRoute>
              }
            />
            <Route
              path="/requisitions/:id/edit"
              element={
                <ProtectedRoute>
                  <AppLayout>
                    <RequisitionEdit />
                  </AppLayout>
                </ProtectedRoute>
              }
            />
            <Route
              path="/requisitions/:id"
              element={
                <ProtectedRoute>
                  <AppLayout>
                    <RequisitionDetail />
                  </AppLayout>
                </ProtectedRoute>
              }
            />
            {/* Catch-all redirect to Home */}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AlertsProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
