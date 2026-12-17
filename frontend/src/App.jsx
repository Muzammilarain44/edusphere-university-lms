import React, {useEffect, useRef, useState, useCallback} from 'react';
// Chart.js loads lazily in ChartCard to keep first load fast on mobile data.

/* ---------------- API layer ---------------- */
const api = {
  token: () => localStorage.getItem('edusphere_token'),
  async call(path, opts = {}, retry = true) {
    // Generous timeout: a sleeping free-tier server can take ~50s to wake.
    // One automatic retry for GETs covers transient network/cold-start drops
    // instead of leaving the user on a blank or stuck screen.
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 90000);
    let res;
    try {
      res = await fetch('/api' + path, {...opts, signal: ctrl.signal, headers: {
        'Content-Type': 'application/json',
        ...(this.token() ? {Authorization: 'Bearer ' + this.token()} : {}), ...(opts.headers || {})}});
    } catch (e) {
      clearTimeout(timer);
      if (retry && (!opts.method || opts.method === 'GET')) {
        await new Promise(r => setTimeout(r, 3000));
        return api.call(path, opts, false);
      }
      throw new Error('Cannot reach the server. It may be waking up — please wait a few seconds and try again.');
    }
    clearTimeout(timer);
    const data = await res.json().catch(() => ({}));
    if (res.status === 401 && this.token()) {  // expired session -> back to login
      localStorage.removeItem('edusphere_token'); window.location.reload(); }
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
    return data;
  },
  get: p => api.call(p), post: (p, b) => api.call(p, {method: 'POST', body: JSON.stringify(b || {})}),
  put: (p, b) => api.call(p, {method: 'PUT', body: JSON.stringify(b || {})}),
  del: p => api.call(p, {method: 'DELETE'}),
  async download(path, filename) {
    const res = await fetch('/api' + path, {headers: {Authorization: 'Bearer ' + this.token()}});
    if (!res.ok) throw new Error('Download failed');
    const a = document.createElement('a'); a.href = URL.createObjectURL(await res.blob());
    a.download = filename; a.click(); URL.revokeObjectURL(a.href);
  }
};
const pretty = s => s.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
const F = (key, label, type = 'text', extra = {}) => ({key, label, type, ...extra});
const sel = (key, label, resource, labelKey = 'name') => F(key, label, 'select', {resource, labelKey});

/* Resource definitions drive every CRUD screen (columns, forms, filters). */
const R = {
  users: {title: 'Users', cols: ['name','email','role','department_name','status'],
    fields: [F('name','Full name'), F('email','Email','email'),
      F('password','Password (8+ chars)','password'), F('role','Role','select',{options:['admin','teacher','student']}),
      sel('department_id','Department','departments'), sel('program_id','Program','programs'),
      sel('semester_id','Semester','semesters'), F('phone','Phone'),
      F('status','Status','select',{options:['active','inactive']})]},
  courses: {title: 'Courses & Subjects', cols: ['code','title','teacher_name','department_name','semester_name','credit_hours','prerequisite_code','enrolled_count','schedule','room'],
    fields: [F('code','Course code'), F('title','Title'), F('description','Description','textarea'),
      F('credit_hours','Credit hours','number'), sel('department_id','Department','departments'),
      sel('program_id','Degree program','programs'), sel('semester_id','Semester','semesters'),
      sel('teacher_id','Instructor','users'), sel('prerequisite_id','Prerequisite course','courses','code'),
      sel('session_id','Academic session','sessions'), F('capacity','Capacity','number'),
      F('schedule','Schedule'), F('room','Room'), F('status','Status','select',{options:['active','archived']})]},
  faculties: {title: 'Faculties', cols: ['name','code','dean','description'],
    fields: [F('name','Name'), F('code','Code'), F('dean','Dean'), F('description','Description','textarea')]},
  departments: {title: 'Departments', cols: ['name','code','faculty_name','head'],
    fields: [F('name','Name'), F('code','Code'), sel('faculty_id','Faculty','faculties'), F('head','Head of department'), F('description','Description','textarea')]},
  programs: {title: 'Degree Programs', cols: ['name','code','department_name','degree','duration_years','total_credits'],
    fields: [F('name','Name'), F('code','Code'), sel('department_id','Department','departments'),
      F('degree','Degree'), F('duration_years','Duration (years)','number'), F('total_credits','Total credits','number')]},
  sessions: {title: 'Academic Sessions', cols: ['name','start_date','end_date','is_current'],
    fields: [F('name','Name'), F('start_date','Start date','date'), F('end_date','End date','date'), F('is_current','Current (1/0)','number')]},
  semesters: {title: 'Semesters', cols: ['name','number','session_name','start_date','end_date'],
    fields: [F('name','Name'), F('number','Semester number','number'), sel('session_id','Session','sessions'),
      F('start_date','Start date','date'), F('end_date','End date','date')]},
  enrollments: {title: 'Enrollments', cols: ['student_name','course_code','course_title','status','enrolled_at'],
    fields: [sel('student_id','Student','users'), sel('course_id','Course','courses','title'),
      F('status','Status','select',{options:['enrolled','completed','dropped']})]},
  lessons: {title: 'Lessons', cols: ['course_code','title','duration_mins','sort_order'],
    fields: [sel('course_id','Course','courses','title'), F('title','Title'), F('content','Lesson content','textarea'),
      F('video_url','Video URL'), F('sort_order','Order','number'), F('duration_mins','Duration (mins)','number')]},
  resources: {title: 'Learning Resources', cols: ['course_title','title','type','url'],
    fields: [sel('course_id','Course','courses','title'), sel('lesson_id','Lesson','lessons','title'),
      F('title','Title'), F('type','Type','select',{options:['pdf','video','link','slides','document']}), F('url','URL'), F('file_name','Uploaded file name')]},
  assignments: {title: 'Assignments', cols: ['course_code','title','due_date','max_marks','submission_count'],
    fields: [sel('course_id','Course','courses','title'), F('title','Title'), F('description','Instructions','textarea'),
      F('due_date','Due date','date'), F('max_marks','Max marks','number')]},
  submissions: {title: 'Submissions & Grading', cols: ['student_name','assignment_title','course_title','submitted_at','marks','max_marks','status','feedback'], fields: []},
  'question-bank': {title: 'Question Bank', cols: ['course_title','question','correct','marks','difficulty'],
    fields: [sel('course_id','Course','courses','title'), F('question','Question','textarea'),
      F('option_a','Option A'), F('option_b','Option B'), F('option_c','Option C'), F('option_d','Option D'),
      F('correct','Correct answer','select',{options:['A','B','C','D']}), F('marks','Marks','number'),
      F('difficulty','Difficulty','select',{options:['easy','medium','hard']})]},
  quizzes: {title: 'Quizzes', cols: ['course_title','title','duration_mins','total_marks','question_count','due_date'],
    fields: [sel('course_id','Course','courses','title'), F('title','Title'), F('description','Description','textarea'),
      F('duration_mins','Duration (mins)','number'), F('due_date','Due date','date')]},
  'quiz-attempts': {title: 'Quiz Results', cols: ['student_name','quiz_title','score','total','attempted_at'], fields: []},
  attendance: {title: 'Attendance', cols: ['student_name','course_title','date','status'],
    fields: [sel('course_id','Course','courses','title'), sel('student_id','Student','users'),
      F('date','Date','date'), F('status','Status','select',{options:['present','absent','late']})]},
  grades: {title: 'Grades & Results', cols: ['student_name','course_code','course_title','component','marks','total','grade','remarks'],
    fields: [sel('student_id','Student','users'), sel('course_id','Course','courses','title'),
      F('component','Component'), F('marks','Marks','number'), F('total','Total','number'), F('grade','Grade'), F('remarks','Remarks')]},
  announcements: {title: 'Announcements', cols: ['pinned','title','body','audience','author_name','created_at'],
    fields: [F('title','Title'), F('body','Message','textarea'),
      F('audience','Audience','select',{options:['all','students','teachers']}), sel('course_id','Course (optional)','courses','title'),
      F('pinned','Pin to top?','select',{options:['0','1']})]},
  notifications: {title: 'Notifications', cols: ['title','body','is_read','created_at'], fields: []},
  timetable: {title: 'Semester Timetable', cols: ['day','start_time','end_time','course_code','course_title','teacher_name','room'],
    fields: [sel('course_id','Course','courses','title'),
      F('day','Day','select',{options:['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday']}),
      F('start_time','Start','time'), F('end_time','End','time'), F('room','Room')]},
  certificates: {title: 'Certificates', cols: ['student_name','course_title','title','code','issued_at'],
    fields: [sel('student_id','Student','users'), sel('course_id','Course','courses','title'), F('title','Certificate title')]},
  settings: {title: 'System Settings', cols: ['key','value'], fields: [F('key','Key'), F('value','Value')]},
  'audit-logs': {title: 'Audit Logs', cols: ['user_name','action','entity','entity_id','details','created_at'], fields: []},
};
const NAV = {
  admin: [['dashboard','Dashboard'],['search','Search'],['discussions','Discussions'],['messages','Messages'],['calendar','Calendar'],['users','Users'],['courses','Courses'],['faculties','Faculties'],
    ['departments','Departments'],['programs','Programs'],['semesters','Semesters'],['sessions','Sessions'],
    ['enrollments','Enrollments'],['announcements','Announcements'],['reports','Reports'],
    ['settings','Settings'],['audit-logs','Audit Logs'],['help','Help'],['profile','Profile']],
  teacher: [['dashboard','Dashboard'],['search','Search'],['discussions','Discussions'],['messages','Messages'],['calendar','Calendar'],['courses','My Courses'],['lessons','Lessons'],['resources','Resources'],
    ['assignments','Assignments'],['submissions','Grading'],['question-bank','Question Bank'],['quizzes','Quizzes'],
    ['quiz-attempts','Quiz Results'],['attendance','Attendance'],['grades','Grades'],['enrollments','Students'],
    ['timetable','Timetable'],['announcements','Announcements'],['certificates','Certificates'],
    ['reports','Course Analytics'],['notifications','Notifications'],['help','Help'],['profile','Profile']],
  student: [['dashboard','Dashboard'],['search','Search'],['discussions','Discussions'],['messages','Messages'],['calendar','Calendar'],['courses','Browse & Enroll'],['enrollments','My Courses'],['timetable','Timetable'],
    ['lessons','Lessons'],['resources','Resources'],['assignments','Assignments'],['submissions','My Submissions'],
    ['quizzes','Quizzes'],['quiz-attempts','Quiz Results'],['grades','Grades'],['attendance','Attendance'],
    ['progress','Progress'],['certificates','Certificates'],['announcements','Announcements'],
    ['notifications','Notifications'],['help','Help'],['profile','Profile']],
};
const UR = {Dashboard:'ڈیش بورڈ', Search:'تلاش', Discussions:'مباحثے', Messages:'پیغامات',
  Calendar:'کیلنڈر', Users:'صارفین', Courses:'کورسز', 'My Courses':'میرے کورسز',
  'Browse & Enroll':'کورسز دیکھیں اور داخلہ لیں', Faculties:'فیکلٹیز', Departments:'شعبے',
  Programs:'پروگرامز', Semesters:'سمیسٹرز', Sessions:'سیشنز', Enrollments:'داخلے',
  Students:'طلبہ', Announcements:'اعلانات', Reports:'رپورٹس', 'Course Analytics':'کورس تجزیات',
  Settings:'ترتیبات', 'Audit Logs':'آڈٹ لاگز', Profile:'پروفائل', Lessons:'اسباق',
  Resources:'وسائل', Assignments:'اسائنمنٹس', Grading:'گریڈنگ', 'My Submissions':'میری جمع شدہ اسائنمنٹس',
  'Question Bank':'سوالات کا ذخیرہ', Quizzes:'کوئزز', 'Quiz Results':'کوئز نتائج',
  Attendance:'حاضری', Grades:'نمبرات', Timetable:'ٹائم ٹیبل', Certificates:'سرٹیفکیٹس',
  Notifications:'اطلاعات', Progress:'پیش رفت', Help:'مدد', 'Sign out':'سائن آؤٹ'};
