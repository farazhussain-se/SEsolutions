// 3) File Manager collections via the cookie API (needs window.__sb from capture_headers.js).
//    Only true media-library files can be in collections; the entries call silently drops other media (HTTP 200, count stays low).
const H = () => ({'Content-Type': 'application/json', 'staffbase-app': window.__sb['staffbase-app'], 'x-csrf-token': window.__sb['x-csrf-token']});
window.__listCollections = async () => (await (await fetch('/api/medialibrary/collections/all', {credentials: 'include', headers: H()})).json());
window.__addEntries = async (collectionId, mediaIds) => (await fetch(`/api/medialibrary/collections/${collectionId}/entries`, {method: 'POST', credentials: 'include', headers: H(), body: JSON.stringify({entries: mediaIds})})).status;
window.__removeEntries = async (collectionId, mediaIds) => (await fetch(`/api/medialibrary/collections/${collectionId}/entries/delete`, {method: 'POST', credentials: 'include', headers: H(), body: JSON.stringify({entries: mediaIds})})).status; // 204
// rename: PUT /api/medialibrary/collections/<id> with the FULL object (name, accessorIds, adminIds, mediumCount, searchable). DELETE and PATCH are not allowed.
const c = await window.__listCollections();
'collections: ' + ((c.entries || c.data || []).length);
