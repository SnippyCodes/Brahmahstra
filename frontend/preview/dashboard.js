const $ = selector => document.querySelector(selector);
const areas = {
  Home: ['Overview','Advice','Prompt history'],
  'Boardroom Analysis': ['Overall','Content','Campaign','Boardroom'],
  Research: ['Business Research','Content Research','Campaign Research','Saved findings','News & blogs'],
  Campaign: ['Strategy','Launch overview','Digital','Traditional','Planner','Scheduler'],
  Content: ['Studio','Ideas & hooks','Collaborations','Creator brief','Posting planner'],
  Integrations: ['Connections'],
  Settings: ['Brand profile','Brand brief','Products & audience','Creative guidelines','Update history']
};
const slug = label => label.toLowerCase().replaceAll(' & ',' and ').replaceAll(' ','-');
const route = (area, view=areas[area][0]) => '#' + slug(area) + '/' + slug(view);
const pages = Object.entries(areas).flatMap(([section,views]) =>
  views.map(title=>({area:section,view:title,href:route(section,title)})));
const redirects = new Map([
  ['#research/findings',route('Research','Saved findings')],
  ['#research/blog-research',route('Research','Content Research')],
  ...['brand-&-field','brand-and-field','competition','swot'].map(hash=>['#research/'+hash,route('Research')]),
  ['#home/integrations',route('Integrations')],
  ['#campaigns/boardroom',route('Boardroom Analysis','Boardroom')],
  ['#analysis/campaigns',route('Boardroom Analysis','Campaign')],
  ['#analysis/overall',route('Boardroom Analysis')],
  ['#analysis/content',route('Boardroom Analysis','Content')],
  ['#analysis',route('Boardroom Analysis')],
  ['#campaigns',route('Campaign','Launch overview')]
]);
for (const page of pages) {
  const original=page.view.toLowerCase().replaceAll(' ','-');
  if (page.area==='Settings') redirects.set('#home/'+original,page.href);
  if (page.area==='Campaign') redirects.set('#campaigns/'+original,page.href);
  redirects.set('#'+slug(page.area)+'/'+original,page.href);
}
function currentPage(){
  let hash=location.hash.toLowerCase();
  try { hash=decodeURIComponent(hash); } catch { hash=''; }
  const key=redirects.get(hash)||hash;
  const page=pages.find(p=>p.href===key || '#'+slug(p.area)===key)||pages[0];
  if(location.hash!==page.href) history.replaceState(null,'',page.href);
  return page;
}
const escapeText = value => String(value).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[char]);
const link = (area, view, label) => '<a class="ghost" href="'+route(area,view)+'">'+label+' ↗</a>';
const card = (title,body,extra='') => '<section class="card '+extra+'"><h2>'+title+'</h2>'+body+'</section>';
const grid = (...items) => '<div class="grid">'+items.join('')+'</div>';
const row = (label,value) => '<div class="item split"><b>'+label+'</b><span>'+value+'</span></div>';
let brand, state, demo, area, view, metric=0, period='30';
function loadBrand(){
  brand=BrandStore.current;
  state=brand.work;
  demo=brand.brand_id==='offrack';
  period=state.period==='7'?'7':'30';
  $('#period').value=period;
  metric=0;
}
loadBrand();
const savedMessage = (ok,text) => ok ? text : 'Updated in this tab only.';
function save(note){
  if(note) state.activity=[note,...state.activity].slice(0,8);
  return BrandStore.commit();
}
function empty(title, explanation, action=''){
  return card(title,'<p>'+escapeText(explanation)+'</p>'+action);
}
function originLabel(origin){return origin==='sourced'?'Sourced':'User-entered'}
function timeLabel(time){
  const date=new Date(time);
  return isNaN(date.getTime())?'':escapeText(date.toLocaleString());
}
function factInput(key){
  const title=BrandStore.fields[key], value=escapeText(brand[key]);
  const long=['description','terminology','exclusions','approval_rules','goals','products_and_services','services','audience','approved_claims','instructions','differentiation','competitors'].includes(key);
  const hint=key==='competitors'?' placeholder="One competitor per line"':'';
  const field=long
    ? '<textarea id="fact-'+key+'" name="'+key+'"'+hint+'>'+value+'</textarea>'
    : '<input id="fact-'+key+'" name="'+key+'" type="'+(key==='last_reviewed'?'date':'text')+'" value="'+value+'" '+(key==='name'?'required maxlength="100"':'')+'>';
  return '<div class="fact"><div class="split"><label for="fact-'+key+'">'+title+'</label>'+
    '<select aria-label="'+title+' origin" name="origin-'+key+'"><option value="user-entered">User-entered</option>'+
    '<option value="sourced" '+(brand.origins[key]==='sourced'?'selected':'')+'>Sourced</option></select></div>'+field+'</div>';
}
function updateHistory(){
  return card('Brand updates',brand.history.slice().reverse().map(item=>
    '<details><summary>'+escapeText(item.action)+' · '+timeLabel(item.time)+'</summary>'+
    item.changes.map(c=>'<div class="change-entry"><b>'+escapeText(BrandStore.fields[c.field]||c.field)+'</b>'+
      (c.before?'<small>Previous · '+originLabel(c.previousOrigin)+'</small><p>'+escapeText(c.before)+'</p>':'')+
      '<small>'+(c.after?originLabel(c.origin):'Cleared')+'</small><p>'+escapeText(c.after)+'</p></div>').join('')+'</details>'
  ).join('')||'<p>No updates yet.</p>');
}
function settings(){
  if(view==='Update history') return updateHistory();
  const all=[
    ['Business details',['name','legal_name','industry','geography','website','description']],
    ['Positioning',['products_and_services','services','audience','goals','differentiation','competitors']],
    ['Brand guidelines',[...instructionKeys,'approved_claims']],
    ['Planning and ownership',['channels','budget_range','owners','last_reviewed']]
  ];
  const subset={
    'Brand brief':['goals','instructions'],
    'Products & audience':['products_and_services','services','audience'],
    'Creative guidelines':[...instructionKeys,'approved_claims']
  }[view];
  const fields = keys=>'<div class="profile-grid">'+keys.map(factInput).join('')+'</div>';
  const logo='<label class="logo-field">Brand logo <small>PNG, JPEG or WebP · up to 150 KB</small><input name="logo" type="file" accept="image/png,image/jpeg,image/webp"></label>';
  const body = subset ? fields(subset) : all.map(([title,keys])=>card(title,fields(keys)+(title==='Business details'?logo:''))).join('');
  const heading=subset && demo && view==='Brand brief'
    ? '<p>'+escapeText(brand.name)+' · '+escapeText(brand.industry)+' · <a href="https://offrack-rho.vercel.app/">Visit storefront ↗</a></p>'
    : '';
  const label = {'Brand brief':'Save brief','Products & audience':'Save context','Creative guidelines':'Save guidelines'}[view]||'Save profile';
  const ids=subset?'':'<details class="fact-id"><summary>Workspace and brand IDs</summary>'+
    row('Workspace ID',escapeText(brand.workspace_id))+row('Brand ID',escapeText(brand.brand_id))+'</details>';
  return heading+'<form id="profile">'+body+ids+'<div class="split profile-actions"><button class="primary">'+label+'</button>'+
    link('Settings','Update history','Update history')+'</div></form>'+(view==='Creative guidelines'?versionHistory():'');
}
function integrations(){
  return grid(...providers.map(([icon,name,desc])=>{
    const enabled=state.sources.includes(name);
    return card(name,'<img class="source-icon" src="app-marks/'+icon+'.webp" alt=""><p>'+desc+'</p><small>Not connected</small>'+
      (demo?'<button data-source="'+name+'" aria-pressed="'+enabled+'">'+(enabled?'Remove Demo source':'Use Demo source')+'</button>':''));
  }));
}
function home(){
  if(view==='Prompt history'){
    return card('Workspace prompts',state.prompts.slice().reverse().map((entry,i)=>
      '<details id="prompt-'+(state.prompts.length-1-i)+'"><summary>'+escapeText(entry.question)+'</summary><small>'+
      escapeText(entry.area)+' · '+timeLabel(entry.time)+'</small><p>'+escapeText(entry.reply)+'</p></details>'
    ).join('')||'<p>Your chat questions and replies will appear here.</p>');
  }
  if(view!=='Advice')return overviewPanels();
  const tasks=reviewQueue();
  const review=card('Recommended next steps',tasks.length?taskList(tasks,true):'<p>No pending decisions or drafts to review.</p>');
  if(!demo)return review;
  return review+grid(card('Test the opening shot','<p>Show the accessory close up and include its name. Compare store clicks across both versions.</p>'+link('Content','Studio','Review the Reel')),card('Review campaign direction','<p>'+escapeText(state.decision||'Decide whether to pilot a creator Reel before assigning the launch budget.')+'</p>'+link('Boardroom Analysis','Boardroom','Enter Boardroom')));
}

