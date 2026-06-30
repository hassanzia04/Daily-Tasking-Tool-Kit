import api from './axios';

export const getTrips = (params = {}) =>
  api.get('/operations/trips/', { params });

export const createTrip = (data) =>
  api.post('/operations/trips/', data);

export const updateTrip = (id, data) =>
  api.patch(`/operations/trips/${id}/`, data);

export const deleteTrip = (id) =>
  api.delete(`/operations/trips/${id}/`);

export const getPendingReview = () =>
  api.get('/operations/trips/pending-review/');
