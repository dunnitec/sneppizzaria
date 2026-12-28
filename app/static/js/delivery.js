const DATA=window.DELIVERY_DATA;
const money=v=>"R$ "+v.toFixed(2).replace(".",",");
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let cart=[];
// código do envio: a mesma cesta reenviada (internet caiu depois do servidor gravar) não vira pedido repetido
let CHECKOUT_REF="", REF_CART="";
function checkoutRef(){
  const sig=JSON.stringify(cart.map(i=>[i.sel,i.qty,i.notes]));
  if(sig!==REF_CART){REF_CART=sig;CHECKOUT_REF=(crypto.randomUUID?crypto.randomUUID():Date.now()+"-"+Math.random().toString(36).slice(2));}
  return CHECKOUT_REF;
}
// adicional: preço de pizza pequena só nos tamanhos pequenos; os outros pagam o de inteira (igual ao servidor)
const SMALL_PIZZA=/broto|pequen|mini|individual|meia/i;

/* ---------- banner ---------- */
let bi=0;const bimgs=[...document.querySelectorAll("#banner .sl")];
(function(){const d=document.getElementById("dots");bimgs.forEach((_,i)=>d.insertAdjacentHTML("beforeend",`<i onclick="goSlide(${i})"></i>`));goSlide(0);
 if(bimgs.length>1)setInterval(()=>slide(1),6000);})();
function goSlide(i){if(!bimgs.length)return;bi=(i+bimgs.length)%bimgs.length;bimgs.forEach((im,k)=>im.classList.toggle("on",k===bi));document.querySelectorAll("#dots i").forEach((x,k)=>x.classList.toggle("on",k===bi));}
function slide(n){goSlide(bi+n);}
bimgs.forEach(sl=>{const im=sl.querySelector("img");sl.style.backgroundImage=`url(${im.src})`;const f=()=>{if(im.naturalWidth/im.naturalHeight>1.4)sl.classList.add("wide");};im.complete?f():im.onload=f;});

/* ---------- popups / status ---------- */
function togglePop(id,ev){ev.stopPropagation();const p=document.getElementById(id);const on=p.classList.contains("on");document.querySelectorAll(".pop").forEach(x=>x.classList.remove("on"));if(!on)p.classList.add("on");}
document.addEventListener("click",()=>document.querySelectorAll(".pop").forEach(x=>x.classList.remove("on")));
// aberto/fechado vem do servidor (horário de Brasília); a prévia estática não tem servidor e usa o relógio local
let CLOSED=DATA.open===false;
const CLOSED_MSG="Estamos fechados no momento. Confira nossos horários de atendimento.";
function showStatus(open){
  CLOSED=!open;
  document.getElementById("st-dot").classList.toggle("open",open);
  document.getElementById("st-txt").textContent=open?"Aberto":"Fechado";
  const f=document.getElementById("ft-st"); f.textContent=open?"◉ Aberto!":"◉ Fechado!"; f.classList.toggle("open",open);
}
(function status(){
  let open=DATA.open;
  if(open===undefined){
    const now=new Date(), d=now.getDay(), m=now.getHours()*60+now.getMinutes();
    const h=DATA.hours[d], y=DATA.hours[(d+6)%7]; open=false;
    if(h){const [a,b]=h; open = m>=a && m<b;}
    if(y&&y[1]>1440&&m<y[1]-1440)open=true; // expediente de ontem que vai até a madrugada
    showStatus(open);return;
  }
  showStatus(open);
  // o dono pode abrir/fechar pelo painel (ou o horário virar) com o site já aberto: confere de tempos em tempos
  const url=DATA.order_url.replace(/api\/.*$/,"api/status");
  const check=()=>fetch(url,{cache:"no-store"}).then(r=>r.json()).then(r=>{
    if(r.open===!CLOSED)return;
    showStatus(r.open);
    if(typeof renderCart==="function")renderCart();
    toast(r.open?"A loja abriu! Já dá para fazer o pedido.":CLOSED_MSG);
  }).catch(()=>{});
  setInterval(check,30000);
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)check();});
})();

/* ---------- ícones dos títulos (painel → categoria → Como aparece no site) ---------- */
const ICONS={
  fatia:'<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round"><path d="M6 10c13-6 27-6 36 0L24 44z"/><path d="M9 16c10-4 20-4 30 0"/><circle cx="20" cy="24" r="2.6" fill="currentColor"/><circle cx="28" cy="21" r="2.2" fill="currentColor"/><circle cx="24" cy="32" r="2.2" fill="currentColor"/></svg>',
  coroa:'<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round"><path d="M6 16l9 9 9-14 9 14 9-9-4 22H10z"/><path d="M10 42h28"/><circle cx="6" cy="14" r="2.5" fill="currentColor"/><circle cx="24" cy="9" r="2.5" fill="currentColor"/><circle cx="42" cy="14" r="2.5" fill="currentColor"/></svg>',
  trem:'<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"><rect x="11" y="5" width="26" height="30" rx="7"/><path d="M11 21h26M18 11h12"/><circle cx="18" cy="28" r="2" fill="currentColor"/><circle cx="30" cy="28" r="2" fill="currentColor"/><path d="M16 35l-6 8M32 35l6 8M14 40h20"/></svg>',
  copo:'<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"><path d="M12 14h24l-3 30H15z"/><path d="M24 14l4-10h6"/><path d="M14 24h20"/></svg>',
  estrela:'<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round"><path d="M24 5l5.9 12 13.1 1.9-9.5 9.3 2.3 13.1L24 35.1l-11.8 6.2 2.3-13.1L5 18.9l13.1-1.9z"/></svg>',
  fogo:'<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round"><path d="M24 44c-9 0-15-6-15-14 0-9 8-13 9-22 6 4 9 9 9 14 2-2 3-5 3-8 6 4 9 10 9 16 0 8-6 14-15 14z"/><path d="M24 44c-4 0-6-3-6-6 0-4 4-6 5-10 3 3 7 6 7 10 0 3-2 6-6 6z"/></svg>',
  lanche:'<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"><path d="M8 21c0-8 7-13 16-13s16 5 16 13z"/><path d="M6 27h36"/><path d="M7 33h34"/><path d="M9 33c0 4 3 7 7 7h16c4 0 7-3 7-7"/><circle cx="18" cy="14" r="1" fill="currentColor"/><circle cx="26" cy="12" r="1" fill="currentColor"/><circle cx="31" cy="16" r="1" fill="currentColor"/></svg>',
  tigela:'<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"><path d="M5 22h38c0 11-8 18-19 18S5 33 5 22z"/><path d="M18 40l-2 4h16l-2-4"/><circle cx="16" cy="16" r="4"/><circle cx="26" cy="14" r="5"/><circle cx="34" cy="17" r="3"/></svg>',
  coracao:'<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round"><path d="M24 42S6 31 6 18a9 9 0 0 1 18-4 9 9 0 0 1 18 4c0 13-18 24-18 24z"/></svg>'
};
/* ---------- promoções (painel → Promoções); o preço com desconto já vem calculado do servidor ---------- */
const PROMOS=DATA.promotions||[];
function catPromo(c){for(const p of c.products||[])for(const v of p.variants)if(v.promo)return v.promo;return "";}
function was(v){return v&&v.regular?`<s class="was">${money(v.regular)}</s>`:"";}
function catHead(cat){
  const c=cat.raw||{}, w=cat.name.trim().split(/\s+/), top=w.length>1?w[0]:"", big=w.length>1?w.slice(1).join(" "):w[0];
  return `<div class="cat-head acc-${esc(c.accent||"vermelho")}"${c.banner?` style="--photo:url('${esc(c.banner)}')"`:""}>
    <span class="cat-ico" aria-hidden="true">${ICONS[c.icon]||ICONS.fatia}</span>
    <div><h2 class="cat-title">${top?`<span class="top">${esc(top)}</span>`:""}<span class="big">${esc(big)}</span></h2>${c.subtitle?`<p class="cat-sub">${esc(c.subtitle)}</p>`:""}</div>${catPromo(c)?`<span class="cat-promo">Promoção</span>`:""}</div>`;
}