function sampleResearch(topic){
 if(researchNotes[topic])return researchDetail(topic);
 if(topic==='SWOT'){
  const findings=[['Strength','Products can be shown in several styling contexts.'],['Weakness','The Demo brief has limited past campaign data.'],['Opportunity','Test creator-led outfit demonstrations.'],['Threat','Competing launches could raise paid placement costs.']];
  return '<div class="swot-wall">'+findings.map(([name,note])=>'<article><span aria-hidden="true">'+name[0]+'</span><h2>'+name+'</h2><p>'+note+'</p></article>').join('')+'</div><small>Working hypotheses from the Demo launch brief.</small>';
 } return card('Product discovery','<small>Research question · Audience</small><h3>Which styling details help shoppers decide?</h3><p>Compare accessory close-ups with full-outfit shots. Record the product detail visible in each creative before choosing a Reel format.</p><details><summary>Source details</summary><p>Illustrative research brief. Verify product details directly against the <a class="ghost" href="https://offrack-rho.vercel.app/">Brand storefront ↗</a> before production.</p></details><p>'+link('Boardroom Analysis','Boardroom','Discuss the launch')+'</p>');
}
const money=n=>'₹'+Number(n).toLocaleString('en-IN');
function launchOverview(){
 const channels = link('Campaign','Digital','Digital channels') + link('Campaign','Traditional','Traditional channels');
 const review = view==='Launch overview' ? link('Boardroom Analysis','Boardroom','Review strategy') : '';
 return card(escapeText(state.campaignName),
  '<small>Collection launch · '+escapeText(campaignStatus())+'</small><p>'+escapeText(brand.goals)+'</p>'+
  row('Direction',escapeText(state.decision||'Awaiting Boardroom decision'))+
  '<div class="card-foot channel-pills">'+channels+review+'</div>');
}

