import api from './axios';

export const getUsers = () => api.get('/admin/users/');
export const createUser = (data) => api.post('/admin/users/', data);
export const updateUser = (id, data) => api.patch(`/admin/users/${id}/`, data);
export const deleteUser = (id) => api.delete(`/admin/users/${id}/`);

export const getReportConfig = () => api.get('/admin/report-config/');
export const updateReportConfig = (data) => api.patch('/admin/report-config/', data);

// Today's service reminder email, opened in a new tab (nothing is sent)
export const previewServiceReminders = async () => {
  const res = await api.get('/admin/service-reminders/preview/', { responseType: 'blob' });
  const url = URL.createObjectURL(new Blob([res.data], { type: 'text/html' }));
  window.open(url, '_blank');
  setTimeout(() => URL.revokeObjectURL(url), 60000);
};
