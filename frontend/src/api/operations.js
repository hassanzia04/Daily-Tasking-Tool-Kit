import api from "./axios";

// Workshops
export const getWorkshops = () => api.get("/operations/workshops/");
export const createWorkshop = (data) =>
  api.post("/operations/workshops/", data);
export const updateWorkshop = (id, data) =>
  api.patch(`/operations/workshops/${id}/`, data);
export const deleteWorkshop = (id) =>
  api.delete(`/operations/workshops/${id}/`);
export const bulkCreateWorkshops = (rows) =>
  api.post("/operations/workshops/bulk/", rows);

// Trips (DEAD CODE NOW)
export const getTrips = (date) =>
  api.get(`/operations/trips/${date ? `?date=${date}` : ""}`);
export const createTrip = (data) => api.post("/operations/trips/", data);
export const updateTrip = (id, data) =>
  api.patch(`/operations/trips/${id}/`, data);
export const deleteTrip = (id) => api.delete(`/operations/trips/${id}/`);
export const getPendingReview = () =>
  api.get("/operations/trips/pending-review/");

// Maintenance
export const getMaintenance = (params = {}) =>
  api.get("/operations/maintenance/", { params });
export const createMaintenance = (data) =>
  api.post("/operations/maintenance/", data);
export const updateMaintenance = (id, data) =>
  api.patch(`/operations/maintenance/${id}/`, data);
export const deleteMaintenance = (id) =>
  api.delete(`/operations/maintenance/${id}/`);

// Driver Attendance
export const getAttendance = (params = {}) =>
  api.get("/operations/attendance/", { params });
export const createAttendance = (data) =>
  api.post("/operations/attendance/", data);
export const updateAttendance = (id, data) =>
  api.patch(`/operations/attendance/${id}/`, data);
export const deleteAttendance = (id) =>
  api.delete(`/operations/attendance/${id}/`);

// Subcontractors
export const getSubcontractors = () => api.get("/operations/subcontractors/");
export const createSubcontractor = (data) =>
  api.post("/operations/subcontractors/", data);
export const updateSubcontractor = (id, data) =>
  api.patch(`/operations/subcontractors/${id}/`, data);
export const deleteSubcontractor = (id) =>
  api.delete(`/operations/subcontractors/${id}/`);

// Subcontractor Trips
export const getSubconTrips = (params = {}) =>
  api.get("/operations/subcon-trips/", { params });
export const createSubconTrip = (data) =>
  api.post("/operations/subcon-trips/", data);
export const updateSubconTrip = (id, data) =>
  api.patch(`/operations/subcon-trips/${id}/`, data);
export const deleteSubconTrip = (id) =>
  api.delete(`/operations/subcon-trips/${id}/`);

// Reports
export const getDailyReport = (date) =>
  api.get("/operations/reports/daily/", { params: { date } });
export const getMonthlyReport = (month, opal) =>
  api.get("/operations/reports/monthly/", {
    params: { month, ...(opal ? { opal } : {}) },
  });
export const getAISummary = (type, data) =>
  api.post("/operations/reports/ai-summary/", { type, data });
export const sendDailyReportEmail = (date) =>
  api.post("/operations/reports/daily/send-email/", { date });

export const getMaintenanceDailyReport = (date) =>
  api.get("/operations/reports/maintenance/daily/", { params: { date } });
export const getMaintenanceMonthlyReport = (months) =>
  api.get("/operations/reports/maintenance/monthly/", {
    params: months ? { months } : {},
  });
export const getUtilizationReport = (month) =>
  api.get("/operations/reports/utilization/", { params: { month } });
export const getMonthlyAttendanceReport = (month) =>
  api.get("/operations/reports/attendance/monthly/", { params: { month } });
export const getDailyAttendanceReport = (date) =>
  api.get("/operations/reports/attendance/daily/", { params: { date } });