function boardroomAnalysis(){
 if(view!=='Boardroom') return analysis();
 if(!demo) return empty('No decisions yet','There are no proposals to review for this brand.');
  return '<iframe title="Boardroom advisor review" class="council-frame" src="../boardroom-preview.html?workspace"></iframe>'+card('Record the direction','<p id="decision-summary">'+escapeText(state.decision||'Choose which proposal goes to planning.')+'</p><div class="actions">'+['Pilot a creator Reel','Test in-house creative first'].map(option=>'<button data-decision="'+option+'" aria-pressed="'+(state.decision===option)+'">'+option+'</button>').join('')+'</div><div class="card-foot">'+link('Campaign','Planner','Continue to budget')+'</div>','decision-record');
}
function campaigns(){
 if(view==='Launch overview' && state.campaignName)return launchOverview();
 if(!demo && !['Planner','Scheduler'].includes(view)){
   if(view==='Strategy') return card('Campaign strategy',
     row('Goal',escapeText(brand.goals||'Not entered'))+
     row('Target audience',escapeText(brand.audience||'Not entered'))+
     row('Channels',escapeText(brand.channels||'Not entered'))+
     row('Budget range',escapeText(brand.budget_range||'Not entered'))+
     '<div class="channel-pills">'+link('Settings','Brand profile','Edit profile')+link('Campaign','Planner','Plan budget')+'</div>');
   const amount=view==='Digital'?state.digital:view==='Traditional'?state.street:'';
   return empty(view,amount===''?'No campaign details yet.':'Planned allocation · '+money(amount),link('Campaign','Planner','Plan budget'));
 }
 if(view==='Strategy'){
  const strategy = card('Campaign strategy',
   row('Target audience',escapeText(brand.audience))+
   (state.decision ? row('Creative guidelines',escapeText(brand.instructions)) : row('Core bet','Pilot one creator styling Reel + store link'))+
   '<div class="card-foot channel-pills">'+link('Boardroom Analysis','Boardroom','Debate in Boardroom')+
   link('Campaign','Planner','Adjust budget')+'</div>');
  return grid(launchOverview(),strategy);
 }
 if(view==='Digital'||view==='Traditional') return campaignChannel(view);

 if(view==='Planner') {
   const inputs=[['digital','Digital','creator Reel & Meta ads'],['street','Traditional','pop-up styling table']].map(([key,label,hint])=>
     '<label>'+label+(demo?' · '+hint:'')+' (₹)<input name="'+key+'" type="number" min="0" max="10000000" required value="'+escapeText(state[key])+'"></label>').join('');
   return card('Launch budget','<p>'+escapeText(state.decision||(demo?'Draft allocation for the accessories launch.':'Enter your planned allocation.'))+
    '</p><form id="budget"><div class="budget-fields">'+inputs+'</div><div class="split"><small>'+
    escapeText(brand.owners||(demo?'Owner · Dev, campaign planner':''))+'</small><b id="budget-live-total">'+
    (state.digital==='' && state.street===''?'No allocation yet':'Total planned · '+money(+state.digital + +state.street))+
    '</b></div><button>Save allocation</button></form>');
 }
 if(view==='Scheduler'){
   const detail=demo?row('Meta ad launch','After creative review')+row('Store event','Tentative'):'';
   return card('Launch calendar',row(escapeText(state.channel||(demo?'Styling Reel · Instagram':'Publication')),escapeText(state.date||'Awaiting date'))+detail+
    (state.approved?'<form id="schedule"><label>Publication date<input type="date" name="date" required value="'+escapeText(state.date)+'"></label><button>Schedule '+(demo?'Reel':'post')+'</button></form>':
      '<p>Approve a script before scheduling.</p>'+link('Content','Studio','Review draft')));
 }
 return launchOverview();
}
function content(){
 if(!demo && view==='Creator brief' && brand.research.some(r=>r.plans.content)){
   return link('Content','Studio','Open Studio');
 }
 if(!demo && !['Studio','Posting planner'].includes(view)) return empty('No saved '+view.toLowerCase(),'There are no items for this brand yet.',link('Content','Studio','Open Studio'));
 if(view==='Ideas & hooks') return ideaLibrary(); if(view==='Collaborations') return collaborators(); if(view==='Posting planner') return postingPlanner();
 if(view==='Creator brief')return card('Styling creator collaboration','<p>Look for a creator who demonstrates accessories with everyday outfits. Review audience fit and Demo work together.</p>'+row('Deliverable','One vertical Reel')+row('Opening hook',escapeText(state.hook))+row('Reviewer','Mira')+row('Creator profile',escapeText(state.creator||'Choose a collaborator'))+'<p>'+link('Content','Studio','Edit script')+'</p>');
  return card(demo?'Styling Reel':'Script','<small>'+ (!state.hook?'No draft yet':state.date?'Scheduled · '+escapeText(state.date):state.approved?'Approved':'Draft · awaiting approval')+'</small><form id="script"><label>Opening hook<textarea name="hook" maxlength="600" required>'+escapeText(state.hook)+'</textarea></label>'+(demo?'<p>Show the accessory close up, style it with three outfits, then close with the product name and store link.</p>':'')+'<div class="actions"><button>Save draft</button><button class="primary" value="approve"'+(state.approved?' disabled':'')+'>'+(state.approved?'Approved ✓':'Approve script')+'</button>'+link('Campaign','Scheduler','Open scheduler')+'</div></form>');
}
const areaIcons={
  Home:'M3 11 12 3l9 8M5 10v11h14V10m-9 11v-7h4v7',
  'Boardroom Analysis':'M3 3v18h18M7 16v-4m5 4V7m5 9v-6',
  Research:'M15 15l6 6M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',
  Campaign:'m3 9 17-6v17L3 14zm3 6 2 6h3l-2-5',
  Integrations:'M8 4V2m8 2V2M5 6h14v3a7 7 0 0 1-14 0zM12 16v6',
  Settings:'M4 7h8m4 0h4M4 17h2m4 0h10M16 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0M10 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
  Content:'m4 17 12-13 4 4L8 21H3zm10-11 4 4'
};
function areaIcon(name){
 return '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="'+areaIcons[name]+'"/></svg>';
}
function studioProof(){
 return '<figure class="studio-proof"><img src="offrack-cover.jpg" alt="Lilac bag with a star charm, Demo creative for the styling Reel"><figcaption><small>Opening frame</small><strong>'+escapeText(state.hook)+'</strong></figcaption></figure>';
}

