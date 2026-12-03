/* Shopsy — фронтенд (SPA на чистом JS, раздаётся api-gateway из /static)
   Страница оплаты — отдельный pay.html (ссылка /pay.html?token=…), кнопка «Оплатить» — на странице заказа.
   Маршруты (hash): / · /product/:id · /seller/:id · /favourites · /cart · /orders · /order/:id · /my-products · /stats · /new · /notifications · /chats · /chat/:id · /profile · /login · /register
   Поиск товаров продавца — только по ссылке «Все товары» на карточке товара (id продавца в фильтрах каталога не показываем).
   Фото товаров: до 5 штук, отдаёт catalog-service через /gateway/catalog/media/... */

const $=s=>document.querySelector(s),app=$('#app');
const PAGE=20,MAXQ=1000,MAXP=5,MAXB=5*1024*1024,IMG_OK=['image/jpeg','image/png','image/webp'];
const S={unread:0,nf:'unread',me:null,av:null,cats:[],F:{sort_by:'by_date'},tab:'active',sp:'week',sm:'revenue',nt:'my',sellers:new Map(),cart:new Map(),cartU:new Set(),busy:new Set(),cd:null,cs:0,prod:new Map(),sel:new Set(),ci:[]};
// сброс данных пользователя (выход, истёкшая сессия)
const clearMe=()=>{S.unread=0;S.me=null;S.av=null;S.cart=new Map();S.cartU=new Set();S.cd=null;S.cs++;chatDisconnect()};
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const byn=n=>new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2}).format(n)+' Br';
const dt=d=>new Date(d).toLocaleString('ru-RU',{day:'numeric',month:'long',hour:'2-digit',minute:'2-digit'});
const since=d=>new Date(d).toLocaleDateString('ru-RU',{month:'long',year:'numeric'});
const ROLE={customer:'Покупатель',provider:'Продавец',admin:'Администратор'};
const SORTS={by_date:'Сначала новые',by_name:'По названию',by_price_asc:'Сначала дешевле',by_price_desc:'Сначала дороже',by_rating:'По рейтингу'};
const LV={info:'ℹ️',created:'✨',deleted:'🗑️',success:'✅',warning:'⚠️',error:'⛔'};
const OPAGE=10,MAXSTOCK=1000000;
// «мало товара»: меньше 10 / 25 / 50 штук. 0 — «нет в наличии» (отдельно), 50 и больше — ничего не показываем
const lowTier=n=>n<=0?0:n<10?10:n<25?25:n<50?50:0;
const lowTag=p=>{const t=lowTier(p.stock);return t?`<i class="tag low l${t}">Осталось менее ${t} шт.</i>`:''};
const STK=new Map();   // product_id → остаток (запоминаем при отрисовке, чтобы «+» в корзине не превышал наличие)
const STATUS={new:'Новый',pending:'Ожидает оплаты',paid:'Оплачен',completed:'Выполнен',cancelled:'Отменён'};
const pl=(n,a)=>{const m=n%100,d=n%10;return n+' '+(m>10&&m<15?a[2]:d===1?a[0]:d>1&&d<5?a[1]:a[2])};
const isSeller=()=>S.me&&['provider','admin'].includes(S.me.role);
const isOwn=p=>!!S.me&&S.me.id===p.user_id;
const go=p=>location.hash='#'+p;
const title=t=>{S.tt=t;document.title=(CH.unread?`(${CH.unread>99?'99+':CH.unread}) `:'')+(t?t+' — Shopsy':'Shopsy — маркетплейс')};
const hue=s=>Math.abs([...String(s)].reduce((a,c)=>(a*31+c.charCodeAt(0))|0,7))%360;
const avSrc=u=>{const m=/avatars\/[^/?#]+$/.exec(u||'');return m?'/gateway/users/media/'+m[0]:null};
// ссылки в тексте уведомлений (например, на оплату) делаем кликабельными
const linkify=t=>esc(t).replace(/https?:\/\/[^\s<]+/g,u=>`<a href="${u}">${u}</a>`);
const retry='<button class="btn" onclick="route()">Повторить</button>';
const empty=(h,p='',b='')=>`<div class="empty"><h2>${h}</h2><p>${p}</p>${b}</div>`;
const sk=()=>'<div class="grid">'+'<div class="card sk"></div>'.repeat(8)+'</div>';
const fld=(n,l,a='',h='')=>`<label>${l}<input name="${n}" ${a}>${h?`<small>${h}</small>`:''}</label>`;
const ava=(src,name,s)=>src?`<img class="ava" style="width:${s}px;height:${s}px" src="${src}" alt="">`:`<span class="ava" style="width:${s}px;height:${s}px;font-size:${s/2.2}px">${esc((name||'?')[0]).toUpperCase()}</span>`;

function errText(d){
  if(typeof d==='string')return d;
  if(Array.isArray(d))return d.map(e=>(e.msg||'').replace(/^Value error, /,'')).join('. ');
  return 'Что-то пошло не так';
}
async function api(path,o={}){
  const h={};let body=o.body;
  if(body&&!(body instanceof FormData)){h['Content-Type']='application/json';body=JSON.stringify(body)}
  let r;try{r=await fetch('/gateway/'+path,{method:o.method||'GET',headers:h,body,credentials:'same-origin'})}catch{throw new Error('Нет связи с сервером')}
  let d=null;try{d=await r.json()}catch{}
  if(!r.ok){if(r.status===401&&S.me){clearMe();head()}const er=new Error(errText(d&&d.detail));er.status=r.status;throw er}
  return d;
}
function toast(m,bad){const t=document.createElement('div');t.className='toast'+(bad?' bad':'');t.textContent=m;t.setAttribute('role',bad?'alert':'status');$('#toasts').append(t);setTimeout(()=>t.remove(),3500)}

/* ---------- шапка ---------- */
function head(){
  const m=S.me;
  $('#nav').innerHTML=m?`<a href="#/favourites">♡ <span>Избранное</span></a>${isSeller()?'<a href="#/my-products">🏷️ <span>Мои товары</span></a><a href="#/stats">📊 <span>Статистика</span></a>':''}<a href="#/orders">📦 <span>Заказы</span></a><a href="#/cart" aria-label="Корзина">🛒 <span>Корзина</span><i class="bdg" id="cb" hidden></i></a><a href="#/chats" aria-label="Чаты">💬 <span>Чаты</span><i class="bdg" id="chbg" hidden></i></a><a href="#/notifications" aria-label="Уведомления">🔔 <span>Уведомления</span><i class="bdg" id="nb" hidden></i></a><a href="#/profile" class="me">${ava(S.av,m.username,32)}<span>${esc(m.username)}</span></a>`
  :'<a class="btn ghost" href="#/login">Войти</a><a class="btn" href="#/register">Регистрация</a>';
  mark();badge();nbadge();chbadge();
}
function mark(){let p=location.hash.slice(1)||'/';if(p.startsWith('/order/'))p='/orders';if(p.startsWith('/chat/'))p='/chats';if(p.startsWith('/profile'))p='/profile';p='#'+p;document.querySelectorAll('#nav>a:not(.btn)').forEach(a=>a.classList.toggle('on',a.getAttribute('href')===p))}
// счётчик непрочитанных уведомлений у колокольчика; уведомления приходят из очереди, поэтому раз в минуту обновляем
function nbadge(){const b=$('#nb');if(!b)return;b.hidden=!S.unread;b.textContent=S.unread>99?'99+':S.unread}
async function syncUnread(){if(!S.me)return;const d=await api('notifications/my?unread_only=true');S.unread=d.unread_count;nbadge()}
setInterval(()=>{if(S.me&&!document.hidden)syncUnread().catch(()=>{})},60000);
async function boot(){
  try{S.me=(await api('users/me')).user_profile_data;
    try{S.av=avSrc((await api('users/me/avatar')).photo_url)}catch{S.av=null}}
  catch{clearMe()}
  head();
  if(S.me){syncCart().then(paintAll,()=>{});syncUnread().catch(()=>{});chatStart()}   // корзину грузим в фоне, чтобы не задерживать страницу
}
const need=seller=>{if(!S.me){toast('Сначала войдите в аккаунт',1);go('/login');return 1}if(seller&&!isSeller()){go('/');return 1}};

/* ---------- продавцы ---------- */
// Имя продавца берём из users/{id}: название магазина, а если его нет — username.
// Если эндпоинт недоступен — возвращаем null, и интерфейс показывает «Продавец №id».
async function seller(id){
  if(S.sellers.has(id))return S.sellers.get(id);
  if(S.me&&S.me.id===id){const shop=S.me.provider_data&&S.me.provider_data.shop_name;   // про себя всё уже известно
    return {id,username:S.me.username,name:shop&&shop!=='Не указан'?shop:S.me.username,av:S.av,since:S.me.created_at}}
  try{
    const u=(await api('users/'+id)).user_profile_data,shop=u.provider_data&&u.provider_data.shop_name;
    let av=null;try{av=avSrc((await api(`users/${id}/avatar`)).photo_url)}catch{}
    const s={id,username:u.username,name:shop&&shop!=='Не указан'?shop:u.username,av,since:u.created_at};
    S.sellers.set(id,s);return s;
  }catch{return null}
}
const sellerLink=(s,uid,own)=>`<a class="seller" href="#/seller/${uid}">${ava(s&&s.av,s?s.name:'П',44)}<span><small>Продавец${own?' · это вы':''}</small><b>${esc(s?s.name:'Продавец №'+uid)}</b></span><em>Все товары →</em></a>`;

/* ---------- рейтинг и отзывы ---------- */
// отзыв можно оставить только после оплаченного заказа с этим товаром (проверяет сервер); один отзыв на товар, его можно изменить и удалить
const RPAGE=10,MAXREV=2000,REV=['отзыв','отзыва','отзывов'];
const rnum=r=>(Math.round((+r||0)*10)/10).toFixed(1).replace('.',',');
const stars=r=>`<span class="stars" style="--r:${+r||0}" role="img" aria-label="Оценка ${rnum(r)} из 5"></span>`;
const ratingLine=p=>p.reviews_count>0?`<span class="rt">${stars(p.rating_avg)}<b>${rnum(p.rating_avg)}</b><small>(${p.reviews_count})</small></span>`:'';
const headRating=s=>s.reviews_count>0?`<button type="button" class="rtl" data-goto="rv">${ratingLine(s)}<small>${pl(s.reviews_count,REV)}</small></button>`:'<small class="mu">Пока нет отзывов</small>';
const rdate=d=>new Date(d).toLocaleDateString('ru-RU',{day:'numeric',month:'long',year:'numeric'});
const distHTML=s=>{const m=Math.max(1,...Object.values(s.distribution));
  return [5,4,3,2,1].map(i=>{const n=s.distribution[i]||0;return `<div class="dr"><span>${i} ★</span><i><u style="width:${n/m*100}%"></u></i><span>${n}</span></div>`}).join('')};
const revItem=r=>`<article class="rev"><span>${ava(null,r.author_name,38)}</span><div><div class="rh"><b>${esc(r.author_name)}</b><small>${rdate(r.created_at)}${new Date(r.updated_at)-new Date(r.created_at)>1000?' · изменён':''}</small></div>${stars(r.rating)}${r.text?`<p>${esc(r.text)}</p>`:''}</div></article>`;

async function reviews(p,own){
  const box=$('#rv');if(!box)return;
  let items=[],fetched=0,total=0,meta=null,editing=false,rate=0;
  const url=off=>`catalog/${p.id}/reviews?limit=${RPAGE}&offset=${off}`;
  const sync=s=>{p.rating_avg=s.rating_avg;p.reviews_count=s.reviews_count;const h=$('#prt');if(h){h.innerHTML=headRating(s);bindGoto()}};
  const bindGoto=()=>document.querySelectorAll('[data-goto]').forEach(b=>b.onclick=()=>{const e=$('#'+b.dataset.goto);if(e)e.scrollIntoView({behavior:'smooth',block:'start'})});
  const load=async()=>{const d=await api(url(0));items=d.reviews;fetched=d.reviews.length;total=d.total;meta=d;sync(d.summary);paint()};

  function meHTML(){
    const mine=meta.my_review;
    if(!S.me)return `<p class="mu"><a href="#/login">Войдите</a>, чтобы оставить отзыв. Оценить можно товар, который вы купили.</p>`;
    if(mine&&!editing)return `<div class="mine"><div class="rh"><b>Ваш отзыв</b><small>${rdate(mine.created_at)}</small></div>${stars(mine.rating)}${mine.text?`<p>${esc(mine.text)}</p>`:''}<div class="acts"><button type="button" class="btn ghost sm" id="re">Изменить</button><button type="button" class="btn ghost sm" id="rd">Удалить</button></div></div>`;
    if(mine||meta.can_review)return `<form id="rf"><b>${mine?'Изменить отзыв':'Оставить отзыв'}</b><div class="pick" role="radiogroup" aria-label="Оценка">${[1,2,3,4,5].map(i=>`<button type="button" role="radio" aria-checked="false" data-r="${i}" aria-label="${i} из 5">★</button>`).join('')}</div>
      <textarea name="text" rows="4" maxlength="${MAXREV}" placeholder="Расскажите о товаре (необязательно)" aria-label="Текст отзыва">${esc(mine?mine.text||'':'')}</textarea><div class="err"></div>
      <div class="acts"><button class="btn" type="submit">${mine?'Сохранить':'Отправить отзыв'}</button>${mine?'<button type="button" class="btn ghost" id="rc">Отмена</button>':''}</div></form>`;
    return meta.review_block_reason?`<p class="mu">${esc(meta.review_block_reason)}</p>`:'';
  }
  function paint(){
    const s=meta.summary,rest=items.filter(r=>!r.is_mine),left=total-fetched;
    box.innerHTML=`<h2>Отзывы${s.reviews_count?` · ${s.reviews_count}`:''}</h2>
    <div class="rv-top">${s.reviews_count?`<div class="rv-sum"><div class="big">${rnum(s.rating_avg)}</div>${stars(s.rating_avg)}<small>${pl(s.reviews_count,REV)}</small></div><div class="rv-dist">${distHTML(s)}</div>`:'<p class="mu">Пока никто не оценил этот товар</p>'}</div>
    <div class="rv-me">${meHTML()}</div>
    <div class="rv-list">${rest.map(revItem).join('')}</div>${left>0?`<div class="more"><button class="btn ghost" id="rmore">Показать ещё · ${left}</button></div>`:''}`;
    bind();
  }
  function bind(){
    const mine=meta.my_review,e=$('#re'),d=$('#rd'),c=$('#rc'),pk=[...document.querySelectorAll('#rf [data-r]')];
    if(e)e.onclick=()=>{editing=true;paint()};
    if(c)c.onclick=()=>{editing=false;paint()};
    if(d)d.onclick=async()=>{if(!confirm('Удалить ваш отзыв?'))return;d.disabled=true;
      try{await api(`catalog/${p.id}/reviews`,{method:'DELETE'});toast('Отзыв удалён');editing=false;await load()}catch(x){toast(x.message,1);d.disabled=false}};
    if(pk.length){
      rate=mine?mine.rating:0;
      const mark=()=>pk.forEach(b=>{const on=+b.dataset.r<=rate;b.classList.toggle('on',on);b.setAttribute('aria-checked',+b.dataset.r===rate)});
      pk.forEach(b=>b.onclick=()=>{rate=+b.dataset.r;mark()});mark();
      form('rf',async v=>{
        if(!rate)throw new Error('Поставьте оценку от 1 до 5');
        await api(`catalog/${p.id}/reviews`,{method:mine?'PUT':'POST',body:{rating:rate,text:(v.text||'').trim()||null}});
        toast(mine?'Отзыв обновлён':'Спасибо за отзыв!');editing=false;await load()});
    }
    const m=$('#rmore');
    if(m)m.onclick=async()=>{const left=total-fetched;m.disabled=true;m.textContent='Загрузка…';
      try{const d=await api(url(fetched));const ids=new Set(items.map(r=>r.id));
        items=items.concat(d.reviews.filter(r=>!ids.has(r.id)));fetched+=d.reviews.length;total=d.total;paint()}
      catch(x){toast(x.message,1);m.disabled=false;m.textContent='Показать ещё · '+left}};
  }
  await load();
  bindGoto();
}

/* ---------- карточки и списки ---------- */
// фото товара по порядку (position); если фото нет или оно не загрузилось — остаётся градиент с буквой категории
const phs=p=>(p.photos||[]).filter(x=>x&&x.url).sort((a,b)=>a.position-b.position);
const art=(p,i=0)=>{const f=phs(p)[i];
  return `<div class="art" style="--h:${hue(p.type)}"><b>${esc((p.type||'?')[0]).toUpperCase()}</b>${f?`<img src="${esc(f.url)}" alt="${esc(p.name)}" loading="lazy" onerror="this.remove()">`:''}</div>`};
// галерея на странице товара: большое фото, миниатюры; владелец может добавлять и удалять фото
function gallery(p,own){
  const l=phs(p);
  return `<div class="gal"><div id="gm">${art(p,0)}</div>`+
  (l.length>1||(own&&l.length)?`<div class="thumbs">${l.map((f,i)=>`<div class="th${i?'':' on'}"><button type="button" data-ph="${i}" aria-label="Фото ${i+1}"><img src="${esc(f.url)}" alt=""></button>${own?`<button type="button" class="x" data-phdel="${f.id}" aria-label="Удалить фото">✕</button>`:''}</div>`).join('')}</div>`:'')+
  (own?`<div class="addph">${l.length<MAXP?`<label class="btn ghost sm">＋ Добавить фото · ${l.length}/${MAXP}<input id="pu" type="file" accept="image/jpeg,image/png,image/webp" hidden></label>`:`<small class="mu">Загружено максимум фото: ${MAXP}</small>`}<small class="mu">jpeg, png, webp · до 5 МБ</small></div>`:'')+`</div>`;
}
const badFile=f=>!IMG_OK.includes(f.type)?'Допустимы только jpeg, png, webp':f.size>MAXB?'Файл больше 5 МБ':'';
function card(p,extra=''){
  const own=isOwn(p),cc=cartCtl(p);
  return `<article class="card"><a href="#/product/${p.id}" aria-label="${esc(p.name)}">${art(p)}</a>
  ${own||p.archived||p.stock<=0||lowTier(p.stock)?`<div class="tags">${own?`<i class="tag own">Ваш товар · ${p.stock} шт.</i>`:''}${p.archived?'<i class="tag arch">В архиве</i>':''}${p.stock<=0?'<i class="tag arch">Нет в наличии</i>':own?'':lowTag(p)}</div>`:''}
  ${own?'':`<button class="heart${p.is_favorite?' on':''}" data-fav="${p.id}" aria-label="В избранное">${p.is_favorite?'♥':'♡'}</button>`}
  <a class="cb" href="#/product/${p.id}"><small>${esc(p.type)}</small><h3>${esc(p.name)}</h3>${ratingLine(p)}<div class="pr">${byn(p.price)}</div></a>${cc?`<div class="cf">${cc}</div>`:''}${extra}</article>`;
}
const archBtn=p=>`<button class="btn ghost sm" data-arch="${p.id}">${p.archived?'Вернуть из архива':'Убрать в архив'}</button>`;
const gridOf=(list,extra)=>`<div class="grid">${list.map(p=>card(p,extra?extra(p):'')).join('')}</div>`;

// Список с подгрузкой: тянет страницы по PAGE штук, показывает кнопку «Показать ещё».
// Устаревшие ответы (если пользователь быстро менял фильтры) отбрасываются.
async function listing(box,path,params,o={}){
  const my=box._t=(box._t||0)+1;let items=[],total=0;
  const draw=()=>{
    if(!items.length){box.innerHTML=o.empty||empty('Ничего не найдено');return}
    const left=total-items.length;
    box.innerHTML=gridOf(items,o.extra)+(left>0?`<div class="more"><button class="btn ghost" id="more">Показать ещё · ${left}</button></div>`:'');
    const b=box.querySelector('#more');
    if(b)b.onclick=async()=>{b.disabled=true;b.textContent='Загрузка…';
      try{await fetchPage()}catch(x){toast(x.message,1);b.disabled=false;b.textContent='Показать ещё · '+left}};
  };
  async function fetchPage(){
    const u=new URLSearchParams({limit:PAGE,offset:items.length});
    for(const k in params)if(params[k]!=null&&params[k]!=='')u.set(k,params[k]);
    const d=await api(path+'?'+u);
    if(box._t!==my)return;
    const ids=new Set(items.map(p=>p.id));
    items=items.concat(d.catalog.filter(p=>!ids.has(p.id)));total=d.total;
    if(o.onData)o.onData(items,total);
    draw();
  }
  box.innerHTML=sk();
  try{await fetchPage()}catch(x){if(box._t===my)box.innerHTML=empty('Не удалось загрузить',esc(x.message),retry)}
}

document.addEventListener('click',async e=>{
  const f=e.target.closest('[data-fav]');
  if(f){e.preventDefault();
    if(!S.me){toast('Войдите, чтобы добавлять в избранное',1);return go('/login')}
    f.disabled=true;
    try{const r=await api(`catalog/${f.dataset.fav}/toggle_favourite`,{method:'PUT'});
      f.classList.toggle('on',r.is_favorite);
      f.textContent=f.dataset.t?(r.is_favorite?'♥ В избранном':'♡ В избранное'):(r.is_favorite?'♥':'♡');
      if(location.hash==='#/favourites'&&!r.is_favorite){f.closest('.card').remove();if(!$('.card'))route()}
    }catch(x){toast(x.message,1)}finally{f.disabled=false}
  }
  const a=e.target.closest('[data-arch]');
  if(a){a.disabled=true;try{const r=await api(`catalog/${a.dataset.arch}/toggle_archive`,{method:'PUT'});
    toast(r.is_archive?'Товар перемещён в архив':'Товар снова в каталоге');route()}catch(x){toast(x.message,1);a.disabled=false}}
  const ca=e.target.closest('[data-cadd],[data-cinc],[data-cdec]');
  if(ca){e.preventDefault();
    if(!S.me){toast('Войдите, чтобы добавить товар в корзину',1);return go('/login')}
    const id=+(ca.dataset.cadd||ca.dataset.cinc||ca.dataset.cdec);
    return cartStep(id,ca.hasAttribute('data-cdec')?-1:1,ca);
  }
  const rm=e.target.closest('[data-crm]');
  if(rm){rm.disabled=true;const id=+rm.dataset.crm;S.cs++;
    try{await api('orders/basket/'+id,{method:'DELETE'});S.cart.delete(id);S.cartU.delete(id);S.sel.delete(id);badge();cartView();toast('Товар удалён из корзины')}
    catch(x){toast(x.message,1);rm.disabled=false}}
  const by=e.target.closest('[data-buy]');
  if(by){const p=S.prod.get(+by.dataset.buy);if(!p)return;
    if(!S.me){toast('Войдите, чтобы сделать заказ',1);return go('/login')}
    if(!confirm(`Заказать «${p.name}» — 1 шт. за ${byn(p.price)}?`))return;
    by.disabled=true;
    try{const o=await api('orders/order',{method:'POST',body:{items:[{product_id:p.id,quantity:1}],from_basket:false}});toast('Заказ №'+o.id+' оформлен');go('/order/'+o.id)}
    catch(x){toast(x.message,1);by.disabled=false}}
  const co=e.target.closest('[data-checkout]');
  if(co)return checkout(co);
  const t=e.target.closest('[data-tab]');if(t){S.tab=t.dataset.tab;route()}
  const sp=e.target.closest('[data-sp]');if(sp){S.sp=sp.dataset.sp;route()}
  const n=e.target.closest('[data-nt]');if(n){S.nt=n.dataset.nt;route()}
  const nf=e.target.closest('[data-nf]');if(nf){S.nf=nf.dataset.nf;route()}
});

function form(id,fn){
  const f=$('#'+id);
  f.onsubmit=async e=>{e.preventDefault();const b=f.querySelector('[type=submit]'),er=f.querySelector('.err');
    b.disabled=true;er.textContent='';
    try{await fn(Object.fromEntries(new FormData(f)))}catch(x){er.textContent=x.message}finally{b.disabled=false}};
}

/* ---------- каталог ---------- */
// словарь категорий приходит с сервера (catalog-service), один раз за сессию
async function loadCats(){
  if(S.cats.length)return;
  try{S.cats=(await api('catalog/categories')).categories}catch{}
}
// выпадающий список категорий с поиском (подстрока без учёта регистра, как ILIKE '%текст%')
const nrm=t=>String(t).toLowerCase().replace(/ё/g,'е').trim();
function catPicker(host,{value='',all='',name='',placeholder='Выберите категорию',onChange}={}){
  let cur=value;
  host.classList.add('cp');
  host.innerHTML=`${name?`<input type="hidden" name="${name}" value="${esc(cur)}">`:''}<button type="button" class="cp-b" aria-haspopup="listbox" aria-expanded="false"><span></span><i aria-hidden="true">▾</i></button>
  <div class="cp-p" hidden><input type="search" class="cp-s" placeholder="🔍 Поиск категории" aria-label="Поиск категории" autocomplete="off"><ul class="cp-l" role="listbox"></ul></div>`;
  const btn=host.querySelector('.cp-b'),pan=host.querySelector('.cp-p'),q=host.querySelector('.cp-s'),ul=host.querySelector('.cp-l'),hid=host.querySelector('input[type=hidden]');
  const label=()=>{const l=btn.firstElementChild;l.textContent=cur||(all&&!name?all:placeholder);l.classList.toggle('mu',!cur)};
  const draw=()=>{
    const t=nrm(q.value),list=S.cats.filter(c=>!t||nrm(c).includes(t)),rows=(all&&!t?['']:[]).concat(list);
    ul.innerHTML=rows.length?rows.map(c=>`<li role="option" tabindex="-1" data-v="${esc(c)}" aria-selected="${c===cur}" class="${c===cur?'on':''}">${esc(c||all)}</li>`).join(''):'<li class="cp-n">Ничего не найдено</li>'};
  const open=o=>{pan.hidden=!o;btn.setAttribute('aria-expanded',o);if(o){q.value='';draw();q.focus()}};
  const pick=v=>{cur=v;if(hid)hid.value=v;label();open(false);btn.focus();if(onChange)onChange(v)};
  btn.onclick=()=>open(pan.hidden);
  q.oninput=draw;
  ul.onclick=e=>{const li=e.target.closest('li[data-v]');if(li)pick(li.dataset.v)};
  q.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();const li=ul.querySelector('li[data-v]'+(q.value?'':'.on'))||ul.querySelector('li[data-v]');if(li)pick(li.dataset.v)}};
  host.onkeydown=e=>{if(e.key==='Escape'&&!pan.hidden){open(false);btn.focus()}};
  document.addEventListener('click',function h(e){if(!host.isConnected){document.removeEventListener('click',h);return}if(!host.contains(e.target)&&!pan.hidden)open(false)});
  label();
}
async function home(){
  title('');
  await loadCats();
  const F=S.F;
  app.innerHTML=`<div class="bar"><h1>Каталог</h1><span class="bar-r"><span id="cnt" class="mu"></span><button type="button" class="btn ghost sm" id="rst" hidden>✕ Сбросить фильтры</button></span></div>
  <div class="filters"><input id="fn" type="search" placeholder="🔍 Поиск по названию" aria-label="Поиск по названию" value="${esc(F.name||'')}"><input id="f1" type="number" min="0" placeholder="Цена от" aria-label="Цена от" value="${F.min_price??''}"><input id="f2" type="number" min="0" placeholder="Цена до" aria-label="Цена до" value="${F.max_price??''}"><select id="fs" aria-label="Сортировка">${Object.entries(SORTS).map(([k,v])=>`<option value="${k}"${k===F.sort_by?' selected':''}>${v}</option>`).join('')}</select></div>
  <div id="chips" class="cp"></div><div id="grid"></div>`;
  let t;const num=v=>v===''?undefined:Math.floor(v);
  const upd=()=>{F.name=$('#fn').value.trim()||undefined;F.min_price=num($('#f1').value);F.max_price=num($('#f2').value);F.sort_by=$('#fs').value;syncReset();clearTimeout(t);t=setTimeout(load,300)};
  ['#fn','#f1','#f2','#fs'].forEach(s=>$(s).oninput=upd);
  catPicker($('#chips'),{all:'Все категории',value:F.type||'',onChange:v=>{F.type=v||undefined;syncReset();load()}});
  $('#rst').onclick=resetF;syncReset();
  await load();
}
// фильтры считаются «включёнными», если хоть что-то отличается от значений по умолчанию
const dirty=()=>{const F=S.F;return !!(F.name||F.type||F.min_price!=null||F.max_price!=null||F.sort_by!=='by_date')};
function syncReset(){const b=$('#rst');if(b)b.hidden=!dirty()}
function resetF(){S.F={sort_by:'by_date'};home()}
async function load(){
  const F=S.F,g=$('#grid');if(!g)return;
  if(F.min_price!=null&&F.max_price!=null&&F.max_price<F.min_price){g.innerHTML=empty('Проверьте цену','Максимальная цена меньше минимальной');return}
  await listing(g,'catalog',F,{
    onData:(items,total)=>{const c=$('#cnt');if(c)c.textContent='Найдено: '+total},
    empty:empty('Ничего не найдено','Попробуйте изменить поиск или фильтры','<button class="btn" onclick="resetF()">Сбросить фильтры</button>')
  });
}

