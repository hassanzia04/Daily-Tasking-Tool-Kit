import api from './axios';

// Drivers
// params.operational: only drivers in departments that log operations
export const getDrivers = (status, params = {}) =>
  api.get('/drivers/drivers/', { params: status ? { status, ...params } : params });
export const createDriver = (data) => api.post('/drivers/drivers/', data);
export const updateDriver = (id, data) => api.patch(`/drivers/drivers/${id}/`, data);
export const deleteDriver = (id) => api.delete(`/drivers/drivers/${id}/`);
export const bulkCreateDrivers = (rows) => api.post('/drivers/drivers/bulk/', rows);
// Admins only: retire (left the company) or bring back — records are kept
export const retireDriver = (id, data) => api.post(`/drivers/drivers/${id}/retire/`, data);
export const reinstateDriver = (id, data) => api.post(`/drivers/drivers/${id}/reinstate/`, data);

// Nationalities
export const getNationalities = () => api.get('/drivers/nationalities/');
export const createNationality = (data) => api.post('/drivers/nationalities/', data);
export const updateNationality = (id, data) => api.patch(`/drivers/nationalities/${id}/`, data);
export const deleteNationality = (id) => api.delete(`/drivers/nationalities/${id}/`);
export const bulkCreateNationalities = (rows) => api.post('/drivers/nationalities/bulk/', rows);

// Assignments
export const getAssignments = (driverId) =>
  api.get(`/drivers/assignments/${driverId ? `?driver=${driverId}&active_only=true` : '?active_only=true'}`);
export const createAssignment = (data) => api.post('/drivers/assignments/', data);
export const updateAssignment = (id, data) => api.patch(`/drivers/assignments/${id}/`, data);

// Driver Leaves
export const getLeaves = (driverId) =>
  api.get(`/drivers/leaves/${driverId ? `?driver=${driverId}` : ''}`);
export const createLeave = (data) => api.post('/drivers/leaves/', data);
export const updateLeave = (id, data) => api.patch(`/drivers/leaves/${id}/`, data);
export const deleteLeave = (id) => api.delete(`/drivers/leaves/${id}/`);
