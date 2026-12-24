import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import { AuthProvider, useAuth } from './context/AuthContext';
import { WebSocketProvider } from './context/WebSocketContext';
import AgentConsolePage from './pages/AgentConsolePage';
import BuyerOrderPage from './pages/BuyerOrderPage';
import ClusterChangesPage from './pages/ClusterChangesPage';
import ClustersPage from './pages/ClustersPage';
import DashboardPage from './pages/DashboardPage';
import LoginPage from './pages/LoginPage';
import NotificationsPage from './pages/NotificationsPage';
import OrdersPage from './pages/OrdersPage';
import PricesPage from './pages/PricesPage';
import RetailersPage from './pages/RetailersPage';
import SettingsPage from './pages/SettingsPage';
import SimulatorPage from './pages/SimulatorPage';

function ProtectedRoute({ children }) {
  const { token, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Verifying session...
      </div>
    );
  }
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return children;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="prices" element={<PricesPage />} />
        <Route path="clusters" element={<ClustersPage />} />
        <Route path="cluster-changes" element={<ClusterChangesPage />} />
        <Route path="retailers" element={<RetailersPage />} />
        <Route path="simulator" element={<SimulatorPage />} />
        <Route path="agent-console" element={<AgentConsolePage />} />
        <Route path="buyer-order" element={<BuyerOrderPage />} />
        <Route path="orders" element={<OrdersPage />} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <WebSocketProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </WebSocketProvider>
    </AuthProvider>
  );
}