async function product(id){
  app.innerHTML=sk();
  const {product:p}=await api('catalog/'+id),own=isOwn(p);S.prod.set(p.id,p);
  title(p.name);
  app.innerHTML=`<a class="back" href="#/">← В каталог</a><div class="pd">${gallery(p,own)}<div><span class="tag">${esc(p.type)}</span>${own?'<i class="tag own">Ваш товар</i>':''}${p.archived?'<i class="tag arch">В архиве</i>':''}
  <h1>${esc(p.name)}</h1><div id="prt">${headRating(p)}</div><div class="pr big">${byn(p.price)}</div>${stockLine(p)}<p class="desc">${esc(p.description)||'<span class="mu">Описание не указано</span>'}</p>
  <div id="sl" data-uid="${p.user_id}">${sellerLink(S.sellers.get(p.user_id)||null,p.user_id,own)}</div>
  <div class="acts">${own?archBtn(p):cartCtl(p,1)+buyBtn(p)+chatBtn(p)+`<button class="btn ghost${p.is_favorite?' on':''}" id="pf" data-fav="${p.id}" data-t="1">${p.is_favorite?'♥ В избранном':'♡ В избранное'}</button>`}</div></div></div><section class="panel rvs" id="rv" aria-live="polite"><div class="sk rvsk"></div></section>`;
  if(own)form('sf',async v=>{const n=Number(v.stock);
    if(!Number.isInteger(n)||n<0||n>MAXSTOCK)throw new Error(`Количество — целое число от 0 до ${MAXSTOCK}`);
    await api(`catalog/${p.id}/stock`,{method:'PATCH',body:{stock:n}});toast('Количество обновлено');route()});
  const th=[...document.querySelectorAll('[data-ph]')];
  th.forEach(b=>b.onclick=()=>{$('#gm').innerHTML=art(p,+b.dataset.ph);th.forEach(x=>x.parentNode.classList.toggle('on',x===b))});
  document.querySelectorAll('[data-phdel]').forEach(b=>b.onclick=async()=>{
    if(!confirm('Удалить это фото?'))return;b.disabled=true;
    try{await api(`catalog/${p.id}/photos/${b.dataset.phdel}`,{method:'DELETE'});toast('Фото удалено');route()}catch(x){toast(x.message,1);b.disabled=false}});
  document.querySelectorAll('[data-chatp]').forEach(b=>b.onclick=()=>chatOpenWith(p,b));
  const pu=$('#pu');
  if(pu)pu.onchange=async()=>{const f=pu.files[0];if(!f)return;const e=badFile(f);if(e){pu.value='';return toast(e,1)}
    const fd=new FormData();fd.append('file',f);
    try{await api(`catalog/${p.id}/photos`,{method:'POST',body:fd});toast('Фото добавлено');route()}catch(x){toast(x.message,1);pu.value=''}};
  reviews(p,own).catch(x=>{const b=$('#rv');if(b)b.innerHTML=`<h2>Отзывы</h2><p class="mu">Не удалось загрузить отзывы: ${esc(x.message)}</p>`});
  // имя продавца подгружаем отдельно, чтобы не задерживать показ товара
  if(!S.sellers.has(p.user_id))seller(p.user_id).then(s=>{const el=$('#sl');if(s&&el&&el.dataset.uid==p.user_id)el.innerHTML=sellerLink(s,p.user_id,own)});
}