const canWrite = (user, res) => ({admin: true,
  teacher: ['courses','lessons','resources','assignments','question-bank','quizzes','attendance','grades','announcements','timetable','certificates'].includes(res),
  student: false}[user.role]);

/* ---------------- Shared UI ---------------- */
function Toast({msg}) { return msg ? <div className="toast" role="status">{msg}</div> : null; }
function Modal({title, onClose, children}) {
  useEffect(() => { const h = e => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', h); return () => window.removeEventListener('keydown', h); }, [onClose]);
  return <div className="overlay" onClick={onClose}><div className="modal" role="dialog" aria-label={title}
    onClick={e => e.stopPropagation()}><div className="modal-head"><h3>{title}</h3>
    <button className="icon-btn" aria-label="Close" onClick={onClose}>×</button></div>{children}</div></div>;
}
function ChartCard({title, rows, type = 'bar'}) {
  const ref = useRef();
  useEffect(() => {
    if (!ref.current || !rows?.length) return;
    let ch, cancelled = false;
    import('chart.js/auto').then(({default: Chart}) => {
      if (cancelled || !ref.current) return;
      ch = new Chart(ref.current, {type, data: {labels: rows.map(r => r.label),
      datasets: [{data: rows.map(r => r.value ?? 0), backgroundColor:
        ['#6366f1','#06b6d4','#f59e0b','#10b981','#ec4899','#8b5cf6','#f43f5e','#14b8a6'],
        borderColor: '#6366f1', borderRadius: 6, tension: .35, fill: type === 'line'}]},
      options: {responsive: true, maintainAspectRatio: false,
        plugins: {legend: {display: type === 'doughnut', position: 'bottom'}},
        scales: type === 'doughnut' ? {} : {y: {beginAtZero: true}, x: {ticks: {maxRotation: 45, autoSkip: true, maxTicksLimit: 8}}}}});
    });
    return () => { cancelled = true; ch?.destroy(); };
  }, [rows, type]);
  return <section className="card chart-card"><h3>{title}</h3>
    {rows?.length ? <div className="chart-box"><canvas ref={ref}/></div>
      : <p className="empty">No data yet — it will appear here as activity is recorded.</p>}</section>;
}

function ResourceForm({res, row, onSave, onClose}) {
  const def = R[res]; const [form, setForm] = useState(row || {}); const [opts, setOpts] = useState({});
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false);
  useEffect(() => { def.fields.filter(f => f.resource).forEach(f =>
    api.get(`/${f.resource}?per_page=100`).then(d => setOpts(o => ({...o, [f.key]: d.data}))).catch(() => {})); }, []);
  const submit = async e => { e.preventDefault(); setBusy(true); setErr('');
    try { const body = {...form}; def.fields.forEach(f => {
        if ((f.type === 'number' || f.resource) && body[f.key] !== '' && body[f.key] != null)
          body[f.key] = Number(body[f.key]); });
      if (!body.password) delete body.password;  // blank = keep current password
      if (row?.id) await api.put(`/${res}/${row.id}`, body); else await api.post(`/${res}`, body);
      onSave(); } catch (ex) { setErr(ex.message); } finally { setBusy(false); } };
  return <form onSubmit={submit} className="form">
    {def.fields.map(f => <label key={f.key}>{f.label}
      {f.type === 'textarea' ? <textarea value={form[f.key] || ''} onChange={e => setForm({...form, [f.key]: e.target.value})}/>
      : f.type === 'select' ? <select value={form[f.key] ?? ''} onChange={e => setForm({...form, [f.key]: e.target.value})}>
          <option value="">— Select —</option>
          {(f.options || []).map(o => <option key={o} value={o}>{pretty(o)}</option>)}
          {(opts[f.key] || []).map(o => <option key={o.id} value={o.id}>{o[f.labelKey] || o.name || o.title} {o.code ? `(${o.code})` : ''}</option>)}
        </select>
      : <input type={f.type} value={form[f.key] ?? ''} required={['name','title','code','email','question'].includes(f.key)}
          onChange={e => setForm({...form, [f.key]: e.target.value})}/>}</label>)}
    {err && <p className="error" role="alert">{err}</p>}
    <div className="row"><button className="btn primary" disabled={busy}>{busy ? 'Saving…' : row?.id ? 'Save changes' : 'Create'}</button>
      <button type="button" className="btn" onClick={onClose}>Cancel</button></div></form>;
}

/* ---------------- Generic CRUD page ---------------- */
function SystemStatus() {
  const [d, setD] = useState(null);
  useEffect(() => { api.get('/admin/system').then(setD).catch(() => {}); }, []);
  if (!d) return null;
  const kb = b => b >= 1048576 ? (b / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(b / 1024)) + ' KB';
  return <section className="card"><h3>🖥️ System status</h3>
    <p className="muted">EduSphere v{d.version} · database {kb(d.database_bytes)} ·
      {d.upload_files} uploaded file(s) ({kb(d.upload_bytes)}) · server time {d.server_time}</p>
    {d.secret_is_default && <p className="error" role="alert">⚠️ Using the default secret key —
      set a long random EDUSPHERE_SECRET before deploying publicly.</p>}
    <div className="stat-grid">{Object.entries(d.counts).map(([k, v]) =>
      <section key={k} className="card stat"><span>{pretty(k)}</span><strong>{v}</strong></section>)}</div>
  </section>;
}
function ResourcePage({res, user, notify, openCourse}) {
  const def = R[res];
  const [rows, setRows] = useState([]); const [total, setTotal] = useState(0); const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1); const [search, setSearch] = useState(''); const [sort, setSort] = useState('id');
  const [dir, setDir] = useState('desc'); const [loading, setLoading] = useState(true); const [err, setErr] = useState('');
  const [editing, setEditing] = useState(null); const [action, setAction] = useState(null);
  const load = useCallback(async () => { setLoading(true); setErr('');
    try { const d = await api.get(`/${res}?search=${encodeURIComponent(search)}&sort=${sort}&dir=${dir}&page=${page}&per_page=10`);
      setRows(d.data); setTotal(d.total); setPages(d.pages); }
    catch (e) { setErr(e.message); } finally { setLoading(false); } }, [res, search, sort, dir, page]);
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);
  const act = async (fn, msg) => { try { await fn(); notify(msg); load(); } catch (e) { notify(e.message); } };
  const writable = canWrite(user, res) && def.fields.length;

  const rowActions = r => <div className="row wrap">
    {res === 'courses' && openCourse &&
      <button className="btn small primary" onClick={() => openCourse(r.id)}>Open course</button>}
    {res === 'courses' && user.role === 'student' &&
      <button className="btn small primary" onClick={() => act(() => api.post(`/courses/${r.id}/enroll`), `Enrolled in ${r.code}`)}>Enroll</button>}
    {res === 'enrollments' && user.role === 'student' &&
      <button className="btn small danger" onClick={() => confirm('Unenroll from this course?') && act(() => api.del(`/enrollments/${r.id}`), 'Unenrolled')}>Unenroll</button>}
    {res === 'assignments' && user.role === 'student' &&
      <button className="btn small primary" onClick={() => setAction({kind: 'submit', row: r})}>Submit</button>}
    {res === 'submissions' && user.role !== 'student' &&
      <button className="btn small primary" onClick={() => setAction({kind: 'grade', row: r})}>Grade</button>}
    {res === 'quizzes' && user.role === 'student' &&
      <button className="btn small primary" onClick={() => setAction({kind: 'quiz', row: r})}>Take quiz</button>}
    {res === 'quizzes' && user.role !== 'student' &&
      <button className="btn small" onClick={() => setAction({kind: 'attach', row: r})}>Attach questions</button>}
    {res === 'lessons' && user.role === 'student' && <>
      {r.video_url && <a className="btn small" href={r.video_url} target="_blank" rel="noreferrer">Watch video</a>}
      <button className="btn small" onClick={() => act(() => api.post(`/lessons/${r.id}/complete`, {completed: true}), 'Lesson marked complete')}>Mark complete</button></>}
    {res === 'resources' && r.url && <a className="btn small" href={r.url} target="_blank" rel="noreferrer">Open {r.type}</a>}
    {res === 'certificates' &&
      <button className="btn small primary" onClick={() => act(() => api.download(`/certificates/${r.id}/pdf`, 'certificate.pdf'), 'Certificate downloaded')}>Download PDF</button>}
    {res === 'notifications' && !r.is_read &&
      <button className="btn small" onClick={() => act(() => api.put(`/notifications/${r.id}`, {is_read: 1}), 'Marked as read')}>Mark read</button>}
    {writable && <button className="btn small" onClick={() => setEditing(r)}>Edit</button>}
    {writable && <button className="btn small danger" onClick={() =>
      confirm(`Delete this ${res.slice(0, -1)}?`) && act(() => api.del(`/${res}/${r.id}`), 'Deleted')}>Delete</button>}
  </div>;

  return <div>
    <div className="page-head"><div><h2>{def.title}</h2><p>{total} record{total !== 1 ? 's' : ''}</p></div>
      <div className="row wrap">
        {res === 'attendance' && user.role !== 'student' &&
          <button className="btn" onClick={() => setAction({kind: 'attendance'})}>Mark attendance</button>}
        {res === 'resources' && user.role !== 'student' && <UploadButton notify={notify} reload={load}/>}
        {res === 'grades' && user.role === 'student' &&
          <button className="btn primary" onClick={() => act(() => api.download('/my/transcript.pdf', 'transcript.pdf'), 'Transcript downloaded')}>Download transcript (PDF)</button>}
        {res === 'users' && user.role === 'admin' && <ImportUsersButton notify={notify} reload={load}/>}
        {res === 'timetable' &&
          <button className="btn primary" onClick={() => act(() => api.download('/my/timetable.pdf', 'timetable.pdf'), 'Timetable downloaded')}>Download timetable (PDF)</button>}
        {res === 'attendance' && user.role !== 'student' &&
          <button className="btn" onClick={() => act(() => api.download('/reports/attendance.csv', 'attendance-register.csv'), 'Attendance register downloaded')}>Attendance register (CSV)</button>}
        {res === 'settings' && user.role === 'admin' &&
          <button className="btn primary" onClick={() => act(() => api.download('/admin/backup', 'edusphere-backup.db'), 'Database backup downloaded')}>Download database backup</button>}
        {writable && <button className="btn primary" onClick={() => setEditing({})}>+ New</button>}
      </div></div>
    {res === 'settings' && user.role === 'admin' && <SystemStatus/>}
    <div className="toolbar card">
      <input aria-label="Search" placeholder={`Search ${def.title.toLowerCase()}…`} value={search}
        onChange={e => {setSearch(e.target.value); setPage(1);}}/>
      <select aria-label="Sort by" value={sort} onChange={e => setSort(e.target.value)}>
        <option value="id">Newest / ID</option>{def.cols.map(c => <option key={c} value={c}>{pretty(c)}</option>)}</select>
      <select aria-label="Direction" value={dir} onChange={e => setDir(e.target.value)}>
        <option value="desc">Descending</option><option value="asc">Ascending</option></select>
    </div>
    {err && <p className="error" role="alert">{err} <button className="btn small" onClick={load}>Retry</button></p>}
    <section className="card table-card">
      {loading ? <p className="empty">Loading…</p>
      : !rows.length ? <p className="empty">Nothing here yet.{writable ? ' Use “+ New” to add the first record.' : ''}</p>
      : <div className="table-wrap"><table><thead><tr>{def.cols.map(c => <th key={c}>{pretty(c)}</th>)}<th>Actions</th></tr></thead>
        <tbody>{rows.map(r => <tr key={r.id}>{def.cols.map(c =>
          <td key={c} data-label={pretty(c)}>{c === 'is_read' ? (r[c] ? 'Read' : 'Unread') : c === 'is_current' ? (r[c] ? 'Yes' : 'No')
            : String(r[c] ?? '—').slice(0, 90)}</td>)}<td data-label="Actions" className="actions-cell">{rowActions(r)}</td></tr>)}</tbody></table></div>}
      <div className="row pager"><button className="btn small" disabled={page <= 1} onClick={() => setPage(page - 1)}>← Prev</button>
        <span>Page {page} of {pages}</span>
        <button className="btn small" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next →</button></div>
    </section>
    {editing && <Modal title={`${editing.id ? 'Edit' : 'New'} — ${def.title}`} onClose={() => setEditing(null)}>
      <ResourceForm res={res} row={editing} onClose={() => setEditing(null)}
        onSave={() => {setEditing(null); notify('Saved'); load();}}/></Modal>}
    {action && <ActionModal action={action} onClose={() => setAction(null)} notify={notify} reload={load}/>}
  </div>;
}

