import api from './axios';

// Types
export const createDocumentType = (data) => api.post('/documents/types/', data);
export const updateDocumentType = (id, data) => api.patch(`/documents/types/${id}/`, data);
export const deleteDocumentType = (id) => api.delete(`/documents/types/${id}/`);

// Inbox
// read=false skips the AI reader: the upload goes straight to review, filed by hand
export const uploadSources = (files, onUploadProgress, read = true) => {
  const form = new FormData();
  files.forEach((f) => form.append('files', f));
  if (!read) form.append('read', 'false');
  return api.post('/documents/sources/', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress,
  });
};
export const getSource = (id) => api.get(`/documents/sources/${id}/`);
export const saveSuggestions = (id, suggestions) => api.patch(`/documents/sources/${id}/`, { suggestions });
export const deleteSource = (id) => api.delete(`/documents/sources/${id}/`);
export const reprocessSource = (id) => api.post(`/documents/sources/${id}/reprocess/`);
// Don't wait for the reader — open for review and file by hand
export const reviewByHand = (id) => api.post(`/documents/sources/${id}/manual/`);
export const confirmSuggestion = (id, data) => api.post(`/documents/sources/${id}/confirm/`, data);
export const skipSuggestions = (id, suggestionIds) =>
  api.post(`/documents/sources/${id}/skip/`, { suggestion_ids: suggestionIds });

// Documents
export const createDocument = (form) =>
  api.post('/documents/documents/', form, { headers: { 'Content-Type': 'multipart/form-data' } });
export const updateDocument = (id, data) => api.patch(`/documents/documents/${id}/`, data);
export const deleteDocument = (id) => api.delete(`/documents/documents/${id}/`);
export const getCompliance = ({ drivers = [], vehicles = [] }) =>
  api.get('/documents/compliance/', { params: { drivers: drivers.join(','), vehicles: vehicles.join(',') } });

// Files come from login-checked endpoints, so fetch them as blobs with the token
const blobUrl = (res) => URL.createObjectURL(res.data);

export const pageImageUrl = async (sourceId, page) =>
  blobUrl(await api.get(`/documents/sources/${sourceId}/pages/${page}/`, { responseType: 'blob' }));

const filenameFrom = (res, fallback) => {
  const match = /filename="([^"]+)"/.exec(res.headers['content-disposition'] || '');
  return match ? match[1] : fallback;
};

const deliver = (res, fallback, open) => {
  const url = blobUrl(res);
  if (open) {
    window.open(url, '_blank', 'noopener');
  } else {
    const a = document.createElement('a');
    a.href = url;
    a.download = filenameFrom(res, fallback);
    document.body.appendChild(a);
    a.click();
    a.remove();
  }
  setTimeout(() => URL.revokeObjectURL(url), 60000);
};

export const openDocument = async (id, { download = false } = {}) =>
  deliver(await api.get(`/documents/documents/${id}/file/`, { responseType: 'blob' }), 'document.pdf', !download);

export const openOriginal = async (sourceId) =>
  deliver(await api.get(`/documents/sources/${sourceId}/original/`, { responseType: 'blob' }), 'original.pdf', true);

export const previewParts = async (sourceId, parts) =>
  deliver(await api.post(`/documents/sources/${sourceId}/preview/`, { parts }, { responseType: 'blob' }), 'preview.pdf', true);

export const downloadBundle = async (ids, format) =>
  deliver(await api.post('/documents/documents/bundle/', { ids, format }, { responseType: 'blob' }),
    format === 'zip' ? 'documents.zip' : 'documents.pdf', false);

export const downloadPack = async ({ drivers = [], vehicles = [] }) =>
  deliver(await api.get('/documents/pack/', {
    params: { drivers: drivers.join(','), vehicles: vehicles.join(',') }, responseType: 'blob',
  }), 'compliance-pack.pdf', false);

// Blob error bodies → readable message
export const blobErrorText = async (err, fallback) => {
  const data = err?.response?.data;
  if (data instanceof Blob) {
    try {
      const json = JSON.parse(await data.text());
      return json.error || Object.values(json).flat().join(' ') || fallback;
    } catch {
      return fallback;
    }
  }
  return fallback;
};

// Shared labels
export const STATUS_META = {
  valid: { label: 'Valid', color: 'green' },
  no_expiry: { label: 'No expiry', color: 'green' },
  expiring: { label: 'Expiring', color: 'orange' },
  expired: { label: 'Expired', color: 'red' },
  missing: { label: 'Missing', color: 'red' },
  invalid: { label: 'No accepted category', color: 'red' },
};

export const APPLIES_LABEL = { truck: 'Truck', trailer: 'Trailer', driver: 'Driver' };

// Trip document check
export const getComplianceSettings = () => api.get('/documents/settings/');
export const setTripCheck = (tripCheck) => api.patch('/documents/settings/', { trip_check: tripCheck });
export const requestOverride = (data) => api.post('/documents/overrides/', data);
export const approveOverride = (id, note) => api.post(`/documents/overrides/${id}/approve/`, { note });
export const rejectOverride = (id, note) => api.post(`/documents/overrides/${id}/reject/`, { note });
export const withdrawOverride = (id) => api.delete(`/documents/overrides/${id}/`);

// A failed trip save caused by the document check → { lines, issues, canOverride } or null
export const complianceBlock = (err) => {
  const data = err?.response?.data;
  if (!data?.compliance) return null;
  return {
    lines: data.compliance,
    issues: data.compliance_issues || [],
    canOverride: String(data.compliance_can_override?.[0] ?? data.compliance_can_override) === 'True',
  };
};
