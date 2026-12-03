/* Shopsy — чат: WebSocket + REST. Подключается ПЕРЕД app.js и пользуется его хелперами
   (api, esc, ava, toast, empty, seller, need, go, linkify, byn, title, S, $, app).
   Маршруты: #/chats — список диалогов · #/chat/:id — переписка.
   Начать диалог: кнопка «Написать продавцу» на странице товара (chatBtn + chatOpenWith).
   Сокет /gateway/chat/ws. Клиент → сервер: {type:'ping'} · {type:'send',conversation_id,text,client_id} · {type:'read',conversation_id}.
   Сервер → клиент: {type:'pong'} · {type:'message',...} · {type:'read',conversation_id} · {type:'unread',...} · {type:'error',message,client_id?}.
   Если сокет не подключён, сообщения уходят обычным REST-запросом, а список и история всегда читаются по REST. */

const CH={ws:null,state:'idle',tries:0,stopped:true,timer:null,pingT:null,pongT:null,wasOpen:false,
  convs:new Map(),unread:0,loading:null,view:null,drafts:new Map()};
const CH_MAX=2000,CH_PAGE=30;
const chReduced=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---------- мелкие помощники ---------- */
const chMe=()=>S.me&&S.me.id;
const chPeerId=c=>c.buyer_id===chMe()?c.seller_id:c.buyer_id;
const chHM=d=>new Date(d).toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'});
const chDay=d=>{const x=new Date(d);return x.getFullYear()+'-'+x.getMonth()+'-'+x.getDate()};
function chDayLabel(d){
  const x=new Date(d),n=new Date(),y=new Date(n);y.setDate(n.getDate()-1);
  if(chDay(x)===chDay(n))return 'Сегодня';
  if(chDay(x)===chDay(y))return 'Вчера';
  return x.toLocaleDateString('ru-RU',x.getFullYear()===n.getFullYear()?{day:'numeric',month:'long'}:{day:'numeric',month:'long',year:'numeric'});
}
function chListTime(d){
  const x=new Date(d),n=new Date(),y=new Date(n);y.setDate(n.getDate()-1);
  if(chDay(x)===chDay(n))return chHM(x);
  if(chDay(x)===chDay(y))return 'Вчера';
  return x.toLocaleDateString('ru-RU',x.getFullYear()===n.getFullYear()?{day:'numeric',month:'short'}:{day:'2-digit',month:'2-digit',year:'2-digit'});
}
// текст сообщения: экранируем, ссылки делаем кликабельными (переносы строк сохраняет CSS: white-space:pre-wrap)
const chText=t=>linkify(t).replace(/<a href=/g,'<a target="_blank" rel="noopener noreferrer" href=');
const chUid=()=>(crypto.randomUUID?crypto.randomUUID():Date.now().toString(36)+Math.random().toString(36).slice(2));
const chSeen=()=>!document.hidden&&document.hasFocus();
const chOpen=()=>CH.ws&&CH.ws.readyState===1;

function chbadge(){
  const b=document.getElementById('chbg');
  if(b){b.hidden=!CH.unread;b.textContent=CH.unread>99?'99+':CH.unread}
  title(S.tt);   // счётчик в заголовке вкладки: «(3) Shopsy»
}
function chSetUnread(n){CH.unread=Math.max(0,+n||0);chbadge()}
function chStatus(){
  const el=document.getElementById('chst');if(!el)return;
  const bad=CH.state==='closed'&&!CH.stopped;
  el.hidden=!bad;if(bad)el.textContent='Нет соединения. Переподключаемся…';
}
function chSetState(s){CH.state=s;chStatus()}