function UploadButton({notify, reload}) {
  const ref = useRef();
  const upload = async e => { const f = e.target.files[0]; if (!f) return;
    const fd = new FormData(); fd.append('file', f);
    try { const res = await fetch('/api/upload', {method: 'POST', body: fd,
        headers: {Authorization: 'Bearer ' + api.token()}});
      const d = await res.json(); if (!res.ok) throw new Error(d.error);
      notify(`Uploaded as ${d.file_name} — use this name in a resource record`); reload(); }
    catch (ex) { notify(ex.message); } };
  return <><input ref={ref} type="file" hidden onChange={upload} aria-label="Upload file"/>
    <button className="btn" onClick={() => ref.current.click()}>Upload file</button></>;
}

function ImportUsersButton({notify, reload}) {
  const ref = useRef();
  const upload = async e => { const f = e.target.files[0]; if (!f) return;
    const fd = new FormData(); fd.append('file', f);
    try { const res = await fetch('/api/admin/import-users', {method: 'POST', body: fd,
        headers: {Authorization: 'Bearer ' + api.token()}});
      const d = await res.json(); if (!res.ok) throw new Error(d.error);
      notify(d.message + (d.errors?.length ? ` (${d.errors[0]})` : '')); reload(); }
    catch (ex) { notify(ex.message); } e.target.value = ''; };
  return <><input ref={ref} type="file" accept=".csv" hidden onChange={upload} aria-label="Import users CSV"/>
    <button className="btn" title="CSV header: name,email,password,role,phone"
      onClick={() => ref.current.click()}>Import users (CSV)</button></>;
}

