import { useState, type ReactNode } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { FolderOpen, Globe, LogOut, Menu, Shield, ShieldCheck, X } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const navItems = [
    { to: '/cases', label: 'My Cases', icon: FolderOpen },
    { to: '/historical', label: 'Historical Intelligence', icon: Globe },
    ...(user?.role === 'admin' ? [{ to: '/admin', label: 'Administration', icon: ShieldCheck }] : []),
  ];

  return (
    <div className="relative flex min-h-screen flex-col bg-[#121013] text-[#E7D8C2]">
      {/* Subtle atmospheric top wash */}
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 -z-10 bg-[radial-gradient(ellipse_at_top_left,_rgba(199,135,97,0.08),_transparent_48%),radial-gradient(ellipse_at_bottom_right,_rgba(114,157,148,0.07),_transparent_52%)]"
      />

      {/* Restored Horizontal Top Navigation */}
      <header className="sticky top-0 z-30 border-b border-[#332D35]/90 bg-[#19161A]/92 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-8">
            <Link to="/cases" className="group flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#C78761]/45 bg-[#C78761]/15 text-[#C78761] transition group-hover:scale-105">
                <Shield className="h-5 w-5" />
              </div>
              <div className="leading-tight">
                <span className="font-display block text-base font-semibold tracking-wide text-[#E7D8C2]">
                  TRACE-DF
                </span>
                <span className="block text-[10px] font-medium uppercase tracking-[0.18em] text-[#B0A4A9]">
                  Forensic Lab
                </span>
              </div>
            </Link>

            <nav className="hidden items-center gap-1.5 md:flex" aria-label="Primary navigation">
              {navItems.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  className={({ isActive }) =>
                    `relative inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-sm font-medium transition ${
                      isActive ? 'text-[#E7D8C2]' : 'text-[#B0A4A9] hover:text-[#E7D8C2]'
                    }`
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && (
                        <motion.span
                          layoutId="top-nav-pill"
                          transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                          className="absolute inset-0 rounded-xl border border-[#332D35] bg-[#221E24]"
                        />
                      )}
                      {isActive && (
                        <motion.span
                          layoutId="top-nav-underline"
                          transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                          className="absolute bottom-0 left-3 right-3 h-0.5 rounded-full bg-[#C78761]"
                        />
                      )}
                      <Icon className={`relative z-10 h-4 w-4 ${isActive ? 'text-[#C78761]' : 'text-[#B0A4A9]'}`} />
                      <span className="relative z-10">{label}</span>
                    </>
                  )}
                </NavLink>
              ))}
            </nav>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden text-right sm:block">
              <div className="text-sm font-medium text-[#E7D8C2]">{user?.full_name}</div>
              <div className="font-mono text-[11px] text-[#B0A4A9]">
                {user?.investigator_id} · <span className="uppercase text-[#D4AE75]">{user?.role}</span>
              </div>
            </div>
            <button
              onClick={handleLogout}
              className="hidden items-center gap-2 rounded-xl border border-[#332D35] bg-[#221E24] px-3.5 py-2 text-xs font-medium text-[#E7D8C2] transition hover:border-[#C78761]/60 hover:text-[#C78761] sm:inline-flex"
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5" />
              Logout
            </button>
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-xl border border-[#332D35] bg-[#221E24] p-2 text-[#E7D8C2] md:hidden"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>
          </div>
        </div>
      </header>

      {/* Mobile Navigation Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <div className="fixed inset-0 z-50 md:hidden">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileOpen(false)}
              className="absolute inset-0 bg-black/75 backdrop-blur-xs"
            />
            <motion.div
              initial={{ x: '100%' }}
              animate={{ x: 0 }}
              exit={{ x: '100%' }}
              transition={{ type: 'spring', stiffness: 360, damping: 34 }}
              className="absolute right-0 top-0 flex h-full w-72 flex-col border-l border-[#332D35] bg-[#19161A]"
            >
              <div className="flex h-16 items-center justify-between border-b border-[#332D35] px-5">
                <span className="font-display text-base font-semibold text-[#E7D8C2]">TRACE-DF</span>
                <button onClick={() => setMobileOpen(false)} className="rounded-lg p-1.5 text-[#B0A4A9]">
                  <X className="h-5 w-5" />
                </button>
              </div>
              <nav className="flex-1 space-y-1 p-4">
                {navItems.map(({ to, label, icon: Icon }) => (
                  <NavLink
                    key={to}
                    to={to}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-xl px-4 py-3 text-sm font-medium ${
                        isActive
                          ? 'border border-[#332D35] bg-[#221E24] text-[#C78761]'
                          : 'text-[#B0A4A9] hover:bg-[#221E24]/60 hover:text-[#E7D8C2]'
                      }`
                    }
                  >
                    <Icon className="h-4 w-4" />
                    {label}
                  </NavLink>
                ))}
              </nav>
              <div className="border-t border-[#332D35] p-4">
                <div className="mb-3 text-xs text-[#B0A4A9]">
                  <div className="font-medium text-[#E7D8C2]">{user?.full_name}</div>
                  <div className="font-mono">{user?.investigator_id} · {user?.role}</div>
                </div>
                <button
                  onClick={handleLogout}
                  className="flex w-full items-center justify-center gap-2 rounded-xl border border-[#332D35] bg-[#221E24] py-2.5 text-xs font-medium text-[#E7D8C2]"
                >
                  <LogOut className="h-4 w-4" /> Sign Out
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      <motion.main
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.24, ease: 'easeOut' }}
        className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6 lg:px-8"
      >
        {children}
      </motion.main>
    </div>
  );
}
