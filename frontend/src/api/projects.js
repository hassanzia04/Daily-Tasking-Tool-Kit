import api from './axios';

// Customers
export const getCustomers = () => api.get('/projects/customers/');
export const createCustomer = (data) => api.post('/projects/customers/', data);
export const updateCustomer = (id, data) => api.patch(`/projects/customers/${id}/`, data);
export const deleteCustomer = (id) => api.delete(`/projects/customers/${id}/`);
export const bulkCreateCustomers = (rows) => api.post('/projects/customers/bulk/', rows);

// Projects
export const getProjects = (customerId) =>
  api.get(`/projects/projects/${customerId ? `?customer=${customerId}` : ''}`);
export const createProject = (data) => api.post('/projects/projects/', data);
export const updateProject = (id, data) => api.patch(`/projects/projects/${id}/`, data);
export const deleteProject = (id) => api.delete(`/projects/projects/${id}/`);
export const bulkCreateProjects = (rows) => api.post('/projects/projects/bulk/', rows);

// Routes
export const getRoutes = (projectId) =>
  api.get(`/projects/routes/${projectId ? `?project=${projectId}` : ''}`);
export const createRoute = (data) => api.post('/projects/routes/', data);
export const updateRoute = (id, data) => api.patch(`/projects/routes/${id}/`, data);
export const deleteRoute = (id) => api.delete(`/projects/routes/${id}/`);
export const bulkCreateRoutes = (rows) => api.post('/projects/routes/bulk/', rows);
