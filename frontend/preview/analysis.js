// Scripted snapshots for the Offrack collection launch.
const launchReports = {
  '30': {
    visits: [1728, 1344, 1056, 672], funnel: [4800, 720, 240, 96], returning: 32, goal: 120,
    views: [7400, 5000], saves: [420, 200], clicks: [190, 120], retention: [100, 82, 65, 49, 38],
    spend: [15000, 9000], budget: [16000, 10000], orders: [46, 18]
  },
  '7': {
    visits: [578, 371, 272, 159], funnel: [1380, 235, 81, 30], returning: 12, goal: 35,
    views: [2400, 1300], saves: [152, 61], clicks: [72, 31], retention: [100, 86, 69, 54, 43],
    spend: [4700, 2300], budget: [5000, 2600], orders: [15, 5]
  }
};
const palette = ['#3B82F6', '#FF5A1F', '#10B981', '#FACC15', '#A855F7'];
const number = n => n.toLocaleString('en-IN');
const total = values => values.reduce((sum, n) => sum + n, 0);

function barChart(labels, values, unit='', maximum=Math.max(...values)) {
  return labels.map((label,i)=>'<div class="plot-row"><div><span>'+label+'</span><b>'+unit+number(values[i])+'</b></div><div class="plot-track"><i style="width:'+100*values[i]/maximum+'%;background:'+palette[i]+'"></i></div></div>').join('');
}

function pctList(values, sum) {
  const raw = values.map(v => (100 * v) / sum);
  const floors = raw.map(Math.floor);
  let rem = 100 - total(floors);
  raw.map((r, i) => [r - floors[i], i]).sort((a, b) => b[0] - a[0]).slice(0, rem).forEach(([, i]) => { floors[i]++; });
  return floors;
}

function ringChart(labels, values, unit) {
  let start=0;
  const sum=total(values);
  const pcts=pctList(values,sum);
  const stops=values.map((value,i)=>{
    const end=start+100*value/sum, stop=palette[i]+' '+start+'% '+end+'%';
    start=end;return stop;
  });
  return '<div class="ring-layout"><div class="plot-ring" aria-hidden="true" style="background:conic-gradient('+stops.join(',')+')"><div><b>'+number(sum)+'</b><small>'+unit+'</small></div></div><ul class="plot-key">'+labels.map((label,i)=>'<li><i style="background:'+palette[i]+'"></i>'+label+' <b>'+number(values[i])+' · '+pcts[i]+'%</b></li>').join('')+'</ul></div>';
}

function lineChart(values, labels, color, unit='') {
  const max=Math.max(...values,1);
  const points=values.map((n,i)=>[50+i*335/(values.length-1),112-92*n/max]);
  const path=points.map(([x,y],i)=>(i?'L':'M')+x+' '+y).join(' ');
  return '<svg class="trend-plot" viewBox="0 0 400 144" aria-hidden="true">'+[0,.5,1].map(f=>'<path d="M50 '+(112-92*f)+'h335" stroke="#403c45" stroke-dasharray="3 4"/><text x="43" y="'+(116-92*f)+'" text-anchor="end">'+number(Math.round(max*f))+'</text>').join('')+'<path d="'+path+' L385 112H50Z" fill="'+color+'" opacity=".13"/><path d="'+path+'" fill="none" stroke="'+color+'" stroke-width="3"/>'+points.map(([x,y],i)=>'<circle cx="'+x+'" cy="'+y+'" r="4" fill="'+color+'"><title>'+labels[i]+': '+unit+number(values[i])+'</title></circle>').join('')+'<text x="50" y="136">'+labels[0]+'</text><text x="385" y="136" text-anchor="end">'+labels.at(-1)+'</text></svg><details class="plot-data"><summary>View data</summary>'+labels.map((s,i)=>row(s,unit+number(values[i]))).join('')+'</details>';
}

// Allocate exact period totals across seven chronological reporting intervals.
function splitTotal(amount, weights) {
  let used=0, weight=0;
  return weights.map(n=>{weight+=n;const cumulative=Math.round(amount*weight/total(weights));const value=cumulative-used;used=cumulative;return value});
}

