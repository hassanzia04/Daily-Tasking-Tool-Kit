import api from './axios';

// Departments
export const createDepartment = (data) => api.post('/core/departments/', data);
export const updateDepartment = (id, data) => api.patch(`/core/departments/${id}/`, data);
export const deleteDepartment = (id) => api.delete(`/core/departments/${id}/`);

// Transfers — kind is 'vehicle' or 'driver'
const assetUrl = (kind, id) =>
  kind === 'vehicle' ? `/fleet/vehicles/${id}/` : `/drivers/drivers/${id}/`;

export const transferAsset = (kind, id, data) => api.post(`${assetUrl(kind, id)}transfer/`, data);
export const getDepartmentHistory = (kind, id) => api.get(`${assetUrl(kind, id)}department-history/`);

// DRF validation errors → one readable line
export const errorText = (err, fallback = 'Failed to save') => {
  const detail = err?.response?.data;
  if (!detail) return fallback;
  if (typeof detail === 'string') return detail;
  if (detail.error) return detail.error;
  if (detail.detail) return detail.detail;
  return Object.values(detail).flat().join(' ') || fallback;
};
