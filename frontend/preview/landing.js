const $=selector=>document.querySelector(selector);
const features=[
 ['Research','Find the evidence','Which styling details help shoppers decide?','Compare accessory close-ups with full-outfit shots.',[
  ['Source','Offrack storefront'],
  ['Question','Product fit & styling'],
  ['Research note','Test both formats']
 ],'research/findings','research','Live scan compares competitor PDPs and attaches evidence.'],
 ['Boardroom','Choose a direction','Creator collaboration or in\u2011house Reel?','Six perspectives examine the same collection brief.',[
  ['Proposal','Pilot one creator Reel'],
  ['Critical Reviewer','Track the store link'],
  ['Decision','Cap the first test']
 ],'campaigns/boardroom','people','Six advisors weigh brand, ROI, and growth before locking a call.'],
 ['Campaign Planner','Allocate the budget','Plan the collection launch','Give every placement an owner and a budget.',[
  ['Digital','\u20b918,000 (75%)'],
  ['Traditional','\u20b96,000 (25%)'],
  ['Owner','Campaign planner']
 ],'campaigns/planner','board','Digital and street placements share one budget and timeline.'],
 ['Content Studio','Shape the creative','One bag, three ways','A styling Reel built around a close-up, three looks and a store link.',[
  ['Format','Vertical Reel'],
  ['Deliverable','Script & creator brief'],
  ['Review','Creative reviewer']
 ],'content/studio','pen','Strategy turns directly into hooks, scripts, and creator briefs.'],
 ['Scheduler','Set publication dates','Launch week','Place digital and traditional activity on the same calendar.',[
  ['Tuesday','Styling Reel'],
  ['Thursday','Ad launch'],
  ['Saturday','Store pop-up']
 ],'campaigns/scheduler','date','Every post and offline activation waits for human sign-off.'],
 ['Performance & Advice','Learn from the launch','From saves to store clicks','Test a product close-up and compare store clicks across both versions.',[
  ['Reel saves','620'],
  ['Store clicks','310 (+38%)'],
  ['Next test','Change the opening shot']
 ],'analysis/content','chart','Outcomes feed back into your brand memory for the next run.']
];

function dashVisual(index){
 if(index===0)return '<div class="dash-anim dash-scan"><div class="scan-bar"></div><span>Scanning 5 competitor URLs · 92% match</span></div>';
 if(index===1)return '<div class="dash-anim dash-board"><span class="db-node">Brand</span><span class="db-node center" >CMO Lock</span><span class="db-node">ROI</span></div>';
 if(index===2)return '<div class="dash-anim dash-bars"><div class="db-row"><span>Digital</span><div class="db-track"><div class="db-fill w75" ></div></div></div><div class="db-row"><span>Street</span><div class="db-track"><div class="db-fill w25" style="background:#f59e0b"></div></div></div></div>';
 if(index===3)return '<div class="dash-anim dash-brief"><span class="db-tag" style="background:#d1fae5;color:#065f46">Hook Ready</span><div class="db-line w80"></div><div class="db-line w55"></div></div>';
 if(index===4)return '<div class="dash-anim dash-cal"><span>MON</span><span class="hot">TUE</span><span>WED</span><span class="hot">THU</span><span class="hot">SAT</span></div>';
 return '<div class="dash-anim dash-chart"><svg viewBox="0 0 300 44" role="img" aria-label="Sample store click trend"><path class="trend-line" d="M4 36 L54 29 L104 32 L154 20 L204 22 L254 12 L296 5" fill="none" stroke="#cbbaff" stroke-width="3" stroke-linecap="round"/></svg><div class="chart-meta"><span>Week 1</span><span>+38% store clicks</span><span>Week 4</span></div></div>';
}

