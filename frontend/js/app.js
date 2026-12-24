const el = id => document.getElementById(id);
let ws, credentials, me, state, selected, retry, alertTimer, lastRead = 0, registering = true;
let lastTyping = 0;
const pending = new Map();
const drafts = new Map();
const time = ms => new Date(ms).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});
function node(tag, text, style='') {
  const item = document.createElement(tag);
  item.textContent = text;
  item.className = style;
  return item;
}
function warn(message) {
  clearTimeout(alertTimer);
  el('alert').textContent = message;
  el('alert').hidden = false;
  alertTimer = setTimeout(()=>el('alert').hidden=true,5000);
}
function send(event) {
  if (ws?.readyState !== WebSocket.OPEN) return false;
  ws.send(JSON.stringify(event));
  return true;
}
function ready() {
  return el('status').textContent === 'Connected' && ws?.readyState === WebSocket.OPEN;
}
function connect(type) {
  const socket = new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/ws');
  ws = socket;
  socket.onopen = ()=>socket.send(JSON.stringify({type,...credentials}));
  socket.onmessage = ({data})=>{
    if (socket !== ws) return;
    const event = JSON.parse(data);
    if (event.type === 'error') {
      warn(event.message);
      if (!me) credentials=null;
    } else if (event.type === 'welcome') {
      me=event.name;
      el('me').textContent=me;
      el('password').value='';
      el('landing').hidden=true;
      el('app').hidden=false;
      el('status').textContent='Connected';
      for (const message of pending.values()) send(message);
    } else if (event.type === 'ack') {
      pending.delete(event.nonce);
    } else if (event.type === 'state') {
      if (selected && !event.room && event.rooms.some(r=>r.id===selected)) {
        send({type:'open',room:selected});
        return;
      }
      render(event);
    }
  };
  socket.onclose = event=>{
    if (socket !== ws) return;
    el('enter').disabled=false;
    if (!me) {
      if (credentials) warn('Connection failed. Please try again.');
      credentials=null;
      return;
    }
    if (event.code === 1008) { location.reload(); return; }
    el('status').textContent='Reconnecting…';
    retry=setTimeout(()=>connect('login'),1500);
  };
}
function markRead() {
  const last=state?.messages.at(-1);
  if (ready() && last && last.id!==lastRead && !document.hidden && el('thread').offsetWidth) {
    send({type:'read',room:selected,last:last.id});
    lastRead=last.id;
  }
}
function render(next) {
  const oldRoom = selected;
  const oldMessages = state?.messages || [];
  selected = next.room;
  state=next;
  const rooms=el('rooms');
  rooms.replaceChildren();
  if (!next.rooms.length) rooms.append(node('small','No conversations yet.'));
  for (const room of next.rooms) {
    const button=node('button','',room.id===selected?'contact current':'contact');
    const label=node('div',room.title);
    label.append(node('small',room.latest?.body || 'New conversation'));
    button.append(node('span',room.title[0].toUpperCase(),'avatar'),label);
    if (room.unread) button.append(node('b',room.unread));
    button.onclick=()=>{
      el('app').classList.add('open');
      if (room.id===selected) markRead();
      else send({type:'open',room:room.id});
    };
    rooms.append(button);
  }
  const room=next.rooms.find(r=>r.id===selected);
  if (!room) return;
  if (oldRoom!==selected) {
    drafts.set(oldRoom,el('body').value);
    el('body').value=drafts.get(selected)||'';
    el('app').classList.add('open');
  }
  el('thread').hidden=false;
  el('empty').hidden=true;
  el('title').textContent=room.title;
  const peers=Object.keys(room.members).filter(p=>p!==me);
  el('presence').textContent=room.group ? Object.keys(room.members).join(', ') :
    next.online.includes(room.title)?'Online':'Offline';
  el('typing').textContent=next.typing.length?next.typing.join(', ')+' typing…':'';
  const timeline=el('timeline');
  const height=timeline.scrollHeight;
  const top=timeline.scrollTop;
  el('more').hidden=!next.more;
  el('messages').replaceChildren();
  for (const message of next.messages) {
    const mine=message.author===me;
    const bubble=node('article','',mine?'mine':'');
    if (!mine) bubble.append(node('b',message.author));
    bubble.append(document.createTextNode(message.body));
    const seen=peers.filter(p=>room.members[p]>=message.id);
    bubble.append(node('small',time(message.sent)+(mine?(seen.length?' · Read by '+seen.join(', '):' · Sent') : '')));
    el('messages').append(bubble);
  }
  if (oldRoom!==selected || oldMessages.at(-1)?.id!==next.messages.at(-1)?.id) timeline.scrollTop=timeline.scrollHeight;
  else if (next.messages.length>oldMessages.length) timeline.scrollTop=top+timeline.scrollHeight-height;
  markRead();
}
el('mode').onclick=()=>{
  registering=!registering;
  el('enter').textContent=registering?'Create account':'Sign in';
  el('mode').textContent=registering?'Already registered? Sign in':'New here? Create account';
  el('password').autocomplete=registering?'new-password':'current-password';
  document.querySelector('#login p').textContent=registering?'Create a local account to start chatting.':'Sign in to reopen your conversations.';
};
el('login').onsubmit=e=>{
  e.preventDefault();
  el('enter').disabled=true;
  credentials={name:el('name').value,password:el('password').value};
  connect(registering?'register':'login');
};
el('logout').onclick=()=>{clearTimeout(retry);ws.close();location.reload();};
el('new').onclick=()=>{
  if (!state || !ready()) return warn('Wait for the connection.');
  el('people').replaceChildren();
  el('group').hidden=true;
  el('groupName').value='';
  for (const person of state.users.filter(p=>p!==me)) {
    const label=node('label','','person');
    const input=node('input','');
    input.type='checkbox';
    input.name='person';
    input.value=person;
    label.append(input,person,node('small',state.online.includes(person)?'Online':'Offline'));
    el('people').append(label);
  }
  if (!el('people').children.length) el('people').append(node('p','Create another account in a second tab, then reopen New chat.'));
  el('dialog').showModal();
};
el('people').onchange=()=>el('group').hidden=document.querySelectorAll(':checked').length<2;
el('close').onclick=()=>el('dialog').close();
el('create').onsubmit=e=>{
  e.preventDefault();
  const people=new FormData(e.target).getAll('person');
  const title=el('groupName').value.trim();
  if (!people.length || (people.length>1&&!title)) return;
  if (send({type:'create',people,title})) {
    el('dialog').close();
    el('app').classList.add('open');
  }
};
el('back').onclick=()=>el('app').classList.remove('open');
el('more').onclick=()=>send({type:'more'});
el('body').oninput=()=>{
  if (Date.now()-lastTyping>900 || !el('body').value) {
    send({type:'typing',room:selected,on:!!el('body').value});
    lastTyping=Date.now();
  }
};
el('body').onkeydown=e=>{
  if (e.key==='Enter'&&!e.shiftKey&&!e.isComposing) {e.preventDefault();el('composer').requestSubmit();}
};
el('composer').onsubmit=e=>{
  e.preventDefault();
  const body=el('body').value.trim();
  if (!body) return;
  if (!ready()) return warn('Reconnecting. Your draft is still here.');
  const message={type:'send',body,room:selected,nonce:crypto.randomUUID()};
  pending.set(message.nonce,message);
  send(message);
  el('body').value='';
  el('body').focus();
};
document.addEventListener('visibilitychange',markRead);
setInterval(()=>{if(ready()) send({type:'ping'});},10000);