/* ---------- подключение ---------- */
function chCleanup(){clearInterval(CH.pingT);clearTimeout(CH.pongT);CH.pingT=CH.pongT=null}
function chDetach(ws){ws.onopen=ws.onmessage=ws.onclose=ws.onerror=null;try{ws.close()}catch{}}
function chRetry(){
  clearTimeout(CH.timer);
  const d=Math.min(30000,1000*2**Math.min(CH.tries++,5))+Math.random()*500;   // 1 → 2 → 4 … 30 с
  CH.timer=setTimeout(chatConnect,d);
}
function chPing(){
  if(!chOpen())return;
  CH.ws.send('{"type":"ping"}');
  clearTimeout(CH.pongT);
  // pong не пришёл — соединение «зависло»: не ждём закрытия, а сразу переподключаемся
  CH.pongT=setTimeout(()=>{const ws=CH.ws;if(!ws)return;CH.ws=null;chDetach(ws);chCleanup();chSetState('closed');if(!CH.stopped)chRetry()},10000);
}
function chatConnect(){
  if(!S.me||(CH.ws&&CH.ws.readyState<2))return;
  CH.stopped=false;clearTimeout(CH.timer);chSetState('connecting');
  let ws;
  try{ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/gateway/chat/ws')}
  catch{chSetState('closed');return chRetry()}
  CH.ws=ws;
  ws.onopen=()=>{
    CH.tries=0;chSetState('open');CH.pingT=setInterval(chPing,25000);
    if(CH.wasOpen)chResync();   // после обрыва подтягиваем то, что пропустили
    CH.wasOpen=true;
  };
  ws.onmessage=e=>{let ev;try{ev=JSON.parse(e.data)}catch{return}chEvent(ev)};
  ws.onerror=()=>{};   // подробности придут в onclose
  ws.onclose=e=>{
    if(CH.ws!==ws)return;
    chCleanup();CH.ws=null;chSetState('closed');
    if(e.code===4401&&!CH.stopped){   // токен истёк или недействителен: переподключаться бессмысленно
      CH.stopped=true;
      if(S.me){clearMe();head();toast('Сессия истекла. Войдите снова',1);go('/login')}
      return;
    }
    if(!CH.stopped)chRetry();
  };
}
function chatDisconnect(){
  CH.stopped=true;clearTimeout(CH.timer);chCleanup();
  const ws=CH.ws;CH.ws=null;if(ws)chDetach(ws);
  CH.state='idle';CH.wasOpen=false;CH.tries=0;CH.convs=new Map();CH.unread=0;CH.loading=null;CH.drafts.clear();
  chatLeave();chbadge();
}
function chatStart(){   // вызывается из boot() после входа; безопасно вызывать повторно
  if(!S.me)return;
  chatConnect();
  chatLoadConvs().catch(()=>{});
}
addEventListener('online',()=>{if(!CH.stopped&&S.me&&!CH.ws){clearTimeout(CH.timer);CH.tries=0;chatConnect()}});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!CH.stopped&&S.me&&!CH.ws){clearTimeout(CH.timer);chatConnect()}});

/* ---------- данные (REST) ---------- */
function chatLoadConvs(){
  if(CH.loading)return CH.loading;
  CH.loading=(async()=>{
    const all=[];
    for(let off=0;off<200;off+=50){   // сервер отдаёт максимум 50 за запрос
      const d=await api('chat/conversations?limit=50&offset='+off);
      all.push(...d.conversations);
      if(d.conversations.length<50)break;
    }
    CH.convs=new Map(all.map(c=>[c.id,c]));
    chSetUnread(all.reduce((s,c)=>s+(c.unread_count||0),0));
    return all;
  })().finally(()=>{CH.loading=null});
  return CH.loading;
}
async function chatConv(id){
  const c=CH.convs.get(id);if(c)return c;
  const d=await api('chat/conversations/'+id);
  CH.convs.set(id,d.conversation);return d.conversation;
}
const chatMsgs=(id,before)=>api(`chat/conversations/${id}/messages?limit=${CH_PAGE}`+(before?'&before_id='+before:''));

