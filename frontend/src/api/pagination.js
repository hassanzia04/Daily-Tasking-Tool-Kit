import api from './axios';

// Walks DRF's page numbers until `next` is null, returning the combined results.
// Use this instead of a single getX(params) call when a view needs the FULL
// dataset (e.g. an "All Trips" or "All Records" panel) rather than one page.
//
// We request `?page=N` against our own relative URL rather than following the
// absolute `next` link: behind a TLS-terminating proxy Django builds `next` as
// http://..., which the browser blocks as mixed content on an https page.
export async function fetchAllPages(url, params = {}) {
  let results = [];
  let page = 1;

  while (true) {
    const res = await api.get(url, { params: { ...params, page } });
    const data = res.data;
    if (Array.isArray(data)) return data; // endpoint isn't paginated
    results = results.concat(data.results || []);
    if (!data.next) break;
    page += 1;
  }

  return results;
}
