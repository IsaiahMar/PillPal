let patients = JSON.parse(document.querySelector('#patient-data').textContent);
const notes = new Map();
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
  find('#detail-meta').textContent = `${patient.age} years · Caregiver: ${patient.caregiver}`;
  find('#medications').replaceChildren();
  patient.medications.forEach(med => {
    const item = document.createElement('div'); item.className = 'medication';
    const name = document.createElement('strong'); name.textContent = med.name;
    const description = document.createElement('p'); description.textContent = `${med.dose} · ${med.time} · ${med.remaining} pills estimated`;
    const status = document.createElement('span'); status.className = `badge ${med.status === 'Confirmed' ? 'success' : 'warning'}`; status.textContent = med.status;
    item.append(name, description, status); find('#medications').append(item);
  });
  if (!patient.medications.length) find('#medications').textContent = 'No medications added yet.';
  find('#activity').replaceChildren();
  if (!patient.activity.length) find('#activity').textContent = 'No recorded activity yet.';
  patient.activity.forEach(event => { const li = document.createElement('li'); li.textContent = event; find('#activity').append(li); });
  find('#note').value = drafts.get(id) ?? notes.get(id) ?? '';
  find('#note-status').textContent = '';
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
find('#save-note').addEventListener('click', () => {
  notes.set(selectedId, find('#note').value); drafts.set(selectedId, find('#note').value);
  find('#note-status').textContent = 'Note saved for this session.';
});
if (patients.length) selectPatient(patients[0].id);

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
    const meta = document.createElement('small'); meta.textContent = `${patient.id} · ${patient.age} years`;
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
find('#add-patient').addEventListener('click', () => {
  find('#patient-form').reset(); find('#patient-error').textContent = '';
  find('#patient-dialog').showModal(); find('#patient-id').focus();
});
find('#cancel-patient').addEventListener('click', () => find('#patient-dialog').close());
find('#patient-form').addEventListener('submit', event => {
  event.preventDefault();
  find('#patient-error').textContent = 'Patient registration is not connected yet. No information was saved.';
});
find('#patient-dialog').addEventListener('close', () => {
  find('#patient-form').reset();
  find('#patient-error').textContent = '';
});
renderPatients();
