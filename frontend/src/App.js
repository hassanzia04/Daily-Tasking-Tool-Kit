import React from "react";
import {
  createBrowserRouter,
  RouterProvider,
  Navigate,
} from "react-router-dom";
import { useAuth } from "./context/AuthContext";

import AppLayout from "./components/AppLayout";
import Login from "./pages/Login";

// Operations
import TripLogging from "./pages/operations/TripLogging";
import Maintenance from "./pages/operations/Maintenance";
import DriverAttendance from "./pages/operations/DriverAttendance";

// Masters
import Vehicles from "./pages/masters/Vehicles";
import Drivers from "./pages/masters/Drivers";
import Customers from "./pages/masters/Customers";
import Projects from "./pages/masters/Projects";
import Workshops from "./pages/masters/Workshops";
import Nationalities from "./pages/masters/Nationalities";
import Configs from "./pages/masters/Configs";
import Subcontractors from "./pages/masters/Subcontractors";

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

const PrivateRoute = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) return null;
  return user ? children : <Navigate to="/login" replace />;
};

const AdminRoute = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  return user.is_superuser ? children : <Navigate to="/operations/trips" replace />;
};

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
      { path: "/operations/trips", element: <TripLogging /> },
      { path: "/operations/maintenance", element: <Maintenance /> },
      { path: "/operations/attendance", element: <DriverAttendance /> },

      // Masters
      { path: "/masters/vehicles", element: <Vehicles /> },
      { path: "/masters/drivers", element: <Drivers /> },
      { path: "/masters/customers", element: <Customers /> },
      { path: "/masters/projects", element: <Projects /> },
      { path: "/masters/workshops", element: <Workshops /> },
      { path: "/masters/nationalities", element: <Nationalities /> },
      { path: "/masters/configs", element: <Configs /> },
      { path: "/masters/subcontractors", element: <Subcontractors /> },

      // Reports
      { path: "/reports", element: <ReportsHome /> },
      { path: "/reports/daily/operations", element: <DailyOperationsReport /> },
      {
        path: "/reports/daily/maintenance",
        element: <DailyMaintenanceReport />,
      },
      { path: "/reports/daily/attendance", element: <DailyAttendanceReport /> },
      {
        path: "/reports/monthly/operations",
        element: <MonthlyOperationsReport />,
      },
      {
        path: "/reports/monthly/maintenance",
        element: <MonthlyMaintenanceReport />,
      },
      {
        path: "/reports/monthly/utilization",
        element: <MonthlyUtilizationReport />,
      },
      {
        path: "/reports/monthly/attendance",
        element: <MonthlyAttendanceReport />,
      },

      // Admin
      { path: "/admin", element: <AdminRoute><Admin /></AdminRoute> },

      // Default
      { index: true, element: <Navigate to="/operations/trips" replace /> },
      { path: "*", element: <Navigate to="/operations/trips" replace /> },
    ],
  },
]);

const App = () => <RouterProvider router={router} />;

export default App;