function sidebar(){
  $('#navigation').innerHTML=Object.entries(areas).map(([title,views])=>{
    const active=area===title;
    const subviews=active && views.length>1 ? '<div class="nested">'+views.map(label=>
      '<a href="'+route(title,label)+'" '+(label===view?'aria-current="page"':'')+'>'+escapeText(label)+'</a>'
    ).join('')+'</div>':'';
    return '<div class="nav-'+slug(title)+'"><a href="'+route(title)+'" class="'+(active?'active':'')+'" '+
      (active&&!subviews?'aria-current="page"':'')+'>'+areaIcon(title)+escapeText(title)+
      (subviews?icon('down'):'')+'</a>'+subviews+'</div>';
  }).join('');
}
function render(message=''){
  ({area,view}=currentPage());
  sidebar();
  document.body.dataset.area=slug(area);
  document.title=brand.name+' · '+view+' · Brahmastra';
  const panel=({Home:home, 'Boardroom Analysis':boardroomAnalysis, Research:ResearchDesk.page, Campaign:campaigns,
    Content:content, Integrations:integrations, Settings:settings})[area]();
 const plannedTotal=Number(state.digital)+Number(state.street);
 const allocation='<figure class="allocation"><figcaption>Launch allocation <strong>'+money(plannedTotal)+'</strong></figcaption><div class="allocation-bar"><i style="width:'+(plannedTotal?100*state.digital/plannedTotal:0)+'%"></i></div><div class="allocation-key"><span>Digital · '+money(state.digital)+'</span><span>Traditional · '+money(state.street)+'</span></div></figure>';

  const budget=area==='Campaign' && ['Strategy','Planner','Launch overview'].includes(view) && (state.digital!==''||state.street!=='');
  const proof=demo && area==='Content' && ['Studio','Creator brief'].includes(view);
  const attached=ResearchDesk.attachments(area,view);
  const body=attached+(budget?allocation+panel:proof?'<div class="studio-layout">'+studioProof()+panel+'</div>':panel);
  const overview=area==='Home' && view==='Overview';
  const heading=area==='Boardroom Analysis'&&view!=='Boardroom'?view+' analysis':view;
  const title='<h1>'+escapeText(heading)+'</h1>';
  const status=$('#status');
  $('#workspace').append(status);
  $('#page').innerHTML=overview?body:'<div class="view-head"><span class="view-label">'+areaIcon(area)+escapeText(area)+'</span><small>'+
    escapeText(brand.name)+(demo?' · Demo':'')+'</small></div>'+title+body;
  if($('#profile'))$('.profile-actions button').after(status);
  if($('#research-status'))$('#research-status').append(status);
  status.textContent=message;
  updateHeader();
  updatePrompt();
}
$('#workspace').onclick=e=>{
 const b=e.target.closest('button');if(!b)return;
 if(b.dataset.research){ResearchDesk.handle(b);return;}
 if(b.id==='switch-home'){
  e.stopPropagation();
  $('#brand-select').focus();
  $('#brand-select').click();
  return;
 }
 if(b.dataset.metric!==undefined){metric=Number(b.dataset.metric);render();document.querySelector('[data-metric="'+metric+'"]').focus({preventScroll:true})}
 if(b.dataset.hook){state.hook=b.dataset.hook;state.approved=false;state.date='';save('Selected a new opening hook.');location.hash=route('Content','Studio');return}
 if(b.dataset.creator){state.creator=b.dataset.creator;save('Selected a collaboration profile.');location.hash=route('Content','Creator brief');return}
 if(b.dataset.source){const name=b.dataset.source;state.sources=state.sources.includes(name)?state.sources.filter(s=>s!==name):[...state.sources,name];render(savedMessage(save(),'Demo sources updated.'));return}
 if(b.dataset.decision){state.decision=b.dataset.decision;const ok=save('Owner recorded the campaign direction.');$('#decision-summary').textContent=state.decision;document.querySelectorAll('[data-decision]').forEach(button=>button.setAttribute('aria-pressed',button===b));$('#status').textContent=savedMessage(ok,'Decision saved.')}
};
$('#workspace').oninput=e=>{
 if(e.target.closest('#competitor-form')){
  for(const field of e.target.form.querySelectorAll('input'))field.setCustomValidity('');
 }
 if(e.target.closest('#profile') && e.target.matches('input,textarea')){
  e.target.setCustomValidity('');
  const key=e.target.name;
  if(key==='logo')return;
  e.target.form.elements['origin-'+key].value=e.target.value===brand[key]?brand.origins[key]||'user-entered':'user-entered';
 }
 if(e.target.matches('#script [name="hook"]')){
  const approve=e.target.form.querySelector('[value="approve"]');
  const unchanged=state.approved && e.target.value===state.hook;
  approve.disabled=unchanged;
  approve.textContent=unchanged?'Approved ✓':'Approve script';
  return;
 }
 if(!e.target.closest('#budget'))return;
 const f=e.target.closest('#budget'),d=Math.max(0,Number(f.digital.value)||0),s=Math.max(0,Number(f.street.value)||0),tot=d+s;
 const live=$('#budget-live-total'),alloc=$('.allocation strong'),bar=$('.allocation-bar i'),keys=document.querySelectorAll('.allocation-key span');
 if(live)live.textContent='Total planned · '+money(tot);
 if(alloc)alloc.textContent=money(tot);
 if(bar)bar.style.width=(tot?100*d/tot:0)+'%';
 if(keys.length===2){keys[0].textContent='Digital · '+money(d);keys[1].textContent='Traditional · '+money(s);}
};

