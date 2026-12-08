let patients = JSON.parse(document.querySelector('#patient-data').textContent);

const drafts = new Map();
let selectedId;
const find = (selector) => document.querySelector(selector);
function selectPatient(id) {
  if (selectedId) drafts.set(selectedId, find('#note').value);
  const patient = patients.find(p => p.id === id);
  if (!patient) return;
  selectedId = id;
  document.querySelectorAll('.patient-row').forEach(row => row.setAttribute('aria-pressed', String(row.dataset.id === id)));
  find('#detail-name').textContent = patient.name;
  find('#detail-id').textContent = patient.id;
  find('#detail-meta').textContent = 'Assigned to you';
  find('#medications').replaceChildren();
  patient.medications.forEach(med => {
    const item = document.createElement('div'); item.className = 'medication';
    const name = document.createElement('strong'); name.textContent = med.name;
    const description = document.createElement('p'); description.textContent = `${med.dose} · ${med.time} · ${med.remaining} pills estimated`;
    const status = document.createElement('span'); status.className = `badge ${med.status === 'Confirmed' ? 'success' : 'warning'}`; status.textContent = med.status;
    const instructions = document.createElement('p'); instructions.textContent = 'Instructions: ' + (med.instructions || 'None entered');
    if (med.photo_url) {
      const photo = document.createElement('img'); photo.className = 'pill-photo';
      photo.src = med.photo_url; photo.alt = `Patient's photo of the ${med.name} pill`; photo.loading = 'lazy';
      item.append(photo);
    }
    item.append(name, description);
    if (med.imprint) { const imprint = document.createElement('p'); imprint.textContent = `Pill imprint: ${med.imprint}`; item.append(imprint); }
    item.append(instructions, status); find('#medications').append(item);
  });
  if (!patient.medications.length) find('#medications').textContent = 'No medications added yet.';
  find('#activity').replaceChildren();
  if (!patient.activity.length) find('#activity').textContent = 'No recorded activity yet.';
  patient.activity.forEach(event => { const li = document.createElement('li'); li.textContent = event; find('#activity').append(li); });
  find('#note').value = drafts.get(id) ?? '';
  find('#note-status').textContent = '';
  loadRecords();
}
function filterPatients() {
  const query = find('#search').value.trim().toLowerCase();
  const status = find('#status').value;
  let count = 0;
  document.querySelectorAll('.patient-row').forEach(row => {
    const patient = patients.find(p => p.id === row.dataset.id);
    const visible = `${patient.name} ${patient.id}`.toLowerCase().includes(query) && (status === 'all' || patient.status === status);
    row.hidden = !visible; if (visible) count++;
  });
  find('#result-count').textContent = `${count} patient${count === 1 ? '' : 's'}`;
  find('#empty').hidden = count !== 0;
}
find('#patient-list').addEventListener('click', event => {
  const row = event.target.closest('.patient-row');
  if (row) selectPatient(row.dataset.id);
});
find('#search').addEventListener('input', filterPatients);
find('#status').addEventListener('change', filterPatients);


function renderPatients() {
  const list = find('#patient-list');
  list.replaceChildren();
  patients.forEach(patient => {
    const row = document.createElement('button');
    row.type = 'button'; row.className = 'patient-row'; row.dataset.id = patient.id;
    row.setAttribute('aria-pressed', String(patient.id === selectedId));
    const avatar = document.createElement('span'); avatar.className = 'avatar'; avatar.textContent = patient.initials;
    const identity = document.createElement('span'); identity.className = 'patient-name';
    const name = document.createElement('strong'); name.textContent = patient.name;
    const meta = document.createElement('small'); meta.textContent = `${patient.id}`;
    identity.append(name, meta);
    const summary = document.createElement('span'); summary.className = 'patient-summary';
    const badge = document.createElement('span'); badge.className = 'badge ' + (patient.status === 'Needs review' ? 'warning' : patient.status === 'Up to date' ? 'success' : 'neutral'); badge.textContent = patient.status;
    const doses = document.createElement('small'); doses.textContent = `${patient.confirmed}/${patient.scheduled} doses confirmed`;
    summary.append(badge, doses); row.append(avatar, identity, summary); list.append(row);
  });
  find('#total-patients').textContent = patients.length;
  find('#review-count').textContent = patients.filter(p => p.status === 'Needs review').length;
  find('#dose-count').textContent = `${patients.reduce((n,p) => n+p.confirmed,0)} / ${patients.reduce((n,p) => n+p.scheduled,0)}`;
  filterPatients();
  if (patients.length) {
    find('.detail').hidden = false;
    selectPatient(patients.some(p => p.id === selectedId) ? selectedId : patients[0].id);
  } else {
    find('.detail').hidden = true;
  }
}

