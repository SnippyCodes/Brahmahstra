const icons={
  menu:'M3 5h18M3 12h18M3 19h18',
  close:'M6 6l12 12M6 18 18 6',
  down:'M6 9l6 6 6-6',
  date:'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm2-2v5m10-5v5M3 11h18',
  search:'M16 16l5 5M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0',
  bell:'M18 9a6 6 0 0 0-12 0c0 6-3 6-3 8h18c0-2-3-2-3-8ZM10 20a2.3 2.3 0 0 0 4 0',
  chat:'M20 11.5a8 8 0 0 1-8 8H9l-5 2 1-5a8 8 0 1 1 15-5Z',
  user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 20c0-7 16-7 16 0',
  check:'M4 12l5 5L20 6',
  plus:'M5 12h14M12 5v14'
};
function icon(name){
  return '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7"><path d="'+icons[name]+'"/></svg>';
}
document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
const drawer=$('#drawer'), search=$('#search'), createDialog=$('#new-brand');
const phone=matchMedia('(max-width:920px)');
const triggerSelector='.tool button[aria-controls]';
function closeMenus(focus=false){
  const trigger=$(triggerSelector+'[aria-expanded="true"]');
  if(!trigger)return;
  trigger.setAttribute('aria-expanded','false');
  document.getElementById(trigger.getAttribute('aria-controls')).hidden=true;
  if(focus)trigger.focus();
}
document.querySelectorAll(triggerSelector).forEach(button=>{
  button.onclick=()=>{
    const popover=document.getElementById(button.getAttribute('aria-controls'));
    const open=popover.hidden;
    closeMenus();
    if(open){
      popover.hidden=false;
      button.setAttribute('aria-expanded','true');
    }
  };
});
document.addEventListener('click',event=>{
  if(!event.target.closest(triggerSelector))closeMenus();
});
document.addEventListener('focusin',event=>{
  if(!event.target.closest('.tool'))closeMenus();
});
function updateHeader(){
  const mark=brandMark();
  $('#brand-select').innerHTML=mark+'<b>'+escapeText(brand.name)+'</b>'+icon('down');
  $('#brand-select').setAttribute('aria-label','Switch brand, current brand '+brand.name);
  $('#brand-list').innerHTML='<strong>Brands</strong>'+BrandStore.brands.map(b=>
    '<button data-brand="'+escapeText(b.brand_id)+'" aria-pressed="'+(b===brand)+'"><span>'+
    escapeText(b.name)+(b.brand_id==='offrack'?' · Demo':'')+'</span>'+(b===brand?icon('check'):'')+'</button>'
  ).join('')+'<button id="add-brand">Add brand'+icon('plus')+'</button>';
  const pending=!!state.hook && !state.approved;
  $('#bell').classList.toggle('pending',pending);
  $('#bell').setAttribute('aria-label','Notifications, '+(pending?'1 pending approval':'no pending approvals'));
  $('#notifications').innerHTML='<strong>Pending approvals</strong>'+(pending?
    '<a href="'+route('Content','Studio')+'"><span>'+(demo?'Demo · ':'')+'Review script<br>'+escapeText(state.hook)+'</span> ↗</a>':
    '<p>No pending approvals.</p>');
}
function openPage(){
  ResearchDesk.reset();
  if(drawer.open)drawer.close();
  closeMenus();
  metric=0;
  render();
  window.scrollTo({top:0,behavior:'instant'});
  const heading=$('#page h1');
  if(heading){heading.tabIndex=-1;heading.focus({preventScroll:true});}
}
function switchBrand(){
  closeMenus();
  $('#query').value='';
  $('#results').replaceChildren();
  loadBrand();
  restoreChat();
  history.replaceState(null,'',route('Home'));
  openPage();
  $('#brand-select').focus();
}
function duplicateName(name,exceptId){
  return BrandStore.brands.some(b=>b.brand_id!==exceptId && b.name.toLowerCase()===name.toLowerCase());
}
$('#brand-list').onclick=e=>{
  const button=e.target.closest('button');
  if(!button)return;
  if(button.id==='add-brand'){
    closeMenus(true);
    $('#create-form').reset();
    $('#create-form input').setCustomValidity('');
    createDialog.showModal();
  }else if(button.dataset.brand){
    BrandStore.select(button.dataset.brand);
    switchBrand();
  }
};
$('#create-form input').oninput=e=>e.target.setCustomValidity('');
$('#create-form').onsubmit=e=>{
  e.preventDefault();
  const input=$('#create-form input'), name=input.value.trim();
  if(!name || duplicateName(name)){
    input.setCustomValidity(!name?'Enter a brand name.':'This brand already exists.');
    input.reportValidity();
    return;
  }
  BrandStore.create(name);
  createDialog.close();
  switchBrand();
};