/* ---------- menu ---------- */
const CATS=[];  // {name, slug, kind, cards:[...]}
(function build(){
  const notes=[...(DATA.notices||[])];
  DATA.categories.filter(c=>c.kind==="metro"&&c.products.length).forEach(c=>notes.push(comboNote(c)));
  if(notes.length)CATS.push({name:"Recados",slug:"recados",kind:"notice",cards:[{notice:true,lines:notes}]});
  DATA.categories.forEach(c=>{
    const cat={name:c.name,slug:c.slug,kind:c.kind,raw:c,cards:[]};
    if(c.kind==="metro"){
      const p=c.products[0], v=p.variants[0];
      const extras=comboOf(c).extras;
      cat.cards.push({title:p.name,desc:(p.description||"")+(extras.length?` Acompanha: ${extras.join(", ")}.`:""),fixed:v.price,was:v.regular||0,promo:v.promo||"",label:v.label,max:v.max_flavors,cat:c,sizes:Array.from({length:v.max_flavors},(_,i)=>i+1)});
    } else if(c.kind==="bebida"){
      // bebida: um card por item, um botão por tamanho; vai direto para a cesta
      c.products.forEach(p=>cat.cards.push({drink:true,p,cat:c,title:p.name}));
    } else if(c.kind==="lanche"||c.kind==="montar"){
      // lanche, porção, açaí...: um card por item, um botão por tamanho; abre adicionais/complementos e confirmação
      c.products.forEach(p=>cat.cards.push({single:true,p,cat:c,title:p.name}));
    } else {
      // agrupa por tamanho (variant label)
      const labels=[...new Set(c.products.flatMap(p=>p.variants.map(v=>v.label)))];
      labels.forEach(lb=>{
        const vs=c.products.map(p=>p.variants.find(v=>v.label===lb)).filter(Boolean), prices=vs.map(v=>v.price);
        const promo=(vs.find(v=>v.promo)||{}).promo||"", regMin=Math.min(...vs.map(v=>v.regular||v.price));
        const maxF=Math.max(...c.products.map(p=>(p.variants.find(v=>v.label===lb)||{}).max_flavors||1));
        const slices=(vs.find(v=>v.slices)||{}).slices||0;
        cat.cards.push({title:lb,from:Math.min(...prices),was:regMin>Math.min(...prices)?regMin:0,promo,label:lb,slices,max:maxF,cat:c,sizes:Array.from({length:maxF},(_,i)=>i+1)});
      });
    }
    CATS.push(cat);
  });
  const sel=document.getElementById("catsel"), box=document.getElementById("cats");
  CATS.forEach((cat,ci)=>{
    sel.insertAdjacentHTML("beforeend",`<option value="${cat.slug}">${esc(cat.name)}</option>`);
    const cards=cat.cards.map((k,ki)=>{
      if(k.notice) return "";
      if(k.single) return `<div class="card drink single" data-name="${esc(k.title)}"><div class="top">${k.p.image?`<img class="th" src="${esc(k.p.image)}" alt="" loading="lazy">`:""}<div><h3>${esc(k.title)}</h3>${k.p.description?`<p class="desc">${esc(k.p.description)}</p>`:""}</div></div><div class="btns">${k.p.variants.map((v,vi)=>`<button class="${v.promo?"has-promo":""}" onclick="startItem(${ci},${ki},${vi})">${k.p.variants.length>1||v.label!=="Único"?esc(v.label):"Escolher"}<small>${was(v)}${money(v.price)}</small>${v.promo?`<i class="promo-tag">${esc(v.promo)}</i>`:""}</button>`).join("")}</div></div>`;
      if(k.drink) return `<div class="card drink" data-name="${esc(k.title)}"><div class="top">${k.p.image?`<img class="th" src="${esc(k.p.image)}" alt="" loading="lazy">`:""}<div><h3>${esc(k.title)}</h3>${k.p.description?`<p class="desc">${esc(k.p.description)}</p>`:""}</div></div><div class="btns">${k.p.variants.map((v,vi)=>`<button class="${v.promo?"has-promo":""}" onclick="addDrink(${ci},${ki},${vi})">${esc(v.label)}<small>${was(v)}${money(v.price)}</small>${v.promo?`<i class="promo-tag">${esc(v.promo)}</i>`:""}</button>`).join("")}</div></div>`;
      const btns=k.sizes.map((n,i)=>`<button class="${i===k.sizes.length-1?"main-btn":""}" onclick="startFlow(${ci},${ki},${n})">${n} sabor${n>1?"es":""}</button>`).join("");
      const tag=k.promo?`<span class="promo-tag">🏷 ${esc(k.promo)}</span>`:"";
      if(k.fixed) return `<div class="card full ${k.promo?"has-promo":""}" data-name="${esc(k.title)}">${tag}<div class="top"><div><h3>${esc(k.title)}</h3><p class="desc">${esc(k.desc)}</p><p class="price">${k.was?`<s class="was">${money(k.was)}</s> `:""}${money(k.fixed)}</p></div></div><div class="btns">${btns}</div></div>`;
      return `<div class="card ${k.promo?"has-promo":""}" data-name="${esc(k.title)}">${tag}<div class="top"><h3>${esc(k.title)}${k.slices?` <small class="slices">${k.slices} pedaços</small>`:""}</h3><span class="from">${k.was?`<span>A partir de <s class="was">${money(k.was)}</s></span>`:"A partir de "}<b>${money(k.from)}</b></span></div><div class="btns">${btns}</div></div>`;
    }).join("");
    if(cat.kind==="notice"){box.insertAdjacentHTML("beforeend",`<section class="cat" id="cat-${cat.slug}" data-slug="${cat.slug}"><div class="notice"><span class="notice-ico" aria-hidden="true">!</span><div><h2>Recados</h2>${cat.cards[0].lines.map(l=>`<p>${esc(l)}</p>`).join("")}</div></div></section>`);return;}
    box.insertAdjacentHTML("beforeend",`<section class="cat" id="cat-${cat.slug}" data-slug="${cat.slug}">${catHead(cat)}<div class="grid">${cards}</div></section>`);
  });
})();
/* ---------- combos do dia: foto no topo, um toque põe na cesta ---------- */
const DAILY=DATA.categories.flatMap(c=>c.products.filter(p=>p.daily&&p.variants.length).map(p=>({c,p,v:p.variants[0]})));
(function renderDaily(){
  const box=document.getElementById("daily");
  if(!box||!DAILY.length)return;
  const notes=document.getElementById("cat-recados");if(notes)notes.after(box);  // logo abaixo dos Recados
  box.innerHTML=`<section class="daily"><h2>🔥 Combo${DAILY.length>1?"s":""} do dia</h2><div class="daily-row">${DAILY.map(({p,v},i)=>`<button type="button" class="daily-card${p.image?"":" no-img"}" onclick="addDaily(${i})" aria-label="Aproveitar oferta: ${esc(p.name)}, ${money(v.price)}">${p.image?`<img src="${esc(p.image)}" alt="" loading="lazy">`:""}<span class="daily-info"><b>${esc(p.name)}</b>${p.description?`<small>${esc(p.description)}</small>`:""}<span class="daily-price">${was(v)}${money(v.price)}</span><span class="daily-add">Aproveitar oferta ›</span></span></button>`).join("")}</div></section>`;
})();
function addDaily(i){
  if(CLOSED){toast(CLOSED_MSG);return;}
  const {c,p,v}=DAILY[i];
  pushDrink(c,p,v,1);
  renderCart();
  const md=document.getElementById("md");
  md.innerHTML=`<button class="x" onclick="closeModal()">×</button><div class="t"><h2>Combo na cesta! ✓</h2></div><div class="body"><p style="margin-top:0"><b>${esc(p.name)}</b> · ${money(v.price)}</p><p>Deseja mais alguma coisa?</p><div class="more-q"><button class="more-yes" onclick="closeModal();document.getElementById('cats').scrollIntoView({behavior:'smooth'})">🍕 Sim, quero ver o cardápio<small>O combo fica guardado na cesta enquanto você escolhe.</small></button><button class="more-no" onclick="openCheckout();if(!document.getElementById('ovl').classList.contains('on'))openCart()">Não, finalizar pedido ›</button></div></div>`;
  document.getElementById("ovl").classList.add("on");
}
// vai até a categoria sem esconder as outras (usado pelo aviso de promoções)
function goCat(slug){const sel=document.getElementById("catsel");if(sel)sel.value="";jumpCat("");const el=document.getElementById("cat-"+slug);if(el)el.scrollIntoView({behavior:"smooth"});}
function jumpCat(slug){document.querySelectorAll(".cat").forEach(s=>s.style.display=(!slug||slug==="all"||s.dataset.slug===slug)?"":"none");if(slug&&slug!=="all")document.getElementById("cat-"+slug).scrollIntoView({behavior:"smooth"});}
function filterMenu(){
  const qi=document.getElementById("q"); if(!qi)return;
  const q=qi.value.trim().toLowerCase();
  document.querySelectorAll(".cat").forEach(s=>{
    const cat=CATS.find(c=>c.slug===s.dataset.slug);
    if(!q){s.style.display="";return;}
    const hit=cat.kind!=="notice"&&(cat.name.toLowerCase().includes(q)||(cat.cards[0].cat||{products:[]}).products.some(p=>p.name.toLowerCase().includes(q)));
    s.style.display=hit?"":"none";
  });
}

/* ---------- fluxo (modal em etapas) ---------- */
let F=null; // {card, n, step, flavors:[], border:null, addons:{i:qtd}, addonAt:{i:onde}, qty, notes}
function startFlow(ci,ki,n){
  const k=CATS[ci].cards[ki];
  F={card:k,n,step:0,flavors:[],border:null,addons:{},addonAt:{},choice:null,qty:1,notes:""};
  renderStep();
  document.getElementById("ovl").classList.add("on");
}
// lanche e monte o seu: o item já vem escolhido; a janela pede complementos, adicionais e quantidade
function startItem(ci,ki,vi){
  const k=CATS[ci].cards[ki], v=k.p.variants[vi];
  F={card:{cat:k.cat,label:v.label,single:true,picksMax:v.max_flavors},n:1,step:0,flavors:[{...k.p,price:v.price,regular:v.regular,promo:v.promo}],border:null,addons:{},choice:null,picks:[],qty:1,notes:""};
  renderStep();
  document.getElementById("ovl").classList.add("on");
}
const isSingle=()=>!!(F&&F.card.single);
const picksOf=()=>F.card.cat.picks||{label:"Complementos",options:[]};
function addDrink(ci,ki,vi){
  if(CLOSED){toast(CLOSED_MSG);return;}
  const k=CATS[ci].cards[ki], v=k.p.variants[vi];
  pushDrink(k.cat,k.p,v,1);
  renderCart();toast(`${k.p.name} (${v.label}) adicionado à cesta.`);
}
function pushDrink(cat,p,v,qty){
  const same=cart.find(i=>i.sel.category_id===cat.id&&i.sel.flavors[0]===p.id&&i.variant===v.label);
  if(same)same.qty+=qty;
  else cart.push({sel:{category_id:cat.id,variant:v.label,flavors:[p.id],border_id:null,addons:[],combo_choice:null},
    title:p.name,variant:v.label,border:"",addons:"",extras:"",notes:"",price:v.price,qty});
}
// tela “Quer uma bebida?” depois da borda: cada bebida do cardápio em cada tamanho
function drinkList(){return DATA.categories.filter(c=>c.kind==="bebida").flatMap(c=>c.products.flatMap(p=>p.variants.map(v=>({c,p,v}))));}
function drinkPicked(){const l=drinkList();return Object.entries(F.drinks||{}).filter(([i,q])=>q>0&&l[i]).map(([i,q])=>({...l[i],q}));}
function drinksTotal(){return drinkPicked().reduce((s,d)=>s+d.q*d.v.price,0);}
function drink(i,d){F.drinks=F.drinks||{};F.drinks[i]=Math.max(0,(F.drinks[i]||0)+d);if(!F.drinks[i])delete F.drinks[i];renderStep();}
// toque fora da janela: fecha, menos em formulário (cadastro, entrar, finalizar pedido), que só fecha no X
function backdropClose(){
  if(document.querySelector("#md #accf, #md #ckf")){
    const x=document.querySelector("#md .x");if(x){x.classList.remove("nudge");void x.offsetWidth;x.classList.add("nudge");}
    toast("Para fechar, toque no X.");return;
  }
  closeModal();
}
function closeModal(){document.getElementById("ovl").classList.remove("on");F=null;}
function flavorPool(){
  const k=F.card;
  if(k.cat.kind==="metro"){const src=comboOf(k.cat).sources;return DATA.categories.filter(c=>c.kind!=="metro"&&src.includes(c.slug)).flatMap(c=>c.products.map(p=>({...p,price:k.fixed,fixed:true})));}
  const of=(c,tag)=>c.products.map(p=>{const v=p.variants.find(v=>v.label===k.label);return v?{...p,price:v.price,regular:v.regular,promo:v.promo,...(tag?{mix:tag}:{})}:null;}).filter(Boolean);
  const own=of(k.cat);
  if(F.n<2||!(k.cat.mix||[]).length)return own;
  // meio a meio também com sabores de outra linha (o dono liga na categoria), ex.: 1/2 Frango 1/2 Oreo
  return own.concat(DATA.categories.filter(c=>k.cat.mix.includes(c.slug)).flatMap(c=>of(c,c.name.replace(/^Pizzas? /i,""))));
}
const mixOk=()=>!F.flavors.length||F.flavors.some(f=>f&&!f.mix);
const mixTag=p=>p.mix?` <i class="mix-tag">${esc(p.mix)}</i>`:"";
const mixHead=(pool,pi)=>pool[pi].mix&&(!pi||!pool[pi-1].mix)?`<div class="mix-sep">Sabores ${esc(pool[pi].mix)} (meio a meio)</div>`:"";
function isPremium(){return !!F.card.cat.allows_addons;}
// adicional na pizza toda ou só numa parte: "toda", "meia" (pizza de 1 sabor) ou o nº do sabor (meio a meio).
// O preço de metade é o que o dono cadastrou em Bordas e adicionais; sem ele, só pizza toda.
const addonWhole=()=>isSingle()||!SMALL_PIZZA.test(F.card.label);
function addonSide(a){if(isSingle()||!["pizza","doce"].includes(F.card.cat.kind))return null;const v=addonWhole()?a.side_whole:a.side_half;return v==null?null:v;}
function addonPart(i){const w=(F.addonAt||{})[i];return w==null||addonSide(DATA.addons[i])==null||(w==="meia"&&F.n!==1)||(typeof w==="number"&&w>=F.n)?"toda":w;}
function addonPrice(i){const a=DATA.addons[i];return addonPart(i)==="toda"?(addonWhole()?a.price_whole:a.price_half):addonSide(a);}
function partLabel(w){if(w==="meia")return "só em meia pizza";const f=F.flavors[w];return `só ${F.n===2?"na metade":"no 1/"+F.n} ${f?f.name:(w+1)+"º sabor"}`;}
function addonLine(i,q){const w=addonPart(i);return `${q}x ${DATA.addons[i].name}${w==="toda"?"":" ("+partLabel(w)+")"}`;}
function addonAt(i,w){F.addonAt[i]=w;renderStep();}
function borderLabel(b){return b.group.replace(/^Borda /,"")+" - "+b.name;}
// bordas que valem para a pizza escolhida (o dono define em Bordas e adicionais → Onde aparece)
function borderOptions(){const k=F.card;if(F.flavors.some(f=>f&&f.no_border))return []; // calzone etc.
  return DATA.borders.map((b,i)=>({b,i})).filter(({b})=>!(b.no_sizes||[]).includes(k.label)&&!(b.no_categories||[]).includes(k.cat.slug));}
