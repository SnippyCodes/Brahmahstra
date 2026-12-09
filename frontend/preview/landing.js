const $=selector=>document.querySelector(selector);
const features=[
 ['Research','Find the evidence','Which styling details help shoppers decide?','Compare accessory close-ups with full-outfit shots.',[['Source','Offrack storefront'],['Question','Product fit & styling'],['Research note','Test both formats']],'research/findings','#c6dcfb','research'],
 ['Boardroom','Choose a direction','Creator collaboration or in-house Reel?','Six perspectives examine the same collection brief.',[['Proposal','Pilot one creator Reel'],['Critical Reviewer','Track the store link'],['Decision','Cap the first test']],'campaigns/boardroom','#edbdd7','people'],
 ['Campaign Planner','Allocate the budget','Plan the collection launch','Give every placement an owner and a budget.',[['Digital','₹18,000'],['Traditional','₹6,000'],['Owner','Campaign planner']],'campaigns/planner','#ffe3a7','board'],
 ['Content Studio','Shape the creative','One bag, three ways','A styling Reel built around a close-up, three looks and a store link.',[['Format','Vertical Reel'],['Deliverable','Script & creator brief'],['Review','Creative reviewer']],'content/studio','#bce6d0','pen'],
 ['Scheduler','Set publication dates','Launch week','Place digital and traditional activity on the same calendar.',[['Tuesday','Styling Reel'],['Thursday','Ad launch'],['Saturday','Store pop-up']],'campaigns/scheduler','#cfc3f6','date'],
 ['Performance & Advice','Learn from the launch','From saves to store clicks','Test a product close-up and compare store clicks across both versions.',[['Reel saves','620'],['Store clicks','310'],['Next test','Change the opening shot']],'analysis/content','#b4d4ed','chart']
];
let selected=0;
const mobile=matchMedia('(max-width:680px)');
function showFeature(index){
 selected=index;const [name,subtitle,title,description,rows,path,color]=features[index];
 const buttons=[...document.querySelectorAll('.casebutton')];buttons.forEach((b,i)=>b.setAttribute('aria-pressed',i===index));
 const preview=$('.preview');if(mobile.matches)buttons[index].after(preview);else $('.casegrid').prepend(preview);
 preview.style.background=color;const paper=$('.paper');
 paper.innerHTML='<small>Offrack / '+name+' · Sample</small><h3>'+title+'</h3><p>'+description+'</p>'+rows.map(([k,v])=>'<div class="row"><span>'+k+'</span><b>'+v+'</b></div>').join('')+(index===5?'<svg viewBox="0 0 300 48" role="img" aria-label="Sample store click trend"><path d="M0 40L50 33 100 36 150 23 200 26 250 15 300 5" fill="none" stroke="#8057a8" stroke-width="3"/></svg>':'')+'<a class="tool-link" href="dashboard.html#'+path+'">Explore '+name+' ↗</a>';
 paper.classList.remove('change');void paper.offsetWidth;paper.classList.add('change');
}
features.forEach(([name,sub,,,,,,key],i)=>{const b=document.createElement('button');b.className='casebutton';b.innerHTML=icon(key)+' '+name+'<small>'+sub+'</small>';b.onclick=()=>showFeature(i);$('#cases').append(b)});
mobile.addEventListener('change',()=>showFeature(selected));showFeature(0);
const input=$('.bar input');input.oninput=()=>$('.bar button').disabled=!input.value.trim();input.onfocus=()=>$('.chips').hidden=false;$('.composer').onfocusout=e=>{if(!$('.composer').contains(e.relatedTarget))$('.chips').hidden=true};
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{input.placeholder=b.dataset.mode==='site'?'Paste your website…':'Describe your business goal…';input.focus()});
$('.bar').onsubmit=e=>{e.preventDefault();if(input.value.trim())location.href='dashboard.html?brief='+encodeURIComponent(input.value.trim())+'#home/overview'};
document.querySelectorAll('.pillar').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon)));
const featureLink=$('a[href="#features"]');new IntersectionObserver(([entry])=>{if(entry.isIntersecting)featureLink.setAttribute('aria-current','location');else featureLink.removeAttribute('aria-current')}).observe($('#features'));


if('IntersectionObserver' in window && !matchMedia('(prefers-reduced-motion: reduce)').matches){
 const reveal=new IntersectionObserver(entries=>{
  entries.forEach(entry=>{if(entry.isIntersecting){entry.target.classList.add('entered');reveal.unobserve(entry.target)}});
 },{threshold:.12});
 document.querySelectorAll('.launch-link,.channels .pillar,.block>h2,.faq details').forEach(el=>reveal.observe(el));
}