let selected=0;
const mobile=matchMedia('(max-width:680px)');
function showFeature(index){
 selected=index;
 const [name,subtitle,title,description,rows,path,,caption]=features[index];
 const buttons=[...document.querySelectorAll('.casebutton')];
 buttons.forEach((b,i)=>b.setAttribute('aria-pressed',i===index));
 const preview=$('.preview');
 if(mobile.matches)buttons[index].after(preview);else $('.casegrid').prepend(preview);
 const cap=$('#previewCaption');
 if(cap)cap.textContent=caption;
 const paper=$('.paper');
 paper.innerHTML='<small>Offrack / '+name+' · Sample</small><h3>'+title+'</h3><p>'+description+'</p>'+dashVisual(index)+rows.map(([k,v])=>'<div class="row"><span>'+k+'</span><b>'+v+'</b></div>').join('')+'<a class="tool-link" href="dashboard.html#'+path+'">Explore '+name+' ↗</a>';
 paper.classList.remove('change');void paper.offsetWidth;paper.classList.add('change');
}
features.forEach(([name,sub,,,,,key],i)=>{
 const b=document.createElement('button');
 b.className='casebutton';
 b.innerHTML='<span class="case-title">'+icon(key)+' '+name+'</span><small>'+sub+'</small>';
 b.onclick=()=>showFeature(i);
 b.onkeydown=e=>{
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){
   e.preventDefault();
   const next=(i+(e.key==='ArrowDown'?1:-1)+features.length)%features.length;
   showFeature(next);
   $('#cases').children[next].focus();
  }
 };
 $('#cases').append(b);
});
mobile.addEventListener('change',()=>showFeature(selected));
showFeature(0);