async function sellerPage(id){
  id=+id;app.innerHTML=sk();
  const s=await seller(id),name=s?s.name:'Продавец №'+id,own=S.me&&S.me.id===id;
  title(name);
  app.innerHTML=`<a class="back" href="#/">← В каталог</a>
  <div class="panel prof">${ava(s&&s.av,name,72)}<div style="flex:1"><h1>${esc(name)}</h1><small>${s?'На Shopsy с '+since(s.since):'Информация о продавце недоступна'}</small></div>${own?'<span class="tag own">Это вы</span>':''}</div>
  <div class="bar"><h2>Товары продавца</h2><span id="cnt" class="mu"></span><select id="ss" aria-label="Сортировка" style="width:auto">${Object.entries(SORTS).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></div><div id="grid"></div>`;
  const P={provider_id:id,sort_by:'by_date'};
  const run=()=>listing($('#grid'),'catalog',P,{onData:(_,t)=>{const c=$('#cnt');if(c)c.textContent='Товаров: '+t},empty:empty('У продавца пока нет товаров')});
  $('#ss').onchange=e=>{P.sort_by=e.target.value;run()};
  await run();
}

async function favs(){
  if(need())return;title('Избранное');
  app.innerHTML=`<div class="bar"><h1>Избранное</h1><span id="cnt" class="mu"></span></div><div id="grid"></div>`;
  await listing($('#grid'),'catalog/my_favourites',{},{onData:(_,t)=>{const c=$('#cnt');if(c)c.textContent='Товаров: '+t},
    empty:empty('Здесь пока пусто','Нажмите ♡ на товаре, чтобы он появился здесь','<a class="btn" href="#/">Перейти в каталог</a>')});
}