/* Workflow modals: submit, grade, quiz, attach questions, attendance */
function ActionModal({action, onClose, notify, reload}) {
  const [form, setForm] = useState({}); const [items, setItems] = useState([]); const [err, setErr] = useState('');
  const [result, setResult] = useState(null);
  const [file, setFile] = useState(null); const [seconds, setSeconds] = useState(null);
  const submittedRef = useRef(false);
  useEffect(() => {
    if (action.kind === 'quiz') api.get(`/quizzes/${action.row.id}/questions`).then(d => setItems(d.data)).catch(e => setErr(e.message));
    if (action.kind === 'attach') api.get(`/question-bank?course_id=${action.row.course_id}&per_page=100`).then(d => setItems(d.data)).catch(e => setErr(e.message));
    if (action.kind === 'attendance') Promise.all([api.get('/courses?per_page=100'), api.get('/enrollments?per_page=100')])
      .then(([c, e]) => setItems([{courses: c.data, enrollments: e.data}])).catch(e => setErr(e.message));
  }, []);
  const done = async fn => { try { const r = await fn(); notify(r?.message || 'Done'); reload(); onClose(); }
    catch (e) { setErr(e.message); } };
  // Quiz countdown: starts when questions load, auto-submits at zero.
  useEffect(() => { if (action.kind === 'quiz' && items.length && seconds === null)
    setSeconds((action.row.duration_mins || 30) * 60); }, [action.kind, items.length]);
  useEffect(() => { if (seconds === null || result) return;
    if (seconds <= 0) { if (!submittedRef.current) { submittedRef.current = true;
      api.post(`/quizzes/${action.row.id}/attempt`, {answers: form})
        .then(setResult).catch(ex => setErr(ex.message)); } return; }
    const t = setTimeout(() => setSeconds(seconds - 1), 1000);
    return () => clearTimeout(t); }, [seconds, result]);
  const mmss = seconds === null ? '' :
    `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;
  if (action.kind === 'submit') return <Modal title={`Submit — ${action.row.title}`} onClose={onClose}>
    <form className="form" onSubmit={e => {e.preventDefault(); done(async () => {
        let fileName = form.file_name || '';
        if (file) { const fd = new FormData(); fd.append('file', file);
          const res = await fetch('/api/upload', {method: 'POST', body: fd,
            headers: {Authorization: 'Bearer ' + api.token()}});
          const d = await res.json(); if (!res.ok) throw new Error(d.error);
          fileName = d.file_name; }
        return api.post(`/assignments/${action.row.id}/submit`,
          {content: form.content || '', file_name: fileName}); });}}>
      <label>Your submission<textarea required={!file} rows={6} value={form.content || ''}
        placeholder="Write your answer here, attach a file below, or both"
        onChange={e => setForm({...form, content: e.target.value})}/></label>
      <label>Attach a file (PDF, document, image… max 25 MB)
        <input type="file" onChange={e => setFile(e.target.files[0] || null)}/></label>
      {file && <p className="muted">Selected: {file.name} ({Math.max(1, Math.round(file.size / 1024))} KB)</p>}
      {err && <p className="error">{err}</p>}<button className="btn primary">Submit assignment</button></form></Modal>;
  if (action.kind === 'grade') return <Modal title={`Grade — ${action.row.student_name}`} onClose={onClose}>
    <form className="form" onSubmit={e => {e.preventDefault();
      done(() => api.post(`/submissions/${action.row.id}/grade`, {marks: Number(form.marks), feedback: form.feedback || ''}));}}>
      <p className="muted">Submission: {action.row.content || '—'}</p>
      {action.row.file_name && <p><a className="btn small"
        href={`/api/files/${action.row.file_name}`} target="_blank" rel="noreferrer">
        Download attachment ({action.row.file_name})</a></p>}
      <label>Marks (0–{action.row.max_marks})<input type="number" required min="0" max={action.row.max_marks}
        onChange={e => setForm({...form, marks: e.target.value})}/></label>
      <label>Feedback<textarea onChange={e => setForm({...form, feedback: e.target.value})}/></label>
      {err && <p className="error">{err}</p>}<button className="btn primary">Save grade</button></form></Modal>;
  if (action.kind === 'quiz') return <Modal title={action.row.title} onClose={onClose}>
    {result ? <div><h3>Score: {result.score} / {result.total} ({result.percent}%)</h3>
      <button className="btn primary" onClick={() => {reload(); onClose();}}>Done</button></div>
    : <form className="form" onSubmit={async e => {e.preventDefault();
        if (submittedRef.current) return; submittedRef.current = true;
        try { setResult(await api.post(`/quizzes/${action.row.id}/attempt`, {answers: form})); }
        catch (ex) { submittedRef.current = false; setErr(ex.message); }}}>
      {!!items.length && <p className={seconds !== null && seconds <= 60 ? 'error' : 'muted'} role="timer">
        ⏱ Time remaining: <strong>{mmss}</strong> — the quiz submits automatically at 00:00.</p>}
      {!items.length && <p className="empty">Loading questions… (if none appear, your teacher has not attached questions yet)</p>}
      {items.map((q, i) => <fieldset key={q.id}><legend>{i + 1}. {q.question} ({q.marks} mark{q.marks > 1 ? 's' : ''})</legend>
        {['a','b','c','d'].map(o => <label key={o} className="radio">
          <input type="radio" name={`q${q.id}`} required value={o.toUpperCase()}
            onChange={() => setForm({...form, [q.id]: o.toUpperCase()})}/> {o.toUpperCase()}. {q['option_' + o]}</label>)}
      </fieldset>)}
      {err && <p className="error">{err}</p>}
      {!!items.length && <button className="btn primary">Submit quiz</button>}</form>}</Modal>;
  if (action.kind === 'attach') return <Modal title={`Attach questions — ${action.row.title}`} onClose={onClose}>
    <form className="form" onSubmit={e => {e.preventDefault();
      done(() => api.post(`/quizzes/${action.row.id}/questions`,
        {question_ids: Object.keys(form).filter(k => form[k]).map(Number)}));}}>
      {!items.length && <p className="empty">No questions in the bank for this course yet — add some under Question Bank first.</p>}
      {items.map(q => <label key={q.id} className="radio"><input type="checkbox"
        onChange={e => setForm({...form, [q.id]: e.target.checked})}/> {q.question}</label>)}
      {err && <p className="error">{err}</p>}
      {!!items.length && <button className="btn primary">Attach selected</button>}</form></Modal>;
  if (action.kind === 'attendance') { const data = items[0] || {courses: [], enrollments: []};
    const students = data.enrollments.filter(e => String(e.course_id) === String(form.course_id));
    return <Modal title="Mark attendance" onClose={onClose}>
    <form className="form" onSubmit={e => {e.preventDefault();
      done(() => api.post('/attendance/bulk', {course_id: Number(form.course_id), date: form.date,
        records: students.map(s => ({student_id: s.student_id, status: form['s' + s.student_id] || 'present'}))}));}}>
      <label>Course<select required onChange={e => setForm({...form, course_id: e.target.value})}>
        <option value="">— Select —</option>{data.courses.map(c =>
        <option key={c.id} value={c.id}>{c.code} — {c.title}</option>)}</select></label>
      <label>Date<input type="date" required onChange={e => setForm({...form, date: e.target.value})}/></label>
      {form.course_id && !students.length && <p className="empty">No enrolled students in this course.</p>}
      {students.map(s => <label key={s.id}>{s.student_name}
        <select defaultValue="present" onChange={e => setForm({...form, ['s' + s.student_id]: e.target.value})}>
          <option>present</option><option>absent</option><option>late</option></select></label>)}
      {err && <p className="error">{err}</p>}
      {!!students.length && <button className="btn primary">Save attendance</button>}</form></Modal>; }
  return null;
}

/* ---------------- Special pages ---------------- */
function Bookmarks({openCourse}) {
  const [rows, setRows] = useState(null);
  useEffect(() => { api.get('/my/bookmarks').then(d => setRows(d.data)).catch(() => setRows([])); }, []);
  if (!rows || !rows.length) return null;
  return <section className="card"><h3>🔖 Bookmarked courses</h3>
    {rows.map(c => <article key={c.id} className="ann row between">
      <span><strong>{c.code} — {c.title}</strong>
        <span className="muted"> · {c.credit_hours} credits · {c.teacher_name || 'TBA'}</span></span>
      <button className="btn small" onClick={() => openCourse && openCourse(c.id)}>Open</button>
    </article>)}
  </section>;
}
function MyTasks() {
  const [tasks, setTasks] = useState(null); const [title, setTitle] = useState('');
  const [due, setDue] = useState(''); const [err, setErr] = useState('');
  const load = () => api.get('/my/tasks').then(d => setTasks(d.data)).catch(() => setTasks([]));
  useEffect(load, []);
  const today = new Date().toISOString().slice(0, 10);
  return <section className="card"><h3>✅ My tasks
      {tasks && tasks.some(t => !t.done) ? ` (${tasks.filter(t => !t.done).length} open)` : ''}</h3>
    <form className="row wrap" onSubmit={async e => { e.preventDefault(); setErr('');
        try { await api.post('/my/tasks', {title, due_date: due});
          setTitle(''); setDue(''); load(); } catch (ex) { setErr(ex.message); }}}>
      <input required placeholder="Add a study task…" value={title} aria-label="Task title"
        onChange={e => setTitle(e.target.value)}
        style={{flex: 2, minWidth: 180, padding: '10px 12px', borderRadius: 10,
                border: '1px solid var(--line)', background: 'var(--surface)', color: 'var(--ink)'}}/>
      <input type="date" value={due} aria-label="Due date" onChange={e => setDue(e.target.value)}
        style={{padding: '10px 12px', borderRadius: 10, border: '1px solid var(--line)',
                background: 'var(--surface)', color: 'var(--ink)'}}/>
      <button className="btn primary">Add</button></form>
    {err && <p className="error" role="alert">{err}</p>}
    {!tasks ? <p className="empty">Loading tasks…</p>
    : !tasks.length ? <p className="empty">No tasks yet — add your first study goal above.</p>
    : tasks.map(t => <article key={t.id} className="ann row between">
        <label className="radio" style={{flex: 1}}>
          <input type="checkbox" checked={!!t.done} aria-label={`Mark "${t.title}" done`}
            onChange={async e => { await api.put(`/my/tasks/${t.id}`, {done: e.target.checked}); load(); }}/>
          <span style={t.done ? {textDecoration: 'line-through', opacity: .6} : {}}>{t.title}
            {t.due_date && <span className={!t.done && t.due_date < today ? 'error' : 'muted'}>
              {' '}· due {t.due_date}{!t.done && t.due_date < today ? ' (overdue)' : ''}</span>}</span>
        </label>
        <button className="btn small danger" aria-label={`Delete "${t.title}"`}
          onClick={async () => { await api.del(`/my/tasks/${t.id}`); load(); }}>Delete</button>
      </article>)}
  </section>;
}
function RecentCourses({openCourse}) {
  const [rows, setRows] = useState([]);
  useEffect(() => { let ids = [];
    try { ids = JSON.parse(localStorage.getItem('edusphere_recent') || '[]'); } catch {}
    if (!ids.length) return;
    api.get('/courses?per_page=100').then(d => {
      const byId = Object.fromEntries(d.data.map(c => [c.id, c]));
      setRows(ids.map(id => byId[id]).filter(Boolean)); }).catch(() => {}); }, []);
  if (!rows.length) return null;
  return <section className="card"><h3>🕘 Recently viewed</h3>
    {rows.map(c => <article key={c.id} className="ann row between">
      <span><strong>{c.code} — {c.title}</strong>
        <span className="muted"> · {c.credit_hours} credits</span></span>
      <button className="btn small" onClick={() => openCourse && openCourse(c.id)}>Open</button>
    </article>)}</section>;
}
function Dashboard({user, go, openCourse, lang}) {
  const [d, setD] = useState(null); const [err, setErr] = useState('');
  useEffect(() => { api.get('/dashboard').then(setD).catch(e => setErr(e.message)); }, []);
  if (err) return <p className="error">{err}</p>;
  if (!d) return <p className="empty">Loading your dashboard…</p>;
  const chartTypes = ['bar', 'doughnut', 'line'];
  const hour = new Date().getHours();
  const greet = lang === 'ur'
    ? (hour < 12 ? 'صبح بخیر' : hour < 17 ? 'السلام علیکم' : 'شام بخیر')
    : (hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening');
  const today = new Date().toLocaleDateString(lang === 'ur' ? 'ur-PK' : undefined,
    {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'});
  return <div><div className="page-head"><div><h2>{greet}, {user.name.split(' ')[0]} 👋</h2>
    <p>{today} · {pretty(user.role)} dashboard · EduSphere University</p></div></div>
    <div className="stat-grid">{Object.entries(d.stats).map(([k, v]) =>
      <section key={k} className="card stat"><span>{pretty(k)}</span><strong>{v}</strong></section>)}</div>
    <div className="grid-2">{Object.entries(d.charts).map(([k, rows], i) =>
      <ChartCard key={k} title={pretty(k)} rows={rows} type={chartTypes[i % 3]}/>)}</div>
    <section className="card"><h3>Upcoming deadlines</h3>
      {d.upcoming?.length ? d.upcoming.map((u, i) =>
        <article key={i} className="ann"><strong>{u.course_code} · {u.title}</strong>
          <p>{pretty(u.kind)} due {u.due_date}</p></article>)
        : <p className="empty">No upcoming assignment or quiz deadlines.</p>}</section>
    <MyTasks/>
    <RecentCourses openCourse={openCourse}/>
    <Bookmarks openCourse={openCourse}/>
    <section className="card"><div className="row between"><h3>Latest announcements</h3>
      <button className="btn small" onClick={() => go('announcements')}>View all</button></div>
      {d.announcements.length ? d.announcements.map(a =>
        <article key={a.id} className="ann"><strong>{a.pinned ? '📌 ' : ''}{a.title}</strong><p>{a.body}</p></article>)
        : <p className="empty">No announcements yet.</p>}</section></div>;
}
function LessonNote({lessonId, notify}) {
  const [open, setOpen] = useState(false); const [note, setNote] = useState(null);
  const toggle = async () => { if (!open && note === null) {
      try { setNote((await api.get(`/lessons/${lessonId}/notes`)).note); }
      catch { setNote(''); } }
    setOpen(!open); };
  return <span>
    <button className="btn small" onClick={toggle} aria-expanded={open}>📝 My notes</button>
    {open && <span className="form" style={{display: 'block', marginTop: 8}}>
      <textarea rows={4} value={note || ''} maxLength={5000}
        placeholder="Private notes for this lesson — only you can see them"
        aria-label="My private lesson notes"
        onChange={e => setNote(e.target.value)}
        style={{width: '100%', padding: '10px 12px', borderRadius: 10,
                border: '1px solid var(--line)', background: 'var(--surface)', color: 'var(--ink)'}}/>
      <button className="btn small primary" onClick={async () => {
        try { const r = await api.put(`/lessons/${lessonId}/notes`, {note: note || ''});
          notify(r.message); } catch (e) { notify(e.message); }}}>Save note</button>
    </span>}
  </span>;
}
function CourseReviews({courseId, user, enrolled, notify}) {
  const [d, setD] = useState(null); const [rating, setRating] = useState(5);
  const [comment, setComment] = useState('');
  const load = () => api.get(`/courses/${courseId}/reviews`).then(r => { setD(r);
    if (r.my_review) { setRating(r.my_review.rating); setComment(r.my_review.comment || ''); } })
    .catch(() => setD({data: [], average: null, count: 0}));
  useEffect(load, [courseId]);
  if (!d) return null;
  const stars = n => '★★★★★'.slice(0, n) + '☆☆☆☆☆'.slice(0, 5 - n);
  return <section className="card"><h3>⭐ Student reviews
      {d.average ? ` — ${d.average}/5 (${d.count} review${d.count > 1 ? 's' : ''})` : ''}</h3>
    {d.data.length ? d.data.map(r => <article key={r.id} className="ann">
      <strong className="stars" aria-label={`${r.rating} of 5 stars`}>{stars(r.rating)}</strong>
      <strong> {r.student}</strong>
      <p className="muted">{r.comment || '—'} · {String(r.created_at).slice(0, 10)}</p></article>)
      : <p className="empty">No reviews yet — enrolled students can be the first.</p>}
    {user.role === 'student' && enrolled && <form className="form" onSubmit={async e => {
        e.preventDefault();
        try { const r = await api.post(`/courses/${courseId}/reviews`, {rating, comment});
          notify(r.message); load(); } catch (ex) { notify(ex.message); }}}>
      <label>Your rating
        <span className="row" role="radiogroup" aria-label="Your rating">
          {[1,2,3,4,5].map(n => <button type="button" key={n}
            className={'star-btn' + (n <= rating ? ' on' : '')}
            aria-label={`${n} star${n > 1 ? 's' : ''}`} aria-checked={rating === n} role="radio"
            onClick={() => setRating(n)}>★</button>)}</span></label>
      <label>Your review<textarea rows={3} value={comment} maxLength={1000}
        placeholder="What did you think of this course?"
        onChange={e => setComment(e.target.value)}/></label>
      <button className="btn primary">{d.my_review ? 'Update review' : 'Post review'}</button>
    </form>}
  </section>;
}
function CourseDetail({courseId, user, go, notify}) {
  const [d, setD] = useState(null); const [err, setErr] = useState('');
  const load = useCallback(() => api.get(`/courses/${courseId}/detail`)
    .then(setD).catch(e => setErr(e.message)), [courseId]);
  useEffect(() => { load(); }, [load]);
  if (err) return <p className="error" role="alert">{err}</p>;
  if (!d) return <p className="empty">Loading course…</p>;
  const c = d.course;
  const act = async (fn, msg) => { try { await fn(); notify(msg); load(); } catch (e) { notify(e.message); } };
  const list = (title, items, fmt, page) => <section className="card">
    <div className="row between"><h3>{title}</h3>
      {page && <button className="btn small" onClick={() => go(page)}>Open</button>}</div>
    {items.length ? items.map((r, i) => <article key={r.id || i} className="ann">{fmt(r)}</article>)
      : <p className="empty">Nothing here yet.</p>}</section>;
  return <div>
    <div className="page-head"><div><h2>{c.code} — {c.title}</h2>
      <p>{c.department_name || ''} · {c.semester_name || ''} · {c.credit_hours} credit hours ·
         Instructor: {c.teacher_name || 'TBA'} · {d.student_count}/{c.capacity} students</p></div>
      <div className="row wrap"><button className="btn" onClick={() => go('courses')}>← All courses</button>
      <button className="btn" onClick={async () => {
        try { const r = await api.post(`/courses/${c.id}/bookmark`, {}); notify(r.message); }
        catch (e) { notify(e.message); }}}>🔖 Bookmark</button>
      {user.role === 'student' && !d.enrolled &&
        <button className="btn primary" onClick={() => act(() => api.post(`/courses/${c.id}/enroll`), `Enrolled in ${c.code}`)}>Enroll now</button>}
      {user.role === 'student' && d.enrolled && <span className="btn" aria-label="Enrolled">✓ Enrolled</span>}
      {user.role === 'student' && d.enrolled &&
        <button className="btn primary" onClick={async () => {
          try { const r = await api.post(`/courses/${id}/certificate`, {});
            notify(r.message + ' Find it under Certificates.'); }
          catch (e) { notify(e.message); }}}>🎓 Claim certificate</button>}</div></div>
    <section className="card"><h3>About this course</h3><p>{c.description || 'No description yet.'}</p>
      <p className="muted">Program: {c.program_name || '—'} · Schedule: {c.schedule || '—'} · Room: {c.room || '—'}
        {c.prerequisite_code ? ` · Prerequisite: ${c.prerequisite_code}` : ''}</p></section>
    <CourseReviews courseId={c.id} user={user} enrolled={d.enrolled} notify={notify}/>
    {!d.can_view_content && <section className="card"><p className="empty">
      Enroll in this course to access lessons, resources, assignments and quizzes.</p></section>}
    <div className="grid-2">
      {list('Lessons', d.lessons, l => <><strong>{l.title}</strong>
        <p className="muted">{l.duration_mins} mins{l.completed ? ' · ✓ completed' : ''}</p>
        <div className="row wrap">{l.video_url &&
          <a className="btn small" href={l.video_url} target="_blank" rel="noreferrer">Watch video</a>}
        {user.role === 'student' && !l.completed &&
          <button className="btn small" onClick={() => act(() => api.post(`/lessons/${l.id}/complete`, {completed: true}), 'Lesson marked complete')}>Mark complete</button>}
        {user.role === 'student' && d.enrolled && <LessonNote lessonId={l.id} notify={notify}/>}</div></>, 'lessons')}
      {list('Resources', d.resources, r => <><strong>{r.title}</strong>
        <p className="muted">{pretty(r.type)}</p>
        {r.url && <a className="btn small" href={r.url} target="_blank" rel="noreferrer">Open</a>}</>, 'resources')}
      {list('Assignments', d.assignments, a => <><strong>{a.title}</strong>
        <p className="muted">Due {a.due_date || '—'} · {a.max_marks} marks</p></>, 'assignments')}
      {list('Quizzes', d.quizzes, z => <><strong>{z.title}</strong>
        <p className="muted">Due {z.due_date || '—'} · {z.duration_mins} mins · {z.total_marks} marks</p></>, 'quizzes')}
      {list('Timetable', d.timetable, t => <><strong>{t.day} {t.start_time}–{t.end_time}</strong>
        <p className="muted">{t.room || ''}</p></>, 'timetable')}
      {!!d.students.length && list('Enrolled students', d.students,
        st => <><strong>{st.name}</strong><p className="muted">{st.email} · {st.status}</p></>, 'enrollments')}
    </div></div>;
}
function CalendarPage() {
  const today = new Date();
  const [cursor, setCursor] = useState(new Date(today.getFullYear(), today.getMonth(), 1));
  const [events, setEvents] = useState([]); const [selected, setSelected] = useState(today);
  const [err, setErr] = useState('');
  const iso = d => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
  useEffect(() => {
    const first = new Date(cursor.getFullYear(), cursor.getMonth(), 1);
    const last = new Date(cursor.getFullYear(), cursor.getMonth()+1, 0);
    api.get(`/calendar?from=${iso(first)}&to=${iso(last)}`)
      .then(d => setEvents(d.data)).catch(e => setErr(e.message));
  }, [cursor]);
  const byDate = {};
  events.forEach(e => { (byDate[e.date] = byDate[e.date] || []).push(e); });
  const first = new Date(cursor.getFullYear(), cursor.getMonth(), 1);
  const lead = (first.getDay() + 6) % 7;  // Monday-first
  const daysInMonth = new Date(cursor.getFullYear(), cursor.getMonth()+1, 0).getDate();
  const cells = [...Array(lead).fill(null),
                 ...Array.from({length: daysInMonth}, (_, i) =>
                   new Date(cursor.getFullYear(), cursor.getMonth(), i+1))];
  const move = n => setCursor(new Date(cursor.getFullYear(), cursor.getMonth()+n, 1));
  const selEvents = byDate[iso(selected)] || [];
  const kindIcon = {class: '🏫', assignment: '📝', quiz: '❓'};
  return <div>
    <div className="page-head"><div><h2>Calendar</h2>
      <p>Classes, assignment and quiz deadlines for your courses</p></div>
      <div className="row wrap">
        <button className="btn small" onClick={() => move(-1)}>← Prev</button>
        <button className="btn small" onClick={() => { setCursor(new Date(today.getFullYear(), today.getMonth(), 1)); setSelected(today); }}>Today</button>
        <button className="btn small" onClick={() => move(1)}>Next →</button></div></div>
    {err && <p className="error" role="alert">{err}</p>}
    <section className="card">
      <h3>{cursor.toLocaleDateString(undefined, {month: 'long', year: 'numeric'})}</h3>
      <div className="cal-grid cal-head">{['Mon','Tue','Wed','Thu','Fri','Sat','Sun']
        .map(d => <span key={d}>{d}</span>)}</div>
      <div className="cal-grid">{cells.map((d, i) => d === null
        ? <span key={'x'+i} className="cal-cell empty-cell"/>
        : <button key={iso(d)} onClick={() => setSelected(d)}
            aria-label={`${iso(d)}, ${(byDate[iso(d)] || []).length} events`}
            className={'cal-cell' + (iso(d) === iso(today) ? ' today' : '') +
                       (iso(d) === iso(selected) ? ' selected' : '')}>
            <strong>{d.getDate()}</strong>
            <span className="cal-dots">{(byDate[iso(d)] || []).slice(0, 4)
              .map((e, j) => <i key={j} className={'dot ' + e.kind}/>)}</span>
          </button>)}</div>
      <p className="muted legend"><i className="dot class"/> Class
        <i className="dot assignment"/> Assignment due
        <i className="dot quiz"/> Quiz due</p>
    </section>
    <section className="card"><h3>{selected.toLocaleDateString(undefined,
      {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'})}</h3>
      {selEvents.length ? selEvents.map((e, i) =>
        <article key={i} className="ann"><strong>{kindIcon[e.kind]} {e.title}</strong>
          <p className="muted">{pretty(e.kind)}{e.time ? ` · ${e.time}` : ''}{e.detail ? ` · ${e.detail}` : ''}</p></article>)
        : <p className="empty">No classes or deadlines on this day.</p>}
    </section>
  </div>;
}
function MessagesPage({user, notify}) {
  const [convs, setConvs] = useState(null); const [thread, setThread] = useState(null);
  const [people, setPeople] = useState([]); const [search, setSearch] = useState('');
  const [body, setBody] = useState('');
  const loadConvs = useCallback(() => api.get('/messages/conversations')
    .then(d => setConvs(d.data)).catch(e => notify(e.message)), []);
  useEffect(() => { loadConvs(); }, [loadConvs]);
  useEffect(() => { const t = setTimeout(() =>
    api.get(`/messages/people?q=${encodeURIComponent(search)}`)
      .then(d => setPeople(d.data)).catch(() => {}), 250);
    return () => clearTimeout(t); }, [search]);
  const open = async id => { try { setThread(await api.get(`/messages/${id}`)); loadConvs(); }
    catch (e) { notify(e.message); } };
  const send = async e => { e.preventDefault();
    try { await api.post('/messages', {recipient_id: thread.other.id, body});
      setBody(''); open(thread.other.id); }
    catch (ex) { notify(ex.message); } };
  if (thread) return <div>
    <div className="page-head"><div><h2>{thread.other.name}</h2>
      <p>{pretty(thread.other.role)} · {thread.other.email}</p></div>
      <button className="btn" onClick={() => { setThread(null); loadConvs(); }}>← All messages</button></div>
    <section className="card chat">
      {thread.data.length ? thread.data.map(m =>
        <div key={m.id} className={'bubble ' + (m.sender_id === user.id ? 'mine' : 'theirs')}>
          <p>{m.body}</p><span>{String(m.created_at).slice(0, 16)}</span></div>)
        : <p className="empty">No messages yet. Say hello below.</p>}
    </section>
    <section className="card"><form className="form" onSubmit={send}>
      <label>Message<textarea required rows={3} maxLength={4000} value={body}
        onChange={e => setBody(e.target.value)} placeholder={`Message ${thread.other.name}…`}/></label>
      <button className="btn primary">Send message</button></form></section>
  </div>;
  return <div>
    <div className="page-head"><div><h2>Messages</h2>
      <p>Private messages with students, teachers and admin</p></div></div>
    <section className="card"><h3>New message</h3>
      <div className="toolbar" style={{padding: 0, boxShadow: 'none', border: 0}}>
        <input aria-label="Search people" placeholder="Search by name or email…"
          value={search} onChange={e => setSearch(e.target.value)}/></div>
      {people.slice(0, 8).map(person => <article key={person.id} className="ann row between">
        <span><strong>{person.name}</strong> <span className="muted">({pretty(person.role)}) · {person.email}</span></span>
        <button className="btn small primary" onClick={() => open(person.id)}>Message</button></article>)}
    </section>
    <section className="card"><h3>Conversations</h3>
      {!convs ? <p className="empty">Loading…</p>
      : !convs.length ? <p className="empty">No conversations yet. Search for someone above to start.</p>
      : convs.map(cv => <article key={cv.user_id} className="ann row between">
          <span><strong>{cv.name}</strong> <span className="muted">({pretty(cv.role)})</span>
            {cv.unread > 0 && <span className="badge">{cv.unread}</span>}
            <br/><span className="muted">{String(cv.last_message || '').slice(0, 90)}</span></span>
          <button className="btn small" onClick={() => open(cv.user_id)}>Open</button></article>)}
    </section>
  </div>;
}
function DiscussionsPage({user, notify}) {
  const [courses, setCourses] = useState([]); const [courseId, setCourseId] = useState('');
  const [threads, setThreads] = useState(null); const [open, setOpen] = useState(null);
  const [form, setForm] = useState({}); const [reply, setReply] = useState('');
  const [err, setErr] = useState('');
  const loadThreads = useCallback(() => {
    const qs = courseId ? `?course_id=${courseId}` : '';
    api.get('/discussions' + qs).then(d => setThreads(d.data))
      .catch(e => { setErr(e.message); setThreads([]); });
  }, [courseId]);
  useEffect(() => { api.get('/courses?per_page=100').then(d => setCourses(d.data)).catch(() => {}); }, []);
  useEffect(() => { loadThreads(); }, [loadThreads]);
  const openThread = async id => { try { setOpen(await api.get(`/discussions/${id}`)); }
    catch (e) { notify(e.message); } };
  const post = async e => { e.preventDefault();
    try { await api.post('/discussions', {...form, course_id: Number(form.course_id || courseId)});
      setForm({}); notify('Discussion posted'); loadThreads(); }
    catch (ex) { notify(ex.message); } };
  const sendReply = async e => { e.preventDefault();
    try { await api.post(`/discussions/${open.data.id}/replies`, {body: reply});
      setReply(''); notify('Reply posted'); openThread(open.data.id); loadThreads(); }
    catch (ex) { notify(ex.message); } };
  const remove = async (path, msg) => { if (!confirm('Delete this?')) return;
    try { await api.del(path); notify(msg); setOpen(null); loadThreads(); }
    catch (e) { notify(e.message); } };
  if (open) return <div>
    <div className="page-head"><div><h2>{open.data.title}</h2>
      <p>{open.data.course_code} · {open.data.author_name} ({pretty(open.data.author_role)}) · {String(open.data.created_at).slice(0, 16)}</p></div>
      <div className="row wrap"><button className="btn" onClick={() => setOpen(null)}>← All discussions</button>
      {(user.role === 'admin' || open.data.author_id === user.id) &&
        <button className="btn danger" onClick={() => remove(`/discussions/${open.data.id}`, 'Discussion deleted')}>Delete thread</button>}</div></div>
    <section className="card"><p style={{whiteSpace: 'pre-wrap'}}>{open.data.body}</p></section>
    {open.replies.map(r => <section key={r.id} className="card">
      <div className="row between"><strong>{r.author_name} <span className="muted">({pretty(r.author_role)})</span></strong>
        <span className="muted">{String(r.created_at).slice(0, 16)}</span></div>
      <p style={{whiteSpace: 'pre-wrap'}}>{r.body}</p>
      {(user.role === 'admin' || r.author_id === user.id) &&
        <button className="btn small danger" onClick={async () => {
          if (!confirm('Delete this reply?')) return;
          try { await api.del(`/discussions/${open.data.id}/replies/${r.id}`);
            notify('Reply deleted'); openThread(open.data.id); }
          catch (e) { notify(e.message); } }}>Delete reply</button>}
    </section>)}
    <section className="card"><h3>Reply</h3>
      <form className="form" onSubmit={sendReply}>
        <label>Your reply<textarea required rows={3} value={reply}
          onChange={e => setReply(e.target.value)}/></label>
        <button className="btn primary">Post reply</button></form></section>
  </div>;
  return <div>
    <div className="page-head"><div><h2>Course Discussions</h2>
      <p>Ask questions and help classmates in your courses</p></div></div>
    <div className="toolbar card">
      <select aria-label="Filter by course" value={courseId} onChange={e => setCourseId(e.target.value)}>
        <option value="">All my courses</option>
        {courses.map(c => <option key={c.id} value={c.id}>{c.code} — {c.title}</option>)}</select>
    </div>
    {err && <p className="error" role="alert">{err}</p>}
    <section className="card"><h3>Start a discussion</h3>
      <form className="form" onSubmit={post}>
        <label>Course<select required value={form.course_id || courseId}
          onChange={e => setForm({...form, course_id: e.target.value})}>
          <option value="">— Select course —</option>
          {courses.map(c => <option key={c.id} value={c.id}>{c.code} — {c.title}</option>)}</select></label>
        <label>Title<input required value={form.title || ''}
          onChange={e => setForm({...form, title: e.target.value})}/></label>
        <label>Message<textarea required rows={3} value={form.body || ''}
          onChange={e => setForm({...form, body: e.target.value})}/></label>
        <button className="btn primary">Post discussion</button></form></section>
    {!threads ? <p className="empty">Loading discussions…</p>
    : !threads.length ? <section className="card"><p className="empty">
        No discussions yet. Start the first one above.</p></section>
    : threads.map(t => <section key={t.id} className="card">
        <div className="row between"><strong>{t.course_code} · {t.title}</strong>
          <span className="muted">{t.reply_count} repl{t.reply_count === 1 ? 'y' : 'ies'}</span></div>
        <p className="muted">{t.author_name} ({pretty(t.author_role)}) · {String(t.created_at).slice(0, 16)}</p>
        <p>{String(t.body).slice(0, 180)}{t.body.length > 180 ? '…' : ''}</p>
        <button className="btn small primary" onClick={() => openThread(t.id)}>Open thread</button>
      </section>)}
  </div>;
}
function SearchPage({go, openCourse}) {
  const [term, setTerm] = useState(''); const [res, setRes] = useState(null);
  const [loading, setLoading] = useState(false); const [err, setErr] = useState('');
  useEffect(() => { if (term.trim().length < 2) { setRes(null); return; }
    setLoading(true);
    const t = setTimeout(() => api.get(`/search?q=${encodeURIComponent(term.trim())}`)
      .then(d => setRes(d.results)).catch(e => setErr(e.message))
      .finally(() => setLoading(false)), 300);
    return () => clearTimeout(t); }, [term]);
  const groups = [['courses','Courses','courses', r => `${r.code} — ${r.title}`],
    ['lessons','Lessons','lessons', r => `${r.course_code} · ${r.title}`],
    ['assignments','Assignments','assignments', r => `${r.course_code} · ${r.title} (due ${r.due_date || '—'})`],
    ['quizzes','Quizzes','quizzes', r => `${r.course_code} · ${r.title} (due ${r.due_date || '—'})`],
    ['announcements','Announcements','announcements', r => r.title],
    ['people','People','users', r => `${r.name} · ${pretty(r.role)} · ${r.email}`]];
  const total = res ? Object.values(res).reduce((n, a) => n + a.length, 0) : 0;
  return <div><div className="page-head"><div><h2>Search EduSphere</h2>
    <p>Courses, lessons, assignments, quizzes, announcements and people</p></div></div>
    <div className="toolbar card"><input autoFocus aria-label="Search EduSphere"
      placeholder="Type at least 2 characters… e.g. CS101, database, quiz"
      value={term} onChange={e => setTerm(e.target.value)}/></div>
    {err && <p className="error" role="alert">{err}</p>}
    {loading && <p className="empty">Searching…</p>}
    {res && !loading && (total === 0
      ? <section className="card"><p className="empty">No results for “{term}”. Try a course code or a shorter word.</p></section>
      : groups.filter(([k]) => res[k]?.length).map(([k, label, page, fmt]) =>
        <section key={k} className="card"><h3>{label}</h3>
          {res[k].map(r => <article key={r.id} className="ann row between">
            <span>{fmt(r)}</span>
            <button className="btn small" onClick={() => k === 'courses' && openCourse ? openCourse(r.id) : go(page)}>Open</button></article>)}
        </section>))}
  </div>;
}
function ProgressPage() {
  const [rows, setRows] = useState(null); const [summary, setSummary] = useState(null);
  const [badges, setBadges] = useState(null); const [board, setBoard] = useState(null);
  useEffect(() => { api.get('/my/progress').then(d => setRows(d.data)).catch(() => setRows([]));
    api.get('/my/academic-summary').then(setSummary).catch(() => {});
    api.get('/my/achievements').then(setBadges).catch(() => {});
    api.get('/leaderboard').then(setBoard).catch(() => {}); }, []);
  if (!rows) return <p className="empty">Loading progress…</p>;
  return <div><div className="page-head"><div><h2>My Progress</h2><p>Lessons, attendance and grades per course</p></div></div>
    {summary && <><div className="stat-grid">
      <section className="card stat"><span>GPA (4.0 scale)</span><strong>{summary.gpa ?? '—'}</strong></section>
      <section className="card stat"><span>Academic standing</span><strong style={{fontSize: 22}}>{summary.standing}</strong></section>
      <section className="card stat"><span>Attendance</span><strong>{summary.attendance_pct ?? '—'}%</strong></section>
      <section className="card stat"><span>Graded credits</span><strong>{summary.graded_credits}</strong></section>
    </div>
    {badges && <section className="card"><h3>🏅 Achievements ({badges.earned}/{badges.total} earned)</h3>
      <p>🔥 <strong>{badges.streak_days || 0}-day study streak</strong> · {badges.active_days || 0} active day(s) — complete a lesson, submit work, attempt a quiz, or post in a discussion to keep it going.</p>
      <div className="badge-grid">{badges.data.map(b =>
        <div key={b.name} className={'badge-card' + (b.earned ? ' earned' : '')}
          title={b.description}>
          <span className="badge-icon" aria-hidden="true">{b.earned ? b.icon : '🔒'}</span>
          <strong>{b.name}</strong><span className="muted">{b.description}</span>
          <span className="muted">{b.progress}</span></div>)}</div></section>}
    {board && <section className="card"><h3>🏆 Leaderboard
        {board.your_rank ? ` — you are #${board.your_rank} of ${board.total_students}` : ''}</h3>
      {board.data.map((r, i) => <article key={r.id} className="ann row between"
          style={r.is_you ? {borderColor: '#f59e0b'} : {}}>
        <span><strong>{['🥇','🥈','🥉'][i] || `#${i + 1}`} {r.name}{r.is_you ? ' (you)' : ''}</strong>
          <span className="muted"> · {r.avg_grade}% avg · {r.lessons} lessons · {r.certificates} certs</span></span>
        <strong>{r.points} pts</strong></article>)}
      <p className="muted">Points = average grade % + 2 per lesson + 10 per certificate + 1 per discussion post.
        {board.opted_out ? ' You have opted out — your name is hidden from everyone. Change this in Profile → Privacy.' : ''}</p>
    </section>}
    {summary.alerts.length > 0 && <section className="card"><h3>⚠️ Needs attention</h3>
      {summary.alerts.map((a, i) => <p key={i} className="error">{a}</p>)}</section>}</>}
    {!rows.length && <section className="card"><p className="empty">Enroll in a course to start tracking progress.</p></section>}
    <div className="grid-2">{rows.map(r => <section key={r.id} className="card">
      <h3>{r.code} — {r.title}</h3>
      <p className="muted">{r.done}/{r.lessons} lessons · Attendance {r.attendance_pct ?? '—'}% · Grade {r.grade_pct ?? '—'}%</p>
      <div className="progress"><span style={{width: r.progress_pct + '%'}}/></div>
      <strong>{r.progress_pct}% complete</strong></section>)}
      {!!rows.length && <ChartCard title="Course completion %" type="bar"
        rows={rows.map(r => ({label: r.code, value: r.progress_pct}))}/>}</div></div>;
}
function ReportsPage({notify}) {
  const [d, setD] = useState(null); const [risk, setRisk] = useState(null);
  useEffect(() => { api.get('/reports/summary').then(setD).catch(e => notify(e.message));
    api.get('/reports/at-risk').then(r => setRisk(r.data)).catch(() => setRisk([])); }, []);
  return <div><div className="page-head"><div><h2>Reports & Analytics</h2><p>Course performance across the university</p></div>
    <div className="row"><button className="btn" onClick={() => api.download('/reports/gradebook.csv', 'gradebook.csv').then(() => notify('Gradebook downloaded')).catch(e => notify(e.message))}>Gradebook CSV</button>
    <button className="btn" onClick={() => api.download('/reports/export?format=csv', 'edusphere-report.csv').then(() => notify('CSV downloaded')).catch(e => notify(e.message))}>Download CSV</button>
    <button className="btn primary" onClick={() => api.download('/reports/export?format=pdf', 'edusphere-report.pdf').then(() => notify('PDF downloaded')).catch(e => notify(e.message))}>Download PDF report</button></div></div>
    {!d ? <p className="empty">Loading report…</p> : <>
    <div className="grid-2">
      <ChartCard title="Average grade % by course" rows={d.course_performance.map(r => ({label: r.code, value: r.avg_grade || 0}))}/>
      <ChartCard title="Students by department" type="doughnut" rows={d.department_summary.map(r => ({label: r.name, value: r.students}))}/></div>
    <section className="card table-card"><div className="table-wrap"><table>
      <thead><tr><th>Code</th><th>Course</th><th>Teacher</th><th>Students</th><th>Avg grade %</th></tr></thead>
      <tbody>{d.course_performance.map(r => <tr key={r.code}><td data-label="Code">{r.code}</td><td data-label="Course">{r.title}</td>
        <td data-label="Teacher">{r.teacher || '—'}</td><td data-label="Students">{r.students}</td><td data-label="Avg grade %">{r.avg_grade ?? '—'}</td></tr>)}</tbody></table></div></section>
    <section className="card"><h3>⚠️ At-risk students</h3>
      {!risk ? <p className="empty">Checking grades and attendance…</p>
      : !risk.length ? <p className="empty">No students below passing grade or attendance threshold. 🎉</p>
      : risk.map((r, i) => <article key={i} className="ann row between">
          <span><strong>{r.student}</strong> <span className="muted">({r.email})</span><br/>
            <span className="muted">{r.course_code} — {r.course}: {r.reasons}</span></span>
        </article>)}
    </section></>}</div>;
}
function HelpPage({user}) {
  const sections = {
    student: [
      ['Getting started', 'Browse & Enroll shows every course with reviews. Open a course, check its prerequisite, and tap Enroll now. Bookmark courses to find them quickly on your dashboard.'],
      ['Learning', 'On a course page: watch lessons, mark them complete, and keep private notes with 📝 My notes. Resources hold PDFs and links from your teacher.'],
      ['Assignments & quizzes', 'Submit written work and/or attach a file. Quizzes are timed — the countdown auto-submits at 00:00, and each quiz allows one attempt.'],
      ['Grades, GPA & certificates', 'Progress shows your GPA, standing, attendance, badges and leaderboard rank. Finish all lessons with a passing average, then tap 🎓 Claim certificate on the course page.'],
      ['Staying organized', 'Calendar shows classes and deadlines, My tasks tracks your own goals, and reminder notifications appear before deadlines. Discussions and Messages connect you with teachers and classmates.'],
    ],
    teacher: [
      ['Your courses', 'Create and edit courses under My Courses. Open a course page to see enrolled students and student reviews.'],
      ['Content', 'Add Lessons (with video links) and Resources (upload or link PDFs). Students only see content for courses they are enrolled in.'],
      ['Assessment', 'Create Assignments, grade submissions with feedback (download student attachments), build a Question Bank, then create Quizzes and attach questions — grading is automatic under a countdown timer.'],
      ['Attendance & grades', 'Mark a whole class at once in Attendance and export the register CSV. Record component marks in Grades; Course Analytics shows performance, gradebook export and at-risk students.'],
      ['Communication', 'Post Announcements to your courses, answer in Discussions, and reply to private Messages. Students are notified automatically.'],
    ],
    admin: [
      ['University structure', 'Manage Faculties, Departments, Programs, Semesters, Sessions, Courses and Enrollments. Prerequisites and capacities are enforced automatically.'],
      ['Users', 'Create accounts individually or bulk-import a CSV with header name,email,password,role,phone. Duplicates are skipped and reported.'],
      ['Reports & oversight', 'Reports shows course performance, gradebook/attendance exports and at-risk students across the university. Audit Logs record who changed what.'],
      ['Settings & safety', 'Settings controls the university name and attendance threshold, shows system status (including a default-secret warning), and offers one-click database backup.'],
      ['Announcements', 'Announce to everyone, students, teachers, or a single course — recipients get notifications instantly.'],
    ],
  };
  const faqs = [
    ['I cannot sign in', 'Check your email and password. After 10 failed attempts sign-in pauses for 10 minutes. Ask an Admin to reset your password if needed.'],
    ['Course content is locked', 'Enroll in the course first — lessons, resources, assignments and quizzes unlock after enrollment.'],
    ['The quiz submitted itself', 'Quizzes are timed. When the countdown reaches 00:00 your answers submit automatically, like a real exam.'],
    ['How do I install EduSphere as an app?', 'In Chrome or Edge (HTTPS or localhost), open the browser menu and choose Install app / Add to Home screen.'],
    ['Can I use EduSphere in Urdu?', 'Yes — tap اردو in the top bar for Urdu navigation with right-to-left layout. Tap English to switch back.'],
    ['Keyboard shortcuts', '/ Search · d Dashboard · c Calendar · m Messages · n Notifications · ? shows help.'],
    ['How do I download my data?', 'Profile → Your data → Download my data (JSON). It contains only your own data, never passwords.'],
    ['Is my certificate genuine?', 'Anyone can verify it on the sign-in screen with 🔎 Verify a certificate and the code printed on the certificate.'],
  ];
  return <div><div className="page-head"><div><h2>Help</h2>
    <p>Guides for {pretty(user.role)}s, plus common questions</p></div></div>
    <div className="grid-2">{(sections[user.role] || []).map(([title, body]) =>
      <section key={title} className="card"><h3>{title}</h3><p>{body}</p></section>)}</div>
    <section className="card"><h3>Common questions</h3>
      {faqs.map(([q, a]) => <details key={q} className="ann">
        <summary><strong>{q}</strong></summary><p className="muted">{a}</p></details>)}
    </section></div>;
}
function ProfilePage({user, setUser, notify}) {
  const [form, setForm] = useState(user); const [pw, setPw] = useState({});
  return <div><div className="page-head"><div><h2>Profile Settings</h2><p>{pretty(user.role)} account</p></div></div>
    <div className="grid-2">
    <section className="card"><h3>Personal details</h3>
      <form className="form" onSubmit={async e => {e.preventDefault();
        try { const d = await api.put('/auth/me', form); setUser(d.user); notify('Profile updated'); }
        catch (ex) { notify(ex.message); }}}>
        <label>Full name<input value={form.name} onChange={e => setForm({...form, name: e.target.value})}/></label>
        <label>Email<input type="email" value={form.email} onChange={e => setForm({...form, email: e.target.value})}/></label>
        <label>Phone<input value={form.phone || ''} onChange={e => setForm({...form, phone: e.target.value})}/></label>
        <button className="btn primary">Save profile</button></form></section>
    <section className="card"><h3>Change password</h3>
      <form className="form" onSubmit={async e => {e.preventDefault();
        try { await api.post('/auth/change-password', pw); notify('Password updated'); setPw({}); }
        catch (ex) { notify(ex.message); }}}>
        <label>Current password<input type="password" required value={pw.current || ''}
          onChange={e => setPw({...pw, current: e.target.value})}/></label>
        <label>New password (8+ chars)<input type="password" required minLength={8} value={pw.new || ''}
          onChange={e => setPw({...pw, new: e.target.value})}/></label>
        <button className="btn primary">Update password</button></form></section></div>
    {user.role === 'student' && <section className="card"><h3>Privacy</h3>
      <label className="row" style={{gap: 10, alignItems: 'center'}}>
        <input type="checkbox" checked={!!form.leaderboard_opt_out}
          onChange={async e => { const v = e.target.checked ? 1 : 0;
            setForm({...form, leaderboard_opt_out: v});
            try { const d = await api.put('/auth/me', {...form, leaderboard_opt_out: v});
              setUser(d.user); notify(v ? 'Hidden from leaderboard' : 'Visible on leaderboard'); }
            catch (ex) { notify(ex.message); } }}/>
        <span>Hide me from the student leaderboard</span></label>
      <p className="muted">Your grades, badges and streak stay private either way — this only controls
        whether your name and points appear on the leaderboard.</p></section>}
    <section className="card"><h3>Your data</h3>
      <p className="muted">Download everything EduSphere holds about you — profile, enrollments,
        grades, attendance, submissions, quiz attempts, certificates, reviews, tasks,
        notifications and messages you sent — as a JSON file. Passwords are never included.</p>
      <button className="btn" onClick={async () => {
        try { await api.download('/my/export.json', 'edusphere-my-data.json');
          notify('Your data export downloaded'); } catch (e) { notify(e.message); }}}>
        ⬇ Download my data (JSON)</button></section></div>;
}

