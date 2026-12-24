import { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  Activity,
  Bell,
  GitBranch,
  History,
  Headphones,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Package,
  Settings,
  ShoppingBag,
  ShoppingCart,
  Sprout,
  Users,
  Wifi,
  WifiOff,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useWebSocket } from '../context/WebSocketContext';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/prices', label: 'Live Prices', icon: Activity },
  { to: '/clusters', label: 'Price Clusters', icon: GitBranch },
  { to: '/cluster-changes', label: 'Cluster Logs', icon: History },
  { to: '/retailers', label: 'Retailers', icon: Users },
  { to: '/simulator', label: 'WhatsApp Simulator', icon: MessageSquare },
  { to: '/agent-console', label: 'Agent Console', icon: Headphones },
  { to: '/buyer-order', label: 'Buyer Order', icon: ShoppingBag },
  { to: '/orders', label: 'Orders', icon: ShoppingCart },
  { to: '/notifications', label: 'Crop Messaging', icon: Bell },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export default function Layout() {
  const { agent, logout } = useAuth();
  const { connected } = useWebSocket();
  const [mobileOpen, setMobileOpen] = useState(false);

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#0f3d2e] text-emerald-50">
      <div className="flex items-center justify-between border-b border-emerald-800/70 px-5 py-4">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500 text-white shadow-sm">
            <Sprout className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-wide text-white">GRAMIK AI</div>
            <div className="text-[11px] font-medium text-emerald-300/90">Price Intelligence</div>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="rounded-lg p-1 text-emerald-200 hover:bg-emerald-800 lg:hidden"
          aria-label="Close navigation menu"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Main navigation">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-emerald-600 text-white shadow-sm'
                  : 'text-emerald-100/80 hover:bg-emerald-900/70 hover:text-white'
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-emerald-800/70 p-4 space-y-3">
        <div className="flex items-center justify-between rounded-lg bg-emerald-950/60 px-3 py-2 text-xs">
          <span className="flex items-center gap-2 text-emerald-200">
            {connected ? (
              <>
                <Wifi className="h-3.5 w-3.5 text-emerald-400" />
                <span>Live WS Connected</span>
              </>
            ) : (
              <>
                <WifiOff className="h-3.5 w-3.5 text-amber-400" />
                <span>WS Reconnecting</span>
              </>
            )}
          </span>
          <span className={`h-2 w-2 rounded-full ${connected ? 'bg-emerald-400' : 'bg-amber-400'}`} />
        </div>

        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <div className="truncate text-xs font-semibold text-white">{agent?.name}</div>
            <div className="truncate text-[11px] uppercase tracking-wider text-emerald-300/80">
              {agent?.role}
            </div>
          </div>
          <button
            type="button"
            onClick={logout}
            title="Sign out"
            className="rounded-lg p-2 text-emerald-200 hover:bg-emerald-800 hover:text-white"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#f5f8f6]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 max-w-[80vw]">{sidebarContent}</aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-emerald-900/10 bg-white/95 px-4 py-3 backdrop-blur lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 lg:hidden"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2 text-sm text-slate-600">
              <Package className="h-4 w-4 text-emerald-700" />
              <span className="font-medium text-slate-800">Uttar Pradesh Agri-Input Network</span>
              <span className="hidden text-slate-400 sm:inline">•</span>
              <span className="hidden text-xs text-slate-500 sm:inline">
                Lucknow • Barabanki • Sitapur • Kanpur
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3 text-xs text-slate-500">
            <span className="hidden rounded-full bg-emerald-50 px-2.5 py-1 font-medium text-emerald-800 sm:inline-block">
              K-Means Clustering Active
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