// combo (kind "metro"): preço fixo, sabores das linhas escolhidas no painel, brindes e uma pergunta opcional ao cliente
function comboOf(c){const x=c.combo||{};return {sources:x.sources||[],extras:x.extras||[],choice_label:x.choice_label||"",choice_options:x.choice_options||[]};}
function lineName(slug){const c=DATA.categories.find(c=>c.slug===slug);return c?c.name.replace(/^Pizzas? /i,""):slug;}
function comboNote(c){
  const src=comboOf(c).sources.map(lineName), max=c.products[0].variants[0].max_flavors;
  const lines=src.length>1?`das linhas ${src.slice(0,-1).join(", ")} e ${src[src.length-1]}`:`da linha ${src[0]||""}`;
  return `${c.name}: preço fixo, até ${max} sabor${max>1?"es":""} ${lines}.`;
}
function isCombo(){return F.card.cat.kind==="metro";}
function comboExtras(){if(!isCombo())return "";const c=comboOf(F.card.cat),x=[...c.extras];if(c.choice_options.length&&F.choice)x.push(`${c.choice_label||"Escolha"}: ${F.choice}`);return x.join(", ");}
// opções escolhidas pelo dono em Aparência → Como o site funciona (services/site_options.py)
const SITE=Object.assign({flavors_one_page:true,borders_grouped:true,flavor_photos:true},DATA.site||{});
const thumb=p=>SITE.flavor_photos&&p.image?`<img class="th" src="${esc(p.image)}" alt="" loading="lazy">`:"";
function steps(){const s=[];
  if(isSingle()){if(F.card.cat.kind==="montar"&&picksOf().options.length&&F.card.picksMax>0)s.push({type:"picks"});if(isPremium())s.push({type:"addons"});s.push({type:"confirm"});return s;}
  if(SITE.flavors_one_page&&F.n>1)s.push({type:"flavors"});else for(let i=0;i<F.n;i++)s.push({type:"flavor",i});
  if(isCombo()){if(comboOf(F.card.cat).choice_options.length)s.push({type:"choice"});}
  else{if(borderOptions().length)s.push({type:"border"});if(isPremium())s.push({type:"addons"});
    if(SITE.ask_more)s.push({type:"more"});  // Sim: esta pizza vai para a cesta e o cliente escolhe outra (sem bebida agora)
    if(SITE.offer_drink&&drinkList().length&&F.more!==true)s.push({type:"drink"});}
  s.push({type:"confirm"});return s;}
function ordinal(i){return `${i+1}º`;}
function unitPrice(){
  const k=F.card; let p;
  if(k.cat.kind==="metro") p=k.fixed; else p=Math.max(...F.flavors.map(f=>f.price));
  if(F.border!=null) p+=DATA.borders[F.border].price;
  Object.entries(F.addons).forEach(([i,q])=>{p+=q*addonPrice(i);});
  return p;
}
function renderStep(){
  const prevBody=document.querySelector("#md .body"), sameStep=F._shown===F.step, keepTop=sameStep&&prevBody?prevBody.scrollTop:0;
  if(!sameStep)F.q="";
  const st=steps()[F.step], md=document.getElementById("md"); let t="",sub="",body="",nextOk=true,nextLbl="Avançar ›";
  if(st.type==="flavor"){
    t=`Escolha o ${ordinal(st.i)} sabor.`;
    const cur=F.flavors[st.i];
    const pool=flavorPool();body=`<input class="srch" placeholder="Busque por um sabor" value="${esc(F.q||"")}" oninput="F.q=this.value;fl(this.value)"><div id="fl">`+pool.map((p,pi)=>`${mixHead(pool,pi)}<div class="opt ${cur&&cur.id===p.id?"sel":""}" data-n="${esc(p.name.toLowerCase())}" onclick="pickFlavor(${pi})">${thumb(p)}<div class="grow"><div class="n">${esc(p.name)}${mixTag(p)}${!p.fixed&&rewardTag(F.card,p.id)?` <i class="gift-tag">🎁 vale no seu prêmio</i>`:""}</div><div class="d">${esc(p.description||"")}</div>${p.fixed?"":`<div class="p">${was(p)}${money(p.price)}${p.promo?` <i class="promo-tag">${esc(p.promo)}</i>`:""}</div>`}</div></div>`).join("")+`</div>`;
    nextOk=!!cur&&(st.i<F.n-1||mixOk());
    if(cur&&st.i===F.n-1&&!mixOk())sub=`Escolha pelo menos 1 sabor ${esc(F.card.cat.name.replace(/^Pizzas? /i,""))}.`;
  } else if(st.type==="flavors"){
    const got=F.flavors.length;
    t=`Escolha ${F.n} sabores`; sub=got<F.n?`Marque ${F.n-got===F.n?"os":"mais"} ${F.n-got} ${F.n-got>1?"sabores":"sabor"} · ${got} de ${F.n}`:`Pronto: ${F.flavors.map(f=>esc(f.name)).join(" + ")}`;
    const pool=flavorPool();body=`<input class="srch" placeholder="Busque por um sabor" value="${esc(F.q||"")}" oninput="F.q=this.value;fl(this.value)"><div id="fl">`+pool.map((p,pi)=>{const on=F.flavors.some(f=>f.id===p.id);return `${mixHead(pool,pi)}<div class="opt multi ${on?"sel":""}" data-n="${esc(p.name.toLowerCase())}" onclick="pickMany(${pi})" role="checkbox" aria-checked="${on}"><span class="ck-box" aria-hidden="true">${on?"✓":""}</span>${thumb(p)}<div class="grow"><div class="n">${esc(p.name)}${mixTag(p)}${!p.fixed&&rewardTag(F.card,p.id)?` <i class="gift-tag">🎁 vale no seu prêmio</i>`:""}</div><div class="d">${esc(p.description||"")}</div>${p.fixed?"":`<div class="p">${was(p)}${money(p.price)}${p.promo?` <i class="promo-tag">${esc(p.promo)}</i>`:""}</div>`}</div></div>`;}).join("")+`</div>`;
    nextOk=got===F.n&&mixOk();
    if(got===F.n&&!mixOk())sub=`Escolha pelo menos 1 sabor ${esc(F.card.cat.name.replace(/^Pizzas? /i,""))}.`;
  } else if(st.type==="choice"){
    const c=comboOf(F.card.cat); t=c.choice_label||"Escolha uma opção"; sub="Vem junto com o combo.";
    body=c.choice_options.map((o,i)=>`<div class="opt" onclick="F.choice=comboOf(F.card.cat).choice_options[${i}];renderStep()"><input type="radio" ${F.choice===o?"checked":""}><div class="grow" style="font-weight:400">${esc(o)}</div></div>`).join("");
    nextOk=!!F.choice;
  } else if(st.type==="border"){
    t="Bordas Recheadas"; sub="Escolha 1 opção para a pizza.";
    const groups=[...new Set(DATA.borders.map(b=>b.group))];
    const none=`<div class="opt" onclick="F.border=null;renderStep()"><input type="radio" ${F.border==null?"checked":""}><div class="grow n" style="font-weight:400">Sem borda</div></div>`;
    const opts=borderOptions(), byGroup=[...new Set(opts.map(o=>o.b.group))];
    const row=({b,i},label)=>`<div class="opt" onclick="F.border=${i};renderStep()"><input type="radio" ${F.border===i?"checked":""}><div class="grow" style="font-weight:400">${esc(label)}</div><span class="pr">${money(b.price)}</span></div>`;
    if(SITE.borders_grouped&&byGroup.length>1){
      // um bloco por tipo (Tradicional, Caracol, Vulcão): o cliente toca no tipo para ver os sabores
      F.openGroups=F.openGroups||new Set(F.border!=null?[DATA.borders[F.border].group]:[]);
      body=none+byGroup.map(g=>{const items=opts.filter(o=>o.b.group===g),from=Math.min(...items.map(o=>o.b.price)),has=items.some(o=>o.i===F.border);
        return `<details class="bgrp${has?" has":""}" data-g="${esc(g)}" ${F.openGroups.has(g)?"open":""} ontoggle="bgToggle(this)"><summary><b>${esc(g)}</b><small>${items.length} sabor${items.length>1?"es":""} · a partir de ${money(from)}${has?" · ✓ escolhida":""}</small></summary>${items.map(o=>row(o,o.b.name)).join("")}</details>`;}).join("");
    } else body=none+opts.map(o=>row(o,`${o.b.group} — ${o.b.name}`)).join("");
  } else if(st.type==="more"){
    const drinkNext=SITE.offer_drink&&drinkList().length;
    t="Quer pedir mais alguma pizza?"; sub=drinkNext?"Se não, seguimos para a bebida e o pagamento.":"Se não, seguimos para o pagamento.";
    body=`<div class="more-q"><button class="more-yes${F.more===true?" on":""}" onclick="moreAnswer(true)">🍕 Sim, quero mais uma pizza<small>Esta pizza fica guardada na cesta e você volta ao cardápio para escolher a próxima.</small></button><button class="more-no${F.more===false?" on":""}" onclick="moreAnswer(false)">Não, continuar ›</button></div>`;
    nextLbl="";
  } else if(st.type==="drink"){
    const got=drinkPicked();
    t="Quer uma bebida?"; sub=got.length?`Bebida: ${money(drinksTotal())} · vai junto para a cesta`:"Toque no + para escolher, ou siga sem bebida.";
    body=drinkList().map(({p,v},i)=>`<div class="opt" style="cursor:default">${thumb(p)}<div class="cnt"><button class="m" onclick="drink(${i},-1)" aria-label="Tirar ${esc(p.name)}">−</button><span>${(F.drinks||{})[i]||0}</span><button class="p" onclick="drink(${i},1)" aria-label="Pôr ${esc(p.name)}">+</button></div><div class="grow" style="font-weight:400">${esc(p.name)}${v.label&&v.label!=="Único"?` <small>${esc(v.label)}</small>`:""}</div><span class="pr">${was(v)}${money(v.price)}</span></div>`).join("");
    nextLbl=got.length?"Avançar ›":"Não quero bebida ›";
  } else if(st.type==="picks"){
    const pk=picksOf(), max=F.card.picksMax, got=F.picks.length;
    t=pk.label; sub=`Escolha até ${max} (grátis) · ${got} de ${max}`;
    body=pk.options.map((o,i)=>{const on=F.picks.includes(o);return `<div class="opt multi ${on?"sel":""}" onclick="pickOption(${i})" role="checkbox" aria-checked="${on}"><span class="ck-box" aria-hidden="true">${on?"✓":""}</span><div class="grow" style="font-weight:400">${esc(o)}</div></div>`;}).join("");
  } else if(st.type==="addons"){
    const anySide=DATA.addons.some(a=>addonSide(a)!=null);
    t="Adicionais"; sub=`Escolha entre 0 e 5 opções${isSingle()?"":" para a pizza"}.${anySide?" Dá para pôr na pizza toda ou só numa metade.":""}`;
    body=DATA.addons.map((a,i)=>{const q=F.addons[i]||0, side=addonSide(a), w=addonPart(i);
      const places=side==null||!q?"":`<div class="where"><button class="${w==="toda"?"on":""}" onclick="addonAt(${i},'toda')">Pizza toda</button>${F.n===1?`<button class="${w==="meia"?"on":""}" onclick="addonAt(${i},'meia')">Só em meia pizza</button>`:F.flavors.map((f,k)=>`<button class="${w===k?"on":""}" onclick="addonAt(${i},${k})">${F.n===2?"Só na metade":"Só no 1/"+F.n} ${esc(f?f.name:(k+1)+"º sabor")}</button>`).join("")}</div>`;
      return `<div class="opt addon" style="cursor:default"><div class="line"><div class="cnt"><button class="m" onclick="addon(${i},-1)">−</button><span>${q}</span><button class="p" onclick="addon(${i},1)">+</button></div><div class="grow" style="font-weight:400">${esc(a.name)}</div><span class="pr">${money(q?addonPrice(i):addonWhole()?a.price_whole:a.price_half)}${side!=null&&!q?`<small class="half-price">só ½ ${money(side)}</small>`:""}</span></div>${places}</div>`;}).join("");
  } else {
    t="Confirmação"; sub="Escolha a quantidade do item"; nextLbl="Adicionar";
    const k=F.card, up=unitPrice();
    const ttl=isSingle()?`${F.flavors[0].name}${k.label!=="Único"?" · "+k.label:""}`:k.cat.kind==="metro"?`${k.title}`:`PIZZA ${k.cat.name.replace(/^Pizzas? /i,"")} ${k.label}${k.slices?` · ${k.slices} pedaços`:""} (${F.n} sabor${F.n>1?"es":""})`;
    body=`<div class="conf"><div class="row"><div><div class="ttl">${esc(ttl)}</div>${isSingle()?(F.picks.length?`<div class="sub">${esc(picksOf().label)}: ${esc(F.picks.join(", "))}</div>`:""):F.flavors.map(f=>`<div class="sub">1 x ${F.n>1?"1/"+F.n+" ":""}${esc(f.name)}</div>`).join("")}${F.border!=null?`<div class="sub">Borda: ${esc(borderLabel(DATA.borders[F.border]))}</div>`:""}${Object.entries(F.addons).filter(([,q])=>q>0).map(([i,q])=>`<div class="sub">${esc(addonLine(i,q))}</div>`).join("")}${comboExtras()?`<div class="sub">Acompanha: ${esc(comboExtras())}</div>`:""}${drinkPicked().map(d=>`<div class="sub">+ ${d.q} x ${esc(d.p.name)}${d.v.label&&d.v.label!=="Único"?" "+esc(d.v.label):""} (${money(d.q*d.v.price)})</div>`).join("")}</div>
      <div><div class="cnt" style="display:flex;gap:8px;align-items:center;justify-content:flex-end"><button class="m" style="width:22px;height:22px;border-radius:50%;border:0;background:var(--red);color:#fff;font-weight:700" onclick="F.qty=Math.max(1,F.qty-1);renderStep()">−</button><span>${F.qty}</span><button style="width:22px;height:22px;border-radius:50%;border:0;background:#2fb344;color:#fff;font-weight:700" onclick="F.qty++;renderStep()">+</button></div>
      <div class="big">${money(up*F.qty+drinksTotal())}<small>${money(up)}${drinkPicked().length?" + bebida":""}</small></div></div></div>
      <textarea placeholder="Observações" oninput="F.notes=this.value">${esc(F.notes)}</textarea>
      ${isSingle()?"":k.cat.kind==="metro"?`<p class="note">*${esc(k.cat.name)}: preço fixo, independente dos sabores.</p>`:F.n>1?`<p class="note">*O valor da pizza será definido pelo sabor de maior valor.</p>`:""}</div>`;
  }
  md.innerHTML=`<button class="x" onclick="closeModal()">×</button><div class="t"><h2>${t}</h2>${sub?`<p>${sub}</p>`:""}</div><div class="body">${body}</div>
    <div class="ft">${F.step>0?`<button class="bk" onclick="F.step--;renderStep()">‹ Voltar</button>`:""}${nextLbl?`<button class="nx" ${nextOk?"":"disabled"} onclick="next()">${nextLbl}</button>`:""}</div>`;
  F._shown=F.step;
  if(F.q)fl(F.q);
  const b=md.querySelector(".body"); if(b)b.scrollTop=keepTop;
}
function moreAnswer(yes){F.more=yes;F.step++;renderStep();}
function fl(q){q=q.toLowerCase();document.querySelectorAll("#fl .opt").forEach(o=>o.style.display=o.dataset.n.includes(q)?"":"none");}
function bgToggle(el){if(!F||!F.openGroups)return;if(el.open)F.openGroups.add(el.dataset.g);else F.openGroups.delete(el.dataset.g);}
function pickMany(pi){
  const p=flavorPool()[pi], at=F.flavors.findIndex(f=>f.id===p.id);
  if(at>=0)F.flavors.splice(at,1);
  else if(F.flavors.length<F.n)F.flavors.push(p);
  else{toast(`Você já marcou ${F.n} sabores. Toque num marcado para trocar.`);return;}
  if(!borderOptions().length)F.border=null;
  renderStep();
}
function pickOption(i){
  const o=picksOf().options[i], at=F.picks.indexOf(o);
  if(at>=0)F.picks.splice(at,1);
  else if(F.picks.length<F.card.picksMax)F.picks.push(o);
  else{toast(`Você já marcou ${F.card.picksMax}. Toque num marcado para trocar.`);return;}
  renderStep();
}
function pickFlavor(pi){F.flavors[steps()[F.step].i]=flavorPool()[pi];if(!borderOptions().length)F.border=null;renderStep();}
function addon(i,d){const tot=Object.values(F.addons).reduce((s,q)=>s+q,0);const cur=F.addons[i]||0;if(d>0&&tot>=5)return;F.addons[i]=Math.max(0,cur+d);if(!F.addons[i]){delete F.addons[i];if(F.addonAt)delete F.addonAt[i];}renderStep();}
function next(){
  const s=steps();
  if(s[F.step].type==="confirm"){
    const k=F.card;
    const title=isSingle()?F.flavors[0].name:k.cat.kind==="metro"?`${k.cat.name}: ${F.flavors.map(f=>f.name).join(" + ")}`:(F.n>1?F.flavors.map(f=>`1/${F.n} ${f.name}`).join(" + "):F.flavors[0].name);
    // sel = o que foi escolhido (ids); é isso que o servidor usa para calcular o preço. O restante é só exibição.
    const sel={category_id:k.cat.id,variant:k.label,flavors:F.flavors.map(f=>f.id),border_id:F.border!=null?DATA.borders[F.border].id:null,addons:Object.entries(F.addons).map(([i,q])=>{const w=addonPart(i);return w==="toda"?{id:DATA.addons[i].id,qty:q}:{id:DATA.addons[i].id,qty:q,part:w};}),combo_choice:F.choice||null,...(isSingle()&&F.card.cat.kind==="montar"?{picks:[...F.picks]}:{})};
    const base=isCombo()?k.fixed:Math.max(...F.flavors.map(f=>f.price));
    cart.push({sel,base,title,variant:k.label,border:F.border!=null?borderLabel(DATA.borders[F.border]):"",addons:Object.entries(F.addons).map(([i,q])=>addonLine(i,q)).join(", "),extras:isSingle()?(F.picks.length?`${picksOf().label}: ${F.picks.join(", ")}`:""):comboExtras(),notes:F.notes.trim(),price:unitPrice(),qty:F.qty});
    const drinks=drinkPicked(); drinks.forEach(d=>pushDrink(d.c,d.p,d.v,d.q));
    const more=F.more, slug=k.cat.slug;
    closeModal();renderCart();
    if(more===true){toast("Pizza na cesta! Agora escolha a próxima pizza.");goCat(slug);return;}
    if(more===false){  // respondeu que não quer mais pizza: vai direto para o pagamento
      openCheckout();if(!document.getElementById("ovl").classList.contains("on"))openCart();return;
    }
    toast(drinks.length?"Pizza e bebida adicionadas à cesta.":"Item adicionado à cesta.");return;
  }
  F.step++;renderStep();
}

