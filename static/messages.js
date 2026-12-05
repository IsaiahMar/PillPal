const el = selector => document.querySelector(selector);
let active = null, conversations = [], version = 0, loading = false;
const drafts = new Map();
async function api(url, fields) {
  const options = {cache:'no-store'};
  if (fields) { options.method='POST'; options.body=new URLSearchParams({...fields,csrf_token:el('meta[name="csrf-token"]').content}); }
  const response=await fetch(url,options);
  if (!response.ok || response.redirected) {
    const data=await response.json().catch(()=>({}));
    throw new Error(data.error || 'Unable to access messages. Check your sign-in and doctor assignment.');
  }
  return response.json();
}
function clearThread() {
  active=null;version++;el('#message-thread').replaceChildren();el('#conversation-title').textContent='Select a conversation';el('#conversation-topic').textContent='';el('#reply-form').hidden=true;el('#reply-body').value='';
}
function renderList() {
  el('#conversation-list').replaceChildren();
  el('#unread-total').textContent=`(${conversations.reduce((sum,c)=>sum+c.unread,0)} unread)`;
  conversations.forEach(c=>{
    const button=document.createElement('button');button.type='button';button.className='conversation-button';button.setAttribute('aria-pressed',String(c.id===active));
    button.textContent=`${c.subject} — ${c.patient} / ${c.doctor}${c.unread ? ` · ${c.unread} unread` : ''}`;
    button.addEventListener('click',()=>{
      if(active) drafts.set(active,el('#reply-body').value);
      active=c.id;el('#reply-body').value=drafts.get(c.id)||'';renderList();loadThread();
    });el('#conversation-list').append(button);
  });
  if(!conversations.length) el('#conversation-list').textContent='No conversations yet.';
}
async function loadThread() {
  if(!active) return;
  const id=active, requestVersion=++version;
  try {
    const messages=await api(`/api/conversations/${id}`);
    if(active!==id || requestVersion!==version) return;
    const conversation=conversations.find(c=>c.id===id);if(!conversation) return;
    el('#conversation-title').textContent=conversation.subject;
    el('#conversation-topic').textContent=conversation.medication ? `Medication: ${conversation.medication}` : 'General question';
    el('#message-thread').replaceChildren();
    messages.forEach(m=>{const article=document.createElement('article');article.className='message-entry';const meta=document.createElement('small');meta.textContent=`${m.author} · ${new Date(m.created_at).toLocaleString()}`;const body=document.createElement('p');body.textContent=m.body;article.append(meta,body);el('#message-thread').append(article);});
    el('#reply-form').hidden=false;
    if(messages.length && !document.hidden) {
      await api(`/api/conversations/${id}/read`,{through_id:messages[messages.length-1].id});
      if(active===id) {conversation.unread=0;renderList();}
    }
  } catch(error) { if(active===id && requestVersion===version){clearThread();el('#message-status').textContent=error.message;} }
}
async function refresh() {
  if(loading) return;loading=true;
  try {conversations=await api('/api/conversations');if(active && !conversations.some(c=>c.id===active)) clearThread();renderList();await loadThread();}
  catch(error){clearThread();el('#conversation-list').replaceChildren();el('#message-status').textContent=error.message;}
  finally{loading=false;}
}
function bindSend(selector, newThread) {
  const form=el(selector);if(!form)return;
  form.addEventListener('submit',async event=>{
    event.preventDefault();const button=form.querySelector('button');button.disabled=true;
    const id=active;const fields=Object.fromEntries(new FormData(form));
    try {
      const result=await api(newThread?'/api/conversations':`/api/conversations/${id}/reply`,fields);
      if(newThread){if(active)drafts.set(active,el('#reply-body').value);active=result.id;el('#reply-body').value='';form.reset();}
      else {drafts.delete(id);if(active===id)form.reset();}
      el('#message-status').textContent='Message sent.';await refresh();
    }catch(error){el('#message-status').textContent=error.message;}
    finally{button.disabled=false;}
  });
}
bindSend('#new-conversation',true);bindSend('#reply-form',false);
el('#refresh-messages').addEventListener('click',refresh);
setInterval(()=>{if(!document.hidden)refresh();},15000);
refresh();
