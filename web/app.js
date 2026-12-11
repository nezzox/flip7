'use strict';

const $ = id => document.getElementById(id);
const storeKey = 'sju-pa-bordet-session-v1';
const lastName = 'sju-pa-bordet-namn';
const apiRoot = location.hostname.endsWith('.github.io') || location.hostname === 'flip7.gryveken.se'
  ? 'https://85.121.124.60/sju/api/' : new URL('api/', location.href).href;
const names = {freeze:'Frys', three:'Dra tre', chance:'Andra chansen'};
const statuses = {ready:'Redo',active:'Med i rundan',banked:'Stannade',frozen:'Fryst',bust:'Sprack'};
let token = localStorage.getItem(storeKey), state, displayKey, seatKey, lastCards = new Map(), busy=false;
let connected=false, timer, errorTimer, misses=0;

function node(tag, name='', value='') {
  const x = document.createElement(tag);
  x.className = name;
  x.textContent = value;
  return x;
}
function net(on) {
  connected = on;
  $('net').classList.toggle('ok', on);
  $('net').textContent = on ? 'UPPKOPPLAD' : token && state ? 'ÅTERANSLUTER' : 'SPELBORD';
}
function error(msg) {
  clearTimeout(errorTimer);
  $('error').textContent=msg;
  $('error').hidden=!msg;
  if (msg) errorTimer=setTimeout(()=>{$('error').hidden=true;},4200);
}
function randomToken() {
  return Array.from(crypto.getRandomValues(new Uint8Array(32)), x=>x.toString(16).padStart(2,'0')).join('');
}
async function request(path, body) {
  const headers = token ? {Authorization:'Bearer '+token} : {};
  if (body) headers['Content-Type']='application/json';
  const ctrl = new AbortController();
  const t = setTimeout(()=>ctrl.abort(), 6500);
  try {
    const r = await fetch(apiRoot+path, {method:body?'POST':'GET',headers,body:body?JSON.stringify(body):undefined,signal:ctrl.signal,cache:'no-store'});
    const data = await r.json();
    return {r,data};
  } finally {clearTimeout(t);}
}

