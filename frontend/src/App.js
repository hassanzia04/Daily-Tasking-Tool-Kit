import React from "react";
import {
  createBrowserRouter,
  RouterProvider,
  Navigate,
  useLocation,
} from "react-router-dom";
import { useAuth } from "./context/AuthContext";

import AppLayout from "./components/AppLayout";
import Login from "./pages/Login";

// Operations
import TripLogging from "./pages/operations/TripLogging";
import Maintenance from "./pages/operations/Maintenance";
import DriverAttendance from "./pages/operations/DriverAttendance";
import Overrides from "./pages/operations/Overrides";

// Masters
import Vehicles from "./pages/masters/Vehicles";
import Drivers from "./pages/masters/Drivers";
import Customers from "./pages/masters/Customers";
import Projects from "./pages/masters/Projects";
import Workshops from "./pages/masters/Workshops";
import Nationalities from "./pages/masters/Nationalities";
import Configs from "./pages/masters/Configs";
import Subcontractors from "./pages/masters/Subcontractors";
import Departments from "./pages/masters/Departments";
import DocumentTypes from "./pages/masters/DocumentTypes";

// Documents
import DocumentInbox from "./pages/documents/Inbox";
import DocumentReview from "./pages/documents/Review";
import DocumentRecords from "./pages/documents/Records";
import DocumentCompliance from "./pages/documents/Compliance";

// Preventive maintenance
import MaintenancePlan from "./pages/preventive/Plan";
import PlanSettings from "./pages/preventive/Settings";

// Admin
import Admin from "./pages/admin/Admin";

// Reports
import ReportsHome from "./pages/reports/ReportsHome";
import ReportPlaceholder from "./pages/reports/ReportPlaceholder";
import DailyOperationsReport from "./pages/reports/DailyOperationsReport";
import MonthlyOperationsReport from "./pages/reports/MonthlyOperationsReport";
import DailyMaintenanceReport from "./pages/reports/DailyMaintenanceReport";
import MonthlyMaintenanceReport from "./pages/reports/MonthlyMaintenanceReport";
import MonthlyUtilizationReport from "./pages/reports/MonthlyUtilizationReport";
import MonthlyAttendanceReport from "./pages/reports/MonthlyAttendanceReport";
import DailyAttendanceReport from "./pages/reports/DailyAttendanceReport";
import KpiReport from "./pages/reports/KpiReport";

// Outsourced Maintenance users only ever see the maintenance plan
const PrivateRoute = ({ children }) => {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  if (user.is_workshop && !location.pathname.startsWith("/maintenance-plan")) {
    return <Navigate to="/maintenance-plan" replace />;
  }
  return children;
};

const AdminRoute = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  return user.is_superuser ? children : <Navigate to="/" replace />;
};

// Trips, attendance, maintenance, projects and reports — not for documents-only users
const OperationsRoute = ({ children }) => {
  const { user } = useAuth();
  return user?.can_access_operations ? children : <Navigate to="/documents/compliance" replace />;
};

// Plan pages — departments that run the plan, or a workshop user
const PreventiveRoute = ({ children, configure }) => {
  const { user } = useAuth();
  if (!user?.can_access_preventive) return <HomeRedirect />;
  if (configure && (user.is_workshop || !user.can_edit)) return <Navigate to="/maintenance-plan" replace />;
  return children;
};

const HomeRedirect = () => {
  const { user } = useAuth();
  if (user?.is_workshop) return <Navigate to="/maintenance-plan" replace />;
  return <Navigate to={user?.can_access_operations ? "/operations/trips" : "/documents/compliance"} replace />;
};

// KPI report — HOD and the users HOD picked
const KpiRoute = ({ children }) => {
  const { user } = useAuth();
  return user?.can_view_kpis ? children : <Navigate to="/reports" replace />;
};

const ops = (element) => <OperationsRoute>{element}</OperationsRoute>;

const router = createBrowserRouter([
  {
    path: "/login",
    element: <Login />,
  },
  {
    element: (
      <PrivateRoute>
        <AppLayout />
      </PrivateRoute>
    ),
    children: [
      // Operations
      { path: "/operations/trips", element: ops(<TripLogging />) },
      { path: "/operations/maintenance", element: ops(<Maintenance />) },
      { path: "/operations/attendance", element: ops(<DriverAttendance />) },
      { path: "/operations/overrides", element: ops(<Overrides />) },

      // Masters
      { path: "/masters/vehicles", element: <Vehicles /> },
      { path: "/masters/drivers", element: <Drivers /> },
      { path: "/masters/departments", element: <Departments /> },
      { path: "/masters/document-types", element: <DocumentTypes /> },

      // Documents
      { path: "/documents/compliance", element: <DocumentCompliance /> },
      { path: "/documents/inbox", element: <DocumentInbox /> },
      { path: "/documents/inbox/:id", element: <DocumentReview /> },
      { path: "/documents/records", element: <DocumentRecords /> },
      { path: "/masters/customers", element: ops(<Customers />) },
      { path: "/masters/projects", element: ops(<Projects />) },
      { path: "/masters/workshops", element: ops(<Workshops />) },
      { path: "/masters/nationalities", element: <Nationalities /> },
      { path: "/masters/configs", element: <Configs /> },
      { path: "/masters/subcontractors", element: ops(<Subcontractors />) },

      // Reports
      { path: "/reports", element: ops(<ReportsHome />) },
      { path: "/reports/daily/operations", element: ops(<DailyOperationsReport />) },
      {
        path: "/reports/daily/maintenance",
        element: ops(<DailyMaintenanceReport />),
      },
      { path: "/reports/daily/attendance", element: ops(<DailyAttendanceReport />) },
      {
        path: "/reports/monthly/operations",
        element: ops(<MonthlyOperationsReport />),
      },
      {
        path: "/reports/monthly/maintenance",
        element: ops(<MonthlyMaintenanceReport />),
      },
      {
        path: "/reports/monthly/utilization",
        element: ops(<MonthlyUtilizationReport />),
      },
      {
        path: "/reports/monthly/attendance",
        element: ops(<MonthlyAttendanceReport />),
      },
      {
        path: "/reports/monthly/kpis",
        element: ops(<KpiRoute><KpiReport /></KpiRoute>),
      },

      // Preventive maintenance
      { path: "/maintenance-plan", element: <PreventiveRoute><MaintenancePlan /></PreventiveRoute> },
      {
        path: "/maintenance-plan/settings",
        element: <PreventiveRoute configure><PlanSettings /></PreventiveRoute>,
      },

      // Admin
      { path: "/admin", element: <AdminRoute><Admin /></AdminRoute> },

      // Default
      { index: true, element: <HomeRedirect /> },
      { path: "*", element: <HomeRedirect /> },
    ],
  },
]);

const App = () => <RouterProvider router={router} />;

export default App;