async function mine(){
  if(need(1))return;title('Мои товары');
  const arch=S.tab==='archive';
  app.innerHTML=`<div class="bar"><h1>Мои товары</h1><a class="btn" href="#/new">+ Добавить товар</a></div>
  <div class="tabs"><button class="chip${arch?'':' on'}" data-tab="active">В продаже</button><button class="chip${arch?' on':''}" data-tab="archive">Архив</button></div><div id="grid"></div>`;
  // «в продаже» — обычный каталог с фильтром по своему id; архив — отдельный эндпоинт
  await listing($('#grid'),arch?'catalog/my_archive':'catalog',arch?{}:{provider_id:S.me.id},{extra:archBtn,
    empty:empty(arch?'Архив пуст':'Вы пока ничего не продаёте',arch?'Скрытые товары появятся здесь':'Добавьте первый товар',arch?'':'<a class="btn" href="#/new">+ Добавить товар</a>')});
}

const PERIODS={day:'За день',week:'За неделю',month:'За месяц',all:'За всё время'};
const PERIOD_HINT={day:'последние 24 часа',week:'последние 7 дней',month:'последние 30 дней',all:'всё время'};
// Статистика продавца: считаются только оплаченные и выполненные заказы; период — по дате оформления заказа
// график продаж: столбики по часам / дням / месяцам (данные приходят с orders-service уже без пропусков)
const MON=['янв','фев','мар','апр','май','июн','июл','авг','сен','окт','ноя','дек'];
function tlabel(t,unit,full){
  const m=/(\d+)-(\d+)-(\d+)T(\d+):/.exec(t),d=+m[3],mo=MON[m[2]-1],y=m[1];
  return unit==='hour'?(full?`${d} ${mo}, ${m[4]}:00`:`${m[4]}:00`):unit==='month'?`${mo} ${y}`:(full?`${d} ${mo} ${y}`:`${d} ${mo}`)}
function niceMax(v){if(v<=0)return 1;const e=10**Math.floor(Math.log10(v)),f=v/e;return ([1,1.2,1.6,2,2.4,3,4,5,6,8].find(k=>f<=k)||10)*e}
function salesChart(tl,unit,metric){
  const W=720,H=260,L=56,R=10,T=14,B=30,w=W-L-R,h=H-T-B,rev=metric==='revenue';
  const val=x=>rev?+x.revenue:x.units,max=niceMax(Math.max(...tl.map(val),0));
  const bw=w/tl.length,bar=Math.max(1,Math.min(40,bw*.7));
  const fmt=n=>rev?byn(n):n+' шт.';
  const grid=[0,.25,.5,.75,1].map(k=>{const y=T+h-h*k;return `<line x1="${L}" x2="${W-R}" y1="${y}" y2="${y}" class="gl"/><text x="${L-8}" y="${y+4}" text-anchor="end" class="gt">${new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2}).format(max*k)}</text>`}).join('');
  const every=Math.ceil(tl.length/7);
  const bars=tl.map((x,i)=>{const v=val(x),bh=v/max*h,cx=L+bw*i+bw/2;
    return `<g class="bg"><rect x="${L+bw*i}" y="${T}" width="${bw}" height="${h}" fill="transparent"/>${v>0?`<rect x="${cx-bar/2}" y="${T+h-bh}" width="${bar}" height="${bh}" rx="3" class="bar"/>`:''}<title>${esc(tlabel(x.t,unit,1))}: ${esc(fmt(v))}${rev?` · ${x.units} шт.`:''}</title></g>`
      +(i%every===0?`<text x="${cx}" y="${H-10}" text-anchor="middle" class="gt">${esc(tlabel(x.t,unit))}</text>`:'')}).join('');
  return `<svg viewBox="0 0 ${W} ${H}" class="chart" role="img" aria-label="График продаж">${grid}${bars}</svg>`;
}
async function stats(){
  if(need(1))return;title('Статистика продаж');
  app.innerHTML=`<div class="bar"><h1>Статистика продаж</h1></div>
  <div class="tabs">${Object.entries(PERIODS).map(([k,v])=>`<button class="chip${S.sp===k?' on':''}" data-sp="${k}">${v}</button>`).join('')}</div><div id="st">${sk()}</div>`;
  const per=S.sp;let d;
  try{d=await api('orders/seller/stats?period='+per)}catch(x){if(per===S.sp)$('#st').innerHTML=empty('Не удалось загрузить',esc(x.message),retry);return}
  if(per!==S.sp)return;   // за время загрузки переключили период — этот ответ уже не нужен
  if(!d.products.length){$('#st').innerHTML=empty('Продаж пока нет','За выбранный период никто не купил ваши товары (учитываются только оплаченные заказы)');return}
  await loadProducts(d.products.map(p=>p.product_id));
  if(per!==S.sp)return;
  const row=p=>{const pr=S.prod.get(p.product_id);
    return `<div class="ord"><div>${pr?`<a href="#/product/${pr.id}"><b>${esc(pr.name)}</b></a>`:`<b>Товар №${p.product_id}</b>`}<small>${pl(p.orders_count,['заказ','заказа','заказов'])} · ${byn(+p.revenue)}</small></div><span class="pr">${p.units_sold} шт.</span></div>`};
  const tl=d.timeline||[],drawChart=()=>{const c=$('#chb');if(c)c.innerHTML=salesChart(tl,d.timeline_unit,S.sm)};
  $('#st').innerHTML=`<div class="stats"><div class="panel"><small>Продано товаров</small><div class="pr big">${d.units_sold} шт.</div></div><div class="panel"><small>Выручка</small><div class="pr big">${byn(+d.revenue)}</div></div><div class="panel"><small>Заказов</small><div class="pr big">${d.orders_count}</div></div></div>
  ${tl.length?`<div class="panel"><div class="bar"><h2>Динамика продаж · ${PERIOD_HINT[per]}</h2><span class="tabs" id="sm">${[['revenue','Выручка'],['units','Штуки']].map(([k,v])=>`<button class="chip${S.sm===k?' on':''}" data-sm="${k}">${v}</button>`).join('')}</span></div><div id="chb"></div></div>`:''}
  <h2>По товарам · ${PERIOD_HINT[per]}</h2>${d.products.map(row).join('')}`;
  drawChart();
  const sm=$('#sm');if(sm)sm.onclick=e=>{const b=e.target.closest('[data-sm]');if(!b)return;S.sm=b.dataset.sm;sm.querySelectorAll('.chip').forEach(x=>x.classList.toggle('on',x===b));drawChart()};
}