async function readLogo(file){
  if(file.size>150*1024 || !['image/png','image/jpeg','image/webp'].includes(file.type))throw Error('Invalid image');
  const src=await new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(reader.result);
    reader.onerror=reject;
    reader.readAsDataURL(file);
  });
  const image=new Image();
  image.src=src;
  await image.decode();
  return src;
}
$('#workspace').onsubmit=async e=>{
  e.preventDefault();
  const form=e.target;
  const data=Object.fromEntries(new FormData(form));
  let message;
  if(form.id==='research-search' || form.matches('.research-plan')){ResearchDesk.submit(form,data);return;}
  if(form.id==='competitor-form'){saveSnapshot(form,data);return;}
  if(form.id==='profile'){
    const name=data.name?.trim();
    if(name!==undefined && (!name || duplicateName(name,brand.brand_id))){
      const input=form.elements.namedItem('name');
      input.setCustomValidity(name?'This brand name is in use.':'Enter a brand name.');
      input.reportValidity();
      return;
    }
    if(data.logo?.name){
      try { data.logo=await readLogo(data.logo); }
      catch {
        const input=form.elements.logo;
        input.setCustomValidity('Choose a PNG, JPEG or WebP image up to 150 KB.');
        input.reportValidity();
        return;
      }
      if(!form.isConnected)return;
    }
    const origins={};
    for(const key of Object.keys(BrandStore.fields)) origins[key]=data['origin-'+key];
    const ok=BrandStore.update(data,origins,'Updated '+view.toLowerCase());
    render(savedMessage(ok,'Brand details saved.'));
    return;
  }
  switch(form.id){
    case 'script':
      if(!data.hook.trim()){form.elements.hook.focus();return;}
      state.hook=data.hook;
      state.approved=e.submitter?.value==='approve';
      if(!state.approved)state.date='';
      message=state.approved?'Script approved.':'Draft saved for review.';
      break;
    case 'schedule':
      if(!state.approved)return;
      if(data.channel)state.channel=data.channel;
      state.date=data.date;
      message='Post scheduled.';
      break;
    case 'budget':
      state.digital=Number(data.digital);
      state.street=Number(data.street);
      message='Budget allocation saved.';
      break;
    default:return;
  }
  render(savedMessage(save(message),message));
};
$('#period').onchange=e=>{
  state.period=period=e.target.value;
  save();
  if(view==='Overview' || (area==='Boardroom Analysis' && view!=='Boardroom'))render();
  else updatePrompt();
};

