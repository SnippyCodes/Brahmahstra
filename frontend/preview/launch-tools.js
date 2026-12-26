const researchNotes = {
 'Brand & field': [
  ['Brand context','What should a shopper know before choosing a bag?','Review the collection page for dimensions, material, closure and strap length. Use missing details to shape the product close-up.','Collection page and product brief'],
  ['Field research','Which styling questions recur?','Sample public questions on accessory styling posts. Group them by fit, outfit pairing and occasion.','Public comments and creator interviews']
 ],
 Competition: [
  ['Fashion marketplace','Compare the shopping experience','Review one comparable bag listing. Record price, number of product angles, size guidance and returns information.','Comparable product listing'],
  ['Independent label','Compare the creative approach','Review a launch Reel. Document its opening shot, product demonstration and path to checkout.','Public launch Reel and linked product page']
 ],
 'Blog research': [
  ['Buying guide','How to choose a shoulder bag for everyday use','Answer questions about strap drop, capacity and comfort. Confirm each measurement before including it.','Product specifications and fitting notes'],
  ['Styling guide','Three outfits, one shoulder bag','Plan three outfit photographs and link each look to the accessory. Turn the strongest opening into a Reel.','Studio shot list and brand brief']
 ]
};
function researchDetail(section){
 return '<p class="research-intro">Demo research brief · questions and sources to review.</p>'+grid(...researchNotes[section].map(([type,title,body,source])=>card(title,'<small>'+type+'</small><p>'+body+'</p><details><summary>Source to review</summary><p>'+source+'</p></details>')))
  +link(section==='Competition'?'Boardroom Analysis':'Content',section==='Competition'?'Boardroom':'Ideas & hooks',section==='Competition'?'Review the strategy':'Explore creative ideas');
}
function ideaLibrary(){
 const ideas=[['Styling tutorial','One bag, three ways to wear it.','Show a workday, weekend and evening outfit.'],['Product close-up','What actually fits in this shoulder bag?','Pack everyday essentials in one continuous shot.'],['Street interview','Which look would you take out tonight?','Ask visitors at the pop-up to pick their favourite pairing.']];
 return grid(...ideas.map(([format,hook,note])=>card(hook,'<small>'+format+'</small><p>'+note+'</p><button data-hook="'+escapeText(hook)+'">Use hook in Studio ↗</button>')));
}
function collaborators(){
 return '<p class="research-intro">Illustrative creator profiles for the styling launch.</p>'+grid(...[
 ['Everyday stylist','A short-form stylist who demonstrates one accessory across different outfits.','One three-look Reel'],
 ['Local fashion host','A local creator who can interview shoppers and document the in-store launch.','Pop-up recap and story set']
 ].map(([name,fit,output])=>card(name,'<p>'+fit+'</p>'+row('Deliverable',output)+'<p><button data-creator="'+name+'">Add to creator brief ↗</button></p>')));
}
function postingPlanner(){
 const channel=state.channel||'Instagram';
 const options=['Instagram','YouTube Shorts','TikTok'].map(s=>'<option '+(s===channel?'selected':'')+'>'+s+'</option>').join('');
 return card('Publication details',row('Creative',demo?'Styling Reel':escapeText(state.hook||'No draft yet'))+row('Approval',state.approved?'Approved':state.hook?'In review':'No draft')+row('Scheduled',escapeText(state.date||'Choose a date'))+
  (state.approved?'<form id="schedule"><label>Posting channel<select name="channel">'+options+'</select></label><label>Publication date<input name="date" type="date" required value="'+escapeText(state.date)+'"></label><button class="primary">Save to campaign calendar</button></form>':'<p>Review the script before choosing a publication date.</p>'+link('Content','Studio','Review script'))+
  '<p>'+link('Campaign','Scheduler','View shared calendar')+'</p>')+
  card('Posting integrations','<p>Not connected. Scheduling updates the local calendar only.</p>'+
    (demo?'<p>Demo sources enabled: '+(state.sources.length?state.sources.map(escapeText).join(', '):'none yet')+'</p>':'')+
    link('Integrations','Connections','Manage integrations'));
}
function campaignChannel(type){
 const digital=type==='Digital';
 return card(type+' campaign plan',row('Planned allocation',money(digital?state.digital:state.street))+
  row('Primary placement',digital?'Creator Reel & Meta ads':'In-store styling pop-up')+
  row('Attribution',digital?'Tracked product link':'Event-specific QR code')+
  '<p>'+link('Campaign','Planner','Edit allocation')+'</p>')+
  grid(card(digital?'Search advertising':'Billboard placement',digital?'<p>Test a product-specific search ad after confirming that relevant queries lead to an in-stock collection.</p>':'<p>Shortlist placements within the store catchment. Confirm visibility, booking dates and cost before reserving space.</p>'),
   card(digital?'Creative handoff':'Event handoff',digital?'<p>Prepare the Reel, product close-up and landing link.</p>'+link('Content','Posting planner','Plan the post'):'<p>Prepare the styling table, signage and QR destination before the event.</p>'+link('Campaign','Scheduler','Review event calendar')));
}
window.addEventListener('message',event=>{
 const frame=document.querySelector('.council-frame');
 if(frame && event.source===frame.contentWindow && event.data?.kind==='boardroom-height' && Number.isFinite(event.data.height)){
  frame.style.height=Math.min(1600,Math.max(360,event.data.height+3))+'px';
 }
});