/* ---------- cesta ---------- */
function subtotal(){return cart.reduce((s,i)=>s+i.price*i.qty,0);}
function renderCart(){
  const c=document.getElementById("cart");
  document.getElementById("mbar-total").textContent=money(subtotal());
  const cnt=document.getElementById("mbar-count"); if(cnt)cnt.textContent=cart.reduce((s,i)=>s+i.qty,0);
  if(!cart.length){c.innerHTML=`<div class="empty"><span class="ic" aria-hidden="true">🛒</span>Sua cesta ainda está vazia. Escolha um item do cardápio.</div>`;return;}
  const wd=document.getElementById("withdraw").checked;
  c.innerHTML=`<div class="hd"><span>🛒 Sua cesta</span><span>${cart.reduce((s,i)=>s+i.qty,0)} item(ns)</span></div>`+
    cart.map((i,idx)=>`<div class="ci"><div><b>${esc(i.title)}</b><small>${esc(i.variant)}${i.border?" · Borda "+esc(i.border):""}${i.addons?" · "+esc(i.addons):""}${i.extras?" · Acompanha: "+esc(i.extras):""}${i.notes?" · Obs: "+esc(i.notes):""}</small><span class="lt">${money(i.price*i.qty)}</span></div>
      <div class="q"><button class="m" onclick="qty(${idx},-1)">−</button>${i.qty}<button class="p" onclick="qty(${idx},1)">+</button></div></div>`).join("")+
    `<div class="ct"><span>Subtotal</span><span>${money(subtotal())}</span></div><div class="ct"><span>Entrega</span><span>${wd?"retirada":DATA.km?"pela distância":"por bairro"}</span></div>
     ${DATA.min_order&&subtotal()<DATA.min_order?`<p class="closed-note">Pedido mínimo: ${money(DATA.min_order)} (sem a entrega).</p>`:""}
     ${CLOSED?`<p class="closed-note">${CLOSED_MSG}</p>`:`<button class="go" onclick="openCheckout()">Finalizar pedido</button>`}`;
}
function qty(i,d){cart[i].qty+=d;if(cart[i].qty<=0)cart.splice(i,1);renderCart();}
function openCart(){
  if(!cart.length){closeModal();toast("Sua cesta ainda está vazia.");return;}
  const md=document.getElementById("md");
  md.innerHTML=`<button class="x" onclick="closeModal()">×</button><div class="t"><h2>Sua cesta</h2></div><div class="body" style="padding:0"><div class="withdraw" style="margin:10px 16px;border:1px solid #ddd"><div>Retirar na loja<small>${esc(DATA.tenant.address)}</small></div><input type="checkbox" ${document.getElementById("withdraw").checked?"checked":""} onchange="document.getElementById('withdraw').checked=this.checked;renderCart()"></div>
    ${cart.map((i,idx)=>`<div class="ci"><div><b>${esc(i.title)}</b><small>${esc(i.variant)}${i.border?" · Borda "+esc(i.border):""}${i.addons?" · "+esc(i.addons):""}${i.extras?" · Acompanha: "+esc(i.extras):""}</small><span class="lt">${money(i.price*i.qty)}</span></div><div class="q"><button class="m" onclick="qty(${idx},-1);openCart()">−</button>${i.qty}<button class="p" onclick="qty(${idx},1);openCart()">+</button></div></div>`).join("")}
    <div class="ct tot"><span>Subtotal</span><span>${money(subtotal())}</span></div></div>
    <div class="ft"><button class="bk" onclick="closeModal()">‹ Voltar</button><button class="nx" onclick="openCheckout()">Finalizar pedido</button></div>`;
  document.getElementById("ovl").classList.add("on");
}
function toast(m){const t=document.getElementById("toast");t.textContent=m;t.classList.add("on");setTimeout(()=>t.classList.remove("on"),2200);}