let recordVersion = 0;
const followUpDrafts = new Map();
function currentPatient() { return patients.find(p => p.id === selectedId); }
function displayTime(value) { return value ? new Date(value).toLocaleString() : ''; }
async function loadRecords() {
  const patient = currentPatient(); if (!patient) return;
  const version = ++recordVersion;
  find('#saved-notes').replaceChildren(); find('#dose-history').replaceChildren();
  find('#review-summary').textContent = ''; find('#follow-up').value = '';
  find('#record-status').textContent = 'Loading records…';
  try {
    const response = await fetch(`/doctor/patients/${patient.patient_id}/records?days=${find('#history-days').value}`, {cache:'no-store'});
    if (!response.ok) throw new Error('Unable to load records. Check your sign-in and patient access.');
    const data = await response.json(); if (version !== recordVersion) return;
    find('#record-status').textContent = '';
    data.history.forEach(row => { const li=document.createElement('li'); li.textContent=`${row.scheduled_date} ${row.scheduled_time} · ${row.name} · Confirmed at ${row.taken_at}`; find('#dose-history').append(li); });
    if (!data.history.length) find('#dose-history').textContent='No dose confirmations recorded in this period.';
    data.notes.forEach(note => { const item=document.createElement('article'); item.className='medication'; const body=document.createElement('p'); body.textContent=note.body; const meta=document.createElement('small'); meta.textContent=`${note.author} · ${displayTime(note.created_at)}`; item.append(meta,body); find('#saved-notes').append(item); });
    if (!data.notes.length) find('#saved-notes').textContent='No saved notes yet.';
    find('#review-summary').textContent=data.review ? `Last reviewed: ${displayTime(data.review.reviewed_at)}. Follow-up: ${data.review.follow_up || 'Not scheduled'}.` : 'Not reviewed yet.';
    find('#follow-up').value=followUpDrafts.get(patient.id) ?? data.review?.follow_up ?? '';
  } catch(error) { if (version===recordVersion) find('#record-status').textContent=error.message; }
}
async function saveRecord(kind, values, button, status) {
  const patient=currentPatient(); if (!patient) return false;
  button.disabled=true;
  try {
    const body=new URLSearchParams({...values, csrf_token:document.querySelector('meta[name="csrf-token"]').content});
    const response=await fetch(`/doctor/patients/${patient.patient_id}/${kind}`, {method:'POST',body});
    if (!response.ok) { const data=await response.json().catch(()=>({})); throw new Error(data.error || 'Unable to save. Check your sign-in and patient access.'); }
    return true;
  } catch(error) { if (selectedId===patient.id) status.textContent=error.message; return false; }
  finally { button.disabled=false; }
}
find('#history-days').addEventListener('change',loadRecords);
find('#follow-up').addEventListener('input',()=>followUpDrafts.set(selectedId,find('#follow-up').value));
find('#save-note').addEventListener('click',async () => {
  const id=selectedId, body=find('#note').value.trim();
  if (!body) { find('#note-status').textContent='Enter a note first.'; return; }
  if (await saveRecord('notes',{body},find('#save-note'),find('#note-status'))) {
    drafts.delete(id);
    if(selectedId===id) {find('#note').value=''; find('#note-status').textContent='Note saved.'; await loadRecords();}
  }
});
find('#save-review').addEventListener('click',async () => {
  const id=selectedId;
  if(await saveRecord('review',{follow_up:find('#follow-up').value},find('#save-review'),find('#record-status'))) {
    followUpDrafts.delete(id); if(selectedId===id) await loadRecords();
  }
});
renderPatients();