async function newp(){
  if(need(1))return;title('Новый товар');
  await loadCats();
  app.innerHTML=`<div class="auth wide"><a class="back" href="#/my-products">← Мои товары</a><h1>Новый товар</h1><form id="nf">${fld('name','Название','required maxlength=100')}
  <label>Категория<div id="tp"></div></label>
  <label>Описание<textarea name="description" rows=5></textarea></label>${fld('price','Цена, Br','type=number min=0 step=0.01 required')}${fld('stock','Количество, шт.',`type=number min=0 max=${MAXSTOCK} step=1 required`,'Сколько штук есть в наличии. Позже можно изменить на странице товара')}
  <label>Фото<input name="photos" type="file" accept="image/jpeg,image/png,image/webp" multiple><small>До ${MAXP} фото · jpeg, png, webp · до 5 МБ каждое</small></label>
  <div class="err"></div><button class="btn" type="submit">Опубликовать</button></form></div>`;
  catPicker($('#tp'),{name:'type'});
  form('nf',async v=>{
    if(!v.type)throw new Error('Выберите категорию из списка');
    const files=[...$('#nf [name=photos]').files];delete v.photos;
    if(files.length>MAXP)throw new Error(`Можно загрузить не больше ${MAXP} фото`);
    for(const f of files){const e=badFile(f);if(e)throw new Error(`${f.name}: ${e}`)}
    v.price=parseFloat(v.price);v.stock=parseInt(v.stock,10);
    if(!Number.isInteger(v.stock)||v.stock<0||v.stock>MAXSTOCK)throw new Error(`Количество — целое число от 0 до ${MAXSTOCK}`);
    const {product:p}=await api('catalog',{method:'POST',body:v});
    let fail=0;
    for(const f of files){const fd=new FormData();fd.append('file',f);   // по одному, чтобы сохранился порядок
      try{await api(`catalog/${p.id}/photos`,{method:'POST',body:fd})}catch{fail++}}
    toast('Товар опубликован');if(fail)toast(`Не удалось загрузить фото: ${fail}. Добавьте их на странице товара`,1);
    go('/product/'+p.id)});
}

/* ---------- корзина (orders-service) ---------- */
// S.cart: product_id → количество. Бэкенд умеет только ДОБАВЛЯТЬ количество (PUT) и удалять позицию (DELETE),
// поэтому «−» сделан как удалить + добавить на 1 меньше (см. cartStep). Когда появится PATCH — заменить в одном месте.
const cq=id=>S.cart.get(id)||0;
function ccHTML(id,full){
  const q=cq(id),b=S.busy.has(id)?' disabled':'';
  if(!q)return `<button type="button" class="btn" data-cadd="${id}"${b}>В корзину</button>`;
  return `<div class="step" role="group" aria-label="Количество в корзине"><button type="button" data-cdec="${id}" aria-label="Убрать одну штуку"${b}>−</button><output aria-live="polite">${q}</output><button type="button" data-cinc="${id}" aria-label="Добавить ещё одну"${b||(q>=MAXQ||q>=(STK.get(id)??MAXQ)?' disabled':'')}>+</button></div>`+(full?'<a class="btn ghost" href="#/cart">Перейти в корзину</a>':'');
}
const stockLine=p=>{STK.set(p.id,p.stock);
  const lt=lowTier(p.stock),own=isOwn(p);
  const t=p.stock<=0?'<span class="stk out">Нет в наличии</span>'
    :own?`<span class="stk">В наличии: ${p.stock} шт.</span>`
    :lt?`<span class="stk low l${lt}"><i class="dot"></i>Осталось менее ${lt} шт.${lt===10?' — скоро закончится':''}</span>`
    :'<span class="stk">В наличии</span>';
  return `<div class="stkrow">${t}</div>`+(isOwn(p)?`<form id="sf" class="stf"><label>Количество на складе<input name="stock" type="number" min="0" max="${MAXSTOCK}" step="1" value="${p.stock}" required></label><button class="btn sm" type="submit">Сохранить</button><div class="err"></div></form>`:'')};
const buyBtn=p=>p.archived||p.stock<=0?'':`<button type="button" class="btn buy" data-buy="${p.id}">Купить сейчас</button>`;
const cartCtl=(p,full)=>{STK.set(p.id,p.stock);return cartCtl0(p,full)};
const cartCtl0=(p,full)=>isOwn(p)?'':p.archived?'<small class="mu">Товар в архиве</small>':p.stock<=0?'<small class="mu">Нет в наличии</small>':`<div class="cc" data-cc="${p.id}"${full?' data-full="1"':''}>${ccHTML(p.id,full)}</div>`;
const paintOne=el=>{el.innerHTML=ccHTML(+el.dataset.cc,el.dataset.full)};
const paint=id=>document.querySelectorAll(`[data-cc="${id}"]`).forEach(paintOne);
const paintAll=()=>document.querySelectorAll('[data-cc]').forEach(paintOne);
function badge(){
  const b=$('#cb');if(!b)return;let n=0;
  S.cart.forEach((q,id)=>{if(!S.cartU.has(id))n+=q});
  b.hidden=!n;b.textContent=n>99?'99+':n;
}
// Загрузка корзины. «Корзина не найдена» = у пользователя ещё не было корзины, это не ошибка.
async function syncCart(){
  if(!S.me)return null;
  const my=++S.cs;let d;
  try{d=await api('orders/basket')}catch(x){if(x.message==='Корзина не найдена')d={items:[],count:0,total:0};else throw x}
  if(my===S.cs&&S.me){S.cart=new Map(d.items.map(i=>[i.product_id,i.quantity]));S.cartU=new Set(d.items.filter(i=>!i.available).map(i=>i.product_id));badge()}
  return d;
}
async function cartStep(id,d,btn){
  if(S.busy.has(id))return;
  const keep=btn&&document.activeElement===btn;   // вернём фокус клавиатурным пользователям после перерисовки
  S.busy.add(id);S.cs++;paint(id);
  try{
    const q=cq(id);
    if(d>0){
      const r=await api('orders/basket',{method:'PUT',body:{product_id:id,quantity:1}});
      S.cart.set(id,r.quantity);if(!q)toast('Добавлено в корзину');
    }else{
      await api('orders/basket/'+id,{method:'DELETE'});S.cart.delete(id);
      if(q>1){
        try{const r=await api('orders/basket',{method:'PUT',body:{product_id:id,quantity:q-1}});S.cart.set(id,r.quantity)}
        catch(x){await syncCart().catch(()=>{});throw x}
      }
    }
  }catch(x){toast(x.message,1)}
  finally{
    S.busy.delete(id);paint(id);badge();
    if(S.cd&&location.hash==='#/cart')cartView();
    if(keep){const q=cq(id),el=document.querySelector(`[data-cc="${id}"] ${q?(d>0?'[data-cinc]':'[data-cdec]'):'[data-cadd]'}`);if(el)el.focus()}
  }
}
async function cart(){
  if(need())return;title('Корзина');app.innerHTML=sk();
  S.cd=await syncCart();S.sel=new Set(S.cd.items.filter(i=>i.available).map(i=>i.product_id));cartView();
}
function cartLine(i){
  const p=i.product,id=i.product_id,ck=(on,dis)=>`<input type="checkbox" data-csel="${id}" aria-label="Выбрать для заказа"${on?' checked':''}${dis?' disabled':''}>`;
  if(!p)return `<div class="ci sel off">${ck(0,1)}<div class="art" style="--h:0"><b>?</b></div><div class="cm"><b>Товар №${id}</b><small class="offn">Товар больше не продаётся</small></div><div class="cr"><button type="button" class="lnk" data-crm="${id}">Удалить</button></div></div>`;
  const off=!i.available;STK.set(p.id,p.stock);
  return `<div class="ci sel${off?' off':''}">${ck(!off&&S.sel.has(id),off)}<a class="th2" href="#/product/${p.id}" aria-label="${esc(p.name)}">${art(p)}</a>
  <div class="cm"><a href="#/product/${p.id}"><b>${esc(p.name)}</b></a><small>${esc(p.type)}</small>${off?`<small class="offn">${p.archived?'Товар в архиве':'Нет в наличии'} — его нельзя заказать</small>`:`<small>${byn(p.price)} за шт.</small>`}${!off&&i.quantity>p.stock?`<small class="offn">В наличии только ${p.stock} шт. — уменьшите количество</small>`:''}</div>
  <div class="cr">${off?'':`<div class="cc" data-cc="${p.id}">${ccHTML(p.id)}</div><div class="pr">${byn(p.price*i.quantity)}</div>`}<button type="button" class="lnk" data-crm="${id}">Удалить</button></div></div>`;
}
// Рисует корзину из S.cd (ответ сервера) и S.cart (актуальные количества) — без лишних запросов при каждом клике на +/−
function cartView(){
  if(!S.cd)return;
  S.ci=S.cd.items.filter(i=>S.cart.has(i.product_id)).map(i=>({...i,quantity:S.cart.get(i.product_id)}));
  if(!S.ci.length){app.innerHTML='<div class="bar"><h1>Корзина</h1></div>'+empty('В корзине пусто','Добавьте товары из каталога — они появятся здесь','<a class="btn" href="#/">Перейти в каталог</a>');return}
  const ok=S.ci.filter(i=>i.available);
  app.innerHTML=`<div class="bar"><h1>Корзина</h1><button type="button" class="btn ghost sm" id="cclr">Очистить корзину</button></div>
  <div class="cart"><div>${ok.length?'<label class="chk"><input type="checkbox" id="csa"> Выбрать все</label>':''}${S.ci.map(cartLine).join('')}</div><aside class="panel sum" id="sum"></aside></div>`;
  paintSum();
  $('#cclr').onclick=async()=>{
    if(!confirm('Удалить все товары из корзины?'))return;S.cs++;
    try{await api('orders/basket',{method:'DELETE'});S.cart=new Map();S.cartU=new Set();S.sel=new Set();badge();cartView();toast('Корзина очищена')}catch(x){toast(x.message,1)}};
}
// сумма и кнопка заказа считаются только по отмеченным товарам; список при этом не перерисовываем
const picked=()=>S.ci.filter(i=>i.available&&S.sel.has(i.product_id));
function paintSum(){
  const el=$('#sum');if(!el)return;
  const ok=S.ci.filter(i=>i.available),sel=picked(),off=S.ci.length-ok.length;
  const units=sel.reduce((n,i)=>n+i.quantity,0),total=Math.round(sel.reduce((n,i)=>n+i.product.price*i.quantity,0)*100)/100;
  const hint=!sel.length?'Выберите хотя бы один товар':sel.length<ok.length?'Остальные товары останутся в корзине':'';
  el.innerHTML=`<h2>Ваш заказ</h2><div class="row"><span>Выбрано</span><span>${units} шт.</span></div><div class="row"><span>Итого</span><span class="pr">${byn(total)}</span></div>
  ${off?`<small>Недоступных товаров: ${off}. Их нельзя заказать.</small>`:''}
  <button type="button" class="btn" data-checkout${sel.length?'':' disabled'}>Оформить заказ</button>${hint?`<small class="mu">${hint}</small>`:''}`;
  const sa=$('#csa');if(sa){sa.checked=ok.length>0&&sel.length===ok.length;sa.indeterminate=sel.length>0&&sel.length<ok.length}
}
document.addEventListener('change',e=>{
  const c=e.target.closest('[data-csel]');
  if(c){c.checked?S.sel.add(+c.dataset.csel):S.sel.delete(+c.dataset.csel);paintSum()}
  if(e.target.id==='csa'){const on=e.target.checked;
    S.ci.forEach(i=>{if(i.available)on?S.sel.add(i.product_id):S.sel.delete(i.product_id)});
    document.querySelectorAll('[data-csel]:not(:disabled)').forEach(x=>x.checked=on);paintSum()}
});
// Оформление выбранных позиций: количество берём из корзины, сервер сам удалит их из корзины (from_basket)
async function checkout(btn){
  const sel=picked();if(!sel.length)return;
  if(S.busy.size)return toast('Подождите, корзина обновляется',1);
  btn.disabled=true;
  try{
    const o=await api('orders/order',{method:'POST',body:{items:sel.map(i=>({product_id:i.product_id,quantity:i.quantity})),from_basket:true}});
    S.cs++;sel.forEach(i=>{S.cart.delete(i.product_id);S.cartU.delete(i.product_id);S.sel.delete(i.product_id)});badge();
    toast('Заказ №'+o.id+' оформлен');go('/order/'+o.id);
  }catch(x){
    toast(x.message,1);
    try{S.cd=await syncCart();if(location.hash==='#/cart')cartView()}catch{btn.disabled=false}
  }
}

