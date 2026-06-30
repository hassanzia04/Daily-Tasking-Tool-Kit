import api from './axios';

// Follows DRF's `next` links until exhausted, returning the combined results.
// Use this instead of a single getX(params) call when a view needs the FULL
// dataset (e.g. an "All Trips" or "All Records" panel) rather than one page.
export async function fetchAllPages(url, params = {}) {
  let results = [];
  let next = url;
  let config = { params };

  while (next) {
    const res = await api.get(next, config);
    const data = res.data;
    if (Array.isArray(data)) return data; // endpoint isn't paginated
    results = results.concat(data.results || []);
    next = data.next;
    config = undefined; // `next` already has query params baked in
  }

  return results;
}
