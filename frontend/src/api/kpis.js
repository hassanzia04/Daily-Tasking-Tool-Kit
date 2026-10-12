import api from './axios';

export const getKpiReport = (month) => api.get('/kpis/report/', { params: { month } });
export const saveKpiActuals = (data) => api.put('/kpis/actuals/', data);
export const getKpiTargets = (year) => api.get('/kpis/targets/', { params: { year } });
export const saveKpiTargets = (data) => api.put('/kpis/targets/', data);
export const getKpiAccess = () => api.get('/kpis/access/');
export const setKpiAccess = (user, kpiAccess) => api.patch('/kpis/access/', { user, kpi_access: kpiAccess });
export const getKpiYear = (year, through) =>
  api.get('/kpis/year/', { params: { year, ...(through ? { through } : {}) } });