function setupPixelHover() {
  const hero = $('.hero');
  const canvas = $('.pixels');
  const copy = $('.hero-center');
  const context = canvas.getContext('2d', {willReadFrequently: true});
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const listeners = new AbortController();
  const options = {passive: true, signal: listeners.signal};
  const radius = 15;
  const fadeTime = 520;
  const shades = [[55, 54, 60], [119, 115, 131], [212, 199, 249]];

  let bounds, width, height, background, image, pixels, palette, grain;
  let active, energy, activeCount = 0;
  let frame = 0, lastTime = 0, lastMove = 0;
  let pointerX = 0, pointerY = 0, x = 0, y = 0, momentum = 0;
  let visible = false, hovering = false, entering = false;
  let needsResize = true, needsBounds = true;
  let pressure = 0, frameBudget = 1000 / 60;

  // Precompute the original 15-cell radial falloff. Near cells push out by
  // one grid step, outer cells draw inward, then settle back as motion slows.
  const brush = [];
  for (let dy = -radius; dy <= radius; dy++) {
    for (let dx = -radius; dx <= radius; dx++) {
      const distance = Math.hypot(dx, dy);
      if (distance >= radius) continue;
      const direction = distance < 6 ? 1 : -1;
      const shiftX = direction * Math.round(dx / (distance || 1));
      const shiftY = direction * Math.round(dy / (distance || 1));
      brush.push({dx, dy, shiftX, shiftY, weight: 1 - distance / radius});
    }
  }

  function resize() {
    const size = hero.clientWidth < 600 ? 7 : 10;
    const cols = Math.ceil(hero.clientWidth / size);
    const rows = Math.ceil(hero.clientHeight / size);
    const count = cols * rows;
    if (!count) return;
    const text = [...copy.querySelectorAll('h1, p')].map(el => el.getBoundingClientRect());
    if (cols !== width || rows !== height) {
      width = canvas.width = cols;
      height = canvas.height = rows;
      active = new Uint32Array(count);
      energy = new Float32Array(count);
      grain = new Float32Array(count);
      palette = new Uint32Array(count * shades.length);
      for (let col = 0; col < width; col++) {
        const u = col / width;
        const wave = .5 + .23 * Math.sin(u * Math.PI * 2);
        const density = (.08 + .92 * (2 * u - 1) ** 2) * .65;
        for (let row = 0; row < height; row++) {
          const cell = row * width + col;
          grain[cell] = Math.abs(Math.sin(col * 12.9898 + row * 78.233) * 43758.5453) % 1;
          if (Math.random() > Math.exp(-Math.abs(row / height - wave) * 7) * density) continue;
          context.fillStyle = Math.random() < .2 ? '#343337' : '#1e1e20';
          context.fillRect(col, row, 1, 1);
        }
      }
      background = context.getImageData(0, 0, width, height);
      image = context.createImageData(width, height);
      pixels = new Uint32Array(image.data.buffer);
    }

    // Cache the three original shades composited over each cell, including
    // the soft contrast falloff behind the headline and description.
    const colors = new Uint8ClampedArray(palette.buffer);
    for (let cell = 0; cell < count; cell++) {
      const px = bounds.left + (cell % width + .5) * bounds.width / width;
      const py = bounds.top + (Math.floor(cell / width) + .5) * bounds.height / height;
      let distance = 80;
      for (const rect of text) {
        distance = Math.min(distance, Math.hypot(
          Math.max(rect.left - px, 0, px - rect.right),
          Math.max(rect.top - py, 0, py - rect.bottom)
        ));
      }
      const alpha = .28 + .72 * distance / 80;
      const base = cell * 4;
      const opaque = background.data[base + 3] === 255;
      for (let shade = 0; shade < shades.length; shade++) {
        const start = base + 4 * count * shade;
        for (let channel = 0; channel < 3; channel++) {
          const color = shades[shade][channel];
          colors[start + channel] = opaque
            ? color * alpha + background.data[base + channel] * (1 - alpha)
            : color;
        }
        colors[start + 3] = opaque ? 255 : 255 * alpha;
      }
    }
    context.putImageData(background, 0, 0);
    energy.fill(0);
    activeCount = 0;
    entering = hovering;
    needsResize = false;
  }

  function light(cell, strength) {
    if (strength <= energy[cell] || strength <= grain[cell]) return;
    if (!energy[cell]) active[activeCount++] = cell;
    energy[cell] = strength;
  }

  function stamp(cx, cy, motion) {
    for (let i = 0; i < brush.length; i++) {
      const dot = brush[i];
      const col = cx + dot.dx;
      const row = cy + dot.dy;
      if (col < 0 || col >= width || row < 0 || row >= height) continue;
      const cell = row * width + col;
      if (grain[cell] >= dot.weight) continue;
      light(cell, dot.weight * (1 - motion * .32));
      if (motion < .04) continue;
      const tx = col + dot.shiftX;
      const ty = row + dot.shiftY;
      if (tx >= 0 && tx < width && ty >= 0 && ty < height) {
        light(ty * width + tx, dot.weight * motion);
      }
    }
  }

  function schedule() {
    if (!frame && visible && !document.hidden) frame = requestAnimationFrame(paint);
  }

  function paint(now) {
    frame = 0;
    if (needsBounds || needsResize) {
      bounds = hero.getBoundingClientRect();
      needsBounds = false;
    }
    if (needsResize) resize();
    if (needsResize || !background || reduced.matches || (!hovering && !activeCount)) return;
    const elapsed = lastTime ? Math.max(0, now - lastTime) : 0;
    const dt = Math.min(elapsed || 1000 / 120, 50);
    lastTime = now;

    // Longer frames reduce only the number of intermediate trail samples.
    // The final pointer position, pixel resolution and colors stay identical.
    if (elapsed > 0) {
      // Learn the display cadence, ignoring early/duplicate frame timestamps.
      if (elapsed >= 6) frameBudget = Math.min(frameBudget, elapsed);
      const overBudget = elapsed > frameBudget * 1.45;
      pressure += (Number(overBudget) - pressure) * (1 - Math.exp(-dt / 180));
    }
    let remaining = 0;
    for (let i = 0; i < activeCount; i++) {
      const cell = active[i];
      const value = energy[cell] - elapsed / fadeTime;
      if (value > grain[cell]) {
        energy[cell] = value;
        active[remaining++] = cell;
      } else {
        energy[cell] = 0;
      }
    }
    activeCount = remaining;

    let moving = false;
    if (hovering) {
      const targetX = (pointerX - bounds.left) * width / bounds.width;
      const targetY = (pointerY - bounds.top) * height / bounds.height;
      if (entering) {
        x = targetX;
        y = targetY;
        momentum = 0;
        if (activeCount) lastMove = now;
        entering = false;
      }
      const dx = targetX - x;
      const dy = targetY - y;
      const travel = Math.hypot(dx, dy);
      const lerp = travel < .035 ? 1 : 1 - Math.exp(-dt / 12);
      const speed = Math.min(1, travel * lerp / Math.max(1, dt) * 4);
      momentum += (speed - momentum) * (1 - Math.exp(-dt / (speed > momentum ? 22 : 85)));
      if (momentum < .01) momentum = 0;
      moving = lerp < 1 || momentum > 0;
      const limit = pressure > .5 ? 3 : 8;
      const samples = Math.min(limit, Math.max(1, Math.ceil(travel * lerp / 3)));
      for (let i = 1; i <= samples; i++) {
        const t = lerp * i / samples;
        stamp(Math.floor(x + dx * t), Math.floor(y + dy * t), momentum);
      }
      x += dx * lerp;
      y += dy * lerp;
      if (moving) lastMove = now;
    }

    // Reuse the same buffer and visit only illuminated cells, including the
    // fading tail. Upload once instead of issuing hundreds of canvas draws.
    image.data.set(background.data);
    for (let i = 0; i < activeCount; i++) {
      const cell = active[i];
      const strength = energy[cell];
      const shade = strength > .7 ? 2 : strength > .42 ? 1 : 0;
      pixels[cell] = palette[shade * energy.length + cell];
    }
    context.putImageData(image, 0, 0);
    if (hovering ? moving || (lastMove && now - lastMove < fadeTime) : activeCount > 0) schedule();
    else lastTime = lastMove = 0;
  }

  function reset() {
    cancelAnimationFrame(frame);
    frame = lastTime = lastMove = activeCount = pressure = 0;
    frameBudget = 1000 / 60;
    hovering = false;
    if (background) {
      energy.fill(0);
      context.putImageData(background, 0, 0);
    }
  }

  function move(event) {
    if (reduced.matches || event.pointerType === 'touch') return;
    if (hovering && !needsBounds && pointerX === event.clientX && pointerY === event.clientY) return;
    if (!hovering) entering = true;
    hovering = true;
    pointerX = event.clientX;
    pointerY = event.clientY;
    schedule();
  }

  function leave() {
    hovering = false;
    if (activeCount) schedule();
  }

  const resizeObserver = new ResizeObserver(() => {
    needsResize = true;
    schedule();
  });
  resizeObserver.observe(hero);
  resizeObserver.observe(copy);
  const visibility = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (!visible) reset();
    else if (needsResize) schedule();
  });
  visibility.observe(hero);

  hero.addEventListener('pointermove', move, options);
  hero.addEventListener('pointerleave', leave, options);
  hero.addEventListener('pointercancel', leave, options);
  window.addEventListener('scroll', () => { needsBounds = true; }, options);
  window.addEventListener('resize', () => { needsBounds = true; }, options);
  window.addEventListener('blur', leave, options);
  reduced.addEventListener('change', () => {
    if (reduced.matches) reset();
  }, options);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) reset();
    else if (needsResize) schedule();
  }, options);
  window.addEventListener('pagehide', event => {
    reset();
    if (event.persisted) return;
    listeners.abort();
    resizeObserver.disconnect();
    visibility.disconnect();
  }, options);
}

