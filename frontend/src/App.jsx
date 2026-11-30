import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './auth/AuthContext';
import { ProtectedRoute } from './auth/ProtectedRoute';
import { NavBar } from './components/NavBar';
import { Login } from './pages/Login';
import { Home } from './pages/Home';
import { RequisitionsList } from './pages/RequisitionsList';
import { RequisitionNew } from './pages/RequisitionNew';
import { RequisitionEdit } from './pages/RequisitionEdit';

function AppLayout({ children }) {
  return (
    <div className="app-layout">
      <NavBar />
      {children}
    </div>
  );
}

function StagePlaceholder({ title }) {
  return (
    <main className="req-list-container">
      <div className="req-state-card">
        <p className="req-empty-title">{title}</p>
        <p className="req-empty-subtitle">Coming in the next stage.</p>
      </div>
    </main>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <AppLayout>
                  <Home />
                </AppLayout>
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
                  <StagePlaceholder title="Requisition Detail (Stage 3)" />
                </AppLayout>
              </ProtectedRoute>
            }
          />
          {/* Catch-all redirect to Home */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