function analysis() {
  if (!demo) return empty('No performance data', 'No reports are available for the last '+period+' days.',link('Integrations','Connections','Review integrations'));
  const d=launchReports[period], spend=total(d.spend), orders=total(d.orders);
  const metrics={
    Overall:[['Store visits',d.funnel[0]],['Orders',d.funnel[3]],['Revenue',d.funnel[3]*900,'₹']],
    Content:[['Reel views',total(d.views)],['Saves',total(d.saves)],['Store clicks',total(d.clicks)]],
    Campaign:[['Spend',spend,'₹'],['Tracked orders',orders],['Cost per order',Math.round(spend/orders),'₹']]
  }[view];
  const [title,value,unit='']=metrics[metric];
  const labels=period==='7'?['Day 1','Day 2','Day 3','Day 4','Day 5','Day 6','Day 7']:['Days 1–4','Days 5–8','Days 9–12','Days 13–16','Days 17–20','Days 21–25','Days 26–30'];
  const weights=[[9,13,10,15,13,18,22],[7,9,15,12,18,17,22],[10,12,9,17,14,20,18]];
  let series=splitTotal(value,weights[metric]);
  if(view==='Campaign' && metric===2){
    const counts=splitTotal(orders,weights[1]);
    series=splitTotal(spend,weights[0]).map((n,i)=>Math.round(n/counts[i]));
  }
  if(view==='Overall' && metric===2)series=splitTotal(d.funnel[3],weights[1]).map(n=>n*900);
  const pieces=['Three-look styling Reel','Accessory close-up'];
  const channels=['Creator link','Pop-up QR'];
  const plots=[];
  if(view==='Overall'){
    plots.push(card('Where visits came from',ringChart(['Social','Search','Direct','Referral'],d.visits,'visits')),
      card('Store conversion funnel',barChart(['Visited','Viewed collection','Started checkout','Ordered'],d.funnel)+'<small>'+ (100*d.funnel[3]/d.funnel[0]).toFixed(1)+'% of visits ended in an order.</small>'),
      card('New and returning buyers',barChart(['First-time','Returning'],[d.funnel[3]-d.returning,d.returning])+'<small>One order per buyer in this Demo.</small>'),
      card('Order goal',barChart(['Orders this period'],[d.funnel[3]],'',Math.max(d.goal,d.funnel[3]))+'<small>'+number(d.goal-d.funnel[3])+' more orders to reach the target of '+d.goal+'.</small>'));
  }else if(view==='Content'){
    plots.push(card('Viewing retention',lineChart(d.retention,['0 sec','3 sec','6 sec','9 sec','12 sec'],palette[1])+'<small>Share of viewers remaining (%) · styling Reel</small>'),
      card('Store clicks by creative',barChart(pieces,d.clicks)),card('Save share',ringChart(pieces,d.saves,'saves')),
      card('Which Reel earned the visit?',barChart(pieces,d.views.map((n,i)=>Math.round(d.clicks[i]/n*1000)))+'<small>Store clicks per 1,000 views</small>'));
  }else{
    plots.push(card('Budget versus spend',channels.map((s,i)=>'<h3>'+s+'</h3>'+barChart(['Planned','Spent'],[d.budget[i],d.spend[i]],'₹',Math.max(...d.budget,...d.spend))).join('')),
      card('Tracked order mix',ringChart(channels,d.orders,'orders')),
      card('Cost per tracked order',barChart(channels,d.spend.map((n,i)=>Math.round(n/d.orders[i])),'₹')),
      card('Unspent allocation',barChart(channels,d.budget.map((n,i)=>n-d.spend[i]),'₹')+'<small>Against the scripted reporting-period budget.</small>'));
  }
  const colors=view==='Campaign'?[palette[4],palette[2],palette[3]]:palette;
  return '<div class="split"><h2>'+view+' performance</h2><small>Demo · Last '+period+' days</small></div>'
    +grid(...metrics.map(([name,n,prefix=''],i)=>'<button class="stat" data-metric="'+i+'" aria-pressed="'+(i===metric)+'" style="background:'+colors[i]+'">'+name+'<b>'+prefix+number(n)+'</b></button>'))
    +card(title+' trend',lineChart(series,labels,colors[metric],unit))
    +'<div class="report-plots">'+plots.join('')+'</div>'
    +card('Suggested next test','<p>Try naming the accessory in the opening shot. Compare store clicks across both versions.</p>'+link('Content','Studio','Open script'));
}