/* ---------- checkout → WhatsApp ---------- */
function openCheckout(){
  if(!cart.length)return;
  if(CLOSED){toast(CLOSED_MSG);return;}
  if(DATA.min_order&&subtotal()<DATA.min_order){toast(`O pedido mínimo é de ${money(DATA.min_order)} (sem a entrega).`);return;}
  const wd=document.getElementById("withdraw").checked;
  const md=document.getElementById("md");
  md.innerHTML=`<button class="x" onclick="closeModal()">×</button><div class="t"><h2>Finalizar pedido</h2><p>${DATA.pix?"Pague pelo Pix aqui no site ou na entrega.":"Pagamento na entrega."} O pedido é enviado pelo WhatsApp.</p></div>
  <form class="body ck" id="ckf" onsubmit="return finish(event)">
    ${ckAccount()}
    <label>Nome<input name="nome" required></label>
    <label>Telefone / WhatsApp<input name="tel" type="tel" required ${ACC?"readonly":""}></label>
    <label style="display:flex;align-items:center;gap:8px;margin-top:12px"><input type="checkbox" id="ck-wd" style="width:18px;height:18px;margin:0" ${wd?"checked":""} onchange="document.getElementById('addr').style.display=this.checked?'none':'';totals()"> Retirar na loja</label>
    <div id="addr" style="${wd?"display:none":""}">
      <div class="res-pick" role="radiogroup" aria-label="Tipo de endereço"><span class="res-lbl">Tipo de endereço</span>${RESIDENCES.map(([v,l])=>`<label><input type="radio" name="tipo" value="${v}" ${v==="casa"?"checked":""} onchange="resChange()"><span>${l}</span></label>`).join("")}</div>
      <label id="predio-box" hidden><span id="predio-lbl">Nome do prédio</span><input name="predio" maxlength="120"></label>
      ${DATA.km?`<label>CEP<input name="cep" id="cep" inputmode="numeric" maxlength="9" placeholder="00000-000" autocomplete="postal-code" oninput="cepInput(this)"></label>
      <p class="km-info" id="km-info" aria-live="polite">${KM_ASK_CEP}</p>`:""}
      <label>Rua<input name="rua"${DATA.km?` onchange="kmQuote()"`:""}></label>
      <div class="r2"><label>Número<input name="num"${DATA.km?` oninput="kmNumberInput()" onchange="kmQuote()"`:""}></label><label>Complemento<input name="comp"></label></div>
      ${DATA.km?`<label>Bairro<input name="bairro" id="bairro" onchange="kmQuote()"></label>`:`<label>Bairro<select name="bairro" id="bairro" onchange="totals()"><option value="">Selecione…</option>${DATA.neighborhoods.map(n=>`<option value="${esc(n.name)}">${esc(n.name)} — ${money(n.fee)}</option>`).join("")}<option value="__outro__">Outro bairro (taxa a confirmar)</option></select></label>`}
      <label>Ponto de referência<input name="ref"></label>
    </div>
    <label>Forma de pagamento<select name="pag" id="pag" required onchange="document.getElementById('troco').style.display=this.value==='Dinheiro'?'':'none';const pn=document.getElementById('pix-note');if(pn)pn.hidden=this.value!=='Pix'"><option value="">Selecione…</option>${DATA.tenant.accepted_payments.split(",").filter(p=>p.trim()).map(p=>`<option>${esc(p.trim())}</option>`).join("")}</select></label>${DATA.pix?`<p class="pix-note" id="pix-note" hidden>Pix: ao finalizar, aparece o QR Code e o “Pix copia e cola” com o valor do pedido para você pagar no app do banco.</p>`:""}
    <label id="troco" style="display:none">Troco para quanto? (opcional; maior que o total)<input name="troco" type="number" step="0.01" min="0" inputmode="decimal"></label>
    <label>Dividir a conta?<select name="dividir" onchange="totals()"><option value="">Não, uma pessoa paga tudo</option>${[2,3,4,5,6,7,8,9,10].map(n=>`<option value="${n}">Dividir entre ${n} pessoas</option>`).join("")}</select></label>
    <div class="cpn-box" id="cpn-box"></div>
    <div class="sum" id="sum"></div>
    <p class="privacy">Usamos seu nome, telefone e endereço só para entregar e falar sobre o seu pedido.</p>
  </form>
  <div class="ft"><button class="bk" type="button" onclick="openCart()">‹ Voltar</button><button class="nx" type="submit" form="ckf" style="background:#25d366">Enviar pelo WhatsApp</button></div>`;
  document.getElementById("ovl").classList.add("on");fillRemembered();fillAccount();renderCouponBox();totals();if(DATA.km)kmQuote();
}
// nome, telefone e endereço ficam salvos só neste aparelho, para o próximo pedido ser mais rápido
const REMEMBER_KEY="snep_cliente_"+DATA.tenant.slug;
/* ---------- Pix com QR Code (painel → Loja → Pix pelo site) ---------- */
function pixBox(r){
  if(r.total<=0)return `<div class="pix-box"><p>Nada a pagar: o desconto cobriu o pedido inteiro. 🎉</p></div>`;
  if(r.pix_pending)return `<div class="pix-box"><p>Pix: como a taxa de entrega do seu bairro ainda vai ser confirmada, a pizzaria te manda o valor final pelo WhatsApp.</p></div>`;
  if(!r.pix)return "";
  return `<div class="pix-box"><h4>Pague com Pix</h4><p class="pix-amount">${money(r.pix.amount)}</p>
    <img class="pix-qr" src="${r.pix.qr}" alt="QR Code do Pix">
    <p class="pix-help">No app do banco: <b>Pix → Ler QR Code</b>. Ou copie o código e use <b>Pix copia e cola</b>:</p>
    <textarea class="pix-code" id="pix-code" readonly rows="3" onclick="this.select()">${esc(r.pix.code)}</textarea>
    <button type="button" class="btn-red pix-copy" onclick="copyPix(this)">Copiar código Pix</button></div>`;
}
function copyPix(btn){
  const ta=document.getElementById("pix-code"), ok=()=>{btn.textContent="Código copiado ✓";toast("Código Pix copiado. Cole no app do banco.");};
  if(navigator.clipboard&&window.isSecureContext)navigator.clipboard.writeText(ta.value).then(ok,()=>{ta.select();document.execCommand("copy");ok();});
  else{ta.select();document.execCommand("copy");ok();}
}
function remember(p){try{
  // retirada: guarda só nome e telefone, sem apagar o endereço do pedido anterior
  const old=p.withdraw?JSON.parse(localStorage.getItem(REMEMBER_KEY)||"{}")||{}:{};
  localStorage.setItem(REMEMBER_KEY,JSON.stringify(p.withdraw?{...old,nome:p.customer_name,tel:p.customer_phone}:
    {nome:p.customer_name,tel:p.customer_phone,cep:p.cep,rua:p.street,num:p.number,comp:p.complement,bairro:p.neighborhood,ref:p.reference,tipo:p.residence,predio:p.building}));}catch(e){}}