/* ---------- события сокета ---------- */
function chEvent(ev){
  switch(ev.type){
    case 'pong':clearTimeout(CH.pongT);break;
    case 'message':chOnMessage(ev);break;
    case 'read':{const v=CH.view;if(v&&v.type==='dialog'&&v.id===ev.conversation_id)v.readAll();break}   // собеседник прочитал мои сообщения
    case 'unread':{const c=CH.convs.get(ev.conversation_id);if(c)c.unread_count=0;chSetUnread(ev.unread_total);chListPaint();break}
    case 'error':{
      const v=CH.view;
      if(ev.client_id&&v&&v.type==='dialog'&&v.fail(ev.client_id,ev.message))break;
      toast(ev.message||'Ошибка чата',1);
    }
  }
}
function chOnMessage(ev){
  const m=ev.message,mine=m.sender_id===chMe(),v=CH.view;
  const open=v&&v.type==='dialog'&&v.id===m.conversation_id,seen=open&&chSeen();
  const old=CH.convs.get(m.conversation_id)||{};
  const c={...old,...ev.conversation,created_at:old.created_at||m.created_at,unread_count:old.unread_count||0};
  if(!mine&&!seen)c.unread_count++;
  CH.convs.set(c.id,c);
  if(!mine)chSetUnread(ev.unread_total-(seen?1:0));   // сервер присылает актуальное число получателю
  if(open)v.add(m,ev.client_id);
  chListPaint();
}
async function chResync(){
  try{await chatLoadConvs()}catch{}
  const v=CH.view;
  if(v&&v.type==='list')chListPaint();
  if(v&&v.type==='dialog')v.resync();
}

/* ---------- кнопка «Написать продавцу» ---------- */
const chatBtn=p=>isOwn(p)?'':`<button type="button" class="btn ghost" data-chatp="${p.id}">💬 Написать продавцу</button>`;
async function chatOpenWith(p,btn){
  if(need())return;
  if(btn.disabled)return;btn.disabled=true;
  try{
    const r=await api('chat/conversations',{method:'POST',body:{product_id:p.id}});
    if(!CH.convs.has(r.conversation.id))CH.convs.set(r.conversation.id,r.conversation);
    go('/chat/'+r.conversation.id);
  }catch(x){toast(x.message,1);btn.disabled=false}
}

/* ---------- страница «Чаты» ---------- */
function chatLeave(){
  const v=CH.view;CH.view=null;
  if(v&&v.dispose)v.dispose();
  app.classList.remove('chatm');app.style.removeProperty('--hh');
}
async function chatsPage(){
  if(need())return;
  title('Чаты');app.onclick=null;app.onkeydown=null;
  app.innerHTML=`<div class="bar"><h1>Чаты</h1></div><div class="chl">${'<div class="chi sk"></div>'.repeat(4)}</div>`;
  const view={type:'list',q:''};CH.view=view;
  let list;
  try{list=await chatLoadConvs()}
  catch(x){if(CH.view===view)app.innerHTML=empty('Не удалось загрузить чаты',esc(x.message),retry);return}
  if(CH.view!==view)return;
  chListPaint(true);
  const ids=[...new Set(list.map(chPeerId))].filter(id=>!S.sellers.has(id));   // имена собеседников (кэш общий с сайтом)
  if(ids.length){await Promise.all(ids.map(seller));if(CH.view===view)chListPaint()}
}
function chRow(c){
  const pid=chPeerId(c),s=S.sellers.get(pid),name=s?s.name:'Пользователь №'+pid,n=c.unread_count||0;
  const role=pid===c.seller_id?'Продавец':'Покупатель';
  return `<a class="chi${n?' u':''}" href="#/chat/${c.id}" aria-label="Чат с ${esc(name)}${n?', непрочитанных: '+n:''}">${ava(s&&s.av,name,48)}`+
    `<div class="chx"><div class="ch1"><b>${esc(name)}</b><time datetime="${c.last_message_at}">${chListTime(c.last_message_at)}</time></div>`+
    `<div class="ch2"><span>${role}</span> · <span>🏷️ ${esc(c.product_name)}</span></div>`+
    `<div class="ch3"><p>${esc(c.last_message_text||'')}</p>${n?`<i class="bdg">${n>99?'99+':n}</i>`:''}</div></div></a>`;
}
function chListPaint(full){
  const v=CH.view;if(!v||v.type!=='list')return;
  const all=[...CH.convs.values()].filter(c=>c.last_message_at)   // диалоги без сообщений в списке не показываем
    .sort((a,b)=>new Date(b.last_message_at)-new Date(a.last_message_at)||b.id-a.id);
  if(full||!document.getElementById('chl')){
    app.innerHTML=`<div class="bar"><h1>Чаты</h1></div><div id="chst" class="chs" role="status" hidden></div>`+
      `<input type="search" id="chq" class="chq" placeholder="Поиск по имени, товару или сообщению" aria-label="Поиск по чатам" autocomplete="off"><div class="chl" id="chl"></div>`;
    const q=$('#chq');q.value=v.q;
    q.oninput=()=>{v.q=q.value;chListPaint()};
    chStatus();
  }
  $('#chq').hidden=all.length<5;
  const q=v.q.trim().toLowerCase();
  const rows=q?all.filter(c=>{const s=S.sellers.get(chPeerId(c));
    return [s&&s.name,c.product_name,c.last_message_text].some(t=>t&&t.toLowerCase().includes(q))}):all;
  $('#chl').innerHTML=rows.length?rows.map(chRow).join(''):
    all.length?empty('Ничего не найдено','Попробуйте изменить запрос'):
    empty('Пока нет диалогов','Откройте товар и нажмите «Написать продавцу» — переписка появится здесь','<a class="btn" href="#/">В каталог</a>');
}

