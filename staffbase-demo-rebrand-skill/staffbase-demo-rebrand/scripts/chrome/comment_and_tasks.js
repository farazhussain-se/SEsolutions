// 4) Test comments for Autopilot (post as the signed-in user) and Tasks (lists and tasks live in the Tasks API, not Studio).
//    Needs window.__csrf from csrf.js. Tasks installation id: Studio > Content > Tasks (the project settings page URL).
window.__comment = async (postId, text) => (await fetch(`/api/posts/${postId}/comments`, {method: 'POST', credentials: 'include', headers: {'Content-Type': 'application/json', 'x-csrf-token': window.__csrf}, body: JSON.stringify({text})})).status; // 201
const TH = () => ({'Content-Type': 'application/json', 'x-csrf-token': window.__csrf});
window.__taskList = async (tasksId, name, color) => (await fetch(`/api/tasks/${tasksId}/lists`, {method: 'POST', credentials: 'include', headers: TH(), body: JSON.stringify({name, color})})).status;
window.__task = async (tasksId, t) => (await fetch(`/api/tasks/${tasksId}/task`, {method: 'POST', credentials: 'include', headers: TH(), body: JSON.stringify(t)})).status;
// t = {title, description, startDate: '2026-12-02T08:00:00Z', priority: 'Priority_2', taskListId, assigneeIds: [userId], groupIds: []}
// Tasks have a start date only; they show in Today once startDate has passed and status is OPEN. Archive: POST .../task/<id>/archive.
'helpers ready: __comment, __taskList, __task';
