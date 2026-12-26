// Brand facts and workflow data belong to one local workspace. The old key is
// left untouched as a backup and is read only when v2 doesn't exist.
const BrandStore = (() => {
  const key = 'brahmastra.workspace.v2';
  const fields = {
    name: 'Brand name', legal_name: 'Legal name', industry: 'Industry', geography: 'Geography',
    audience: 'Target audience', goals: 'Goals', products_and_services: 'Products',
    approved_claims: 'Approved claims', tone: 'Tone', differentiation: 'Differentiation',
    competitors: 'Competitors', channels: 'Marketing channels', budget_range: 'Budget range',
    owners: 'Owners', last_reviewed: 'Last-reviewed date', instructions: 'General instructions'
  };
  // These keys are optional on records saved before the Home panels existed.
  const homeFields = {
    website:'Website', description:'Business description', services:'Services',
    terminology:'Terminology', exclusions:'Exclusions', budget_limits:'Budget limits',
    approval_rules:'Approval rules'
  };
  Object.assign(fields,homeFields);
  const demoFacts = {
    website:'https://offrack-rho.vercel.app/',
    name: 'Offrack', industry: 'Clothing and accessories', products_and_services: 'Clothing and accessories',
    goals: 'Turn styling Reel views into store visits and accessory orders.',
    audience: 'Shoppers looking for everyday styling ideas.',
    instructions: 'Show the accessory in use. Include the product name and store link.'
  };
  const isObject = v => v && typeof v === 'object' && !Array.isArray(v);
  const string = v => typeof v === 'string' ? v : '';
  const strings = list => Array.isArray(list) ? list.filter(v => typeof v === 'string') : [];
  const amount = n => n !== '' && n != null && Number.isFinite(Number(n)) && Number(n) >= 0 ? Number(n) : '';

  function makeBrand(id, name, legacy = {}) {
    const demo = id === 'offrack';
    const record = {brand_id:id, workspace_id:'local', origins:{}, history:[]};
    for (const field of Object.keys(fields)) record[field] = '';
    if (demo) {
      Object.assign(record, demoFacts);
      for (const [old, field] of Object.entries({goal:'goals',products:'products_and_services',audience:'audience',instructions:'instructions'})) {
        if (typeof legacy[old] === 'string') record[field] = legacy[old];
      }
    }
    record.name = name;
    for (const field of Object.keys(fields)) {
      if (record[field]) record.origins[field] = demo && record[field] === demoFacts[field] ? 'sourced' : 'user-entered';
    }
    const work = record.work = {
      digital: amount(legacy.digital ?? (demo ? 18000 : '')),
      street: amount(legacy.street ?? (demo ? 6000 : '')),
      hook: string(legacy.hook ?? (demo ? 'One bag, three ways to wear it.' : '')),
      approved: legacy.approved === true, date: string(legacy.date), channel: string(legacy.channel),
      creator: string(legacy.creator), decision: string(legacy.decision),
      sources: strings(legacy.sources), activity: strings(legacy.activity),
      prompts: Array.isArray(legacy.prompts) ? legacy.prompts.filter(isObject).map(item => ({
        question:string(item.question), reply:string(item.reply), area:string(item.area), time:string(item.time)
      })) : []
    };
    if (!work.hook) work.approved = false;
    record.history.push({
      time:new Date().toISOString(),
      action:demo ? (Object.keys(legacy).length ? 'Imported previous workspace' : 'Loaded Demo profile') : 'Created brand',
      changes:Object.keys(fields).filter(field=>record[field]).map(field=>({
        field, before:'', after:record[field], origin:record.origins[field]
      }))
    });
    return prepareBrand(record);
  }

  function prepareBrand(record) {
    if(record.research===undefined)record.research=[];
    for (const key of Object.keys(homeFields)) {
      if (typeof record[key]==='string') continue;
      record[key] = record.brand_id==='offrack' ? demoFacts[key]||'' : '';
      if(record[key]) record.origins[key]='sourced';
    }
    if(typeof record.logo!=='string') record.logo='';
    if(!Array.isArray(record.competitor_details)) record.competitor_details=[];
    if(record.brand_id==='offrack' && !record.work.campaignName) record.work.campaignName='The styling edit';
    return record;
  }
  function initial(legacy) {
    return {version:2, selected_brand_id:'offrack', brands:{offrack:makeBrand('offrack','Offrack',legacy)}};
  }
  let db, previous, locked = false;
  function warn(message) {
    const notice = document.getElementById('storage-warning');
    notice.textContent = message;
    notice.hidden = !message;
  }
  function commit() {
    if (locked) return false;
    try {
      if (localStorage.getItem(key) !== previous) {
        locked = true;
        warn('Another tab changed this workspace. Reload before saving. Changes here are temporary.');
        return false;
      }
      const next = JSON.stringify(db);
      localStorage.setItem(key,next);
      previous = next;
      warn('');
      return true;
    } catch {
      warn('Storage is unavailable or full. Changes are temporary until a save succeeds.');
      return false;
    }
  }
  function validResearch(r){
    const strings=['title','category','topic','source','query','url','date','sourceType','kind',
      'tags','summary','findings','limitations','competitors','actions','feedback','retainUntil'];
    return isObject(r) && typeof r.id==='string' && /^[a-z0-9-]+$/i.test(r.id) &&
      ['Business','Content','Campaign'].includes(r.category) &&
      strings.every(k=>typeof r[k]==='string') && isObject(r.plans) &&
      Object.values(r.plans).every(p=>isObject(p)&&typeof p.notes==='string');
  }
  function valid(b,id) {
    return isObject(b) && b.brand_id===id && (id==='offrack' || /^brand-[a-z0-9-]+$/i.test(id)) &&
      b.workspace_id==='local' && Object.keys(fields).every(f=>typeof b[f]==='string') &&
      Array.isArray(b.research) && b.research.every(validResearch) &&
      isObject(b.origins) && Array.isArray(b.history) && b.history.every(h=>isObject(h) &&
        Array.isArray(h.changes) && h.changes.every(isObject)) &&
      isObject(b.work) && Array.isArray(b.work.prompts) && b.work.prompts.every(isObject) &&
      Array.isArray(b.work.sources) && Array.isArray(b.work.activity);
  }
  try {
    previous = localStorage.getItem(key);
    if (previous === null) {
      const old = JSON.parse(localStorage.getItem('offrack.workspace.v1') ?? '{}');
      if (!isObject(old)) throw new Error('Invalid old workspace');
      db = initial(old);
      commit();
    } else {
      const data = JSON.parse(previous);
      if(isObject(data?.brands)){
        for(const b of Object.values(data.brands)){
          if (isObject(b) && isObject(b.origins) && isObject(b.work)) prepareBrand(b);
        }
      }
      if (data.version !== 2 || !isObject(data.brands) || !Object.hasOwn(data.brands,'offrack') ||
          !Object.entries(data.brands).every(([id,b])=>valid(b,id))) throw new Error('Invalid workspace');
      for (const b of Object.values(data.brands)) {
        b.work.digital = amount(b.work.digital);
        b.work.street = amount(b.work.street);
      }
      db = data;
      if (!Object.hasOwn(db.brands, db.selected_brand_id)) db.selected_brand_id='offrack';
    }
  } catch {
    locked = true;
    db = initial({});
    warn('Saved data could not be read. This temporary Demo will not overwrite your workspace.');
  }

  function update(values, origins, action) {
    const b = db.brands[db.selected_brand_id];
    const changes = [];
    for (const field of Object.keys(fields)) {
      if (!Object.hasOwn(values,field)) continue;
      const after = values[field].trim();
      const origin = after && (origins[field]==='sourced' ? 'sourced' : 'user-entered');
      if (b[field]===after && (b.origins[field]||'')===origin) continue;
      changes.push({field,before:b[field],after,previousOrigin:b.origins[field]||'',origin});
      b[field]=after;
      if (after) b.origins[field]=origin;
      else delete b.origins[field];
    }
    if (typeof values.logo==='string' && values.logo!==b.logo) {
      changes.push({field:'logo',before:b.logo?'Previous logo':'',after:'Uploaded logo',origin:'user-entered'});
      b.logo=values.logo;
      b.origins.logo='user-entered';
    }
    if (changes.length) b.history.push({time:new Date().toISOString(),action,changes});
    return commit();
  }
  function saveCompetitors(records) {
    const b=db.brands[db.selected_brand_id];
    const changes=[];
    for (const record of records) {
      const prior=b.competitor_details.find(c=>c?.name===record.name);
      for (const key of ['website','positioning','finding','date']) {
        const before=prior?.[key]||'';
        if(before!==record[key]) changes.push({field:record.name+' · '+key, before,
          after:record[key], origin:'user-entered',previousOrigin:'user-entered'});
      }
    }
    if(changes.length){
      b.competitor_details=records;
      b.history.push({time:new Date().toISOString(),action:'Updated competitor snapshot',changes});
    }
    return commit();
  }
  function select(id) {
    if (!Object.hasOwn(db.brands,id)) return false;
    db.selected_brand_id=id;
    return commit();
  }
  function today(){
    const now=new Date();
    return new Date(now.getTime()-now.getTimezoneOffset()*60000).toISOString().slice(0,10);
  }
  // Retention is inclusive of the last local calendar day chosen by the user.
  function expireResearch(){
    const day=today();
    let changed=false;
    for(const b of Object.values(db.brands)){
      const kept=b.research.filter(item=>!item.retainUntil || item.retainUntil>=day);
      if(kept.length!==b.research.length){
        b.research=kept;
        changed=true;
      }
    }
    if(changed)commit();
    return changed;
  }
  expireResearch();
  function create(name) {
    const id='brand-'+Array.from(crypto.getRandomValues(new Uint32Array(3)),n=>n.toString(36)).join('-');
    db.brands[id]=makeBrand(id,name);
    return select(id);
  }
  return {fields,commit,update,saveCompetitors,select,create,today,expireResearch,
    get current(){return db.brands[db.selected_brand_id]},
    get brands(){return Object.values(db.brands)}
  };
})();
