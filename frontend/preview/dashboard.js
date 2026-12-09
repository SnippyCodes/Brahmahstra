const $ = selector => document.querySelector(selector);
const areas = {
  Home: ['Overview','Brand brief','Products & audience','Creative guidelines','Integrations','Advice','Prompt history'],
  Analysis: ['Overall','Content','Campaigns'],
  Research: ['Findings','Brand & field','Competition','Blog research','SWOT'],
  Campaigns: ['Launch overview','Digital','Traditional','Boardroom','Planner','Scheduler'],
  Content: ['Studio','Ideas & hooks','Collaborations','Creator brief','Posting planner']
};
const slug = label => label.toLowerCase().replaceAll(' ','-');
const route = (area, view = areas[area][0]) => '#' + slug(area) + '/' + slug(view);
const escapeText = value => String(value).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[char]);
const link = (area, view, label) => '<a class="ghost" href="'+route(area,view)+'">'+label+' ↗</a>';
const card = (title,body,extra='') => '<section class="card '+extra+'"><h2>'+title+'</h2>'+body+'</section>';
const grid = (...items) => '<div class="grid">'+items.join('')+'</div>';
const row = (label,value) => '<div class="item split"><b>'+label+'</b><span>'+value+'</span></div>';
const initial = {goal:'Turn styling Reel views into store visits and accessory orders.', instructions:'Show the accessory in use. Include the product name and store link.', decision:'', digital:18000, street:6000, hook:'One bag, three ways to wear it.', approved:false, date:'', activity:[], prompts:[], sources:[], products:"Clothing and accessories", audience:"Shoppers looking for everyday styling ideas."};
let state = {...initial}, area, view, metric=0, period='30';
try { Object.assign(state,JSON.parse(localStorage.getItem('offrack.workspace.v1') || '{}')); } catch {}
function save(note) {
  if(note) state.activity=[note,...state.activity].slice(0,8);
  try { localStorage.setItem('offrack.workspace.v1',JSON.stringify(state)); } catch {}
}
const incoming=new URLSearchParams(location.search).get('brief');
if(incoming){state.goal=incoming.slice(0,400);save();try { history.replaceState(null,'',location.href.split('?')[0]+route('Home')); } catch {}}
function home(){
  if(view==='Brand brief') return card('Brand brief','<p><b>Offrack</b> · Clothing and accessories<br><a href="https://offrack-rho.vercel.app/">Visit storefront ↗</a></p><form id="brief"><label>Current goal<textarea name="goal" required maxlength="400">'+escapeText(state.goal)+'</textarea></label><label>General instructions<textarea name="instructions" required>'+escapeText(state.instructions)+'</textarea></label><button>Save brief</button></form>');
  if(view==='Products & audience') return card('Products & audience','<form id="context"><label>Product range<textarea name="products" required>'+escapeText(state.products)+'</textarea></label><label>Audience<textarea name="audience" required>'+escapeText(state.audience)+'</textarea></label><button>Save context</button></form>');
  if(view==='Creative guidelines') return card('Standing instructions','<form id="context"><label>What should the team keep in mind?<textarea name="instructions" required>'+escapeText(state.instructions)+'</textarea></label><button>Save guidelines</button></form>');
  if(view==='Integrations') return grid(...[['instagram','Instagram','Reel performance'],['analytics','Google Analytics','Store visits and conversion reports'],['drive','Google Drive','Campaign briefs and creative files']].map(([icon,name,desc])=>card(name,'<img class="source-icon" src="app-marks/'+icon+'.webp" alt=""><p>'+desc+'</p><small>Sample data source</small><button data-source="'+name+'" aria-pressed="'+state.sources.includes(name)+'">'+(state.sources.includes(name)?'Remove sample source':'Use sample source')+'</button>')));
  if(view==='Advice') return grid(card('Test the opening shot','<p>Show the accessory close up and include its name. Compare store clicks across both versions.</p>'+link('Content','Studio','Review the Reel')),card('Review campaign direction','<p>'+escapeText(state.decision||'Decide whether to pilot a creator Reel before assigning the launch budget.')+'</p>'+link('Campaigns','Boardroom','Enter Boardroom')));
  if(view==='Prompt history') return card('Workspace prompts',state.prompts.length?state.prompts.slice().reverse().map(entry=>'<details><summary>'+escapeText(entry.question)+'</summary><small>'+escapeText(entry.area)+' · '+escapeText(new Date(entry.time).toLocaleString())+'</small><p>'+escapeText(entry.reply)+'</p></details>').join(''):'<p>Your chat questions and their replies will appear here after your first prompt.</p>');  return campaignCover()
    +grid(card('Current goal','<p>'+escapeText(state.goal)+'</p>'+link('Home','Brand brief','Edit brand brief'),'goal-note'),card('Next milestone','<p>'+(state.date?'Publish the styling Reel on '+escapeText(state.date):state.approved?'Choose a publication date for the styling Reel.':'Approve the styling Reel before setting its publication date.')+'</p>'+link(state.approved?'Campaigns':'Content',state.approved?'Scheduler':'Studio',state.approved?'View schedule':'Review the Reel'),'milestone-note'))    +grid(card('Competition in brief','<small>Illustrative comparison</small>'+row('Fashion marketplaces','Breadth of choice')+row('Creator-led labels','Styling demonstrations')+'<p>Offrack can test a close-up and three outfit pairings on the same product page.</p>'+link('Research','Findings','Review research')),card('Boardroom','<p>'+escapeText(state.decision||'Should the launch start with a creator partnership or an in-house Reel?')+'</p>'+link('Campaigns','Boardroom','Review decision')))
    +grid(card('Advice','<p>Pair a product close-up with a tracked store link in the next Reel.</p>'+link('Home','Advice','See recommendations')),card('General instructions','<p>'+escapeText(state.instructions)+'</p>'));
}
function research(){
 if(researchNotes[view]) return researchDetail(view);
 if(view==='SWOT'){
  const findings=[['Strength','Products can be shown in several styling contexts.'],['Weakness','The sample brief has limited past campaign data.'],['Opportunity','Test creator-led outfit demonstrations.'],['Threat','Competing launches could raise paid placement costs.']];
  return '<div class="swot-wall">'+findings.map(([name,note])=>'<article><span aria-hidden="true">'+name[0]+'</span><h2>'+name+'</h2><p>'+note+'</p></article>').join('')+'</div><small>Working hypotheses from the sample launch brief.</small>';
 } return card('Product discovery','<small>Research question · Audience</small><h3>Which styling details help shoppers decide?</h3><p>Compare accessory close-ups with full-outfit shots. Record the product detail visible in each creative before choosing a Reel format.</p><details><summary>Source details</summary><p>Illustrative research brief. Verify product details directly against the <a class="ghost" href="https://offrack-rho.vercel.app/">Brand storefront ↗</a> before production.</p></details><p>'+link('Campaigns','Boardroom','Discuss the launch')+'</p>');
}
const money=n=>'₹'+Number(n).toLocaleString('en-IN');
function campaigns(){
 if(view==='Digital'||view==='Traditional') return campaignChannel(view);
 if(view==='Boardroom')return '<iframe title="Boardroom advisor review" class="council-frame" src="../boardroom-preview.html?workspace"></iframe>'+card('Record the direction','<p id="decision-summary">'+escapeText(state.decision||'Choose which proposal goes to planning.')+'</p><div class="actions">'+['Pilot a creator Reel','Test in-house creative first'].map(option=>'<button data-decision="'+option+'" aria-pressed="'+(state.decision===option)+'">'+option+'</button>').join('')+'</div><p>'+link('Campaigns','Planner','Continue to budget')+'</p>','decision-record');
 if(view==='Planner')return card('Launch budget','<p>'+escapeText(state.decision||'Draft allocation for the accessories launch.')+'</p><form id="budget"><label>Digital · creator Reel & Meta ads (₹)<input name="digital" type="number" min="0" max="10000000" required value="'+state.digital+'"></label><label>Traditional · pop-up styling table (₹)<input name="street" type="number" min="0" max="10000000" required value="'+state.street+'"></label><small>Owner · Dev, campaign planner</small><button>Save allocation</button></form><p>Total planned · '+money(+state.digital + +state.street)+'</p>');
 if(view==='Scheduler')return card('Launch calendar',row('Styling Reel · '+escapeText(state.channel||'Instagram'),escapeText(state.date||'Awaiting date'))+row('Meta ad launch','After creative review')+row('Store event','Tentative')+(state.approved?'<form id="schedule"><label>Reel publication date<input type="date" name="date" required value="'+escapeText(state.date)+'"></label><button>Schedule Reel</button></form>':'<p>Approve the script to schedule the Reel.</p>'+link('Content','Studio','Review draft')));
 return card('The styling edit','<small>Collection launch · Planning</small><p>'+escapeText(state.goal)+'</p>'+grid(link('Campaigns','Digital','Digital channels'),link('Campaigns','Traditional','Traditional channels'))+row('Direction',escapeText(state.decision||'Awaiting Boardroom decision'))+'<p>'+link('Campaigns','Boardroom','Review strategy')+'</p>');
}
function content(){
 if(view==='Ideas & hooks') return ideaLibrary(); if(view==='Collaborations') return collaborators(); if(view==='Posting planner') return postingPlanner();
 if(view==='Creator brief')return card('Styling creator collaboration','<p>Look for a creator who demonstrates accessories with everyday outfits. Review audience fit and sample work together.</p>'+row('Deliverable','One vertical Reel')+row('Opening hook',escapeText(state.hook))+row('Reviewer','Mira')+row('Creator profile',escapeText(state.creator||'Choose a collaborator'))+'<p>'+link('Content','Studio','Edit script')+'</p>');
 return card('Styling Reel','<small>'+ (state.date?'Scheduled · '+escapeText(state.date):state.approved?'Approved':'Draft · awaiting approval')+'</small><form id="script"><label>Opening hook<textarea name="hook" maxlength="600" required>'+escapeText(state.hook)+'</textarea></label><p>Show the accessory close up, style it with three outfits, then close with the product name and store link.</p><div class="actions"><button>Save draft</button><button class="primary" value="approve">Approve script</button></div></form><p>'+link('Campaigns','Scheduler','Open scheduler')+'</p>');
}
function campaignCover(){
  return '<section class="campaign-cover"><div class="cover-copy"><small>Active campaign</small><h1>The<br>styling edit<span>.</span></h1>'+link('Campaigns','Launch overview','Open campaign')+'</div><img src="offrack-cover.jpg" alt="Sample campaign artwork featuring a lilac shoulder bag on orange"></section>';
}
const areaIcons={
  Home:'M3 11 12 3l9 8M5 10v11h14V10m-9 11v-7h4v7',
  Analysis:'M3 3v18h18M7 16v-4m5 4V7m5 9v-6',
  Research:'M15 15l6 6M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',
  Campaigns:'m3 9 17-6v17L3 14zm3 6 2 6h3l-2-5',
  Content:'m4 17 12-13 4 4L8 21H3zm10-11 4 4'
};
function areaIcon(name){
 return '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="'+areaIcons[name]+'"/></svg>';
}
function studioProof(){
 return '<figure class="studio-proof"><img src="offrack-cover.jpg" alt="Lilac bag with a star charm, sample creative for the styling Reel"><figcaption><small>Opening frame</small><strong>'+escapeText(state.hook)+'</strong></figcaption></figure>';
}const sections={
 Research:[['Discovery','Findings','Brand & field','Blog research'],['Market review','Competition','SWOT']],
 Campaigns:[['Launch plan','Launch overview','Planner','Scheduler'],['Channels','Digital','Traditional'],['Boardroom','Boardroom']],
 Content:[['Creative studio','Studio','Ideas & hooks'],['Partnerships','Collaborations','Creator brief'],['Publishing','Posting planner']]
};
function render(message=''){
 const [a,v]=location.hash.slice(1).split('/');
 area=Object.keys(areas).find(x=>slug(x)===a)||'Home';view=areas[area].find(x=>slug(x)===v)||areas[area][0];
 const navLink=(label,href,active)=>'<a href="'+href+'" '+(active?'aria-current="page"':'')+'>'+label+'</a>';
 $('#areas').innerHTML=Object.keys(areas).map(s=>navLink(areaIcon(s)+s,route(s),s===area)).join('');
 const contextViews=['Brand brief','Products & audience','Creative guidelines'];
 const sideLink=s=>navLink(s,route(area,s),s===view);
 const groups=sections[area];
 const currentGroup=groups?.find(([, ...views])=>views.includes(view));
 const groupedNav=groups?.map(([label,first,...other])=>navLink(label,route(area,first),currentGroup[0]===label)).join('');
 const subnav=currentGroup?.length>2?'<nav class="view-switch" aria-label="'+currentGroup[0]+' tools">'+currentGroup.slice(1).map(sideLink).join('')+'</nav>':'';
 const homeNav=sideLink('Overview')+'<details class="context-menu" open><summary>Context</summary>'+contextViews.map(sideLink).join('')+'</details>'+navLink('Boardroom',route('Campaigns','Boardroom'),false)+['Integrations','Advice','Prompt history'].map(sideLink).join('');
 $('#sidebar').innerHTML=(area==='Home'?'<div class="workspace-brand"><img class="store-logo" src="offrack-logo.png" alt="Offrack"></div>':'')+(area==='Home'?homeNav:(groupedNav||areas[area].map(sideLink).join('')));
 document.body.dataset.area=slug(area);
 const panel=({Home:home,Analysis:analysis,Research:research,Campaigns:campaigns,Content:content}[area])();
 const heading=area==='Home'&&view==='Overview'?'Workspace home':area==='Analysis'?view+' analysis':view;
 const plannedTotal=Number(state.digital)+Number(state.street);
 const allocation='<figure class="allocation"><figcaption>Launch allocation <strong>'+money(plannedTotal)+'</strong></figcaption><div class="allocation-bar"><i style="width:'+(plannedTotal?100*state.digital/plannedTotal:0)+'%"></i></div><div class="allocation-key"><span>Digital · '+money(state.digital)+'</span><span>Traditional · '+money(state.street)+'</span></div></figure>';
 const body=area==='Campaigns'&&['Planner','Launch overview'].includes(view)?allocation+panel:area==='Content'&&['Studio','Creator brief'].includes(view)?'<div class="studio-layout">'+studioProof()+panel+'</div>':panel;
 const overview=area==='Home'&&view==='Overview';
 $('#workspace').innerHTML='<div class="view-head"><span class="view-label">'+areaIcon(area)+area+'</span><small>Sample workspace</small></div>'+(overview?'':'<h1>'+heading+'</h1>')+subnav+body+'<p role="status" id="status"></p>'; $('#status').textContent=message;
 updatePrompt();
}
$('#workspace').onclick=e=>{
 const b=e.target.closest('button');if(!b)return;
 if(b.dataset.metric!==undefined){metric=Number(b.dataset.metric);render();document.querySelector('[data-metric="'+metric+'"]').focus({preventScroll:true})}
 if(b.dataset.hook){state.hook=b.dataset.hook;state.approved=false;state.date='';save('Selected a new opening hook.');location.hash=route('Content','Studio');return}
 if(b.dataset.creator){state.creator=b.dataset.creator;save('Selected a collaboration profile.');location.hash=route('Content','Creator brief');return}
 if(b.dataset.source){const name=b.dataset.source;state.sources=state.sources.includes(name)?state.sources.filter(s=>s!==name):[...state.sources,name];save();render('Sample sources updated.');return}
 if(b.dataset.decision){state.decision=b.dataset.decision;save('Owner recorded the campaign direction.');$('#decision-summary').textContent=state.decision;document.querySelectorAll('[data-decision]').forEach(button=>button.setAttribute('aria-pressed',button===b));$('#status').textContent='Decision saved.'}
};
$('#workspace').onchange=e=>{if(e.target.id==='period'){period=e.target.value;render();$('#period').focus({preventScroll:true})}};
$('#workspace').onsubmit=e=>{
 e.preventDefault();const data=Object.fromEntries(new FormData(e.target));let msg;
 switch(e.target.id){
 case 'context':Object.assign(state,data);msg='Brand context saved.';break;
 case 'brief':Object.assign(state,data);msg='Brand brief saved.';break;
 case 'script':state.hook=data.hook;state.approved=e.submitter?.value==='approve';if(!state.approved)state.date='';msg=state.approved?'Script approved.':'Draft saved for review.';break;
 case 'schedule':if(data.channel)state.channel=data.channel;state.date=data.date;msg='Reel scheduled.';break;
 case 'budget':state.digital=Number(data.digital);state.street=Number(data.street);msg='Budget allocation saved.';break;
 default:return;
 }
 save(msg);render(msg);
};
const header=document.querySelector('.workspace-page > header');
new ResizeObserver(()=>document.body.style.setProperty('--header-height',header.offsetHeight+'px')).observe(header);
const compact=matchMedia('(max-width:760px)');
function toggleChat(open,focus=false){
 $('#chat').hidden=!open;
 $('#chat-open').setAttribute('aria-expanded',String(open));
 if(focus)(open?$('#ask input'):$('#chat-open')).focus();
}
toggleChat(!compact.matches);
compact.addEventListener('change',()=>toggleChat(!compact.matches));
$('#chat-open').onclick=()=>toggleChat($('#chat').hidden,true);
$('#chat-close').onclick=()=>toggleChat(false,true);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('#chat').hidden)toggleChat(false,true)});
function appendChat(entry){
 $('.chatlog').insertAdjacentHTML('beforeend','<p><strong>You</strong>'+escapeText(entry.question)+'</p><p><strong>'+escapeText(entry.area)+' advice</strong>'+escapeText(entry.reply)+'</p>');
 $('.chatlog').scrollTop=$('.chatlog').scrollHeight;
}
state.prompts.forEach(appendChat);
$('#ask').onsubmit=e=>{
 e.preventDefault();const q=new FormData(e.target).get('question').trim();if(!q)return;
 const topics=workspacePrompts();
 const normalized=q.toLowerCase();
 const topic=topics.find(t=>normalized===t.question.toLowerCase())||topics.find(t=>t.terms.test(normalized));
 const reply=topic?topic.answer:'This walkthrough covers the brand goal, budget, script, release date and campaign decision. Try “What is the launch budget?”';
 const entry={question:q,area,reply,time:new Date().toISOString()};
 state.prompts=[...state.prompts,entry].slice(-50);
 save();appendChat(entry);if(view==='Prompt history') render();e.target.reset();
};
function workspacePrompts(){
 return [
  {area:'Home',question:'What is our launch goal?',terms:/goal|objective/,answer:state.goal},
  {area:'Campaigns',question:'What is the launch budget?',terms:/budget|spend|allocation/,answer:'The launch plan assigns '+money(state.digital)+' to digital and '+money(state.street)+' to traditional placements.'},
  {area:'Content',question:'What is the current script hook?',terms:/hook|script/,answer:'The opening line is “'+state.hook+'”. '+(state.approved?'The script is approved.':'It is awaiting creative approval.')},
  {area:'Scheduler',question:'When is the Reel scheduled?',terms:/schedul|when|date/,answer:state.date?'The Reel is scheduled for '+state.date+' on '+(state.channel||'Instagram')+'.':state.approved?'The script is approved. Open the posting planner to choose a date.':'The Reel needs script approval before a publication date can be set.'},
  {area:'Research',question:'Which sources should I review?',terms:/source|research|competit/,answer:'Review the collection page for capacity and strap details. Compare the same details on a competing listing, then check how they appear in a styling Reel.'},
  {area:'Analysis',question:'Which Reel brought more store clicks?',terms:/click|performance|result/,answer:'In the 30-day sample, the styling Reel drove 190 store clicks and the product close-up drove 120. Compare clicks per 1,000 views to account for their different reach.'},
  {area:'Boardroom',question:'Which direction did we choose?',terms:/direction|decision/,answer:state.decision||'The decision is still open. Review the creator pilot and in-house options in Boardroom.'}
 ];
}
function updatePrompt(){
 const topicArea=view==='Boardroom'?'Boardroom':['Scheduler','Posting planner'].includes(view)?'Scheduler':area;
 $('#chat-prompt').textContent=workspacePrompts().find(t=>t.area===topicArea).question;
}
$('#chat-prompt').onclick=()=>{$('#ask input').value=$('#chat-prompt').textContent;$('#ask').requestSubmit()};
window.addEventListener('hashchange',()=>{metric=0;render();const h=$('#workspace h1');if(h){h.tabIndex=-1;h.focus({preventScroll:true});window.scrollTo({top:0,behavior:'instant'})}});render();
