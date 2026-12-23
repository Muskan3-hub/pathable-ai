import { useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { BrandMark } from '../../components/BrandMark';
import { useAuth } from '../../features/auth/AuthContext';

const linkBase =
  'flex items-center rounded-lg px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-400';

type SidebarProps = {
  open: boolean;
  onClose: () => void;
};

export function Sidebar({ open, onClose }: SidebarProps) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);

  async function handleLogout() {
    setLoggingOut(true);
    setLogoutError(null);
    try {
      await logout();
      onClose();
      navigate('/login', { replace: true });
    } catch {
      setLogoutError('Could not log out. Try again.');
    } finally {
      setLoggingOut(false);
    }
  }

  const navClass = ({ isActive }: { isActive: boolean }) =>
    `${linkBase} ${
      isActive
        ? 'bg-sky-500/15 text-sky-300'
        : 'text-slate-300 hover:bg-slate-800 hover:text-white'
    }`;

  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-[950] bg-slate-900/50 lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}
      <aside
        id="app-sidebar"
        className={`fixed inset-y-0 left-0 z-[1000] flex w-72 shrink-0 flex-col bg-slate-900 transition-transform duration-200 lg:static lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center justify-between gap-2 px-5 py-5">
          <BrandMark />
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation"
            className="rounded-md p-2 text-slate-400 transition-colors hover:bg-slate-800 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-400 lg:hidden"
          >
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
            </svg>
          </button>
        </div>

        <nav aria-label="Main navigation" className="flex-1 space-y-1 overflow-y-auto px-3 py-2">
          <NavLink to="/" end onClick={onClose} className={navClass}>
            Dashboard
          </NavLink>
          <NavLink to="/map" onClick={onClose} className={navClass}>
            Accessibility map
          </NavLink>
          <NavLink to="/accessibility" onClick={onClose} className={navClass}>
            Accessibility intelligence
          </NavLink>
          <NavLink to="/routes" onClick={onClose} className={navClass}>
            Route planning
          </NavLink>
          <NavLink to="/reports/new" onClick={onClose} className={navClass}>
            Report obstruction
          </NavLink>
          <NavLink to="/reports/mine" onClick={onClose} className={navClass}>
            My reports
          </NavLink>
          <NavLink to="/profile" onClick={onClose} className={navClass}>
            Profile
          </NavLink>
          {(user?.role === 'admin' || user?.role === 'moderator') && (
            <NavLink to="/admin" onClick={onClose} className={navClass}>
              Admin
            </NavLink>
          )}
        </nav>

        <div className="border-t border-slate-800 px-5 py-4">
          {user && (
            <div className="mb-3 min-w-0">
              <p className="truncate text-sm font-medium text-white">{user.full_name}</p>
              <p className="truncate text-xs text-slate-400">{user.email}</p>
            </div>
          )}
          {logoutError && (
            <p role="alert" className="mb-2 text-xs text-red-400">
              {logoutError}
            </p>
          )}
          <button
            type="button"
            onClick={() => void handleLogout()}
            disabled={loggingOut}
            className="w-full rounded-lg border border-slate-700 px-3 py-2 text-sm font-medium text-slate-200 transition-colors hover:bg-slate-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loggingOut ? 'Logging out…' : 'Log out'}
          </button>
          <p className="mt-3 text-xs text-slate-500">Phase 7 · Accessibility intelligence</p>
        </div>
      </aside>
    </>
  );
}