const compact=matchMedia('(max-width:1100px)');
function toggleChat(open,focus=false){
  $('#chat').hidden=!open;
  $('#chat-open').setAttribute('aria-expanded',String(open));
  for(const el of [$('.toolbar'),$('#sidebar'),$('#workspace')]) el.inert=open && compact.matches;
  if(focus)(open?$('#ask input'):$('#chat-open')).focus();
}
function appendChat(entry){
  $('.chatlog').insertAdjacentHTML('beforeend','<p><strong>You</strong>'+escapeText(entry.question)+'</p><p><strong>'+
    escapeText(entry.area)+' advice</strong>'+escapeText(entry.reply)+'</p>');
  const thread=$('.chat-thread');
  thread.scrollTop=thread.scrollHeight;
}
function restoreChat(){
  $('#ask').reset();
  $('.chatlog').replaceChildren();
  state.prompts.forEach(appendChat);
}
function rememberPrompt(question,reply,topic){
  const entry={question,area:topic,reply,time:new Date().toISOString()};
  state.prompts=[...state.prompts,entry].slice(-50);
  save();
  appendChat(entry);
  if(view==='Prompt history')render();
}
function workspacePrompts(){
  const clicks=demo?launchReports[period].clicks:null;
  const savedSources=brand.research.map(item=>item.source);
  const sources=competitorsForBrand().filter(c=>c.website).map(c=>c.name+' ('+c.website+')');
  return [
    {area:'Home',question:'What is our launch goal?',terms:/goal|objective/,answer:brand.goals||'No goals yet. Add a goal in Brand brief.'},
    {area:'Campaign',question:'What is the launch budget?',terms:/budget|spend|allocation/,
      answer:state.digital===''&&state.street===''?'No budget has been entered. Open Planner to set an allocation.':
        'The launch plan assigns '+money(state.digital)+' to digital and '+money(state.street)+' to traditional placements.'},
    {area:'Content',question:'What is the current script hook?',terms:/hook|script/,answer:state.hook?
      'The opening line is “'+state.hook+'”. '+(state.approved?'The script is approved.':'It is awaiting creative approval.'):'No script yet. Open Studio to write a draft.'},
    {area:'Scheduler',question:'When is the post scheduled?',terms:/schedul|when|date/,answer:state.date?
      'The post is scheduled for '+state.date+(state.channel?' on '+state.channel:'')+'.':state.approved?
      'The script is approved. Open the posting planner to choose a date.':'Approve a script before setting a publication date.'},
    {area:'Research',question:'Which sources should I review?',terms:/source|research|competit/,answer:savedSources.length?
      'Review the sources in Saved findings: '+[...new Set(savedSources)].slice(0,5).join(', ')+'.':sources.length?
      'Saved competitor websites in Business Research include '+sources.join(', ')+'.':demo?
      'Review the collection page for capacity and strap details. Compare the same details on a competing listing, then check how they appear in a styling Reel.':'There are no saved research sources for this brand.'},
    {area:'Boardroom Analysis',question:demo?'Which Reel brought more store clicks?':'What performance data is available?',terms:/click|performance|result/,
      answer:demo?'In the '+period+'-day Demo, the styling Reel drove '+clicks[0]+' store clicks and the product close-up drove '+clicks[1]+'. Compare clicks per 1,000 views to account for reach.':'No performance data is available for this brand.'},
    {area:'Boardroom',question:'Which direction did we choose?',terms:/direction|decision/,answer:state.decision||(demo?
      'The decision is still open. Review the creator pilot and in-house options in Boardroom.':'No decision has been recorded.')},
    {area:'Integrations',question:'Which services are connected?',terms:/integrat|connect/,answer:'Not connected.'+(demo&&state.sources.length?' Demo sources: '+state.sources.join(', '):'')},
    {area:'Settings',question:'Who is our audience?',terms:/audience|customer/,answer:brand.audience||'No audience entered. Update the brand profile in Settings.'}
  ];
}
function updatePrompt(){
  const topic=view==='Boardroom'?'Boardroom':['Scheduler','Posting planner'].includes(view)?'Scheduler':area;
  const prompts=workspacePrompts();
  $('#chat-prompt').textContent=(prompts.find(t=>t.area===topic)||prompts[0]).question;
  $('#chat-context').textContent=brand.name+(demo?' · Demo assistant':' · Workspace assistant');
}
$('#ask').onsubmit=e=>{
  e.preventDefault();
  const q=$('#ask input').value.trim();
  if(!q)return;
  const topics=workspacePrompts(),normalized=q.toLowerCase();
  const topic=topics.find(t=>normalized===t.question.toLowerCase())||topics.find(t=>t.terms.test(normalized));
  rememberPrompt(q,topic?.answer||'Try asking about the current goal, budget, script, release date or campaign decision.',area);
  e.target.reset();
};
$('#chat-prompt').onclick=()=>{$('#ask input').value=$('#chat-prompt').textContent;$('#ask').requestSubmit()};
compact.addEventListener('change',()=>toggleChat(!compact.matches));
$('#chat-open').onclick=()=>toggleChat($('#chat').hidden,true);
$('#chat-close').onclick=()=>toggleChat(false,true);
function receiveBrief(){
  const url=new URL(location.href);
  const brief=url.searchParams.get('brief')?.trim().slice(0,400);
  if(!brief)return;
  const ok=BrandStore.update({goals:brief},{goals:'user-entered'},'Received brand brief');
  url.searchParams.delete('brief');
  url.hash=route('Home');
  history.replaceState(null,'',url);
  toggleChat(true);
  rememberPrompt(brief,savedMessage(ok,'Saved as your active workspace goal.')+' Review the goal in Strategy or plan your budget in Planner.','Strategy');
}