/* ---------- страница диалога ---------- */
async function chatPage(id){
  id=+id;
  if(need())return;
  title('Чат');app.onclick=null;app.onkeydown=null;
  app.classList.add('chatm');
  // высота чата = экран минус шапка; шапка может менять высоту (поворот телефона, перенос меню), поэтому следим за ней
  const hd=document.querySelector('header'),setHH=()=>app.style.setProperty('--hh',(hd.offsetHeight||60)+'px');
  setHH();const ro=new ResizeObserver(setHH);ro.observe(hd);
  app.innerHTML=`<div class="chw"><div class="chh sk"></div><div class="chm"></div></div>`;
  const V={type:'dialog',id,conv:null,prod:null,msgs:[],more:false,pend:new Map(),busy:false,newCount:0,firstUnread:null};
  CH.view=V;
  const bail=()=>CH.view!==V;
  V.dispose=()=>ro.disconnect();
  try{V.conv=await chatConv(id)}
  catch(x){
    if(bail())return;
    app.classList.remove('chatm');
    app.innerHTML=empty(x.status===404?'Диалог не найден':'Не удалось загрузить диалог',esc(x.message),'<a class="btn" href="#/chats">К чатам</a>');
    return;
  }
  if(bail())return;
  const conv=V.conv,me=chMe(),peerId=chPeerId(conv),peerIsSeller=peerId===conv.seller_id;
  let peer=S.sellers.get(peerId)||null;
  const pname=()=>peer?peer.name:'Пользователь №'+peerId;

  app.innerHTML=`<div class="chw"><div class="chh" id="chh"></div><div id="chst" class="chs" role="status" hidden></div>`+
    `<div class="chm" id="chm" role="log" aria-live="polite" aria-label="Переписка" tabindex="0"><div id="chlist"></div><div id="chpend"></div></div>`+
    `<button type="button" class="chdn" id="chdn" aria-label="Вниз к новым сообщениям" hidden>↓</button>`+
    `<form class="chc" id="chf" autocomplete="off"><div class="cht"><textarea id="cht" rows="1" maxlength="${CH_MAX}" placeholder="Напишите сообщение…" aria-label="Сообщение" enterkeyhint="send"></textarea><small id="chcn" hidden></small></div>`+
    `<button class="btn" id="chsn" type="submit" aria-label="Отправить" disabled>➤</button></form></div>`;
  chStatus();

  const box=()=>document.getElementById('chm');
  const nearBottom=()=>{const b=box();return !b||b.scrollHeight-b.scrollTop-b.clientHeight<140};
  const toBottom=smooth=>{const b=box();if(b)b.scrollTo({top:b.scrollHeight,behavior:smooth&&!chReduced()?'smooth':'auto'})};
  const pill=()=>{const p=document.getElementById('chdn');if(!p)return;
    const far=!nearBottom();p.hidden=!far;p.textContent=V.newCount?`↓ ${V.newCount} нов.`:'↓'};

  function paintHead(){
    const el=document.getElementById('chh');if(!el)return;
    const prod=V.prod;
    const who=`${ava(peer&&peer.av,pname(),44)}<span><b>${esc(pname())}</b><small>${peerIsSeller?'Продавец':'Покупатель'}</small></span>`;
    el.innerHTML=`<a class="chbk" href="#/chats" aria-label="Все чаты">←</a>`+
      (peerIsSeller?`<a class="chpe" href="#/seller/${peerId}">${who}</a>`:`<div class="chpe">${who}</div>`)+
      `<a class="chpd" href="#/product/${conv.product_id}"><small>Товар${prod&&prod.archived?' · в архиве':''}</small><b>${esc(prod?prod.name:conv.product_name)}</b>${prod?`<em>${byn(prod.price)}</em>`:''}</a>`;
    title('Чат — '+pname());
  }
  paintHead();
  if(!peer)seller(peerId).then(s=>{if(!bail()&&s){peer=s;paintHead()}});
  api('catalog/'+conv.product_id).then(d=>{if(!bail()){V.prod=d.product;paintHead()}}).catch(()=>{});

  /* --- отрисовка сообщений --- */
  function row(m,prev){
    const mine=m.sender_id===me,pend=m.cid!==undefined,failed=m.state==='failed';
    const day=!prev||chDay(prev.created_at)!==chDay(m.created_at)?`<div class="chd"><span>${chDayLabel(m.created_at)}</span></div>`:'';
    const fresh=!pend&&m.id===V.firstUnread?`<div class="chd new" id="chnew"><span>Непрочитанные сообщения</span></div>`:'';
    const cont=prev&&!day&&!fresh&&prev.sender_id===m.sender_id&&new Date(m.created_at)-new Date(prev.created_at)<5*60e3;
    let st='';
    if(mine)st=pend?(failed?'':'<span class="tick" title="Отправляется">🕓</span>')
      :`<span class="tick${m.read_at?' rd':''}" title="${m.read_at?'Прочитано':'Доставлено'}">${m.read_at?'✓✓':'✓'}</span>`;
    return day+fresh+`<div class="chr ${mine?'cmine':'cpeer'}${cont?' cont':''}${failed?' bad':''}" id="${pend?'mc-'+m.cid:'m-'+m.id}">`+
      `<div class="chbub"><p>${chText(m.text)}</p><span class="chmt"><time datetime="${m.created_at}">${chHM(m.created_at)}</time>${st}</span></div>`+
      (failed?`<div class="chfl" role="alert"><span>${esc(m.err||'Не удалось отправить')}</span><button type="button" data-retry="${m.cid}">Повторить</button><button type="button" data-drop="${m.cid}">Удалить</button></div>`:'')+`</div>`;
  }
  const rows=(list,prev)=>list.map((m,i)=>row(m,i?list[i-1]:prev)).join('');
  const lastReal=()=>V.msgs[V.msgs.length-1];
  function paintList(){
    const el=document.getElementById('chlist');if(!el)return;
    el.innerHTML=(V.more?'<button type="button" class="chmore" data-older>Показать более ранние</button>':'')+
      (V.msgs.length?rows(V.msgs):'<div class="chempty"><span>👋</span><p>Напишите первое сообщение — продавец увидит его сразу</p></div>');
    paintPend();
  }
  function paintPend(){
    const el=document.getElementById('chpend');if(!el)return;
    const list=[...V.pend.values()];
    el.innerHTML=rows(list,lastReal());
    const e=document.querySelector('#chlist .chempty');if(e&&list.length)e.remove();
  }
  function dedupePending(){   // сообщение могло дойти, а подтверждение потеряться при обрыве связи
    for(const [cid,p] of V.pend){
      if(p.state==='sending'&&!(p.timer))continue;
      if(V.msgs.some(m=>m.sender_id===me&&m.text===p.text&&new Date(m.created_at)>=new Date(p.created_at)-5000)){clearTimeout(p.timer);V.pend.delete(cid)}
    }
    paintPend();
  }

  /* --- живые сообщения --- */
  V.add=(m,cid)=>{
    const p=cid&&V.pend.get(cid);
    if(p){clearTimeout(p.timer);V.pend.delete(cid)}
    if(V.msgs.some(x=>x.id===m.id)){paintPend();return}   // уже есть (пришло и по сокету, и по REST)
    const mine=m.sender_id===me,stick=nearBottom()||mine;
    const empty0=!V.msgs.length;
    V.msgs.push(m);
    if(empty0)paintList();
    else{document.getElementById('chlist').insertAdjacentHTML('beforeend',row(m,V.msgs[V.msgs.length-2]));paintPend()}
    if(stick)toBottom(true);
    else if(!mine){V.newCount++;pill()}
    if(!mine)V.markRead();
  };
  V.fail=(cid,msg)=>{
    const p=V.pend.get(cid);if(!p)return false;
    clearTimeout(p.timer);p.state='failed';p.err=msg;paintPend();return true;
  };
  V.readAll=()=>{   // собеседник прочитал: мои сообщения получают «✓✓»
    for(const m of V.msgs){
      if(m.sender_id!==me||m.read_at)continue;
      m.read_at=new Date().toISOString();
      const t=document.querySelector(`#m-${m.id} .tick`);
      if(t){t.classList.add('rd');t.textContent='✓✓';t.title='Прочитано'}
    }
  };
  V.markRead=()=>{
    if(!chSeen())return;
    if(!V.msgs.some(m=>m.sender_id!==me&&!m.read_at)&&!conv.unread_count)return;
    for(const m of V.msgs)if(m.sender_id!==me&&!m.read_at)m.read_at=new Date().toISOString();
    conv.unread_count=0;const c=CH.convs.get(id);if(c)c.unread_count=0;
    if(chOpen())CH.ws.send(JSON.stringify({type:'read',conversation_id:id}));   // сервер ответит событием unread
    else api(`chat/conversations/${id}/read`,{method:'POST'}).then(r=>chSetUnread(r.unread_total)).catch(()=>{});
  };
  V.resync=async()=>{   // после переподключения: забираем пропущенное
    try{
      const d=await chatMsgs(id);if(bail())return;
      const known=new Set(V.msgs.map(m=>m.id)),byId=new Map(d.messages.map(m=>[m.id,m]));
      const fresh=d.messages.filter(m=>!known.has(m.id));
      let changed=fresh.length>0;
      for(const m of V.msgs){const n=byId.get(m.id);if(n&&n.read_at!==m.read_at){m.read_at=n.read_at;changed=true}}
      if(fresh.length){
        if(d.has_more&&fresh.length===d.messages.length){V.msgs=d.messages;V.more=true}   // пропущено больше страницы
        else V.msgs.push(...fresh);
      }
      if(changed){const stick=nearBottom();paintList();dedupePending();if(stick)toBottom()}
      V.markRead();
    }catch{}
  };

  /* --- более ранние сообщения --- */
  async function older(){
    if(V.busy||!V.more||!V.msgs.length)return;
    V.busy=true;
    const b=box(),h=b.scrollHeight,top=b.scrollTop;
    try{
      const d=await chatMsgs(id,V.msgs[0].id);if(bail())return;
      V.msgs=[...d.messages,...V.msgs];V.more=d.has_more;
      paintList();b.scrollTop=top+(b.scrollHeight-h);   // оставляем экран на месте
    }catch(x){toast(x.message,1)}
    finally{V.busy=false}
  }
  let raf=0;
  box().addEventListener('scroll',()=>{
    if(raf)return;
    raf=requestAnimationFrame(()=>{raf=0;if(!box())return;
      if(box().scrollTop<120)older();
      if(nearBottom())V.newCount=0;
      pill()});
  },{passive:true});
  box().addEventListener('click',e=>{
    if(e.target.closest('[data-older]'))return older();
    const r=e.target.closest('[data-retry]');if(r)return send(r.dataset.retry);
    const d=e.target.closest('[data-drop]');if(d){V.pend.delete(d.dataset.drop);paintPend()}
  });
  document.getElementById('chdn').onclick=()=>{V.newCount=0;toBottom(true)};

  /* --- отправка --- */
  const ta=document.getElementById('cht'),sn=document.getElementById('chsn'),cn=document.getElementById('chcn');
  function fit(){
    ta.style.height='auto';ta.style.height=Math.min(ta.scrollHeight,140)+'px';
    const n=ta.value.length;
    cn.hidden=n<CH_MAX*.85;cn.textContent=n+'/'+CH_MAX;cn.classList.toggle('over',n>=CH_MAX);
    sn.disabled=!ta.value.trim();
  }
  function send(retryCid){
    let cid=retryCid,p;
    if(cid){p=V.pend.get(cid);if(!p)return;p.state='sending';p.err=null;p.created_at=new Date().toISOString()}
    else{
      const text=ta.value.trim();if(!text)return;
      cid=chUid();p={cid,text,sender_id:me,created_at:new Date().toISOString(),state:'sending'};
      V.pend.set(cid,p);ta.value='';CH.drafts.delete(id);fit();
    }
    paintPend();toBottom(true);
    if(chOpen()){
      CH.ws.send(JSON.stringify({type:'send',conversation_id:id,text:p.text,client_id:cid}));
      p.timer=setTimeout(()=>V.fail(cid,'Нет ответа от сервера. Проверьте соединение'),15000);
    }else{   // сокет не подключён — отправляем обычным запросом
      api(`chat/conversations/${id}/messages`,{method:'POST',body:{text:p.text}}).then(r=>V.add(r.message,cid)).catch(x=>V.fail(cid,x.message));
    }
  }
  ta.value=CH.drafts.get(id)||'';
  ta.oninput=()=>{fit();CH.drafts.set(id,ta.value)};
  ta.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();send()}};
  document.getElementById('chf').onsubmit=e=>{e.preventDefault();send()};
  fit();

  /* --- «прочитано» при возвращении на вкладку --- */
  const onVis=()=>{if(!document.hidden)V.markRead()};
  document.addEventListener('visibilitychange',onVis);addEventListener('focus',onVis);
  V.dispose=()=>{
    ro.disconnect();
    document.removeEventListener('visibilitychange',onVis);removeEventListener('focus',onVis);
    if(ta)CH.drafts.set(id,ta.value);
    for(const p of V.pend.values())clearTimeout(p.timer);
  };

  /* --- первая загрузка истории --- */
  try{
    const d=await chatMsgs(id);if(bail())return;
    V.msgs=d.messages;V.more=d.has_more;
    V.firstUnread=(V.msgs.find(m=>m.sender_id!==me&&!m.read_at)||{}).id||null;
  }catch(x){
    if(bail())return;
    document.getElementById('chlist').innerHTML=empty('Не удалось загрузить сообщения',esc(x.message),retry);
    return;
  }
  paintList();
  const nw=document.getElementById('chnew');
  if(nw)nw.scrollIntoView({block:'start'});else toBottom();
  pill();V.markRead();
  if(matchMedia('(pointer:fine)').matches)ta.focus();
}