/* ---------- заказы (orders-service) ---------- */
// В заказе хранятся только id товара, цена на момент заказа и количество, поэтому названия и фото берём из каталога (кэш S.prod).
async function loadProducts(ids){
  const miss=[...new Set(ids)].filter(id=>!S.prod.has(id));
  await Promise.allSettled(miss.map(async id=>S.prod.set(id,(await api('catalog/'+id)).product)));
}
const stTag=s=>`<i class="tag st-${esc(s)}">${esc(STATUS[s]||s)}</i>`;
const unitsOf=o=>o.items.reduce((n,i)=>n+i.quantity,0);
async function orders(){
  if(need())return;title('Мои заказы');
  app.innerHTML='<div class="bar"><h1>Мои заказы</h1></div><div id="ol"></div>';
  const box=$('#ol');let list=[],more=false;
  const draw=()=>{
    if(!list.length){box.innerHTML=empty('Заказов пока нет','Оформите первый заказ — он появится здесь','<a class="btn" href="#/">Перейти в каталог</a>');return}
    box.innerHTML=list.map(o=>`<a class="ord" href="#/order/${o.id}"><div><b>Заказ №${o.id}</b><small>${dt(o.created_at)} · ${pl(o.items.length,['позиция','позиции','позиций'])}, ${unitsOf(o)} шт.</small></div>${stTag(o.status)}<span class="pr">${byn(+o.total)}</span></a>`).join('')+(more?'<div class="more"><button class="btn ghost" id="more">Показать ещё</button></div>':'');
    const b=$('#more');
    if(b)b.onclick=async()=>{b.disabled=true;b.textContent='Загрузка…';try{await page()}catch(x){toast(x.message,1);b.disabled=false;b.textContent='Показать ещё'}};
  };
  async function page(){
    const d=await api('orders/order?'+new URLSearchParams({limit:OPAGE,offset:list.length})),ids=new Set(list.map(o=>o.id));
    list=list.concat(d.filter(o=>!ids.has(o.id)));more=d.length===OPAGE;draw();
  }
  box.innerHTML=sk();await page();
}
async function orderPage(id){
  if(need())return;app.innerHTML=sk();
  let o;
  try{o=await api('orders/order/'+id)}
  catch(x){if(x.status===404){title('Заказ не найден');app.innerHTML=empty('Заказ не найден','Проверьте номер: чужие заказы здесь не показываются','<a class="btn" href="#/orders">К моим заказам</a>');return}throw x}
  title('Заказ №'+o.id);
  await loadProducts(o.items.map(i=>i.product_id));
  const line=i=>{const p=S.prod.get(i.product_id);
    return `<div class="ci">${p?`<a class="th2" href="#/product/${p.id}" aria-label="${esc(p.name)}">${art(p)}</a>`:'<div class="art" style="--h:0"><b>?</b></div>'}<div class="cm">${p?`<a href="#/product/${p.id}"><b>${esc(p.name)}</b></a><small>${esc(p.type)}</small>`:`<b>Товар №${i.product_id}</b><small>Информация о товаре недоступна</small>`}<small>${byn(+i.unit_price)} × ${i.quantity} шт.</small></div><div class="cr"><div class="pr">${byn(+i.unit_price*i.quantity)}</div></div></div>`};
  app.innerHTML=`<a class="back" href="#/orders">← Мои заказы</a><div class="bar"><h1>Заказ №${o.id}</h1>${stTag(o.status)}</div>
  <div class="cart"><div>${o.items.map(line).join('')}</div><aside class="panel sum"><h2>Детали заказа</h2><div class="row"><span>Оформлен</span><span>${dt(o.created_at)}</span></div><div class="row"><span>Товаров</span><span>${unitsOf(o)} шт.</span></div><div class="row"><span>Итого</span><span class="pr">${byn(+o.total)}</span></div><div class="payb" id="payb"></div><small>Цены зафиксированы на момент оформления</small></aside></div>`;
  if(o.status==='new'||o.status==='pending')payBlock(o.id);
}
// Кнопка «Оплатить»: ссылку на оплату даёт payments-service. Платёж создаётся по событию, поэтому сразу после заказа его может ещё не быть.
async function payBlock(id){
  let p;try{p=await api('payments/order/'+id)}catch{return}
  const el=$('#payb');if(!el||p.status!=='pending')return;
  el.innerHTML=`<a class="btn" href="/pay.html?token=${encodeURIComponent(p.pay_token)}">Оплатить ${esc(p.currency==='BYN'?new Intl.NumberFormat('ru-RU',{minimumFractionDigits:2,maximumFractionDigits:2}).format(p.amount)+' Br':new Intl.NumberFormat('ru-RU',{style:'currency',currency:p.currency}).format(p.amount))}</a><small class="mu">Оплатить можно до ${dt(p.expires_at)}</small>`;
}

