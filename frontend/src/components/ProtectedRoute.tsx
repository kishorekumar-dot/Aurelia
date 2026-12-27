// src/components/ProtectedRoute.tsx
// Enforces authentication and optional role-based access.
// Redirects unauthenticated users to /login and wrong-role users to their home.

import { Navigate, useLocation } from 'react-router-dom';
import { isAuthenticated, getUserRole, getApprovalStatus } from '../utils/auth';

interface ProtectedRouteProps {
  children: React.ReactNode;
  /** If provided, only users with this role (uppercase) can access this route */
  requiredRole?: 'LECTURER' | 'STUDENT' | 'ADMIN';
}

export default function ProtectedRoute({ children, requiredRole }: ProtectedRouteProps) {
  const location = useLocation();

  if (!isAuthenticated()) {
    // Redirect to login, preserving the intended destination
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (requiredRole) {
    const userRole = getUserRole();
    const approvalStatus = getApprovalStatus();

    // Pending or rejected lecturers cannot access lecturer workspace
    if (userRole === 'LECTURER' && approvalStatus !== 'APPROVED') {
      return <Navigate to="/pending-approval" replace />;
    }

    if (requiredRole === 'ADMIN' && userRole !== 'ADMIN') {
      const fallback = userRole === 'STUDENT' ? '/student' : '/dashboard';
      return <Navigate to={fallback} replace />;
    }

    if (requiredRole === 'LECTURER' && userRole !== 'LECTURER' && userRole !== 'ADMIN') {
      return <Navigate to="/student" replace />;
    }

    if (requiredRole === 'STUDENT' && userRole !== 'STUDENT' && userRole !== 'ADMIN') {
      return <Navigate to="/dashboard" replace />;
    }
  }

  return <>{children}</>;
}
