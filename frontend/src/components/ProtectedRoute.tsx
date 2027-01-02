import { Navigate } from 'react-router-dom';
import type { ReactNode } from 'react';
import { useAuth } from '../context/AuthContext';

export function ProtectedRoute({ children, roles }: { children: ReactNode; roles?: string[] }) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#121013]">
        <div className="flex items-center gap-3 text-[#B0A4A9]">
          <div className="h-5 w-5 animate-spin rounded-full border-2 border-[#332D35] border-t-[#C78761]" />
          <span className="text-sm font-medium tracking-wide">Initializing TRACE-DF workspace...</span>
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (roles && !roles.includes(user.role)) {
    return <Navigate to="/cases" replace />;
  }

  return <>{children}</>;
}
