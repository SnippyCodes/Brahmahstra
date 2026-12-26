// Home is a projection of the selected brand. Only the profile and workflow
// editors write data, so a changed goal, allocation or approval is visible here.
const instructionKeys=['instructions','tone','terminology','exclusions','budget_limits','approval_rules'];
const providers=[
  ['instagram','Instagram','Reel performance'],
  ['analytics','Google Analytics','Store visits and conversion reports'],
  ['drive','Google Drive','Campaign briefs and creative files']
];

function brandMark(){
  const local=/^data:image\/(png|jpeg|webp);base64,[a-z0-9+/=]+$/i.test(brand.logo);
  const src=local?brand.logo:demo?'offrack-logo.png':'';
  return src?'<img src="'+src+'" alt="">':'<span class="brand-tile" aria-hidden="true">'+escapeText(Array.from(brand.name)[0]||'')+'</span>';
}
function websiteLabel(value){
  return escapeText(String(value).replace(/^https?:\/\//i,'').replace(/\/$/,''));
}
function brandHeader(){
  const workspace=brand.workspace_id==='local'?'Local workspace':brand.workspace_id;
  const info=[escapeText(brand.industry),websiteLabel(brand.website)].filter(Boolean);
  return '<section class="card home-brand" aria-label="Brand header">'+brandMark()+
    '<div class="brand-copy"><small>'+escapeText(workspace)+(demo?' · Demo':'')+'</small>'+
    '<h1>'+escapeText(brand.name)+'</h1><div>'+ (info.map(value=>'<span>'+value+'</span>').join('')||'Add your industry and website in the brand profile.')+'</div></div>'+
    '<button type="button" id="switch-home" aria-controls="brand-list">Switch brand '+icon('down')+'</button></section>';
}
function homePanel(id,title,symbol,contents,action){
  return '<section class="card home-panel '+id+'" aria-labelledby="title-'+id+'">'+
    '<h2 id="title-'+id+'">'+symbol+title+'</h2><div class="panel-content">'+contents+'</div>'+
    '<div class="panel-action">'+action+'</div></section>';
}
function factsList(rows){
  const present=rows.filter(([,value])=>value!=='');
  if(!present.length)return '';
  return '<dl class="home-facts">'+present.map(([label,value])=>
    '<div><dt>'+label+'</dt><dd>'+escapeText(value)+'</dd></div>').join('')+'</dl>';
}
function homeEmpty(title,body){
  return '<div class="home-empty"><strong>'+title+'</strong><p>'+body+'</p></div>';
}
function businessPanel(){
  const rows=[['Products',brand.products_and_services],['Services',brand.services],
    ['Audience',brand.audience],['Locations',brand.geography],['Positioning',brand.differentiation],
    ['Objectives',brand.goals],['Budget range',brand.budget_range]];
  const content=(brand.description?'<p>'+escapeText(brand.description)+'</p>':'')+factsList(rows);
  return homePanel('business','Business context',areaIcon('Home'),
    content||homeEmpty('Start with your business','Add what you offer, who you serve and what you want to achieve.'),
    link('Settings','Brand profile','Edit profile'));
}

// Replay only guideline edits. Saving other profile fields never increments
// the version, and older v2 records retain their original change timestamps.
function instructionVersions(){
  const versions=[], snapshot={};
  for(const event of brand.history){
    let changed=false;
    for(const change of event.changes){
      if(!instructionKeys.includes(change.field))continue;
      if(change.before!==change.after)changed=true;
      snapshot[change.field]=change.after;
    }
    if(changed)versions.push({time:event.time,values:{...snapshot}});
  }
  return versions;
}
function versionHistory(){
  const versions=instructionVersions();
  if(!versions.length)return '';
  return card('Instruction versions',versions.map(({time,values},i)=>
    '<details><summary>Version '+(i+1)+' · '+timeLabel(time)+'</summary>'+
    (factsList(instructionKeys.map(key=>[BrandStore.fields[key],values[key]||'']))||'<p>Instructions cleared.</p>')+
    '</details>').reverse().join(''));
}
function instructionsPanel(){
  const versions=instructionVersions();
  const number=versions.length;
  const header=number?'<small>Version '+number+' · '+timeLabel(versions[number-1].time)+'</small>':'';
  const body=(brand.instructions?'<p>'+escapeText(brand.instructions)+'</p>':'')+
    factsList([['Voice',brand.tone],['Terminology',brand.terminology],['Exclusions',brand.exclusions],
      ['Budget limits',brand.budget_limits],['Approval rules',brand.approval_rules]]);
  return homePanel('guidelines','General instructions',areaIcon('Content'),
    header+(body||homeEmpty('No instructions yet','Set the brand voice, terms to use or avoid, spending limits and approval rules.')),
    link('Settings','Creative guidelines','Edit instructions'));
}
function competitorsForBrand(){
  const names=new Set(brand.competitors.split(/[,;\n]+/).map(name=>name.trim()).filter(Boolean));
  return Array.from(names,name=>{
    const match=brand.competitor_details.find(c=>c?.name===name);
    return {name,website:match?.website||'',positioning:match?.positioning||'',finding:match?.finding||'',date:match?.date||''};
  });
}
function competitorsPanel(){
  const records=competitorsForBrand();
  let body=records.slice(0,3).map(c=>'<div class="competitor"><strong>'+escapeText(c.name)+'</strong>'+
    (c.website?'<small>'+websiteLabel(c.website)+'</small>':'')+
    (c.positioning?'<p>'+escapeText(c.positioning)+'</p>':'')+
    (c.finding?'<p><time>'+escapeText(c.date||'Undated')+'</time> · '+escapeText(c.finding)+'</p>':'<small>No findings recorded.</small>')+
    '</div>').join('');
  if(records.length>3)body+='<small>+ '+(records.length-3)+' more in Business Research</small>';
  return homePanel('competitors','Competitor snapshot',areaIcon('Research'),
    body||homeEmpty('No competitors saved','Add names in your profile, then record websites, positioning and dated findings in Business Research.'),
    link('Research','Business Research','Open Business Research'));
}
function competitorEditor(){
  const records=competitorsForBrand();
  const profile=link('Settings','Brand profile',records.length?'Edit competitor names':'Add competitors');
  if(!records.length)return empty('Competitor snapshot','Add competitor names to your brand profile to start a comparison.',profile);
  return '<form id="competitor-form">'+records.map((c,i)=>card(escapeText(c.name),
    '<div class="profile-grid">'+[['website','Website'],['positioning','Positioning'],['finding','Finding'],['date','Finding date']].map(([key,label])=>
      '<label>'+label+'<input type="'+(key==='date'?'date':'text')+'" name="'+key+i+'" value="'+escapeText(c[key])+'"></label>'
    ).join('')+'</div>')).join('')+'<div class="split"><button class="primary">Save snapshot</button>'+profile+'</div></form>';
}
function saveSnapshot(form,data){
  const records=competitorsForBrand();
  for(const [i,c] of records.entries()){
    for(const key of ['website','positioning','finding','date'])c[key]=data[key+i].trim();
    if(!!c.date!==!!c.finding){
      const field=form.elements[(c.finding?'date':'finding')+i];
      field.setCustomValidity('Enter both a finding and its date.');
      field.reportValidity();
      return;
    }
  }
  render(savedMessage(BrandStore.saveCompetitors(records),'Competitor snapshot saved.'));
}
function onboardingPanel(){
  const steps=[
    ['Describe your business',brand.description||brand.products_and_services||brand.services,'Brand profile'],
    ['Define your audience',brand.audience,'Products & audience'],
    ['Set your objectives',brand.goals,'Brand brief'],
    ['Add brand instructions',instructionKeys.some(k=>brand[k]),'Creative guidelines'],
    ['Enter a budget range',brand.budget_range,'Brand profile']
  ];
  const next=steps.find(([,done])=>!done);
  const done=steps.filter(([,value])=>value).length;
  const list='<small>'+done+' of '+steps.length+' complete</small><ul class="setup-list">'+steps.map(([label,complete])=>
    '<li><span class="check-ring" role="img" aria-label="'+(complete?'Complete':'Incomplete')+'">'+
    (complete?icon('check'):'')+'</span>'+label+'</li>').join('')+'</ul>';
  return homePanel('onboarding','Onboarding checklist',areaIcon('Campaign'),list,
    next?link('Settings',next[2],done?'Continue setup':'Start setup'):link('Campaign','Strategy','Open campaign strategy'));
}
function campaignPanel(){
  if(!state.campaignName)return onboardingPanel();
  const hasBudget=state.digital!==''||state.street!=='';
  const channel=state.channel||brand.channels||(demo?'Instagram · In-store':'');
  const status=campaignStatus();
  const measurement=demo?total(launchReports[period].orders)+' tracked orders · '+period+' days · Demo':'No linked results';
  const content='<div class="current-launch">'+(demo?'<img alt="" src="offrack-cover.jpg">':'')+
    '<div><strong>'+escapeText(state.campaignName)+'</strong><small>'+escapeText(status)+'</small></div></div>'+
    factsList([['Channel',channel||'Not specified'],['Objective',brand.goals||'Not set'],
      ['Planned budget',hasBudget?money(+state.digital + +state.street):'Not set'],
      ['Measurement',measurement]]);
  return homePanel('ongoing','Ongoing campaigns',areaIcon('Campaign'),content,
    link('Campaign','Launch overview','Open campaign'));
}
function campaignStatus(){
  if(!state.approved)return 'Planning';
  return state.date?'Post scheduled · '+state.date:'Script approved';
}

// One Review action on Home. Each item in the review queue opens its own
// source record, using the same state as the editor and approval bell.
function reviewQueue(){
  const tasks=[];
  if(demo && !state.decision){
    tasks.push({title:'Choose the campaign direction',source:'Boardroom',evidence:'Creator pilot or in-house shoot',
      href:route('Boardroom Analysis','Boardroom')});
  }
  if(state.hook && !state.approved){
    tasks.push({title:'Review the draft for approval',source:'Studio',evidence:state.hook,href:route('Content','Studio')});
  }else if(state.approved && !state.date){
    tasks.push({title:'Schedule the approved script',source:'Posting planner',evidence:state.hook,href:route('Content','Posting planner')});
  }
  return tasks;
}
function taskList(tasks,review=false){
  return '<ul class="home-tasks">'+tasks.map(task=>{
    const body='<strong>'+escapeText(task.title)+'</strong><small>'+task.source+' · '+escapeText(task.evidence)+'</small>';
    return '<li>'+(review?'<a href="'+task.href+'"><span>'+body+'</span> ↗</a>':body)+'</li>';
  }).join('')+'</ul>';
}
function nextPanel(){
  const tasks=reviewQueue();
  return homePanel('recommended','Recommended next steps',icon('check'),
    tasks.length?taskList(tasks):homeEmpty('Nothing pending','Drafts and decisions will appear here when they need review.'),
    link('Home','Advice','Review'));
}
function integrationPanel(){
  const list=providers.map(([key,title])=>'<div class="service"><img src="app-marks/'+key+'.webp" alt=""><div><strong>'+title+'</strong>'+
    '<small>Last sync · Never'+(demo&&state.sources.includes(title)?' · Demo source':'')+'</small></div><span>Not connected</span></div>').join('');
  return homePanel('integrations','Integration summary',areaIcon('Integrations'),list,
    link('Integrations','Connections','Manage'));
}
function overviewPanels(){
  return '<div class="home-panels">'+brandHeader()+businessPanel()+instructionsPanel()+competitorsPanel()+
    campaignPanel()+nextPanel()+integrationPanel()+'</div>';
}