/* ---------------- Auth screens ---------------- */
const DEMO = [['Admin', 'admin@edusphere.edu', 'Admin@123'], ['Teacher', 'teacher@edusphere.edu', 'Teacher@123'],
              ['Student', 'student@edusphere.edu', 'Student@123']];
function AuthScreen({onLogin}) {
  const [mode, setMode] = useState('login'); const [form, setForm] = useState({});
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false);
  const submit = async e => { e.preventDefault(); setBusy(true); setErr('');
    try { const d = await api.post(mode === 'login' ? '/auth/login' : '/auth/register', form);
      localStorage.setItem('edusphere_token', d.token); onLogin(d.user); }
    catch (ex) { setErr(ex.message); } finally { setBusy(false); } };
  const demo = async (email, password) => { setBusy(true); setErr('');
    try { const d = await api.post('/auth/login', {email, password});
      localStorage.setItem('edusphere_token', d.token); onLogin(d.user); }
    catch (ex) { setErr(ex.message); } finally { setBusy(false); } };
  return <main className="auth-wrap"><section className="auth-hero">
      <div className="logo">🎓 EduSphere</div>
      <h1>The university learning platform for students, teachers & admins.</h1>
      <p>Courses, lessons, assignments, quizzes, attendance, grades, timetables and certificates — in one place.</p>
      <ul><li>✓ Role-based dashboards</li><li>✓ Auto-graded quizzes</li><li>✓ PDF certificates & reports</li></ul>
    </section>
    <section className="card auth-card"><h2>{mode === 'login' ? 'Sign in' : 'Create student account'}</h2>
      <form className="form" onSubmit={submit}>
        {mode === 'register' && <label>Full name<input required value={form.name || ''}
          onChange={e => setForm({...form, name: e.target.value})}/></label>}
        <label>Email<input type="email" required value={form.email || ''}
          onChange={e => setForm({...form, email: e.target.value})}/></label>
        <label>Password<input type="password" required minLength={mode === 'register' ? 8 : 1} value={form.password || ''}
          onChange={e => setForm({...form, password: e.target.value})}/></label>
        {err && <p className="error" role="alert">{err}</p>}
        <button className="btn primary big" disabled={busy}>{busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Register'}</button>
      </form>
      <button className="link" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
        {mode === 'login' ? 'New student? Create an account' : 'Already registered? Sign in'}</button>
      <VerifyCertificate/>
      <div className="demo"><h4>Demo accounts — tap to sign in</h4>
        {DEMO.map(([role, email, pw]) => <button key={role} className="btn demo-btn" disabled={busy}
          onClick={() => demo(email, pw)}><strong>{role}</strong><span>{email} · {pw}</span></button>)}
      </div></section></main>;
}