function searchItems(){
  const items=pages.map(p=>({label:p.area+' / '+p.view,href:p.href,type:'Pages'}));
  function add(label,value,section,title,focus=''){
    if(value===undefined || value===null || value==='')return;
    items.push({label,value:String(value),href:route(section,title),focus,type:'Saved items'});
  }
  for(const [field,label] of Object.entries(BrandStore.fields))add(label,brand[field],'Settings','Brand profile','fact-'+field);
  for(const c of competitorsForBrand()){
    add(c.name,[c.website,c.positioning,c.date,c.finding].filter(Boolean).join(' · '),'Research','Business Research');
  }
  for(const item of brand.research){
    add(item.title,[item.source,item.query,item.url,item.category,item.topic,item.summary,item.findings,item.tags].join(' '),
      'Research','Saved findings','finding-'+item.id);
  }
  add('Campaign',state.campaignName,'Campaign','Launch overview');
  add('Script',state.hook,'Content','Studio');
  add('Creator',state.creator,'Content','Creator brief');
  add('Decision',state.decision,'Boardroom Analysis','Boardroom');
  add('Publication date',state.date,'Content','Posting planner');
  add('Posting channel',state.channel,'Content','Posting planner');
  for(const [key,label] of [['digital','Digital'],['street','Traditional']]){
    if(state[key]!=='')add(label+' budget',money(state[key]),'Campaign','Planner');
  }
  for(const source of state.sources)add('Demo source',source,'Integrations','Connections');
  state.prompts.forEach((p,i)=>add('Prompt history',p.question+' · '+p.reply,'Home','Prompt history','prompt-'+i));
  return items;
}
function findItems(){
  const query=$('#query').value.trim().toLowerCase();
  let group='',html='';
  for(const item of searchItems()){
    const text=(item.label+' '+(item.value||'')).toLowerCase();
    if(!text.includes(query) && !text.replaceAll(',','').includes(query))continue;
    if(item.type!==group){
      group=item.type;
      html+='<small>'+group+'</small>';
    }
    html+='<a href="'+item.href+'" data-focus="'+escapeText(item.focus||'')+'">'+escapeText(item.label)+
      (item.value?'<span>'+escapeText(item.value.slice(0,130))+'</span>':'')+'</a>';
  }
  $('#results').innerHTML=html||'<p>No matches in '+escapeText(brand.name)+'.</p>';
  $('#results').scrollTop=0;
}
function openSearch(){
  closeMenus();
  $('#query').value='';
  findItems();
  search.showModal();
}
$('#open-search').onclick=openSearch;
$('#query').oninput=findItems;
$('#query').onkeydown=e=>{
  if(e.key==='Enter'){
    e.preventDefault();
    $('#results a')?.click();
  }
  if(e.key==='ArrowDown'){e.preventDefault();$('#results a')?.focus();}
};
$('#results').onclick=e=>{
  const item=e.target.closest('a');
  if(!item)return;
  e.preventDefault();
  search.close();
  if(item.hash!==location.hash){
    history.pushState(null,'',item.hash);
    openPage();
  }
  if(item.dataset.focus.startsWith('finding-')){
    ResearchDesk.open(item.dataset.focus.slice(8));
    return;
  }
  const target=document.getElementById(item.dataset.focus);
  if(target){
    if(target.tagName==='DETAILS')target.open=true;
    target.focus({preventScroll:true});
    target.scrollIntoView({block:'center'});
  }
};

// The drawer hosts the same navigation as the desktop rail.
function placeSidebar(){
  if(drawer.open)drawer.close();
  if(phone.matches)drawer.append($('#sidebar'));
  else $('.shell').prepend($('#sidebar'));
}
placeSidebar();
phone.addEventListener('change',placeSidebar);
$('#open-nav').onclick=()=>{
  drawer.showModal();
  $('#open-nav').setAttribute('aria-expanded','true');
};
drawer.onclose=()=>$('#open-nav').setAttribute('aria-expanded','false');
$('#navigation').onclick=e=>{if(drawer.open && e.target.closest('a'))drawer.close()};
for(const dialog of [drawer,search,createDialog]){
  const closeButton=dialog===drawer?$('#close-nav'):dialog.querySelector('[data-icon="close"]');
  closeButton.onclick=()=>dialog.close();
  dialog.onclick=e=>{
    if(e.target!==dialog)return;
    const rect=dialog.getBoundingClientRect();
    if(e.clientX<rect.left || e.clientX>rect.right || e.clientY<rect.top || e.clientY>rect.bottom)dialog.close();
  };
}
document.addEventListener('keydown',e=>{
  if($('dialog[open]'))return;
  if(e.key==='Escape'){
    if($(triggerSelector+'[aria-expanded="true"]'))closeMenus(true);
    else if(!$('#chat').hidden)toggleChat(false,true);
  }
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){
    e.preventDefault();
    if(compact.matches)toggleChat(false);
    openSearch();
  }
});
const header=$('.toolbar');
new ResizeObserver(()=>document.body.style.setProperty('--header-height',header.offsetHeight+'px')).observe(header);
window.addEventListener('hashchange',openPage);
toggleChat(!compact.matches);
restoreChat();
receiveBrief();
render();
