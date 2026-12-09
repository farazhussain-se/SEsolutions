// 1) CSRF token for any write that returns 403 "Access denied" with the API token or without x-csrf-token.
//    /auth/discover also contains an apitoken: never return or print that JSON.
const d = await (await fetch('/auth/discover', {credentials: 'include'})).json();
window.__csrf = d.csrfToken;
'csrf ' + (window.__csrf ? 'ok' : 'missing');
