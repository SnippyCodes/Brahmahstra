// Local research only. URLs are citations and are never fetched by the app.
const ResearchDesk=(()=>{
  const categories={
    Business:['Trends','Competitors','Website analysis','Audience','News'],
    Content:['Topics','Audience interests','Competitor content','Formats','Gaps'],
    Campaign:['Channel opportunities','Public competitor creative','Targeting','Messaging','Case studies']
  };
  const destinations={
    boardroom:['Boardroom Analysis','Boardroom','Open in Boardroom','Boardroom discussion','Decision to consider'],
    content:['Content','Creator brief','Convert to content brief','Content brief','Format and direction'],
    campaign:['Campaign','Strategy','Create campaign draft','Campaign draft','Channels and messaging']
  };
  const verbs={Business:'Save finding',Content:'Save idea',Campaign:'Save evidence'};
  const types=['User-provided','Live','Cached','Demo'];
  const kinds=['Note','News','Blog'];
  const dialog=$('#research-dialog');
  const esc=escapeText;
  const category=()=>Object.keys(categories).find(c=>view===c+' Research');
  const isFeed=()=>view==='News & blogs';
  const lookup=id=>brand.research.find(r=>r.id===id);
  const selectOptions=(choices,chosen)=>choices.map(value=>
    '<option'+(chosen===value?' selected':'')+'>'+esc(value)+'</option>').join('');
  let query='',topic='';
  function reset(){
    query=topic='';
    if(dialog.open)dialog.close();
  }
  function webURL(value){
    const text=String(value||'').trim();
    if(!/^https?:\/\/[^\s]+$/i.test(text))return '';
    try{
      const url=new URL(text);
      return url.hostname && !url.username && !url.password ? url.href : '';
    }catch{return '';}
  }
  function sourceLink(url,label='Open source'){
    const href=webURL(url);
    return href?'<a class="source-link" href="'+esc(href)+'" rel="noopener noreferrer" target="_blank">'+label+' ↗</a>':'';
  }
  function button(action,label,id='',primary=false){
    return '<button type="button" data-research="'+action+'" data-id="'+esc(id)+'"'+
      (primary?' class="primary"':'')+'>'+label+'</button>';
  }
  function tags(r){
    return [r.category,r.topic,...r.tags.split(',').map(s=>s.trim()).filter(Boolean)].map(tag=>
      '<span>'+esc(tag)+'</span>').join('');
  }
  function citation(r){
    return '<small>'+esc(r.source)+' · <time>'+esc(r.date)+'</time> · '+esc(r.sourceType)+
      (r.kind==='Note'?'':' · '+esc(r.kind))+'</small>';
  }
  function warning(r){
    return r.findings?'':'<p class="evidence-warning">Insufficient evidence. Record a key finding from the source before reusing it.</p>';
  }
  function result(r){
    const text=r.summary||(isFeed()?'No summary added.':r.findings);
    return '<article class="research-result"><div class="research-tags">'+tags(r)+'</div>'+
      '<h3>'+esc(r.title)+'</h3>'+citation(r)+(text?'<p>'+esc(text.slice(0,300))+(text.length>300?'…':'')+'</p>':'')+
      warning(r)+'<div class="actions">'+button('open','Open finding',r.id)+sourceLink(r.url)+'</div></article>';
  }
  function matches(r){
    const key=query.toLowerCase();
    return (!category()||category()===r.category) && (!topic || topic===r.topic) &&
      (!isFeed() || (r.kind!=='Note' && webURL(r.url))) &&
      (!key || [r.title,r.category,r.topic,r.source,r.url,r.query,r.findings,r.summary,r.competitors,r.tags,r.kind]
        .some(s=>s.toLowerCase().includes(key)));
  }
  function results(){
    const rows=brand.research.filter(matches).sort((a,b)=>b.date.localeCompare(a.date));
    const title=isFeed()?'Reading feed':query||topic?'Search results':'Saved research';
    const url=webURL(query);
    const source=url?'<div class="research-citation"><strong>'+esc(new URL(url).hostname)+'</strong>'+
      sourceLink(url)+'<small>Open the original, then add your own notes. No page content has been retrieved.</small></div>':'';
    const message=query||topic?'No matching sources in this view.':isFeed()?
      'Save a news or blog link with a date and a short summary to start your feed.':
      'Save a source and note what it supports. Your findings will appear here.';
    const blank='<div class="research-empty">'+areaIcon('Research')+'<div><strong>'+
      (isFeed()&&!query?'No reading links yet':'Insufficient evidence')+'</strong><p>'+message+'</p></div></div>';
    return '<div class="split"><h2>'+title+' <span>'+rows.length+'</span></h2>'+
      (category()==='Business'?button('compare','Compare'):'')+'</div>'+source+
      (rows.length?rows.map(result).join(''):blank);
  }
  function samples(c){
    if(!demo || !c || c==='Campaign')return '';
    const titles=c==='Content'?['Blog research']:['Product discovery','Brand & field','Competition','SWOT'];
    return '<div class="research-samples"><h2>Demo research briefs</h2><small>Questions to investigate for the sample launch. These are not saved findings.</small>'+
      titles.map(title=>'<details><summary>'+title+'</summary>'+sampleResearch(title)+'</details>').join('')+'</div>';
  }
  function page(){
    const c=category();
    const filters=c?'<div class="research-topics">'+categories[c].map(name=>
      '<button type="button" data-research="topic" aria-pressed="'+(topic===name)+'" data-id="'+name+'">'+name+'</button>').join('')+'</div>':'';
    const intro=isFeed()?'Short summaries from your saved news and blog links, newest first.':
      'Search saved sources or paste a URL to record notes. Live search · Not connected';
    const editor=c==='Business'?'<details class="snapshot-editor"'+(competitorsForBrand().length?' open':'')+
      '><summary>Competitor snapshot</summary>'+competitorEditor()+'</details>':'';
    return '<div class="research-desk"><section class="card research-tools"><form id="research-search">'+
      '<label for="research-query">'+intro+'</label><div class="research-searchbar">'+icon('search')+
      '<input id="research-query" name="query" type="search" maxlength="2048" placeholder="Search by keyword or URL" value="'+esc(query)+'">'+
      '<button>Search</button></div>'+filters+'</form><div class="actions">'+
      button('new',icon('plus')+(verbs[c]||(isFeed()?'Add article':'Save finding')),'',true)+
      (view!=='Saved findings'?link('Research','Saved findings','Saved findings'):'')+
      (!isFeed()?link('Research','News & blogs','News & blogs'):'')+'</div></section>'+
      '<div id="research-status"></div><section class="card research-results" aria-live="polite">'+results()+'</section>'+
      editor+samples(c)+'</div>';
  }
  function refresh(){
    const input=$('#research-query');
    query=input.value.trim();
    document.querySelectorAll('.research-topics button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.id===topic));
    $('.research-results').innerHTML=results();
  }
  $('#workspace').addEventListener('input',e=>{
    if(e.target.id==='research-query' && !e.target.value)refresh();
  });
  function show(title,body){
    dialog.innerHTML='<div class="split research-heading"><h2 id="research-title">'+esc(title)+'</h2>'+
      button('close',icon('close')+'<span class="sr-only">Close</span>')+'</div>'+body;
    if(!dialog.open)dialog.showModal();
    dialog.scrollTop=0;
    dialog.querySelector('button').focus({preventScroll:true});
  }
  function fields(rows){
    return factsList(rows.map(([k,v])=>[k,v||'']));
  }
  function evidence(r){
    const lines=r.findings.split('\n').filter(s=>s.trim());
    return citation(r)+sourceLink(r.url)+'<p>'+esc(r.summary||'No summary added.')+'</p>'+warning(r)+
      (lines.length?'<strong>Key findings</strong><ul>'+lines.map(line=>'<li>'+esc(line)+'</li>').join('')+'</ul>':'')+
      fields([['Limitations',r.limitations||'Not recorded']]);
  }
  function open(id,notice=''){
    const r=lookup(id);
    if(!r)return;
    const linked=[],reuse=[];
    for(const [key,[,,action,label]] of Object.entries(destinations)){
      const attached=r.plans[key];
      if(attached || r.findings)(attached?linked:reuse).push(button('send-'+key,attached?label+' ↗':action,id));
    }
    show(r.title,'<div class="research-detail">'+(notice?'<p role="status">'+esc(notice)+'</p>':'')+
      '<div class="research-tags">'+tags(r)+'</div>'+evidence(r)+
      fields([['Query',r.query],['URL',r.url],['Competitors',r.competitors],['Suggested actions',r.actions],
        ['Feedback',r.feedback],['Keep through',r.retainUntil||'Until deleted']])+
      (linked.length?'<h3>Linked plans</h3><div class="actions">'+linked.join('')+'</div>':'')+
      (reuse.length?'<h3>Reuse evidence</h3><div class="actions">'+reuse.join('')+'</div>':'')+
      '<div class="actions research-footer">'+button('edit','Edit & give feedback',id,true)+button('delete','Delete',id)+'</div></div>');
  }
  function editor(record){
    const q=$('#research-query')?.value.trim()||'';
    const url=webURL(q);
    const c=category()||'Business';
    const r=record||{category:c,topic:topic||(isFeed()?'News':categories[c][0]),date:BrandStore.today(),
      query:url?'':q,url,source:url?new URL(url).hostname:'',kind:isFeed()||topic==='News'?'News':'Note'};
    function input(name,label,type='text',attributes=''){
      const value=esc(r[name]||'');
      return '<label>'+label+(type==='textarea'?'<textarea name="'+name+'" '+attributes+'>'+value+'</textarea>':
        '<input name="'+name+'" type="'+type+'" value="'+value+'" '+attributes+'>')+'</label>';
    }
    const select=(key,label,values)=>'<label>'+label+'<select name="'+key+'">'+selectOptions(values,r[key])+'</select></label>';
    const label=record?'Save changes':verbs[c];
    show(record?'Edit finding':isFeed()?'Add to reading feed':label,
      '<form id="research-edit" data-id="'+esc(record?.id||'')+'">'+
      input('title','Title','text','required maxlength="160"')+
      '<div class="research-pair">'+select('category','Category',Object.keys(categories))+select('topic','Topic',categories[r.category])+'</div>'+
      input('url','Source URL','url','maxlength="2048" placeholder="https://"')+
      '<div id="url-preview">'+sourceLink(url||r.url)+'</div>'+
      '<div class="research-pair">'+input('query','Original query','text','maxlength="2048"')+input('source','Source','text','maxlength="240" placeholder="Publisher or document"')+'</div>'+
      '<small>Enter a query or URL. Add notes manually. Source type describes the original material, not a connection to this app.</small>'+
      '<div class="research-pair">'+input('date','Source or capture date','date','required max="'+BrandStore.today()+'"')+select('sourceType','Source type',types)+
      select('kind','Feed entry',kinds)+input('tags','Tags, comma separated','text','maxlength="150"')+'</div>'+
      input('summary','Short summary','textarea','maxlength="300" placeholder="Up to 300 characters"')+
      input('findings','Key findings','textarea','maxlength="1800" placeholder="One observation per line. Required for reuse."')+
      input('limitations','Limitations','textarea','maxlength="500"')+
      input('competitors','Competitors','text','maxlength="300"')+
      input('actions','Suggested actions','textarea','maxlength="600"')+
      input('feedback','Feedback and corrections','textarea','maxlength="600"')+
      input('retainUntil','Keep through (optional)','date','min="'+BrandStore.today()+'"')+
      '<small>Leave blank to keep until deleted. Expiration also removes the linked drafts and discussion notes from this browser.</small>'+
      '<div class="actions research-footer"><button class="primary">'+label+'</button>'+
      (record?button('open','Cancel',record.id):button('close','Cancel'))+'</div></form>');
  }
  function saveFinding(form){
    const data=Object.fromEntries(Array.from(new FormData(form),([key,value])=>[key,value.trim()]));
    function invalid(name,reason){
      const field=form.elements.namedItem(name);
      field.setCustomValidity(reason);
      field.reportValidity();
    }
    if(!data.title)return invalid('title','Enter a title.');
    if(data.url&&!webURL(data.url))return invalid('url','Use an HTTP or HTTPS address without login details.');
    if(!data.url&&!data.query)return invalid('query','Enter a query or a source URL.');
    if(!data.source && data.url)data.source=new URL(data.url).hostname;
    if(!data.source)return invalid('source','Name the source.');
    if(data.findings && !/[\p{L}\p{N}]/u.test(data.findings))return invalid('findings','Describe an observation or leave this blank.');
    if(data.kind!=='Note'){
      if(!data.url)return invalid('url','Add the original link for this feed entry.');
      if(!data.summary)return invalid('summary','Write a short summary in your own words.');
    }
    let r=lookup(form.dataset.id);
    if(!r){
      r={id:crypto.randomUUID(),plans:{}};
      brand.research.unshift(r);
    }
    Object.assign(r,data);
    const ok=BrandStore.commit();
    query=topic='';
    const destination=route('Research',isFeed()&&r.kind!=='Note'?view:view==='Saved findings'?view:r.category+' Research');
    if(location.hash!==destination)history.pushState(null,'',destination);
    render();
    open(r.id,savedMessage(ok,'Saved to '+brand.name+'.'));
  }
  function compare(){
    const rows=brand.research.filter(r=>r.category==='Business' && r.findings);
    const options=rows.map(r=>'<option value="'+esc(r.id)+'">'+esc(r.title)+' · '+esc(r.source)+'</option>').join('');
    if(rows.length<2){
      show('Compare findings','<p>Insufficient evidence. Save at least two Business sources with key findings to compare them.</p>'+button('new','Save finding','',true));
      return;
    }
    show('Compare findings','<div class="research-pair">'+['First finding','Second finding'].map(label=>
      '<div><label>'+label+'<select class="compare-choice">'+options+'</select></label><div class="comparison"></div></div>').join('')+'</div>');
    dialog.querySelectorAll('select')[1].selectedIndex=1;
    compareSelection();
  }
  function compareSelection(){
    const choices=dialog.querySelectorAll('.compare-choice');
    choices.forEach((select,i)=>{
      const r=lookup(select.value);
      const same=choices[1-i].value===r.id;
      select.closest('div').querySelector('.comparison').innerHTML=same?'<p>Choose two different findings.</p>':
        '<h3>'+esc(r.title)+'</h3>'+evidence(r)+fields([['Competitors',r.competitors],['Suggested actions',r.actions]])+button('open','Open finding',r.id);
    });
  }
  // A linked plan belongs to its finding. Source corrections propagate without
  // overwriting the user's brief, strategy, existing scripts or approvals.
  function send(id,key){
    const r=lookup(id);
    const [section,title]=destinations[key];
    if(!r || (!r.findings&&!r.plans[key]))return;
    const fresh=!r.plans[key];
    if(fresh)r.plans[key]={notes:r.actions,created:new Date().toISOString()};
    const ok=!fresh||BrandStore.commit();
    dialog.close();
    history.pushState(null,'',route(section,title));
    openPage();
    const plan=document.getElementById('plan-'+id);
    plan.open=true;
    plan.querySelector('summary').focus({preventScroll:true});
    plan.scrollIntoView({block:'center',behavior:'instant'});
    if(fresh)plan.querySelector('[role=status]').textContent=savedMessage(ok,'Linked to this finding.');
  }
  function attachments(section,title){
    const key=Object.keys(destinations).find(k=>destinations[k][0]===section&&destinations[k][1]===title);
    if(!key)return '';
    const items=brand.research.filter(r=>r.plans[key]);
    if(!items.length)return '';
    const [,,,label,prompt]=destinations[key];
    return '<section class="card research-linked"><h2>'+label+' · Research</h2>'+items.map(r=>
      '<details id="plan-'+esc(r.id)+'"'+(items.length===1?' open':'')+'><summary>'+esc(r.title)+'</summary>'+
      '<div class="research-detail"><div class="research-tags">'+tags(r)+'</div>'+evidence(r)+
      '<form class="research-plan" data-key="'+key+'" data-id="'+esc(r.id)+'">'+
      '<label>'+prompt+'<textarea name="notes" maxlength="2000">'+esc(r.plans[key].notes)+'</textarea></label>'+
      '<div class="actions"><button class="primary">'+(key==='boardroom'?'Save discussion notes':'Save draft')+'</button>'+
      button('open','View finding',r.id)+'<small role="status"></small></div></form></div></details>').join('')+'</section>';
  }
  function submit(form,data){
    if(form.id==='research-search'){ refresh();return; }
    const r=lookup(form.dataset.id);
    r.plans[form.dataset.key].notes=data.notes.trim();
    form.querySelector('[role=status]').textContent=savedMessage(BrandStore.commit(),'Saved.');
  }
  function handle(b){
    const {research:action,id}=b.dataset;
    if(action.startsWith('send-'))return send(id,action.slice(5));
    switch(action){
      case 'topic':topic=topic===id?'':id;refresh();break;
      case 'new':editor();break;
      case 'edit':editor(lookup(id));break;
      case 'open':open(id);break;
      case 'close':dialog.close();break;
      case 'compare':compare();break;
      case 'delete':
        show('Delete finding?','<p>This removes “'+esc(lookup(id).title)+'” and any linked research drafts and notes for '+esc(brand.name)+'. This cannot be undone.</p>'+
          '<div class="actions">'+button('open','Cancel',id)+button('confirm','Delete finding',id)+'</div>');
        break;
      case 'confirm':
        brand.research=brand.research.filter(item=>item.id!==id);
        dialog.close();
        render(savedMessage(BrandStore.commit(),'Finding deleted.'));
        break;
    }
  }
  dialog.addEventListener('click',e=>{
    const button=e.target.closest('[data-research]');
    if(button)handle(button);
  });
  dialog.addEventListener('submit',e=>{e.preventDefault();saveFinding(e.target)});
  dialog.addEventListener('input',e=>{
    const form=e.target.form;
    if(!form)return;
    for(const input of form.elements)input.setCustomValidity('');
    if(e.target.name==='url'){
      const url=webURL(e.target.value);
      $('#url-preview').innerHTML=sourceLink(url);
      form.elements.source.placeholder=url?new URL(url).hostname:'Publisher or document';
    }
  });
  dialog.addEventListener('change',e=>{
    if(e.target.matches('.compare-choice'))return compareSelection();
    const form=e.target.form;
    if(e.target.name==='category')form.elements.topic.innerHTML=selectOptions(categories[e.target.value]);
    if(e.target.name==='topic' && e.target.value==='News')form.elements.kind.value='News';
  });
  function expire(){
    if(BrandStore.expireResearch()){
      reset();
      render();
    }
  }
  function scheduleExpiry(){
    const next=new Date();
    next.setHours(24,0,0,0);
    setTimeout(()=>{expire();scheduleExpiry()},next-Date.now()+100);
  }
  scheduleExpiry();
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)expire()});
  return {page,handle,submit,open,attachments,reset};
})();
