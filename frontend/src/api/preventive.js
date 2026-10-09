import api from './axios';

// Plan — every truck with estimated km, next service and history
export const getPlan = (params = {}) => api.get('/preventive/plan/', { params });

export const exportPlan = async (params = {}) => {
  const res = await api.get('/preventive/plan/export/', { params, responseType: 'blob' });
  const match = /filename="([^"]+)"/.exec(res.headers['content-disposition'] || '');
  const url = URL.createObjectURL(res.data);
  const a = document.createElement('a');
  a.href = url;
  a.download = match ? match[1] : 'Maintenance Plan.xlsx';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
};

// Service entries
export const getServices = (params = {}) => api.get('/preventive/services/', { params });
export const createService = (data) => api.post('/preventive/services/', data);
export const updateService = (id, data) => api.patch(`/preventive/services/${id}/`, data);
export const deleteService = (id) => api.delete(`/preventive/services/${id}/`);

// Manual dashboard km
export const getReadings = (params = {}) => api.get('/preventive/readings/', { params });
export const createReading = (data) => api.post('/preventive/readings/', data);
export const deleteReading = (id) => api.delete(`/preventive/readings/${id}/`);

// Per-truck settings and one-off jobs
export const updateTruckSettings = (id, data) => api.patch(`/preventive/trucks/${id}/settings/`, data);
export const assignWorkshop = (vehicles, workshop) =>
  api.post('/preventive/trucks/assign-workshop/', { vehicles, workshop });
export const setJobStatus = (data) => api.post('/preventive/job-status/', data);

// Configuration (HOD / Operations)
export const getServicePlans = () => api.get('/preventive/service-plans/');
export const createServicePlan = (data) => api.post('/preventive/service-plans/', data);
export const updateServicePlan = (id, data) => api.patch(`/preventive/service-plans/${id}/`, data);
export const deleteServicePlan = (id) => api.delete(`/preventive/service-plans/${id}/`);
export const getTruckMakes = () => api.get('/preventive/truck-makes/');

export const getJobs = () => api.get('/preventive/jobs/');
export const createJob = (data) => api.post('/preventive/jobs/', data);
export const updateJob = (id, data) => api.patch(`/preventive/jobs/${id}/`, data);
export const deleteJob = (id) => api.delete(`/preventive/jobs/${id}/`);

export const getPlanSettings = () => api.get('/preventive/settings/');
export const updatePlanSettings = (data) => api.patch('/preventive/settings/', data);
export const syncNow = () => api.post('/preventive/settings/sync-now/');

export const importSheet = (file, dryRun) => {
  const form = new FormData();
  form.append('file', file);
  form.append('dry_run', dryRun ? 'true' : 'false');
  return api.post('/preventive/import/', form, { headers: { 'Content-Type': 'multipart/form-data' } });
};

// Milestone km → column label, matching the backend
export const milestoneLabel = (km) => {
  if (km === 0) return '1st Free Service';
  if (km % 1000 === 0) return `${km / 1000}K Service`;
  return `${km.toLocaleString()} km Service`;
};

// Milestones a truck's plan offers, up to a little past where it is now
export const planMilestones = (plan, upToKm) => {
  if (!plan) return [];
  const out = [];
  if (plan.first_service_km) out.push(0);
  for (let km = plan.interval_km; km && km <= upToKm + plan.interval_km * 2; km += plan.interval_km) {
    out.push(km);
  }
  return out;
};

// Plan tasks that belong to a milestone (e.g. Hub Greasing at 100K)
export const tasksFor = (plan, milestoneKm) =>
  (plan?.tasks || [])
    .filter(t => milestoneKm !== 0 && t.at_km && (t.repeat ? milestoneKm % t.at_km === 0 : milestoneKm === t.at_km))
    .map(t => t.name);