/* ---------- уведомления ---------- */
// Фильтр «Все / Непрочитанные» работает на сервере (?unread_only=true). Прочитать можно только свои уведомления:
// по одному (клик по всей карточке → PATCH notifications/{id}/read) или все сразу (POST notifications/my/read_all).
// По умолчанию показываются непрочитанные.
async function notes(){
  if(need())return;title('Уведомления');app.innerHTML=sk();
  const adm=S.me.role==='admin',all=adm&&S.nt==='all',un=S.nf==='unread';
  const d=await api((all?'notifications':'notifications/my')+(un?'?unread_only=true':''));
  let list=(all?d.notifications:d.notifications.filter(x=>x.user_id===S.me.id)).sort((a,b)=>b.id-a.id);
  if(!all){S.unread=d.unread_count;nbadge()}
  const draw=()=>{
    const left=all?0:S.unread;
    app.innerHTML=`<div class="bar"><h1>Уведомления</h1>${left?'<button type="button" class="btn ghost sm" data-nreadall>Прочитать все · '+left+'</button>':''}</div>`+
    (adm?`<div class="tabs"><button class="chip${all?'':' on'}" data-nt="my">Мои</button><button class="chip${all?' on':''}" data-nt="all">Все пользователи</button></div>`:'')+
    `<div class="tabs"><button class="chip${un?' on':''}" data-nf="unread">Непрочитанные${!all&&S.unread?' · '+S.unread:''}</button><button class="chip${un?'':' on'}" data-nf="all">Все</button></div>`+
    (list.length?list.map(x=>{const rd=x.is_read,can=!all&&!rd;return `<div class="nt${rd?'':' u'}${can?' click':''}"${can?` data-nread="${x.id}" role="button" tabindex="0" title="Нажмите, чтобы отметить прочитанным"`:''}><span>${LV[x.level]||'ℹ️'}</span><div><b>${esc(x.title)}</b><p>${linkify(x.text)}</p><small>${dt(x.created_at)}${all?` · пользователь №${x.user_id}`:''}</small></div><em class="ns ${rd?'rd':'nw'}">${rd?'✓ Прочитано':'● Не прочитано'}</em></div>`}).join('')
      :un?empty('Всё прочитано','Новые уведомления появятся здесь'):empty('Уведомлений нет','Здесь будут важные события вашего аккаунта'));
  };
  draw();
  const act=async e=>{
    const b=e.target.closest('[data-nread],[data-nreadall]');if(!b||b.dataset.busy)return;
    b.dataset.busy=1;
    try{
      if(b.hasAttribute('data-nreadall')){await api('notifications/my/read_all',{method:'POST'});list.forEach(n=>n.is_read=true);S.unread=0}
      else{const id=+b.dataset.nread,r=await api(`notifications/${id}/read`,{method:'PATCH'});S.unread=r.unread_count;const n=list.find(n=>n.id===id);if(n)n.is_read=true}
      if(un)list=list.filter(n=>!n.is_read);   // в «Непрочитанных» прочитанное сразу исчезает
      nbadge();draw();
    }catch(err){toast(err.message,1);delete b.dataset.busy}
  };
  app.onclick=act;
  app.onkeydown=e=>{if((e.key==='Enter'||e.key===' ')&&e.target.matches('[data-nread]')){e.preventDefault();act(e)}};
}

/* ---------- аккаунт ---------- */
// Страница ввода 6-значного кода из письма. ok(код) — подтверждение, again() — «отправить повторно» (пауза 60 с).
function codePage({h,sub,ok,again,back}){
  title(h);
  app.innerHTML=`<div class="auth codep"><div class="cico">✉️</div><h1>${h}</h1><small>${sub}</small><form id="cf"><input class="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength=6 pattern="\\d{6}" required autofocus placeholder="••••••" aria-label="Код из письма"><div class="err"></div><button class="btn" type="submit">Подтвердить</button></form><div class="alt"><button type="button" class="btn ghost" id="rs">Отправить код ещё раз</button><a href="${back}">← Назад</a></div></div>`;
  const ci=$('#cf .code');ci.oninput=()=>{ci.value=ci.value.replace(/\D/g,'').slice(0,6)};
  form('cf',async v=>{
    v.code=v.code.trim();
    if(!/^\d{6}$/.test(v.code))throw new Error('Код — 6 цифр');
    await ok(v.code);
  });
  const rs=$('#rs');
  rs.onclick=async()=>{rs.disabled=true;try{const r=await again();toast(r&&r.msg||'Код отправлен повторно')}catch(x){toast(x.message,1)}setTimeout(()=>{rs.disabled=false},3000)};
}
function login(){
  title('Вход');
  app.innerHTML=`<div class="auth"><h1>Вход</h1><small>Рады видеть вас снова</small><form id="lf">${fld('username','Имя пользователя',`required autocomplete=username value="${esc(S.pre||'')}"`)}${fld('password','Пароль','type=password required autocomplete=current-password')}<div class="err"></div><button class="btn" type="submit">Войти</button></form><div class="alt"><a href="#/forgot">Забыли пароль?</a><small>Нет аккаунта? <a href="#/register" style="color:var(--ac)">Зарегистрироваться</a></small></div></div>`;
  form('lf',async v=>{
    const r=await api('users/login',{method:'POST',body:v});
    if(r&&r.two_fa_required)return codePage({h:'Подтверждение входа',sub:'Мы отправили код на вашу почту. Введите его, чтобы войти.',back:'#/login',
      ok:async code=>{await api('users/login/2fa',{method:'POST',body:{code}});S.pre='';await boot();toast('Добро пожаловать!');go('/')},
      again:()=>api('users/login/2fa/resend',{method:'POST'})});
    S.pre='';await boot();toast('Добро пожаловать!');go('/');
  });
}
function register(){
  title('Регистрация');
  app.innerHTML=`<div class="auth"><h1>Регистрация</h1><small>Создайте аккаунт покупателя</small><form id="rf">${fld('username','Имя пользователя','required minlength=3 autocomplete=username','Минимум 3 символа: буквы, цифры и _')}${fld('email','Почта','type=email required autocomplete=email')}${fld('password','Пароль','type=password required minlength=6 autocomplete=new-password','Минимум 6 символов, заглавная буква и цифра')}<div class="err"></div><button class="btn" type="submit">Создать аккаунт</button></form><small>Уже есть аккаунт? <a href="#/login" style="color:var(--ac)">Войти</a></small></div>`;
  form('rf',async v=>{
    if(!/^[A-Za-zА-Яа-яЁё0-9_]{3,}$/.test(v.username))throw new Error('Имя: буквы, цифры и _, минимум 3 символа');
    if(!/[A-ZА-ЯЁ]/.test(v.password))throw new Error('Пароль должен содержать заглавную букву');
    if(!/\d/.test(v.password))throw new Error('Пароль должен содержать цифру');
    await api('users/registration',{method:'POST',body:v});
    codePage({h:'Подтвердите почту',sub:'Мы отправили 6-значный код на '+esc(v.email)+'. Он действует 10 минут.',back:'#/register',
      ok:async code=>{await api('users/registration/verify_email',{method:'POST',body:{code}});S.pre=v.username;toast('Аккаунт создан! Теперь войдите');go('/login')},
      again:()=>api('users/registration/verify_email/resend_code',{method:'POST'})});
  });
}
function forgot(){
  title('Восстановление пароля');
  app.innerHTML=`<div class="auth"><h1>Забыли пароль?</h1><small>Укажите почту — пришлём ссылку для сброса</small><form id="ff">${fld('email','Почта','type=email required autocomplete=email')}<div class="err"></div><button class="btn" type="submit">Отправить ссылку</button></form><small><a href="#/login" style="color:var(--ac)">← Ко входу</a></small></div>`;
  form('ff',async v=>{const r=await api('users/forgot_password',{method:'POST',body:{email:v.email.trim()}});toast(r.msg);go('/login')});
}
function resetPwd(){
  title('Новый пароль');
  const token=new URLSearchParams(location.hash.split('?')[1]||'').get('token');
  if(!token){app.innerHTML=empty('Ссылка недействительна','Запросите новую','<a class="btn" href="#/forgot">Восстановить пароль</a>');return}
  app.innerHTML=`<div class="auth"><h1>Новый пароль</h1><form id="rp">${fld('new_password','Новый пароль','type=password required minlength=6 autocomplete=new-password','Минимум 6 символов, заглавная буква и цифра')}${fld('repeat','Повторите пароль','type=password required autocomplete=new-password')}<div class="err"></div><button class="btn" type="submit">Сохранить</button></form></div>`;
  form('rp',async v=>{
    if(v.new_password!==v.repeat)throw new Error('Пароли не совпадают');
    if(!/[A-ZА-ЯЁ]/.test(v.new_password))throw new Error('Пароль должен содержать заглавную букву');
    if(!/\d/.test(v.new_password))throw new Error('Пароль должен содержать цифру');
    const r=await api('users/reset_password',{method:'POST',body:{token,new_password:v.new_password}});toast(r.msg);go('/login');
  });
}
// Профиль: сверху только данные и кнопка «Изменить данные». Всё редактирование — на отдельных страницах
// #/profile/edit (список действий) и #/profile/edit/{name|email|password|settings|shop|photo}.
async function profile(){
  if(need())return;title('Профиль');app.innerHTML=sk();
  const {settings:s}=await api('users/me/settings'),m=S.me,pd=m.provider_data;
  app.innerHTML=`<div class="panel prof">${ava(S.av,m.username,84)}<div style="flex:1"><h1>${esc(m.username)}</h1><span class="tag">${ROLE[m.role]||esc(m.role)}</span><div><small>На Shopsy с ${since(m.created_at)}</small></div></div><a class="btn" href="#/profile/edit">Изменить данные</a></div>
  <div class="panel"><h2>Данные аккаунта</h2><div class="row"><span>Почта</span><span>${esc(m.email)}${s.show_email?'':' <small>(скрыта от других)</small>'}</span></div><div class="row"><span>Дата регистрации</span><span>${dt(m.created_at)}</span></div>
  <div class="row"><span>Показывать почту другим</span><span>${s.show_email?'Да':'Нет'}</span></div><div class="row"><span>Двухфакторная защита</span><span>${s.two_fa_enabled?'Включена':'Выключена'}</span></div></div>
  ${pd?`<div class="panel"><h2>Магазин</h2><div class="row"><span>Название</span><span>${esc(pd.shop_name)}</span></div><div class="row"><span>Адрес магазина</span><span>${esc(pd.shop_address)}</span></div><div class="row"><span>Адрес склада</span><span>${esc(pd.warehouse_address)}</span></div><div class="row"><span>Страница продавца</span><span><a href="#/seller/${m.id}" style="color:var(--ac)">Посмотреть, как видят покупатели →</a></span></div></div>`
  :`<div class="panel"><h2>Хотите продавать?</h2><small>Заполните данные магазина — и сможете публиковать товары</small><form id="pf2">${fld('shop_name','Название магазина','required minlength=3 maxlength=100')}${fld('shop_address','Адрес магазина','required minlength=3 maxlength=100')}${fld('warehouse_address','Адрес склада','required minlength=3 maxlength=100')}<div class="err"></div><button class="btn" type="submit">Стать продавцом</button></form></div>`}
  <button class="btn ghost" id="lo">Выйти из аккаунта</button>`;
  $('#lo').onclick=async()=>{try{await api('users/logout',{method:'POST'})}catch{}clearMe();head();toast('Вы вышли из аккаунта');go('/')};
  if(!pd)form('pf2',async v=>{await api('users/registration/as_provider',{method:'POST',body:v});S.sellers.delete(m.id);await boot();toast('Теперь вы продавец!');route()});
}