function setResidence(tipo,predio){
  const r=document.querySelector(`#ckf [name=tipo][value="${tipo}"]`);if(!r||resType()!=="casa")return;
  r.checked=true;const f=document.getElementById("ckf");if(predio&&!f.predio.value)f.predio.value=predio;resChange();
}
// bairro: lista (frete por bairro) ou campo de texto (frete por distância)
function setBairro(v){const b=document.getElementById("bairro");if(!v||b.value)return;if(b.tagName!=="SELECT"||[...b.options].some(o=>o.value===v))b.value=v;}
function fillRemembered(){
  let d=null;try{d=JSON.parse(localStorage.getItem(REMEMBER_KEY)||"null");}catch(e){}
  if(!d)return;
  const f=document.getElementById("ckf");
  ["nome","tel","cep","rua","num","comp","ref"].forEach(k=>{const el=f.querySelector(`[name=${k}]`);if(el&&!el.value&&d[k])el.value=d[k];});
  setBairro(d.bairro);setResidence(d.tipo,d.predio);
}
/* ---------- frete por distância (painel → Entrega → Por distância) ---------- */
let KMQ=null, KMQ_KEY="", KMQ_RUN=null, KMQ_TIMER=null; // última consulta: {status: ok|far|unknown|store|number, km, fee, approx}
const KM_ASK_CEP="Digite o CEP e o número da casa para calcular a entrega.", KM_ASK_NUMBER="Agora digite o número da casa para calcular a entrega.";
const kmKey=()=>{const f=document.getElementById("ckf");return [f.cep.value.replace(/\D/g,""),f.rua.value.trim(),f.num.value.trim(),f.bairro.value.trim()].join("|");};
const kmText=v=>Number(v).toFixed(1).replace(".",",");
function cepInput(el){
  const d=el.value.replace(/\D/g,"").slice(0,8);el.value=d.length>5?d.slice(0,5)+"-"+d.slice(5):d;
  if(d.length===8){const f=document.getElementById("ckf");f.rua.value="";f.bairro.value="";kmQuote();}
}
// número mudou: o valor antigo já não vale; calcula quando a pessoa para de digitar
function kmNumberInput(){
  clearTimeout(KMQ_TIMER);KMQ=null;KMQ_KEY="";KMQ_RUN=null;
  const f=document.getElementById("ckf"),info=document.getElementById("km-info");
  info.className="km-info";info.textContent=f.num.value.trim()?"Calculando a entrega…":KM_ASK_NUMBER;totals();
  KMQ_TIMER=setTimeout(kmQuote,700);
}
function kmQuote(){
  const f=document.getElementById("ckf");if(!f||!DATA.km)return Promise.resolve();
  clearTimeout(KMQ_TIMER);
  const key=kmKey(),info=document.getElementById("km-info");
  if(key===KMQ_KEY&&KMQ_RUN)return KMQ_RUN;
  const cep=f.cep.value.replace(/\D/g,""),rua=f.rua.value.trim(),num=f.num.value.trim(),hood=f.bairro.value.trim();
  if((cep.length!==8&&!rua)||(!num&&rua)){KMQ=null;KMQ_KEY="";KMQ_RUN=null;info.className="km-info";info.textContent=rua?KM_ASK_NUMBER:KM_ASK_CEP;totals();return Promise.resolve();}
  info.textContent="Calculando a entrega…";info.className="km-info";KMQ_KEY=key;
  const qs=new URLSearchParams({cep,street:rua,number:num,neighborhood:hood});
  KMQ_RUN=fetch(DATA.km.quote_url+"?"+qs).then(r=>r.json()).then(r=>{
    if(KMQ_KEY!==key)return;
    if(!r.ok){KMQ=null;info.textContent=r.error||"Não deu para calcular agora. A pizzaria confirma a taxa.";totals();return;}
    const filled=r.street&&!f.rua.value;
    if(filled)f.rua.value=r.street;
    if(r.neighborhood&&!f.bairro.value)f.bairro.value=r.neighborhood;
    // o endereço mudou enquanto calculava: este valor é do endereço antigo, calcula de novo
    if(f.num.value.trim()!==num||(rua&&f.rua.value.trim()!==rua)||(hood&&f.bairro.value.trim()!==hood)||f.cep.value.replace(/\D/g,"")!==cep){KMQ=null;KMQ_KEY="";KMQ_RUN=null;return kmQuote();}
    KMQ=r;KMQ_KEY=kmKey();
    info.className="km-info"+(r.status==="far"?" bad":r.status==="ok"?" ok":"");
    info.textContent=r.status==="number"?KM_ASK_NUMBER:r.status==="ok"?`Entrega: ${kmText(r.km)} km até você${r.approx?" (aproximado: não achamos este número exato no mapa)":""}`:
      r.status==="far"?`Este endereço fica a cerca de ${kmText(r.km)} km. Entregamos até ${kmText(DATA.km.max)} km. Você pode retirar na loja.`:
      cep.length===8&&!r.cep_found?"CEP não encontrado. Confira o número ou preencha rua e bairro.":
      "Não achamos este endereço no mapa. A pizzaria confirma a taxa pelo WhatsApp.";
    if(r.status==="number"&&filled)f.num.focus();
    totals();
  }).catch(()=>{if(KMQ_KEY===key){KMQ=null;info.textContent="Sem conexão para calcular. A pizzaria confirma a taxa.";totals();}});
  return KMQ_RUN;
}
// casa, apartamento ou condomínio: o dono pode cobrar a mais na entrega (painel → Entrega)
const RESIDENCES=[["casa","Casa"],["apartamento","Apartamento"],["condominio","Condomínio"]];
const resFee=v=>(DATA.residence_fees||{})[v]||0;
function resType(){const r=document.querySelector("#ckf [name=tipo]:checked");return r?r.value:"casa";}
function resChange(){
  const v=resType(),box=document.getElementById("predio-box"),comp=document.querySelector("#ckf [name=comp]");
  box.hidden=v==="casa";
  document.getElementById("predio-lbl").textContent=v==="condominio"?"Nome do condomínio":"Nome do prédio";
  if(comp)comp.placeholder=v==="apartamento"?"Bloco e apartamento (ex.: bloco B, apto 12)":v==="condominio"?"Quadra, rua interna e nº da casa":"";
  totals();
}
function baseFee(){
  if(DATA.km) return KMQ&&KMQ.status==="ok"?KMQ.fee:null;
  const b=document.getElementById("bairro").value; if(!b||b==="__outro__") return null;
  const n=DATA.neighborhoods.find(x=>x.name===b); return n?n.fee:null;
}
function fee(){
  if(document.getElementById("ck-wd").checked) return 0;
  const f=baseFee(); return f===null?null:Math.round((f+resFee(resType()))*100)/100;
}
// mesma conta do servidor (services/split.py): partes iguais, os centavos que sobram nas primeiras
function splitParts(total,n){const c=Math.round(total*100),b=Math.floor(c/n),x=c-b*n;return Array.from({length:n},(_,i)=>(b+(i<x?1:0))/100);}
function splitText(total,n){const p=splitParts(total,n),x=p.filter(v=>v!==p[n-1]).length;return x?`${x} de ${money(p[0])} e ${n-x} de ${money(p[n-1])}`:`${money(p[0])} cada`;}
function totals(){if(COUPON)renderCouponBox();const f=fee(),s=subtotal(),d=accDiscount(),dv=document.querySelector("#md [name=dividir]"),n=dv?Number(dv.value):0;document.getElementById("sum").innerHTML=`<div><span>Subtotal</span><span>${money(s)}</span></div>${d.items?`<div class="disc"><span>Desconto (${esc(d.note)})</span><span>-${money(d.items)}</span></div>`:""}<div${d.free?' class="disc"':""}><span>Entrega${f&&DATA.km&&KMQ?` (${kmText(KMQ.km)} km)`:""}${d.free?` grátis (cupom ${esc(COUPON.code)})`:""}</span><span>${d.free?`<s>${money(f)}</s> ${money(0)}`:f===null?(DATA.km&&KMQ&&KMQ.status==="far"?"fora da área":DATA.km&&!document.querySelector("#ckf [name=num]").value.trim()?"falta o número":"a confirmar"):money(f)}</span></div><div class="tt"><span>Total${f===null?" (sem entrega)":""}</span><span>${money(s-d.value+(f||0))}</span></div>${n>1?`<div class="split"><span>Por pessoa (${n})</span><span>${splitText(s-d.value+(f||0),n)}</span></div>`:""}`;}
function finish(ev){ev.preventDefault();sendOrder(ev.target);return false;}
async function sendOrder(f){
  const wd=document.getElementById("ck-wd").checked;
  if(!wd&&(!f.rua.value||!f.num.value||(!DATA.km&&!f.bairro.value))){toast("Preencha o endereço de entrega.");return false;}
  if(!wd&&DATA.km){
    if(kmKey()!==KMQ_KEY||!KMQ_RUN)await kmQuote();else await KMQ_RUN;
    if(KMQ&&KMQ.status==="far"){toast("Este endereço fica fora da nossa área de entrega. Você pode retirar na loja.");return false;}
  }
  const cash=f.pag.value==="Dinheiro", troco=cash&&f.troco.value?Number(f.troco.value):null;
  const total=subtotal()-accDiscount().value+(fee()||0);
  if(troco!==null&&troco<total-0.004){toast(`O troco tem que ser para um valor maior que o total (${money(total)}).`);f.troco.focus();return false;}
  const payload={withdraw:wd,customer_name:f.nome.value,customer_phone:f.tel.value,street:wd?"":f.rua.value,cep:wd||!DATA.km?"":f.cep.value,number:wd?"":f.num.value,complement:wd?"":f.comp.value,residence:wd?"":resType(),building:wd||resType()==="casa"?"":f.predio.value,
    neighborhood:wd?"":(f.bairro.value==="__outro__"?"":f.bairro.value),reference:wd?"":f.ref.value,payment_method:f.pag.value,change_for:troco,split_people:f.dividir.value?Number(f.dividir.value):null,coupon:COUPON?COUPON.code:"",use_rewards:usedRewards(),push_endpoint:PUSH_ENDPOINT,client_ref:checkoutRef(),
    items:cart.map(i=>({...i.sel,notes:i.notes,quantity:i.qty,title:i.title,border:i.border,addons_text:i.addons,extras_text:i.extras,unit_price:i.price}))};
  const btn=document.querySelector(".md .ft .nx");btn.disabled=true;btn.textContent="Enviando…";
  fetch(DATA.order_url,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)})
    .then(r=>r.json()).then(r=>{
      if(!r.ok){toast(r.error||"Erro ao enviar pedido.");btn.disabled=false;btn.textContent="Enviar pelo WhatsApp";return;}
      keepTrack((r.track_url||"").split("/").pop());  // card de acompanhamento no topo do site
      document.getElementById("md").innerHTML=`<button class="x" onclick="closeModal()">×</button><div class="body succ"><h3>Pedido pronto! 🍕</h3>${r.order_id?`<p>Pedido <b>#${r.ticket}</b> · Total ${money(r.total)}${r.delivery_fee===null?" + entrega a confirmar":""}</p>`:""}${r.discount?`<p class="disc-ok">Desconto de ${money(r.discount)} (${esc(r.discount_note)}) ✓</p>`:""}${r.track_url?`<a class="btn-track" href="${r.track_url}">Acompanhar pedido ›</a>`:""}${pushAskHtml((r.track_url||"").split("/").pop())}${r.eta?`<p class="eta-box">${r.eta_label}: <b>${r.eta}</b></p>`:""}${pixBox(r)}<p>${r.pix?"Depois de pagar, abra o WhatsApp para enviar o pedido e o comprovante para a pizzaria.":"Clique abaixo para abrir o WhatsApp com o pedido preenchido e enviar para a pizzaria."}</p><a class="btn-red btn-wa" style="display:block;padding:14px;font-size:16px" href="${r.wa_link}" target="_blank" rel="noopener">Abrir WhatsApp</a></div><div class="ft"><button class="bk" style="flex:1" onclick="closeModal()">Fechar</button></div>`;
      remember(payload);cart=[];REF_CART="";renderCart();accApi("").then(setAcc);if(COUPON)setCoupon(null);
    }).catch(()=>{toast("Falha de conexão. Tente novamente.");btn.disabled=false;btn.textContent="Enviar pelo WhatsApp";});
  return false;
}
renderCart();