function VerifyCertificate() {
  const [code, setCode] = useState(''); const [result, setResult] = useState(null);
  const check = async e => { e.preventDefault(); setResult(null);
    try { setResult(await api.get('/certificates/verify/' + encodeURIComponent(code.trim()))); }
    catch (ex) { setResult({valid: false, error: ex.message}); } };
  return <div className="demo"><h4>🔎 Verify a certificate</h4>
    <form className="row wrap" onSubmit={check}>
      <input required placeholder="Certificate code (e.g. EDU-DEMO2026)" value={code}
        onChange={e => setCode(e.target.value)} aria-label="Certificate code"
        style={{flex: 1, minWidth: 200, padding: '10px 12px', borderRadius: 10,
                border: '1px solid var(--line)', background: 'var(--surface)', color: 'var(--ink)'}}/>
      <button className="btn">Verify</button></form>
    {result && (result.valid
      ? <p className="success" role="status">✅ Genuine — {result.student} earned
          “{result.title}”{result.course ? ` (${result.course_code} ${result.course})` : ''}
          {' '}at {result.university}, issued {String(result.issued_at).slice(0, 10)}.</p>
      : <p className="error" role="alert">❌ {result.error}</p>)}
  </div>;
}
/* ---------------- App shell ---------------- */
export default function App() {
  const [user, setUser] = useState(null); const [page, setPage] = useState('dashboard');
  const [courseId, setCourseId] = useState(null);
  const [toast, setToast] = useState(''); const [menu, setMenu] = useState(false); const [booting, setBooting] = useState(true);
  const [unread, setUnread] = useState(0); const [unreadMsgs, setUnreadMsgs] = useState(0);
  const [theme, setTheme] = useState(() => localStorage.getItem('edusphere_theme') ||
    (window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'));
  useEffect(() => { document.documentElement.dataset.theme = theme;
    localStorage.setItem('edusphere_theme', theme); }, [theme]);
  const [lang, setLang] = useState(() => localStorage.getItem('edusphere_lang') || 'en');
  useEffect(() => { document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ur' ? 'rtl' : 'ltr';
    localStorage.setItem('edusphere_lang', lang); }, [lang]);
  const t = label => (lang === 'ur' && UR[label]) || label;
  const [fontScale, setFontScale] = useState(() =>
    Math.min(1.3, Math.max(0.85, parseFloat(localStorage.getItem('edusphere_font')) || 1)));
  const [online, setOnline] = useState(navigator.onLine);
  const [version, setVersion] = useState('');
  const [showTop, setShowTop] = useState(false);
  useEffect(() => { const onScroll = () => setShowTop(window.scrollY > 600);
    window.addEventListener('scroll', onScroll, {passive: true});
    return () => window.removeEventListener('scroll', onScroll); }, []);
  useEffect(() => { fetch('/api/health').then(r => r.json())
    .then(d => setVersion(d.version || '')).catch(() => {}); }, []);
  useEffect(() => {
    const on = () => { setOnline(true); setToast('Back online — you can continue.'); };
    const off = () => setOnline(false);
    window.addEventListener('online', on); window.addEventListener('offline', off);
    return () => { window.removeEventListener('online', on); window.removeEventListener('offline', off); };
  }, []);
  useEffect(() => { document.documentElement.style.fontSize = (16 * fontScale) + 'px';
    localStorage.setItem('edusphere_font', String(fontScale)); }, [fontScale]);
  useEffect(() => { if (user) { api.get('/notifications?is_read=0&per_page=1')
      .then(d => setUnread(d.total)).catch(() => {});
    api.get('/messages/conversations').then(d => setUnreadMsgs(d.unread_total)).catch(() => {}); } },
    [user, page]);
  const notify = m => { setToast(m); setTimeout(() => setToast(''), 3500); };
  useEffect(() => { if (api.token()) api.get('/auth/me').then(d => setUser(d.user))
    .catch(() => localStorage.removeItem('edusphere_token')).finally(() => setBooting(false));
    else setBooting(false); }, []);
  if (booting) return <p className="empty center">Loading EduSphere…</p>;
  if (!user) return <><AuthScreen onLogin={u => {setUser(u); setPage('dashboard');}}/><Toast msg={toast}/></>;
  const go = p => { setPage(p); setMenu(false); };
  // Keyboard shortcuts (ignored while typing): / search, d dashboard,
  // c calendar, m messages, n notifications, ? shows this help via toast.
  useEffect(() => { const h = e => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const tag = (e.target.tagName || '').toLowerCase();
      if (['input', 'textarea', 'select'].includes(tag) || e.target.isContentEditable) return;
      const map = {'/': 'search', d: 'dashboard', c: 'calendar', m: 'messages', n: 'notifications'};
      if (e.key === '?') notify('Shortcuts: / search · d dashboard · c calendar · m messages · n notifications');
      else if (map[e.key]) { e.preventDefault(); go(map[e.key]); } };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h); });
  const openCourse = id => { setCourseId(id); setPage('course'); setMenu(false);
    try { const recent = [id, ...JSON.parse(localStorage.getItem('edusphere_recent') || '[]')
      .filter(x => x !== id)].slice(0, 5);
      localStorage.setItem('edusphere_recent', JSON.stringify(recent)); } catch {} };
  return <div className="shell"><a className="skip-link" href="#main-content">Skip to content</a>
    {menu && <button className="backdrop" aria-label="Close menu" onClick={() => setMenu(false)}/>}
    <aside className={'sidebar' + (menu ? ' open' : '')} aria-hidden={false}>
      <div className="row between"><div className="logo">🎓 EduSphere</div>
        <button className="icon-btn side-close" aria-label="Close menu" onClick={() => setMenu(false)}>×</button></div>
      <nav aria-label="Main">{NAV[user.role].map(([key, label]) =>
        <button key={key} className={page === key ? 'nav active' : 'nav'}
          aria-current={page === key ? 'page' : undefined} onClick={() => go(key)}>{t(label)}</button>)}</nav>
      <div className="side-user">
        <div className="row" style={{gap: 10, alignItems: 'center'}}>
          <span className="avatar" aria-hidden="true"
            style={{background: {admin: '#dc2626', teacher: '#059669', student: '#4f46e5'}[user.role]}}>
            {user.name.split(' ').map(w => w[0]).slice(0, 2).join('').toUpperCase()}</span>
          <strong>{user.name}</strong></div>
        <span>{pretty(user.role)} · {user.email}</span>
        <button className="btn small" onClick={() => {localStorage.removeItem('edusphere_token'); setUser(null);}}>{t('Sign out')}</button></div>
    </aside>
    <div className="main">
      <header className="topbar"><button className="icon-btn burger" aria-label="Open menu" aria-expanded={menu} onClick={() => setMenu(!menu)}>☰</button>
        <strong>{t((NAV[user.role].find(n => n[0] === page) || [])[1] || 'EduSphere')}</strong>
        <button className="btn small" aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>{theme === 'dark' ? '☀️ Light' : '🌙 Dark'}</button>
        <button className="btn small" aria-label="Decrease text size"
          onClick={() => setFontScale(Math.max(0.85, +(fontScale - 0.1).toFixed(2)))}>A−</button>
        <button className="btn small" aria-label="Increase text size"
          onClick={() => setFontScale(Math.min(1.3, +(fontScale + 0.1).toFixed(2)))}>A+</button>
        <button className="btn small" aria-label="Switch language"
          onClick={() => setLang(lang === 'ur' ? 'en' : 'ur')}>{lang === 'ur' ? 'English' : 'اردو'}</button>
        <button className="btn small badge-btn" onClick={() => go('messages')}>
          {t('Messages')}{unreadMsgs > 0 && <span className="badge" aria-label={`${unreadMsgs} unread messages`}>{unreadMsgs > 99 ? '99+' : unreadMsgs}</span>}
        </button>
        <button className="btn small badge-btn" onClick={() => go('notifications')}>
          {t('Notifications')}{unread > 0 && <span className="badge" aria-label={`${unread} unread`}>{unread > 99 ? '99+' : unread}</span>}
        </button></header>
      <main className="content" id="main-content" key={page}>
        {!online && <div className="error" role="alert">📡 You are offline. EduSphere needs a connection to load and save data — your current page stays as it is, and we will tell you when you are back online.</div>}
        {page === 'dashboard' ? <Dashboard user={user} go={go} openCourse={openCourse} lang={lang}/>
        : page === 'search' ? <SearchPage go={go} openCourse={openCourse}/>
        : page === 'discussions' ? <DiscussionsPage user={user} notify={notify}/>
        : page === 'messages' ? <MessagesPage user={user} notify={notify}/>
        : page === 'calendar' ? <CalendarPage/>
        : page === 'course' ? <CourseDetail courseId={courseId} user={user} go={go} notify={notify}/>
        : page === 'progress' ? <ProgressPage/>
        : page === 'reports' ? <ReportsPage notify={notify}/>
        : page === 'help' ? <HelpPage user={user}/>
        : page === 'profile' ? <ProfilePage user={user} setUser={setUser} notify={notify}/>
        : <ResourcePage res={page} user={user} notify={notify} openCourse={openCourse}/>}
      </main>
      <footer>🎓 EduSphere University LMS{version ? ` v${version}` : ''} · React + Flask + SQLite
        · © {new Date().getFullYear()} EduSphere University
        {' '}<button className="btn small" onClick={() => go('help')}>{t('Help')}</button>
        {' '}<button className="btn small" onClick={() => go('profile')}>{t('Profile')}</button>
      </footer>
    </div>{showTop && <button className="to-top" aria-label="Back to top"
      onClick={() => window.scrollTo({top: 0, behavior: 'smooth'})}>↑</button>}
    <Toast msg={toast}/></div>;
}