// «Изменить данные»: список действий и страница для каждого. После сохранения перечитываем профиль (boot) и возвращаемся в профиль.
async function profileEdit(sec){
  if(need())return;
  const m=S.me,pd=m.provider_data;
  const done=async msg=>{S.sellers.delete(m.id);await boot();toast(msg);go('/profile')};
  const page=(h,sub,body)=>{title(h);app.innerHTML=`<div class="auth"><a class="back" href="#/profile/edit">← Изменить данные</a><h1>${h}</h1>${sub?`<small>${sub}</small>`:''}${body}</div>`};

  if(!sec){
    app.innerHTML=sk();
    const {settings:s}=await api('users/me/settings');title('Изменить данные');
    const row=(to,h,v)=>`<a class="erow" href="#/profile/edit/${to}"><span><b>${h}</b><small>${v}</small></span><em>›</em></a>`;
    app.innerHTML=`<a class="back" href="#/profile">← Профиль</a><div class="bar"><h1>Изменить данные</h1></div><div class="elist">
    ${row('photo','Изменить фото',S.av?'Фото установлено':'Фото не загружено')}
    ${row('name','Изменить имя',esc(m.username))}
    ${row('email','Изменить почту',esc(m.email))}
    ${row('password','Изменить пароль','Нужен текущий пароль')}
    ${row('settings','Изменить настройки','Почта '+(s.show_email?'видна другим':'скрыта от других'))}
    ${pd?row('shop','Изменить данные магазина',esc(pd.shop_name)):''}</div>`;
    return;
  }

  if(sec==='name'){
    page('Изменить имя','Его видят другие пользователи',`<form id="fe">${fld('username','Имя','required minlength=3 maxlength=50 autocomplete=username value="'+esc(m.username)+'"','Буквы, цифры и _, минимум 3 символа')}<div class="err"></div><button class="btn" type="submit">Сохранить</button></form>`);
    form('fe',async v=>{
      v.username=v.username.trim();
      if(!/^[A-Za-zА-Яа-яЁё0-9_]{3,50}$/.test(v.username))throw new Error('Имя: буквы, цифры и _, от 3 до 50 символов');
      if(v.username===m.username)throw new Error('Это ваше текущее имя');
      await api('users/me',{method:'PATCH',body:{username:v.username}});await done('Имя обновлено');
    });
  }else if(sec==='email'){
    page('Изменить почту','Сейчас: '+esc(m.email),`<form id="fe">${fld('email','Новая почта','type=email required autocomplete=email')}${fld('current_password','Текущий пароль','type=password required autocomplete=current-password','Нужен, чтобы подтвердить смену почты')}<div class="err"></div><button class="btn" type="submit">Сохранить</button></form>`);
    form('fe',async v=>{
      v.email=v.email.trim();
      if(v.email.toLowerCase()===m.email.toLowerCase())throw new Error('Это ваша текущая почта');
      await api('users/me/email',{method:'POST',body:{new_email:v.email,current_password:v.current_password}});
      codePage({h:'Подтвердите новую почту',sub:'Код отправлен на '+esc(v.email)+'. Он действует 10 минут.',back:'#/profile/edit/email',
        ok:async code=>{await api('users/me/email/confirm',{method:'POST',body:{code}});await done('Почта изменена')},
        again:()=>api('users/me/email/resend_code',{method:'POST'})});
    });
  }else if(sec==='password'){
    page('Изменить пароль','',`<form id="fe">${fld('current_password','Текущий пароль','type=password required autocomplete=current-password')}${fld('new_password','Новый пароль','type=password required minlength=6 autocomplete=new-password','Минимум 6 символов, заглавная буква и цифра')}${fld('repeat','Повторите новый пароль','type=password required autocomplete=new-password')}<div class="err"></div><button class="btn" type="submit">Сохранить</button></form>`);
    form('fe',async v=>{
      if(v.new_password!==v.repeat)throw new Error('Пароли не совпадают');
      if(!/[A-ZА-ЯЁ]/.test(v.new_password))throw new Error('Пароль должен содержать заглавную букву');
      if(!/\d/.test(v.new_password))throw new Error('Пароль должен содержать цифру');
      await api('users/me/password',{method:'POST',body:{current_password:v.current_password,new_password:v.new_password}});
      toast('Пароль изменён');go('/profile');
    });
  }else if(sec==='2fa'){
    app.innerHTML=sk();
    const {settings:s}=await api('users/me/settings'),on=s.two_fa_enabled;
    page((on?'Выключить':'Включить')+' 2FA',on?'После выключения вход будет только по паролю':'При каждом входе мы будем присылать код на вашу почту',`<form id="fe">${fld('password','Текущий пароль','type=password required autocomplete=current-password')}<div class="err"></div><button class="btn" type="submit">${on?'Выключить':'Включить'}</button></form>`);
    form('fe',async v=>{await api('users/me/2fa/'+(on?'disable':'enable'),{method:'POST',body:{password:v.password}});await done(on?'2FA выключена':'2FA включена')});
  }else if(sec==='settings'){
    app.innerHTML=sk();
    const {settings:s}=await api('users/me/settings');
    page('Изменить настройки','',`<form id="fe"><label class="chk"><input type="checkbox" name="show_email"${s.show_email?' checked':''}> Показывать мою почту другим пользователям</label>
    <div class="row"><span>Двухфакторная защита (код на почту при входе)</span><span>${s.two_fa_enabled?'Включена':'Выключена'}</span></div><div class="err"></div><button class="btn" type="submit">Сохранить</button></form><a class="btn ghost" href="#/profile/edit/2fa">${s.two_fa_enabled?'Выключить':'Включить'} двухфакторную защиту</a>`);
    form('fe',async()=>{
      const on=$('#fe [name=show_email]').checked;
      if(on===s.show_email)throw new Error('Настройки не изменились');
      await api('users/me/settings',{method:'PATCH',body:{show_email:on}});await done('Настройки сохранены');
    });
  }else if(sec==='shop'){
    if(!pd)return go('/profile');
    page('Изменить данные магазина','',`<form id="fe">${fld('shop_name','Название магазина','required minlength=3 maxlength=100 value="'+esc(pd.shop_name)+'"')}${fld('shop_address','Адрес магазина','required minlength=3 maxlength=100 value="'+esc(pd.shop_address)+'"')}${fld('warehouse_address','Адрес склада','required minlength=3 maxlength=100 value="'+esc(pd.warehouse_address)+'"')}<div class="err"></div><button class="btn" type="submit">Сохранить</button></form>`);
    form('fe',async v=>{
      const ch={};for(const k of ['shop_name','shop_address','warehouse_address']){v[k]=v[k].trim();if(v[k]!==pd[k])ch[k]=v[k]}
      if(!Object.keys(ch).length)throw new Error('Данные магазина не изменились');
      await api('users/me/provider',{method:'PATCH',body:ch});await done('Данные магазина сохранены');
    });
  }else if(sec==='photo'){
    page('Изменить фото','jpeg, png, webp · до 5 МБ',`<div class="prof" style="margin:16px 0">${ava(S.av,m.username,120)}</div><div class="acts"><label class="btn" style="cursor:pointer">${S.av?'Загрузить другое':'Загрузить фото'}<input id="up" type="file" accept="image/jpeg,image/png,image/webp" hidden></label>${S.av?'<button type="button" class="btn ghost" id="da">Удалить фото</button>':''}</div>`);
    $('#up').onchange=async e=>{const f=e.target.files[0];if(!f)return;const bad=badFile(f);if(bad){e.target.value='';return toast(bad,1)}
      const fd=new FormData();fd.append('file',f);
      try{const r=await api('users/me/avatar',{method:'PUT',body:fd});S.av=avSrc(r.avatar_url);S.sellers.delete(m.id);head();toast('Фото обновлено');go('/profile')}catch(x){toast(x.message,1);e.target.value=''}};
    const da=$('#da');
    if(da)da.onclick=async()=>{if(!confirm('Удалить фото профиля?'))return;da.disabled=true;
      try{await api('users/me/avatar',{method:'DELETE'});S.av=null;S.sellers.delete(m.id);head();toast('Фото удалено');go('/profile')}catch(x){toast(x.message,1);da.disabled=false}};
  }
}

/* ---------- роутер ---------- */
const R=[[/^\/$/,home],[/^\/product\/(\d+)$/,product],[/^\/seller\/(\d+)$/,sellerPage],[/^\/favourites$/,favs],[/^\/cart$/,cart],[/^\/orders$/,orders],[/^\/order\/(\d+)$/,orderPage],[/^\/my-products$/,mine],[/^\/stats$/,stats],[/^\/new$/,newp],[/^\/notifications$/,notes],[/^\/chats$/,chatsPage],[/^\/chat\/(\d+)$/,chatPage],[/^\/profile$/,profile],[/^\/profile\/edit(?:\/(name|email|password|2fa|settings|shop|photo))?$/,profileEdit],[/^\/login$/,login],[/^\/register$/,register],[/^\/forgot$/,forgot],[/^\/reset_password(?:\?.*)?$/,resetPwd]];
async function route(){
  const p=location.hash.slice(1)||'/';
  mark();chatLeave();
  for(const [re,fn] of R){const m=re.exec(p);if(m){window.scrollTo(0,0);
    try{await fn(...m.slice(1))}catch(x){title('Ошибка');app.innerHTML=empty('Не удалось загрузить',esc(x.message),retry)}return}}
  title('Страница не найдена');app.innerHTML=empty('Страница не найдена','','<a class="btn" href="#/">В каталог</a>');
}
addEventListener('hashchange',route);
boot().then(route);