setupPixelHover();

// Offscreen SVG animations otherwise keep scheduling layout during every
// pointer frame. Resume them just before the artwork scrolls into view.
const sceneVisibility = new IntersectionObserver(entries => {
  for (const entry of entries) entry.target.classList.toggle('in-view', entry.isIntersecting);
}, {rootMargin: '48px'});
document.querySelectorAll('#treeSvg, .mc-footer .scene-svg').forEach(scene => sceneVisibility.observe(scene));
window.addEventListener('pagehide', event => {
  if (!event.persisted) sceneVisibility.disconnect();
});

const featureLink=$('a[href="#features"]');
new IntersectionObserver(([entry])=>{if(entry.isIntersecting)featureLink.setAttribute('aria-current','location');else featureLink.removeAttribute('aria-current')}).observe($('#features'));

if('IntersectionObserver' in window && !matchMedia('(prefers-reduced-motion: reduce)').matches){
 const reveal=new IntersectionObserver(entries=>{
  entries.forEach(entry=>{if(entry.isIntersecting){entry.target.classList.add('entered');reveal.unobserve(entry.target)}});
 },{threshold:.02,rootMargin:'0px 0px -10% 0px'});
 document.querySelectorAll('.block>h2,.faq details').forEach(el=>reveal.observe(el));
}