/* ---------- conta do cliente: cadastro pelo telefone, histórico, cartões fidelidade e 1º pedido ---------- */
let ACC=null, AFTER_LOGIN=null; // ACC = dados da conta logada (GET /api/conta)
async function accApi(path,body){
  if(!DATA.account_url)return {ok:false,logged:false}; // plano sem cadastro de cliente
  try{
    const r=await fetch(DATA.account_url+path,{method:body?"POST":"GET",headers:body?{"Content-Type":"application/json"}:{},body:body?JSON.stringify(body):undefined,credentials:"same-origin"});
    return await r.json();
  }catch(e){return {ok:false,error:"Falha de conexão. Tente de novo."};}
}
function setAcc(j){
  ACC=j&&j.logged?j:null;renderAccCard();if(ACC&&typeof pushSync==="function")pushSync();
  const l=document.getElementById("acc-label");if(l)l.textContent=ACC?ACC.name.split(" ")[0]:"Entrar";
}
function perks(){const p=[];if(DATA.first_order)p.push(DATA.first_order.text);(DATA.loyalty||[]).forEach(x=>p.push(`Cartão ${x.name}: a cada ${x.goal} pizzas, ${x.reward}`));return p;}
function stampsHtml(l){let h='<div class="stamps">';for(let i=0;i<l.goal;i++)h+=`<span class="${i<l.filled?"on":""}">${i<l.filled?"🍕":i+1}</span>`;return h+`<span class="gift${l.rewards?" on":""}">🎁</span></div>`;}
function cardHtml(l,click){
  const head=l.full?`<b class="done">Cartão completo! 🎁 ${l.rewards>1?l.rewards+" pizzas grátis":"1 pizza grátis"} para usar</b>`
    :`${l.filled} de ${l.goal} selos${l.rewards?` · 🎁 ${l.rewards} grátis para usar`:` · a cada ${l.goal}, ${esc(l.reward_text)}`}`;
  return `<div class="acc-card${l.full?" full":""}"${click?` onclick="openAccount()" role="button" tabindex="0"`:""}><div class="acc-txt"><b>Cartão ${esc(l.name)}</b>
    <small>${head}<br>Você já comprou ${l.total_stamps} pizza${l.total_stamps===1?"":"s"} ${esc(l.name)}${l.full?(l.saved?` · você já tem ${l.saved} selo${l.saved>1?"s":""} guardado${l.saved>1?"s":""} para o próximo cartão`:" · o próximo cartão começa no seu próximo pedido"):""}</small>
    ${l.pending?`<small class="pending">⏳ +${l.pending} selo${l.pending>1?"s":""} chegando: assim que a pizzaria confirmar seu pedido</small>`:""}</div>${stampsHtml(l)}</div>`;
}
// o cliente volta para o site (ex.: depois da pizzaria confirmar): atualiza o cartão
document.addEventListener("visibilitychange",()=>{if(document.visibilityState==="visible"&&ACC)accApi("").then(setAcc);});
// cartões lado a lado: o cliente arrasta para ver cada um (Promocional, Premium...)
function sliderHtml(cs,click){
  return `<div class="acc-slider"><div class="acc-track" onscroll="slideDots(this)">${cs.map(l=>cardHtml(l,click)).join("")}</div>${cs.length>1?`<div class="acc-dots">${cs.map((_,i)=>`<i class="${i?"":"on"}"></i>`).join("")}</div><p class="acc-swipe">Arraste para o lado para ver o outro cartão ›</p>`:""}</div>`;
}
function slideDots(track){const i=Math.round(track.scrollLeft/track.clientWidth);track.parentElement.querySelectorAll(".acc-dots i").forEach((d,k)=>d.classList.toggle("on",k===i));}
function renderAccCard(){
  const box=document.getElementById("acc-card");if(!box)return;
  if(ACC&&ACC.loyalty&&ACC.loyalty.length)box.innerHTML=sliderHtml(ACC.loyalty,true);
  else if(!ACC&&perks().length)box.innerHTML=`<div class="acc-card invite"><span class="ic" aria-hidden="true">🎁</span><div class="acc-txt"><b>Crie seu cadastro e ganhe</b><small>${perks().map(esc).join("<br>")}</small></div><button class="btn-red" onclick="openAccount('cadastro')">Criar cadastro</button></div>`;
  else box.innerHTML="";
}
function openAccount(tab){
  document.getElementById("md").innerHTML=ACC?accountView():authView(tab||"entrar");
  document.getElementById("ovl").classList.add("on");
}
function authView(tab){
  const reg=tab==="cadastro";
  return `<button class="x" onclick="closeModal()" aria-label="Fechar">×</button><div class="t"><h2>${reg?"Criar cadastro":"Entrar"}</h2><p>Só com seu telefone e uma senha de números.</p></div>
  <form class="body ck" id="accf" onsubmit="return accSubmit(event,'${reg?"cadastro":"entrar"}')">
    ${reg&&perks().length?`<div class="perks">🎁 ${perks().map(esc).join("<br>🍕 ")}</div>`:""}
    ${reg?`<label>Nome<input name="name" required autocomplete="name"></label>`:""}
    <label>Telefone / WhatsApp<input name="phone" type="tel" required autocomplete="tel"></label>
    <label>${reg?"Crie uma senha (6 números)":"Senha"}<input name="pin" type="password" inputmode="numeric" pattern="${reg?"[0-9]{6}":"[0-9]{4,6}"}" maxlength="6" required autocomplete="${reg?"new-password":"current-password"}"></label>
    ${reg?`<label>Repita a senha<input name="pin2" type="password" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" required autocomplete="new-password"></label>`:""}
    <p class="acc-err" id="acc-err" role="alert"></p>
    <p class="acc-switch">${reg?`Já tem cadastro? <a href="#" onclick="openAccount('entrar');return false">Entrar</a>`:`Ainda não tem? <a href="#" onclick="openAccount('cadastro');return false">Criar cadastro</a>`}</p>
    ${reg?`<p class="privacy">Usamos seu nome e telefone só para os seus pedidos e a fidelidade.</p>`:`<p class="privacy">Esqueceu a senha? Peça uma nova para a pizzaria pelo WhatsApp.</p>`}
  </form><div class="ft"><button class="bk" type="button" onclick="backFromLogin()">‹ Voltar</button><button class="nx" type="submit" form="accf">${reg?"Criar cadastro":"Entrar"}</button></div>`;
}
function backFromLogin(){const fn=AFTER_LOGIN;AFTER_LOGIN=null;if(fn)fn();else closeModal();}
async function accSubmit(ev,mode){
  ev.preventDefault();const f=ev.target,err=document.getElementById("acc-err");err.textContent="";
  if(mode==="cadastro"&&f.pin.value!==f.pin2.value){err.textContent="As duas senhas não são iguais.";return false;}
  const btn=document.querySelector(".md .ft .nx");btn.disabled=true;
  const j=await accApi("/"+mode,mode==="cadastro"?{name:f.name.value,phone:f.phone.value,pin:f.pin.value}:{phone:f.phone.value,pin:f.pin.value});
  btn.disabled=false;
  if(!j.ok){err.textContent=j.error||"Não deu certo. Tente de novo.";return false;}
  setAcc(j);toast(mode==="cadastro"?"Cadastro criado!":`Olá, ${ACC.name.split(" ")[0]}!`);
  if(AFTER_LOGIN){const fn=AFTER_LOGIN;AFTER_LOGIN=null;fn();}else openAccount();
  return false;
}
function accountView(){
  const a=ACC,cs=a.loyalty||[];
  return `<button class="x" onclick="closeModal()" aria-label="Fechar">×</button><div class="t"><h2>Olá, ${esc(a.name.split(" ")[0])}!</h2><p>${esc(a.phone)}</p></div><div class="body acc">
    ${a.first_order?`<div class="perks">🎉 Você tem <b>${esc(a.first_order)}</b>. Já sai no seu próximo pedido.</div>`:""}
    ${cs.length?`<h3>Cartões fidelidade</h3>${sliderHtml(cs,false)}${cs.filter(l=>l.rewards).map(l=>`<p class="gift-note">🎁 Você ganhou <b>${l.rewards>1?l.rewards+" × ":""}${esc(l.reward_text)}</b>. Sabores: ${l.flavors.map(esc).join(", ")}. Ponha na cesta e marque “usar” ao finalizar.</p>`).join("")}`:""}
    <h3>Meus pedidos</h3>
    ${a.orders.length?a.orders.map(o=>`<div class="hist"><div class="hl"><b>#${o.ticket}</b> · ${esc(o.date)}<small>${o.items.map(esc).join(", ")}</small></div><div class="hr"><span class="st st-${esc(o.status_code)}">${esc(o.status)}</span><b>${money(o.total)}</b>${o.track_url?`<a href="${o.track_url}">Acompanhar ›</a>`:""}</div></div>`).join(""):`<p class="empty-h">Seus pedidos vão aparecer aqui.</p>`}
    ${pushAccountHtml()}
    <details class="pinchg"><summary>Trocar senha</summary><form onsubmit="return pinChange(event)"><label>Senha atual<input name="pin" type="password" inputmode="numeric" maxlength="6" required></label><label>Senha nova (6 números)<input name="new_pin" type="password" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" required></label><button class="btn-red">Trocar senha</button></form></details>
  </div><div class="ft"><button class="bk" onclick="accLogout()">Sair</button><button class="nx" onclick="closeModal()">Ver cardápio</button></div>`;
}
async function pinChange(ev){ev.preventDefault();const f=ev.target;const j=await accApi("/senha",{pin:f.pin.value,new_pin:f.new_pin.value});if(!j.ok){toast(j.error);return false;}setAcc(j);toast("Senha trocada.");openAccount();return false;}
async function accLogout(){await accApi("/sair",{});setAcc(null);closeModal();toast("Você saiu da sua conta.");}
// prêmio: pizza da categoria/tamanho do cartão, só com sabores liberados pelo dono
function rewardFits(l,catId,label,ids){return catId===l.category_id&&(!l.size||label===l.size)&&ids.every(id=>l.product_ids.includes(id));}
function rewardItems(l){return cart.map((i,idx)=>({i,idx})).filter(({i})=>rewardFits(l,i.sel.category_id,i.variant,i.sel.flavors));}
function rewardTag(card,pid){return !!(ACC&&(ACC.loyalty||[]).some(l=>l.rewards>0&&rewardFits(l,card.cat.id,card.label,[pid])));}
function ckAccount(){
  if(ACC){
    const cs=(ACC.loyalty||[]).filter(l=>l.rewards>0);
    return `<div class="acc-line"><b>✓ Pedido no cadastro de ${esc(ACC.name.split(" ")[0])}</b>${ACC.first_order?`<span>🎉 ${esc(ACC.first_order)}</span>`:""}
      ${cs.map(l=>rewardItems(l).length?`<label class="use-reward"><input type="checkbox" class="use-reward-cb" data-id="${l.id}" onchange="totals()" checked> Usar ${esc(l.reward_text)}</label>`
        :`<span class="hint">🎁 Você tem ${esc(l.reward_text)}: ponha na cesta 1 pizza ${esc(l.name)}${l.size?" "+esc(l.size):""} de um destes sabores: ${l.flavors.map(esc).join(", ")}.</span>`).join("")}</div>`;
  }
  return perks().length?`<div class="acc-line invite"><span>🎁 Com cadastro você ganha: ${perks().map(esc).join(" · ")}</span><span class="acc-links"><a href="#" onclick="AFTER_LOGIN=openCheckout;openAccount('cadastro');return false">Criar cadastro</a> · <a href="#" onclick="AFTER_LOGIN=openCheckout;openAccount('entrar');return false">Entrar</a></span></div>`:"";
}
function usedRewards(){return [...document.querySelectorAll(".use-reward-cb:checked")].map(c=>Number(c.dataset.id));}
function fillAccount(){
  if(!ACC)return;const f=document.getElementById("ckf");
  // os dados guardados no aparelho são de outra pessoa (outro telefone): limpa antes de usar os da conta
  const digits=x=>String(x||"").replace(/\D/g,"").slice(-11);
  if(digits(f.tel.value)!==digits(ACC.phone)){["nome","rua","num","comp","ref"].forEach(k=>{const el=f.querySelector(`[name=${k}]`);if(el)el.value="";});document.getElementById("bairro").value="";}
  f.nome.value=f.nome.value||ACC.name;f.tel.value=ACC.phone;
  const a=ACC.address||{};["rua","num","comp","ref"].forEach(k=>{const el=f.querySelector(`[name=${k}]`);if(el&&!el.value&&a[k])el.value=a[k];});
  setBairro(a.bairro);setResidence(a.tipo,a.predio);
}
// mesma conta do servidor (services/loyalty.py), só para o cliente ver o total antes de enviar
let COUPON=null;  // cupom guardado: {code,title,text,type,value,min_order}
function couponOff(rest){  // prévia na tela; quem calcula de verdade é o servidor
  if(!COUPON||subtotal()<(COUPON.min_order||0))return 0;
  if(COUPON.type==="frete"){const f=fee();if(!f)return 0;if(COUPON.max_km&&DATA.km&&KMQ&&KMQ.km>COUPON.max_km)return 0;return f;}
  return COUPON.type==="percent"?Math.round(rest*COUPON.value+1e-9)/100:Math.min(rest,COUPON.value);
}
function accDiscount(){
  let v=0;const notes=[];const s=subtotal();const free={};
  if(ACC)usedRewards().forEach(id=>{
    const l=(ACC.loyalty||[]).find(x=>x.id===id);if(!l)return;
    const opts=rewardItems(l).filter(({i,idx})=>(free[idx]||0)<i.qty);if(!opts.length)return;
    const best=opts.reduce((a,b)=>(b.i.base||0)>(a.i.base||0)?b:a);free[best.idx]=(free[best.idx]||0)+1;v+=best.i.base||0;notes.push(`${l.name} grátis`);
  });
  let first=0;
  if(ACC&&ACC.first_order&&DATA.first_order){const rest=s-v;const cents=Math.round(rest*100);/* em centavos inteiros, arredondando meio centavo para cima como o servidor */first=DATA.first_order.type==="percent"?Math.round(cents*DATA.first_order.value/100+1e-9)/100:Math.min(rest,DATA.first_order.value);}
  const co=couponOff(s-v);  // cupom não junta com o 1º pedido: vale o maior
  let freeFee=0;  // entrega grátis: sai da linha da entrega, não do desconto dos itens
  if(co>first){if(COUPON.type==="frete")freeFee=co;else{v+=co;notes.push(`Cupom ${COUPON.code}`);}}
  else if(first>0){v+=first;notes.push("1º pedido");}
  return {value:Math.min(v,s)+freeFee,items:Math.min(v,s),free:freeFee,note:notes.join(" + ")};
}
accApi("").then(setAcc);

/* ---------- cupons: vitrine no topo do cardápio e campo no pagamento ---------- */
function setCoupon(c){
  COUPON=c;
  try{if(c)localStorage.setItem("cupom_"+DATA.tenant.slug,JSON.stringify(c));else localStorage.removeItem("cupom_"+DATA.tenant.slug);}catch(e){}
  renderCoupons();
  if(document.getElementById("cpn-box")){renderCouponBox();totals();}
}
function renderCoupons(){
  const box=document.getElementById("coupons"), list=DATA.coupons||[];
  if(!box||!list.length)return;
  box.innerHTML=`<section class="cpn-shelf"><h2>🎟 Cupons para você</h2><div class="cpn-row">${list.map((c,i)=>{const got=COUPON&&COUPON.code===c.code;return `<div class="cpn${got?" got":""}"><div class="cpn-txt"><b>${esc(c.title)}</b><small>${esc(c.text)}</small><span class="cpn-code">${esc(c.code)}</span></div><button type="button" onclick="grabCoupon(${i})" ${got?"disabled":""}>${got?"✓ Guardado":"Pegar"}</button></div>`;}).join("")}</div></section>`;
}
function grabCoupon(i){setCoupon(DATA.coupons[i]);toast("Cupom guardado! O desconto entra no pagamento.");}
function renderCouponBox(){
  const box=document.getElementById("cpn-box");if(!box)return;
  if(COUPON){
    const short=subtotal()<(COUPON.min_order||0), wd=COUPON.type==="frete"&&document.getElementById("ck-wd")&&document.getElementById("ck-wd").checked;
    const far=COUPON.type==="frete"&&!wd&&COUPON.max_km&&DATA.km&&KMQ&&KMQ.km>COUPON.max_km;
    box.innerHTML=`<div class="cpn-on"><span>🎟 <b>${esc(COUPON.code)}</b><small>${short?`Falta pedido mínimo de ${money(COUPON.min_order)} para valer.`:wd?"Entrega grátis não vale para retirada.":far?`Entrega grátis só até ${kmText(COUPON.max_km)} km. Remova o cupom para continuar.`:esc(COUPON.text)}</small></span><button type="button" onclick="setCoupon(null)">Remover</button></div>`;
    return;
  }
  box.innerHTML=`<label>Cupom de desconto<span class="cpn-in"><input id="cpn-code" maxlength="20" placeholder="Digite o código" autocapitalize="characters" onkeydown="if(event.key==='Enter'){event.preventDefault();applyCoupon()}"><button type="button" onclick="applyCoupon()">Aplicar</button></span></label>`;
}
async function applyCoupon(){
  const el=document.getElementById("cpn-code"), code=el?el.value.trim():"";
  if(!code){toast("Digite o código do cupom.");return;}
  const tel=document.querySelector("#ckf [name=tel]");
  try{
    const r=await fetch(`/${DATA.tenant.slug}/api/cupom`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({code,subtotal:subtotal(),phone:tel?tel.value:""})});
    const j=await r.json();
    if(!j.ok){toast(j.error||"Cupom inválido.");return;}
    setCoupon(j.coupon);toast("Cupom aplicado!");
  }catch(e){toast("Falha de conexão. Tente novamente.");}
}
try{COUPON=JSON.parse(localStorage.getItem("cupom_"+DATA.tenant.slug)||"null");}catch(e){COUPON=null;}
renderCoupons();

/* ---------- app no celular (PWA) e avisos (Web Push) ---------- */
const SLUG=DATA.tenant.slug;
const STANDALONE=window.matchMedia("(display-mode: standalone)").matches||navigator.standalone===true;
const IOS=/iphone|ipad|ipod/i.test(navigator.userAgent);
let SWREG=null, INSTALL_EVT=null, PUSH_ENDPOINT="";
function lsGet(k){try{return localStorage.getItem(k+"_"+SLUG);}catch(e){return null;}}
function lsSet(k,v){try{localStorage.setItem(k+"_"+SLUG,v);}catch(e){}}
if("serviceWorker" in navigator){
  navigator.serviceWorker.register(`/${SLUG}/sw.js`,{scope:`/${SLUG}/`}).then(r=>{SWREG=r;pushSync();}).catch(()=>{});
}
window.addEventListener("beforeinstallprompt",e=>{e.preventDefault();INSTALL_EVT=e;renderAppBar();});
window.addEventListener("appinstalled",()=>{INSTALL_EVT=null;renderAppBar();toast("App instalado! Procure o ícone na tela do celular.");});
function iosNeedsInstall(){return IOS&&!STANDALONE;}
// faixa “Instale o app” acima do cardápio; fechada, volta depois de 7 dias
function renderAppBar(){
  const box=document.getElementById("app-bar");if(!box)return;
  const closed=Number(lsGet("app_bar_fechada")||0);
  if(!DATA.app||STANDALONE||(Date.now()-closed<7*864e5)||!(INSTALL_EVT||iosNeedsInstall())){box.innerHTML="";return;}
  box.innerHTML=`<div class="app-bar"><img src="/${SLUG}/icone-96.png" alt="" width="44" height="44"><div class="ab-txt"><b>Instale o app da ${esc(DATA.tenant.name)}</b><small>Peça mais rápido e receba avisos do seu pedido.</small></div><button class="btn-red" onclick="installApp()">Instalar</button><button class="ab-x" onclick="lsSet('app_bar_fechada',String(Date.now()));renderAppBar()" aria-label="Fechar">×</button></div>`;
}
function installApp(){
  if(INSTALL_EVT){INSTALL_EVT.prompt();INSTALL_EVT.userChoice.finally(()=>{INSTALL_EVT=null;renderAppBar();});}
  else showIosHelp();
}
function showIosHelp(forPush){
  document.getElementById("md").innerHTML=`<button class="x" onclick="closeModal()" aria-label="Fechar">×</button><div class="t"><h2>Instalar no iPhone</h2><p>${forPush?"No iPhone, os avisos só funcionam com o app instalado.":"Leva 10 segundos."}</p></div>
  <div class="body ios-help"><ol>
    <li>Abra este site no <b>Safari</b>.</li>
    <li>Toque em <b>Compartilhar</b> <span class="ios-share" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M12 3v12M8 7l4-4 4 4M5 11v9h14v-9" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></span> (o quadrado com a seta, na barra de baixo).</li>
    <li>Role e toque em <b>Adicionar à Tela de Início</b>.</li>
    <li>Toque em <b>Adicionar</b>. Pronto: o ícone da ${esc(DATA.tenant.name)} aparece na tela do celular.</li>
    ${forPush?`<li>Abra o app pelo ícone e toque em <b>Ativar avisos</b>.</li>`:""}
  </ol></div><div class="ft"><button class="nx" onclick="closeModal()">Entendi</button></div>`;
  document.getElementById("ovl").classList.add("on");
}
function canPush(){return !!(DATA.push_key&&SWREG&&"PushManager" in window&&"Notification" in window);}
function pushOn(){return !!PUSH_ENDPOINT&&"Notification" in window&&Notification.permission==="granted";}
function urlB64(s){const p="=".repeat((4-s.length%4)%4);const r=atob((s+p).replace(/-/g,"+").replace(/_/g,"/"));return Uint8Array.from([...r].map(c=>c.charCodeAt(0)));}
async function pushPost(sub,track){
  try{await fetch(`/${SLUG}/api/push`,{method:"POST",headers:{"Content-Type":"application/json"},credentials:"same-origin",body:JSON.stringify({subscription:sub.toJSON(),track:track||""})});}catch(e){}
}
async function pushSubscribe(track){
  if(!canPush()){if(iosNeedsInstall())showIosHelp(true);else toast("Este navegador não aceita avisos.");return false;}
  const perm=await Notification.requestPermission();
  if(perm!=="granted"){toast("Avisos bloqueados. Dá para liberar nas configurações do navegador.");return false;}
  try{
    let sub=await SWREG.pushManager.getSubscription();
    if(!sub)sub=await SWREG.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:urlB64(DATA.push_key)});
    PUSH_ENDPOINT=sub.endpoint;await pushPost(sub,track);
  }catch(e){toast("Não deu para ativar os avisos agora.");return false;}
  toast("Avisos ativados ✓");document.querySelectorAll(".push-ask").forEach(el=>el.remove());return true;
}
// já tinha ativado: guarda o endereço (vai junto no pedido) e liga à conta, se entrou
async function pushSync(){
  if(!canPush())return;
  const sub=await SWREG.pushManager.getSubscription();
  PUSH_ENDPOINT=sub&&Notification.permission==="granted"?sub.endpoint:"";
  if(PUSH_ENDPOINT&&ACC)pushPost(sub);
}
function pushAskHtml(track){
  if(pushOn())return "";
  if(canPush())return `<div class="push-ask"><span>🔔</span><div><b>Quer ser avisado quando sua pizza sair?</b><small>A gente avisa no celular quando o pedido for confirmado e quando sair para entrega.</small></div><button class="btn-red" onclick="pushSubscribe('${esc(track||"")}')">Ativar avisos</button></div>`;
  if(iosNeedsInstall()&&DATA.push_key)return `<div class="push-ask"><span>🔔</span><div><b>Receba avisos do seu pedido</b><small>No iPhone, instale o app para receber os avisos.</small></div><button class="btn-red" onclick="showIosHelp(true)">Como instalar</button></div>`;
  return "";
}
async function pushPrefs(body){
  const j=await fetch(`/${SLUG}/api/push/preferencias`,{method:"POST",headers:{"Content-Type":"application/json"},credentials:"same-origin",body:JSON.stringify({endpoint:PUSH_ENDPOINT,...body})}).then(r=>r.json()).catch(()=>({}));
  if(body.off){try{const s=await SWREG.pushManager.getSubscription();if(s)await s.unsubscribe();}catch(e){}PUSH_ENDPOINT="";toast("Avisos desligados.");openAccount();}
  else toast(j.promos?"Você vai receber as promoções.":"Promoções desligadas. Os avisos do pedido continuam.");
}
function pushAccountHtml(){
  if(!DATA.push_key)return "";
  if(pushOn())return `<h3>Avisos no celular</h3><div class="push-prefs"><p>🔔 Avisos do pedido ligados.</p><label class="use-reward"><input type="checkbox" checked onchange="pushPrefs({promos:this.checked})"> Receber promoções</label><button class="link-btn" onclick="pushPrefs({off:true})">Desligar todos os avisos</button></div>`;
  return `<h3>Avisos no celular</h3>${pushAskHtml("")||`<p class="hint">Este navegador não aceita avisos.</p>`}`;
}
renderAppBar();
function openPromos(){
  const md=document.getElementById("md");
  md.innerHTML=`<button class="x" onclick="closeModal()" aria-label="Fechar">×</button><div class="t"><h2>🏷 Promoções de hoje</h2></div><div class="body promos">`+
    PROMOS.map(p=>`<div class="promo-card">${p.image?`<img src="${esc(p.image)}" alt="">`:""}<div class="promo-body"><span class="promo-tag">${esc(p.badge)}</span><h3>${esc(p.name)}</h3>${p.message?`<p>${esc(p.message)}</p>`:""}<p class="promo-rule">${esc(p.text)}</p>
      <button class="btn-red" onclick="closeModal();goCat('${esc(p.category)}')">Ver no cardápio</button></div></div>`).join("")+
    `</div><div class="ft"><button class="bk" style="flex:1" onclick="closeModal()">Fechar</button></div>`;
  document.getElementById("ovl").classList.add("on");
}
(function promoInit(){
  if(!PROMOS.length)return;
  // selo das promoções no topo, junto da conta e do WhatsApp (flutuando, ele tapava o cartão fidelidade)
  const actions=document.querySelector(".hero-actions");
  if(actions)actions.insertAdjacentHTML("afterbegin",`<button type="button" class="hero-promo" onclick="openPromos()" aria-label="Ver promoções"><span aria-hidden="true">🏷</span><b>PROMO</b>${PROMOS.length>1?`<i>${PROMOS.length}</i>`:""}</button>`);
  const key="promos_vistas_"+DATA.tenant.slug, ids=PROMOS.filter(p=>p.popup).map(p=>p.id).join(",");
  let seen=""; try{seen=sessionStorage.getItem(key)||"";}catch(e){}
  if(ids&&seen!==ids){setTimeout(()=>{if(!document.getElementById("ovl").classList.contains("on"))openPromos();},900);try{sessionStorage.setItem(key,ids);}catch(e){}}
})();

/* ---------- acompanhamento no topo do site: pedido em andamento aparece sozinho; entregue ou cancelado some ---------- */
const TRACK_KEY="pedidos_"+DATA.tenant.slug, TRACK_HOURS=12;
function trackTokens(){
  let list=[];try{list=JSON.parse(localStorage.getItem(TRACK_KEY)||"[]");}catch(e){}
  const now=Date.now();return Array.isArray(list)?list.filter(x=>x&&x.t&&now-x.at<TRACK_HOURS*3600e3):[];
}
function keepTrack(token){
  if(!token)return;
  const list=trackTokens().filter(x=>x.t!==token);list.unshift({t:token,at:Date.now()});
  try{localStorage.setItem(TRACK_KEY,JSON.stringify(list.slice(0,5)));}catch(e){}
  setTimeout(trackLive,500);
}
let TRACK_TIMER=null;
async function trackLive(){
  const box=document.getElementById("track-live");if(!box)return;
  const tokens=trackTokens().map(x=>x.t);
  let orders=[];
  try{const r=await fetch(`/${DATA.tenant.slug}/api/acompanhar?t=${encodeURIComponent(tokens.join(","))}`,{credentials:"same-origin"});if(r.ok)orders=(await r.json()).orders||[];}catch(e){return;}
  box.innerHTML=orders.map(o=>`<a class="trk" href="${o.url}"><span class="trk-ico" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M3 7l9-4 9 4v10l-9 4-9-4z M3 7l9 4 9-4 M12 11v10" fill="none" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></svg></span><span class="trk-main"><b>Acompanhe seu pedido</b><small>Pedido #${esc(String(o.ticket))} · ${esc(o.status)}${o.eta?` · previsão ${esc(o.eta)}`:""}</small><span class="trk-steps">${o.steps.map((s,i)=>`<span class="trk-st${s.done?" done":""}${s.done&&!(o.steps[i+1]||{}).done?" now":""}"><i></i><em>${esc(s.label)}</em></span>`).join("")}</span></span><span class="trk-go" aria-hidden="true">›</span></a>`).join("");
  clearTimeout(TRACK_TIMER);
  if(orders.length)TRACK_TIMER=setTimeout(trackLive,30000);
}
trackLive();
document.addEventListener("visibilitychange",()=>{if(document.visibilityState==="visible")trackLive();});
