import api from './axios';

// Vehicles
// params.operational: only vehicles in departments that log operations (trip/maintenance dropdowns)
export const getTrucks = (params = {}) => api.get('/fleet/vehicles/', { params: { type: 'truck', ...params } });
export const getTrailers = (params = {}) => api.get('/fleet/vehicles/', { params: { type: 'trailer', ...params } });
export const getVehicles = (type, params = {}) =>
  api.get('/fleet/vehicles/', { params: type ? { type, ...params } : params });
export const createVehicle = (data) => api.post('/fleet/vehicles/', data);
export const updateVehicle = (id, data) => api.patch(`/fleet/vehicles/${id}/`, data);
export const deleteVehicle = (id) => api.delete(`/fleet/vehicles/${id}/`);
export const bulkCreateVehicles = (rows) => api.post('/fleet/vehicles/bulk/', rows);
// Admins only: retire (sold/scrapped) or bring back — records are kept
export const retireVehicle = (id, data) => api.post(`/fleet/vehicles/${id}/retire/`, data);
export const reinstateVehicle = (id, data) => api.post(`/fleet/vehicles/${id}/reinstate/`, data);

// Makes
export const getVehicleMakes = (vehicleType) =>
  api.get(`/fleet/makes/${vehicleType ? `?vehicle_type=${vehicleType}` : ''}`);
export const createVehicleMake = (data) => api.post('/fleet/makes/', data);
export const updateVehicleMake = (id, data) => api.patch(`/fleet/makes/${id}/`, data);
export const deleteVehicleMake = (id) => api.delete(`/fleet/makes/${id}/`);

// Configs
export const getVehicleConfigs = (vehicleType) =>
  api.get(`/fleet/configs/${vehicleType ? `?vehicle_type=${vehicleType}` : ''}`);
export const createVehicleConfig = (data) => api.post('/fleet/configs/', data);
export const updateVehicleConfig = (id, data) => api.patch(`/fleet/configs/${id}/`, data);
export const deleteVehicleConfig = (id) => api.delete(`/fleet/configs/${id}/`);

// Sub Types
export const getVehicleSubTypes = (vehicleType) =>
  api.get(`/fleet/subtypes/${vehicleType ? `?vehicle_type=${vehicleType}` : ''}`);
export const createVehicleSubType = (data) => api.post('/fleet/subtypes/', data);
export const updateVehicleSubType = (id, data) => api.patch(`/fleet/subtypes/${id}/`, data);
export const deleteVehicleSubType = (id) => api.delete(`/fleet/subtypes/${id}/`);

// Pairings
export const getActivePairings = () => api.get('/fleet/pairings/?active_only=true');
export const getPairings = () => api.get('/fleet/pairings/');
export const createPairing = (data) => api.post('/fleet/pairings/', data);
export const updatePairing = (id, data) => api.patch(`/fleet/pairings/${id}/`, data);
export const deletePairing = (id) => api.delete(`/fleet/pairings/${id}/`);