function button(label, type, cb, disabled=false) {
  const b=node('button',type,label);
  b.type='button';
  b.disabled=disabled;
  b.addEventListener('click',cb);
  return b;
}
function stat(score, name) {
  const box=node('div');
  box.append(node('b','',score),node('small','',name));
  return box;
}
function renderSeat(p,i,s) {
  const next=s.phase==='play' && (s.pending ? s.pending.actor===i : s.turn===i);
  const own=i===s.me;
  const seat=node('article','seat'+(own?' my':'')+(next?' current':''));
  seat.dataset.seat=i;
  const top=node('div','seat-top'), info=node('div','seat-id'), who=node('div','who');
  const label=p.name+(own?' · Du':'');
  info.append(node('div','avatar',p.name[0].toLocaleUpperCase('sv')),who);
  let caption=next?'På tur':s.phase==='lobby'?'Redo':statuses[p.status];
  if (!p.online) caption='Ansluter igen';
  else if (s.phase==='play' && s.dealer===i) caption+=' · Givare';
  if (s.seven===i) caption='Sju olika! +15';
  who.append(node('span','name',label),node('span','state',caption));
  who.title=label;
  const score=node('div','score');
  const done=s.phase==='result'||s.phase==='won';
  score.append(stat(done?p.earned:p.points,'Runda'),stat(p.score,'Totalt'));
  const line=node('div','track');
  const bar=node('i');
  // Quantize the decorative progress bar without inline styles in CSP.
  bar.className='p'+Math.min(10,Math.floor(p.score/20));
  line.append(bar);
  top.append(info,score);
  const cards=node('div','cards'), chips=node('div','bonuses');
  cards.setAttribute('aria-label','Sifferkort');
  const old=lastCards.get(i), nums=[...p.numbers].sort((a,b)=>a-b);
  for(const n of nums) {
    const hue=['lime','violet','peach',''][n%4];
    const c=node('span','card '+hue+(old&&!old.includes(n)?' last':''),n);
    cards.append(c);
  }
  if(p.duplicate!==null) cards.append(node('span','card bust slot-extra',p.duplicate));
  for(let n=nums.length+(p.duplicate!==null?1:0);n<7;n++) {
    const slot=node('span','card empty');
    slot.setAttribute('aria-hidden','true');
    cards.append(slot);
  }
  for(const mod of p.modifiers) chips.append(node('span','chip',mod));
  if(p.chance) chips.append(node('span','chip shield','Andra chansen'));
  lastCards.set(i,nums);
  seat.append(top,line,cards,chips);
  return seat;
}
function renderStandings(s) {
  const members=s.players.map((p,i)=>({name:p.name,score:p.score,i})).sort((a,b)=>b.score-a.score);
  const title=$('winner');
  title.textContent=s.players[s.winner].name+' vinner!';
  let rank=0;
  const list=$('standings');
  const top=list.scrollTop;
  list.replaceChildren(...members.map((m,i)=>{
    if(i===0 || m.score!==members[i-1].score) rank=i+1;
    const li=node('li','rank-row'+(m.i===s.winner?' rank-winner':'')+(m.i===s.me?' rank-me':''));
    li.append(node('span','rank-number',rank),node('span','rank-name',m.name+(m.i===s.me?' · Du':'')),node('span','rank-score',m.score));
    return li;
  }));
  list.scrollTop=top;
}
function render(s) {
  if (state && s.rev<state.rev) return;
  const showFinal=s.phase==='won',wasFinal=state?.phase==='won';
  if (!state || s.round!==state.round) lastCards = new Map(s.players.map((_,i)=>[i,[]]));
  state=s;
  $('gate').hidden=true;
  $('table').hidden=false;
  const key=s.rev+':'+s.me+':'+s.players.map(p=>p.online?'1':'0').join('')+':'+busy+':'+connected;
  if(key===displayKey) return;
  displayKey=key;
  $('stage').textContent=s.phase==='lobby'?'DET PRIVATA BORDET':s.phase==='won'?'SPELET ÄR AVGJORT':s.phase==='result'?'RUNDAN ÄR KLAR':'SPELET ÄR IGÅNG';
  $('round').textContent=showFinal?'Slutställning':s.phase==='lobby'?'Spelbordet':'Runda '+s.round;
  $('final').hidden=!showFinal;
  for(const id of ['seats','my-seat','history']) $(id).hidden=showFinal;
  $('table').classList.toggle('show-final',showFinal);
  const indexes=s.players.map((_,i)=>i).filter(i=>i!==s.me);
  const seats=$('seats');
  seats.dataset.size=indexes.length>=7?'crowd':indexes.length>=4?'compact':'normal';
  const nextSeatKey=JSON.stringify([s.round,s.turn,s.pending?.actor,s.phase,s.seven,s.me,s.players]);
  if(showFinal && nextSeatKey!==seatKey){
    seatKey=nextSeatKey;
    renderStandings(s);
  } else if(!showFinal && nextSeatKey!==seatKey){
    seatKey=nextSeatKey;
    const pos=seats.scrollTop;
    seats.replaceChildren(...indexes.map(i=>renderSeat(s.players[i],i,s)));
    seats.scrollTop=pos;
    $('my-seat').replaceChildren(renderSeat(s.players[s.me],s.me,s));
  }
  const c=$('controls'), notice=$('notice');
  c.replaceChildren();
  $('console').classList.toggle('special',!!s.pending||s.phase==='won');
  $('reset').hidden=!['play','result'].includes(s.phase);
  $('reset').disabled=busy||!connected;
  if($('reset').hidden && $('reset-dialog').open) $('reset-dialog').close('cancel');
  $('leave').hidden=!['lobby','won'].includes(s.phase);
  $('leave').disabled=busy||!connected;
  const p=s.players[s.me], disabled=busy||!connected;
  let title='', sub='';
  function move(label,type,m,target,off=disabled){c.append(button(label,type,()=>sendMove(m,target),off));}
  if(s.phase==='lobby') {
    const min=s.minPlayers??3,max=s.maxPlayers??18;
    title=s.players.length+' av '+max+' på plats';
    sub=s.players.length<min?'Minst '+min+' spelare behövs. Dela spelkoden med de andra.':'Starta när alla som vill spela är här.';
    if(s.players.length>=min) move('Starta spelet','primary','start');
  } else if(s.phase==='won') {
    move('Starta nytt spel','primary','new');
  } else if(s.phase==='result') {
    title=s.seven===null?'Rundan är slut':s.players[s.seven].name+' fick sju olika!';
    sub='Du fick '+p.earned+' poäng den här rundan.';
    move('Nästa runda','primary','next');
  } else if(s.pending) {
    const a=s.pending;
    if(a.actor===s.me) {
      title=names[a.card]+': välj en spelare';
      sub=a.card==='freeze'?'Spelaren stannar och behåller rundans poäng.':a.card==='three'?'Spelaren måste ta tre kort.':'Ge extrakortet till någon som inte har ett.';
      if(a.targets.length<=3) {
        for(const i of a.targets) move(i===s.me?'Mig själv':s.players[i].name,'choice','target',i);
      } else {
        const select=node('select','target-picker');
        select.setAttribute('aria-label','Spelare att välja');
        const placeholder=node('option','','Välj spelare');
        placeholder.value=''; placeholder.disabled=true; placeholder.selected=true;
        select.append(placeholder);
        for(const i of a.targets) {const option=node('option','',i===s.me?'Mig själv':s.players[i].name);option.value=i;select.append(option);}
        select.disabled=disabled;
        const apply=button('Spela kort','primary',()=>sendMove('target',Number(select.value)),true);
        select.addEventListener('change',()=>{apply.disabled=disabled||!select.value;});
        c.append(select,apply);
      }
    } else {
      title=s.players[a.actor].name+' väljer spelare';
      sub='Specialkort: '+names[a.card]+'.';
    }
  } else if(s.turn===s.me) {
    title='Din tur';
    sub=p.bank?'Du har '+p.points+' poäng på bordet.':'Du behöver ett kort framför dig för att kunna stanna.';
    move('Dra ett kort','primary','draw');
    move('Stanna','secondary','bank',undefined,disabled||!p.bank);
  } else {
    title=s.players[s.turn].name+' spelar';
    sub=p.status==='bust'?'Du sprack den här rundan.':p.status==='frozen'||p.status==='banked'?'Dina poäng är säkrade.':'Det blir din tur snart.';
  }
  if(!connected) sub='Ansluter igen. Din plats och spelet sparas.';
  notice.hidden=showFinal && connected;
  notice.replaceChildren(node('h2','',title),node('p','',sub));
  if(showFinal&&!wasFinal) $('winner').focus({preventScroll:true});
  $('log').replaceChildren(...[...s.log].reverse().map(t=>node('li','',t)));
}
function gate(message) {
  clearTimeout(timer);
  token=null;
  localStorage.removeItem(storeKey);
  state=null; displayKey=null; seatKey=null; lastCards.clear();
  $('table').hidden=true; $('gate').hidden=false;
  net(false);
  if(message) error(message);
}
function schedule(){
  clearTimeout(timer);
  if(token) timer=setTimeout(poll,document.hidden?4400:Math.min(6500,(state?.players.length>=9?1350:950)+misses*900)+Math.random()*200);
}
async function poll(){
  if(!token || busy) return schedule();
  try {
    const {r,data}=await request('state');
    if(r.status===401) return gate(data.error);
    if(!r.ok) throw Error();
    misses=0;net(true);render(data);
  } catch {
    misses++; if(misses>=2){net(false);if(state)render(state);}
  }
  schedule();
}
async function sendMove(move,target) {
  if(busy||!state||!connected) return;
  busy=true;
  render(state);
  try {
    const {r,data}=await request('move',{move,target,rev:state.rev});
    if(r.status===401 || data.left) return gate(data.error);
    if(data.error) error(data.error);
    if(data.players) render(data);
  } catch {error('Tappade kontakten. Spelet synkas när nätet är tillbaka.');net(false);}
  finally {busy=false;if(state)render(state);schedule();}
}
$('join').addEventListener('submit',async e=>{
  e.preventDefault();
  if(busy)return;
  token ||= randomToken();
  localStorage.setItem(storeKey,token);
  const b=$('join').querySelector('button');
  busy=true;b.disabled=true;
  try {
    const {r,data}=await request('join',{name:$('name').value,code:$('code').value});
    if(!r.ok) return error(data.error);
    localStorage.setItem(lastName,$('name').value);
    $('code').value='';
    net(true);error('');render(data);schedule();
  } catch {error('Ingen kontakt med spelbordet. Försök igen.');}
  finally {busy=false;b.disabled=false;if(state)render(state);}
});
$('reset').addEventListener('click',()=>{
  const dialog=$('reset-dialog');
  dialog.returnValue='cancel';
  dialog.showModal();
});
$('reset-dialog').addEventListener('close',()=>{
  if($('reset-dialog').returnValue==='reset') sendMove('reset');
});
$('leave').addEventListener('click',()=>sendMove('leave'));
$('name').value=localStorage.getItem(lastName)||'';
document.addEventListener('visibilitychange',()=>{if(!document.hidden){clearTimeout(timer);poll();}});
window.addEventListener('online',()=>{clearTimeout(timer);poll();});
window.addEventListener('offline',()=>{net(false);if(state)render(state);});
if(token)poll();else net(false);
