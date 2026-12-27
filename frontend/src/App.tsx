import { lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import ProtectedRoute from './components/ProtectedRoute';

const Landing = lazy(() => import('./pages/Landing'));
const HowItWorks = lazy(() => import('./pages/HowItWorks'));
const Demo = lazy(() => import('./pages/Demo'));
const Architecture = lazy(() => import('./pages/Architecture'));
const Research = lazy(() => import('./pages/Research'));
const About = lazy(() => import('./pages/About'));
const Contact = lazy(() => import('./pages/Contact'));
const Login = lazy(() => import('./pages/Login'));
const Register = lazy(() => import('./pages/Register'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const ClassWorkspace = lazy(() => import('./pages/ClassWorkspace'));
const EvaluationWorkflow = lazy(() => import('./pages/EvaluationWorkflow'));
const AdminDashboard = lazy(() => import('./pages/AdminDashboard'));
const PendingApproval = lazy(() => import('./pages/PendingApproval'));
const RulesTemplates = lazy(() => import('./pages/RulesTemplates'));
const NewReview = lazy(() => import('./pages/NewReview'));
const LivePipeline = lazy(() => import('./pages/LivePipeline'));
const Report = lazy(() => import('./pages/Report'));
const History = lazy(() => import('./pages/History'));
const StudentDashboard = lazy(() => import('./pages/StudentDashboard'));
const StudentSubmit = lazy(() => import('./pages/StudentSubmit'));
const StudentFeedback = lazy(() => import('./pages/StudentFeedback'));
const StudentHistory = lazy(() => import('./pages/StudentHistory'));

function PageLoader() {
  return (
    <div className="min-h-screen bg-black text-white flex items-center justify-center font-mono text-xs text-[#8a8b98]">
      <div className="flex items-center gap-3">
        <div className="w-3 h-3 rounded-full border border-white/20 border-t-white animate-spin" />
        <span>Loading Aurelia...</span>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <Suspense fallback={<PageLoader />}>
        <Routes>
          {/* Public Routes */}
          <Route path="/" element={<Landing />} />
          <Route path="/how-it-works" element={<HowItWorks />} />
          <Route path="/demo" element={<Demo />} />
          <Route path="/architecture" element={<Architecture />} />
          <Route path="/research" element={<Research />} />
          <Route path="/about" element={<About />} />
          <Route path="/contact" element={<Contact />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/pending-approval" element={
            <ProtectedRoute>
              <PendingApproval />
            </ProtectedRoute>
          } />

          {/* Admin Space — requires authentication + ADMIN role */}
          <Route path="/admin" element={
            <ProtectedRoute requiredRole="ADMIN">
              <AdminDashboard />
            </ProtectedRoute>
          } />

          {/* Lecturer Space — requires authentication + LECTURER role */}
          <Route path="/dashboard" element={
            <ProtectedRoute requiredRole="LECTURER">
              <Dashboard />
            </ProtectedRoute>
          } />
          <Route path="/classes/:classId" element={
            <ProtectedRoute requiredRole="LECTURER">
              <ClassWorkspace />
            </ProtectedRoute>
          } />
          <Route path="/classes/:classId/teams/:teamId" element={
            <ProtectedRoute requiredRole="LECTURER">
              <ClassWorkspace />
            </ProtectedRoute>
          } />
          <Route path="/evaluate" element={
            <ProtectedRoute requiredRole="LECTURER">
              <EvaluationWorkflow />
            </ProtectedRoute>
          } />
          <Route path="/evaluate/:id" element={
            <ProtectedRoute requiredRole="LECTURER">
              <EvaluationWorkflow />
            </ProtectedRoute>
          } />
        <Route path="/rules" element={
          <ProtectedRoute requiredRole="LECTURER">
            <RulesTemplates />
          </ProtectedRoute>
        } />
        <Route path="/reviews/new" element={
          <ProtectedRoute requiredRole="LECTURER">
            <NewReview />
          </ProtectedRoute>
        } />
        <Route path="/reviews/:id/live" element={
          <ProtectedRoute requiredRole="LECTURER">
            <LivePipeline />
          </ProtectedRoute>
        } />
        <Route path="/reviews/:id" element={
          <ProtectedRoute requiredRole="LECTURER">
            <Report />
          </ProtectedRoute>
        } />
        <Route path="/reports/:id" element={
          <ProtectedRoute requiredRole="LECTURER">
            <Report />
          </ProtectedRoute>
        } />
        <Route path="/history" element={
          <ProtectedRoute requiredRole="LECTURER">
            <History />
          </ProtectedRoute>
        } />
        <Route path="/archive" element={
          <ProtectedRoute requiredRole="LECTURER">
            <History />
          </ProtectedRoute>
        } />

        {/* Student Space — requires authentication + STUDENT role */}
        <Route path="/student" element={
          <ProtectedRoute requiredRole="STUDENT">
            <StudentDashboard />
          </ProtectedRoute>
        } />
        <Route path="/student/submit" element={
          <ProtectedRoute requiredRole="STUDENT">
            <StudentSubmit />
          </ProtectedRoute>
        } />
        <Route path="/student/feedback" element={
          <ProtectedRoute requiredRole="STUDENT">
            <StudentFeedback />
          </ProtectedRoute>
        } />
        <Route path="/student/history" element={
          <ProtectedRoute requiredRole="STUDENT">
            <StudentHistory />
          </ProtectedRoute>
        } />

        {/* Catch-all fallback */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      </Suspense>
    </BrowserRouter>
  );
}
