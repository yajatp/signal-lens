(async function(){
'use strict';
const survey=typeof Survey==='undefined'?null:Survey;
const {district,profile,routeChart,esc,f}=survey??{};
const $=s=>document.querySelector(s),work=$('#workspace'),modes=['inspect','compare','walks','validate'];
const signed=(v,k=1)=>Number.isFinite(v)?(v>0?'+':'')+f(v,k):'—';
const num=(v,k=1,u='')=>Number.isFinite(v)?f(v,k)+(u?' '+u:''):'Unknown';
const list=(rows)=>'<dl class="budget">'+rows.map(([k,v,c])=>'<div'+(c?' class="'+c+'"':'')+'><dt>'+k+'</dt><dd>'+v+'</dd></div>').join('')+'</dl>';
const cap=(title,sub,tag='')=>'<div class="panel-head"><div><h2>'+title+'</h2><small>'+sub+'</small></div>'+(tag?'<span class="tag">'+tag+'</span>':'')+'</div>';
const panel=(x,cls='',testId='')=>'<section class="card panel '+cls+'"'+(testId?' data-testid="'+testId+'"':'')+'>'+x+'</section>';
const opt=(value,label,selected)=>'<option value="'+esc(value)+'"'+(selected?' selected':'')+'>'+esc(label)+'</option>';
const control=(id,label,options)=>'<label class="control"><span>'+label+'</span><select id="'+id+'" data-testid="'+id+'">'+options+'</select></label>';
const pill=text=>'<span class="stamp">'+esc(text)+'</span>';
const s={mode:modes.includes(location.hash.slice(1))?location.hash.slice(1):'inspect',field:true,target:'b',step:0};
const read=async(name,retry=false)=>{const embedded=document.getElementById(name+'-data');if(embedded)return JSON.parse(embedded.textContent);const res=await fetch('data/'+name+'.json',{cache:retry?'reload':'default'});if(!res.ok)throw Error('Missing '+name+' dataset');return res.json();};
try {
if(!survey)throw Error('Missing atlas diagrams');
const atlas=await read('atlas');let report=null,reportStatus='loading';
const sc=atlas.scenario,pts=new Map(atlas.samples.map(z=>[z.id,z])),grid=atlas.samples.filter(v=>v.kind==='grid'),named=new Map(sc.landmarks.map(l=>[l.sample_id,l.name]));
s.pin=sc.landmarks[0].sample_id;s.a=s.pin;s.b=sc.landmarks[1]?.sample_id||s.a;s.route=atlas.routes[0]?.id;
const name=v=>named.get(v.id)||((v.kind==='route'?'Walk':'Grid')+' · '+Math.round(v.x_m)+' E, '+Math.round(v.y_m)+' N');
function pointSelect(id,key){const selected=s[key];return control(id,id==='landmark'?'Jump to a landmark':'Point '+key.toUpperCase(),(!named.has(selected)?opt(selected,name(pts.get(selected)),true):'')+sc.landmarks.map(z=>opt(z.sample_id,z.name,z.sample_id===selected)).join(''));}
const aroute=()=>atlas.routes.find(r=>r.id===s.route);
function current(){return s.mode==='compare'?pts.get(s[s.target]):s.mode==='walks'?pts.get(aroute().sample_ids[s.step]):pts.get(s.pin);}
function mapHtml(chosen,opts,hint){
 return '<section class="map-card"><div class="map-head"><div><h2>Meridian Ward</h2><small>Synthetic district · 40 m grid</small></div><div class="map-tools"><button id="field-toggle" class="chip" aria-pressed="'+s.field+'" title="Show or hide the modeled signal field">Signal field</button></div></div>'+district(atlas,chosen,{field:s.field,...opts})+'<div class="map-caption"><span id="map-instructions">'+hint+'</span>'+(s.field?'<span class="legend" aria-label="Modeled power scale, minus 120 to minus 50 dBm">−120 <i aria-hidden="true" class="grad"></i> <span>−50 dBm</span></span>':'<span class="legend">Signal field hidden</span>')+'</div></section>';
}
function observed(v){if(!Number.isFinite(v.predicted_dbm)){return esc(v.detail_note||'There is not enough usable information to calculate this link.');}
 const roofs=v.obstruction_ids.map(id=>sc.buildings.find(q=>q.id===id)?.name||id);const text=roofs.length?'The ray crosses below '+(roofs.length===1?'one roof':'the roofs of '+roofs.length+' buildings')+': '+roofs.map(esc).join(', ')+'.':'No modeled roof intersects this ray.';
 return text+' '+(v.terrain_penalty_db>0?'The terrain also rises above the sightline.':'No terrain penalty is applied.');
}
function power(v){return '<div class="stat-label">Modeled received power</div><div class="kpi">'+(Number.isFinite(v.predicted_dbm)?f(v.predicted_dbm)+' <small>dBm</small>':'Unknown')+'</div>';}
function sens(v){return Number.isFinite(v.sensitivity_low_dbm)?'<div class="note help">Sensitivity: <b>'+f(v.sensitivity_low_dbm)+' to '+f(v.sensitivity_high_dbm)+' dBm</b> when the distance-loss exponent and loss per roof vary. Not a confidence interval.</div>':'';}
function budget(v){return panel(cap('Link budget','Model arithmetic · one candidate')+list([['Assumed transmit EIRP',num(v.assumed_eirp_dbm,1,'dBm')],['Distance loss',num(v.distance_loss_db,1,'dB')],['Unobstructed baseline',num(v.baseline_dbm,1,'dBm')],['Subtract roof loss',num(v.obstruction_penalty_db,1,'dB')],['Subtract terrain loss',num(v.terrain_penalty_db,1,'dB')],['Modeled power',num(v.predicted_dbm,1,'dBm'),'total']]));}
function profileCard(v){return panel(cap('Along the sightline','Height above local datum (m) · sampled cross-section')+profile(v)+'<div class="profile-foot"><span><i class="key" style="background:#285c49"></i>Sightline</span><span><i class="key" style="background:#819673"></i>Terrain</span><span><i class="key" style="background:#bc814f"></i>Roof</span></div>');}
function inspect(){const v=current();return '<div class="topgrid">'+mapHtml([{v,label:'P',c:'#e4efaf'}],{},'Tap the map or use arrow keys to move the point.')+panel(cap('Point inspector','01 / Explore','Synthetic')+'<div class="controls">'+pointSelect('landmark','pin')+'</div><h3 class="point-title">'+esc(name(v))+'</h3>'+power(v)+'<p class="desc">'+observed(v)+'</p><div class="tileline">'+pill('Candidate '+(v.tower_id||'unknown'))+pill(num(v.tower_distance_m,0,'m')+' link')+'</div>'+sens(v))+'</div><div class="bottomgrid">'+profileCard(v)+budget(v)+'</div>';}
const delta=(b,a)=>Number.isFinite(b)&&Number.isFinite(a)?b-a:null;
function compare(){const a=pts.get(s.a),b=pts.get(s.b),d=delta(b.predicted_dbm,a.predicted_dbm);const rows=[['Baseline','baseline_dbm','dBm',1],['Roof loss','obstruction_penalty_db','dB',-1],['Terrain loss','terrain_penalty_db','dB',-1],['Prediction','predicted_dbm','dBm',1]];
 const table='<table class="compare-table"><caption class="sr">Modeled link budget comparing points A and B</caption><thead><tr><th scope="col">Quantity</th><th scope="col">Point A</th><th scope="col">Point B</th><th scope="col">B − A (dB)</th></tr></thead><tbody>'+rows.map(([k,field,u,sgn])=>{let diff=delta(b[field],a[field]);return '<tr><th scope="row">'+k+'</th><td>'+num(a[field],1,u)+'</td><td>'+num(b[field],1,u)+'</td><td>'+signed(diff===null?null:diff*sgn)+'</td></tr>';}).join('')+'</tbody></table>';
 return '<div class="topgrid">'+mapHtml([{v:a,label:'A',c:'#deed9d'},{v:b,label:'B',c:'#ffc189'}],{},'Map and arrow keys move point '+s.target.toUpperCase()+'.')+panel(cap('Around the corner','02 / Compare','A → B')+'<div class="controls">'+pointSelect('point-a','a')+pointSelect('point-b','b')+'</div><div class="toggle" aria-label="Map editing target">'+['a','b'].map(k=>'<button id="pick-'+k+'" data-pick="'+k+'" aria-pressed="'+(s.target===k)+'">Move '+k.toUpperCase()+'</button>').join('')+'</div><hr class="hr"><div class="stat-label">Modeled change · B minus A</div><div class="kpi">'+(d===null?'Unknown':signed(d)+' <small>dB</small>')+'</div><p class="desc">'+(d===null?'No difference can be calculated because at least one point has no estimate.':d===0?'No modeled change between these selections.':'Point B is modeled '+f(Math.abs(d))+' dB '+(d>0?'stronger':'weaker')+' than point A.')+'</p><div class="note help">A: '+esc(a.tower_id||'unavailable')+' · B: '+esc(b.tower_id||'unavailable')+'. These are candidate transmitters, not confirmed serving cells.</div>')+'</div><div class="bottomgrid">'+panel(cap('What changed from A to B?','An increase in roof or terrain loss reduces modeled power.')+'<div class="overflow">'+table+'</div><p class="help note">Baseline change + change from roofs + change from terrain = change in modeled power, before rounding.</p>','','compare-ledger')+panel(cap('Point B · '+esc(name(b)),'Cross-section at the comparison endpoint')+profile(b)+'<p class="help">'+observed(b)+'</p>')+'</div>';
}
function walks(){const r=aroute(),v=current(),n=r.sample_ids.length;const stats=atlas.routes.map(z=>'<tr><th scope="row">'+esc(z.name)+'</th><td>'+f(z.summary.length_m,0)+'</td><td>'+f(z.summary.modeled_m,0)+'</td><td>'+f(z.summary.unknown_m,0)+'</td><td>'+f(z.summary.weak_m,0)+'</td></tr>').join('');
 return '<div class="topgrid">'+mapHtml([{v,label:'P',c:'#e4efaf'}],{route:r.id},'Tap the route or use arrow keys to change interval.')+panel(cap('Walk the link','03 / Route transects','Synthetic')+'<div class="controls">'+control('route-picker','Choose a walk',atlas.routes.map(z=>opt(z.id,z.name,z.id===s.route)).join(''))+'</div><h3 class="point-title">'+esc(r.name)+'</h3>'+power(v)+'<p class="desc">'+observed(v)+'</p><label class="monolabel" for="route-step">Interval '+(s.step+1)+' of '+n+'</label><input class="range" type="range" id="route-step" data-testid="route-step" min="0" max="'+(n-1)+'" value="'+s.step+'" aria-label="Walk interval" aria-valuetext="Interval '+(s.step+1)+' of '+n+'"><div class="row"><button id="prev" class="action secondary" '+(s.step===0?'disabled':'')+'>Previous stop</button><button id="next" class="action" '+(s.step===n-1?'disabled':'')+'>Next stop</button></div>')+'</div><div class="bottomgrid">'+panel(cap('Power along the walk','dBm at interval midpoints · dashed = '+f(r.summary.threshold_dbm,0)+' dBm')+routeChart(r,pts,s.step)+'<p class="help">The vertical marker follows the selected interval. A gap means no estimate, not weak reception.</p>')+panel(cap('Two routes, same endpoints','Distances in meters · threshold '+f(r.summary.threshold_dbm,0)+' dBm')+'<div class="overflow"><table class="compare-table"><thead><tr><th>Walk</th><th>Total</th><th>Modeled</th><th>Unknown</th><th scope="col">Below threshold</th></tr></thead><tbody>'+stats+'</tbody></table></div><p class="help note">Compare distance, not just the worst point. The cutoff is illustrative, not a carrier service threshold.</p>','','route-totals')+'</div>';
}
function foldFinding(q){const bad=q.walks.filter(w=>w.corrected.mae_db>w.raw.mae_db).sort((a,b)=>(b.corrected.mae_db-b.raw.mae_db)-(a.corrected.mae_db-a.raw.mae_db))[0];if(!bad)return '';return '<p class="help note"><b>Counterexample:</b> '+esc(bad.walk_id)+' goes from '+f(bad.raw.mae_db,2)+' to '+f(bad.corrected.mae_db,2)+' dB MAE after correction.</p>';}
function validate(){if(!report)return panel('<h2 tabindex="-1" id="validation-heading">Validation notebook</h2>'+(reportStatus==='loading'?'<p class="detail" role="status">Loading the synthetic examples…</p>':'<p class="detail" role="alert">The synthetic calibration examples didn’t load. The map, comparisons and walks still work.</p><button type="button" class="action" id="retry-calibration">Retry validation</button>'));const q=report,ex=q.example;
 const rows=q.walks.map(z=>'<tr><th scope="row">'+esc(z.walk_id)+'</th><td>'+f(z.n_train,0)+'</td><td>'+f(z.n_test,0)+'</td><td>'+signed(z.offset_db)+'</td><td>'+f(z.raw.mae_db)+'</td><td>'+f(z.corrected.mae_db)+'</td></tr>').join('');
 const metric=(name,x)=>'<div class="metricbox"><div class="stat-label">'+name+' MAE</div><b>'+f(x.mae_db,2)+' <small>dB</small></b><em>Bias '+signed(x.bias_db,2)+' dB</em></div>';
 return '<div data-testid="validation-results"><div class="topgrid">'+panel('<div class="eyebrow">04 / Validation notebook</div><h2 id="validation-heading" tabindex="-1">Hold out a whole walk.</h2><p class="validation-label">Synthetic examples, not field accuracy.</p><p class="desc">Learn one offset on the other walks, then score the walk the model has not seen. The held-out walk never contributes to the offset used to score it.</p><div class="metricgrid">'+metric('Uncorrected',q.raw)+metric('Corrected',q.corrected)+'</div><p class="help"><b>'+f(q.accepted_rows,0)+' accepted pairs</b> · '+f(q.walk_count,0)+' held-out walks · '+f(q.excluded_rows,0)+' excluded rows</p>','validation')+panel(cap('One paired example','Evidence type · synthetic reference','Not field data')+(ex?'<h3 class="point-title">'+esc(ex.walk_id)+' walk</h3>'+list([['Modeled power',num(ex.predicted_dbm,1,'dBm')],['Synthetic reference',num(ex.reference_dbm,1,'dBm')],['Prediction minus reference',num(ex.predicted_dbm-ex.reference_dbm,1,'dB')]]):'')+'<p class="help note">This is a separate illustrative fixture, not a sample from the district map, a phone reading or a throughput measurement.</p>')+'</div><div class="bottomgrid">'+panel(cap('Every held-out walk','Errors and corrections in dB · train/test are paired-row counts')+'<div class="overflow"><table class="compare-table"><thead><tr><th>Walk</th><th>Train</th><th>Test</th><th>Offset</th><th>Raw MAE</th><th>Corrected</th></tr></thead><tbody>'+rows+'</tbody></table></div>')+panel(cap('Read the errors','Smaller MAE means closer predictions')+'<p class="detail"><b>MAE</b> is the average absolute prediction error. <b>Bias</b> is the average signed prediction minus reference. A positive bias is an overly optimistic prediction.</p><p class="detail note">The offset is the median reference minus prediction on training walks only. A lower pooled error can still hide a worse walk.</p>'+foldFinding(q)+'<p class="detail note">Synthetic results do not establish field accuracy.</p>')+'</div></div>';
}
const viewFns={inspect,compare,walks,validate};
function render(announce=false,restore=''){
  const active=restore||document.activeElement?.id;
  for(const btn of document.querySelectorAll('[data-mode]')){btn.disabled=false;const on=btn.dataset.mode===s.mode;btn.classList.toggle('active',on);if(on)btn.setAttribute('aria-current','page');else btn.removeAttribute('aria-current');}
  work.innerHTML=viewFns[s.mode]();work.setAttribute('aria-busy','false');
  if(active&&active!=='workspace'){const el=document.getElementById(active);if(el&&!el.disabled)el.focus({preventScroll:true});else if(active==='next'||active==='prev')document.getElementById('route-step')?.focus({preventScroll:true});}
  if(announce)$('#live').textContent=s.mode==='validate'?'Validation notebook.':(s.mode==='walks'?aroute().name+', interval '+(s.step+1):name(current()))+': '+num(current().predicted_dbm,1,'dBm');
}
async function loadReport(retry=false){
 reportStatus='loading';if(retry&&s.mode==='validate')render(false,'validation-heading');
 try{report=await read('calibration',retry);reportStatus='ready'}catch{report=null;reportStatus='missing'}
 if(s.mode==='validate')render()
}
const setMode=m=>{if(modes.includes(m)){s.mode=m;render();}};
for(const btn of document.querySelectorAll('[data-mode]'))btn.addEventListener('click',()=>{const m=btn.dataset.mode;if(location.hash!=='#'+m)location.hash=m;else setMode(m);});
window.addEventListener('hashchange',()=>{const h=location.hash.slice(1);if(h==='method')$('#method').open=true;else if(!h)setMode('inspect');else setMode(h);});
$('.method-link').addEventListener('click',()=>$('#method').open=true);
function setPoint(v){if(s.mode==='compare')s[s.target]=v.id;else if(s.mode==='walks')s.step=aroute().sample_ids.indexOf(v.id);else s.pin=v.id;render(true,'mapplot');}
work.addEventListener('change',ev=>{const e=ev.target;
 if(e.id==='landmark')s.pin=e.value;else if(e.id==='point-a'){s.a=e.value;s.target='a';}else if(e.id==='point-b'){s.b=e.value;s.target='b';}
 else if(e.id==='route-picker'){s.route=e.value;s.step=0;}else if(e.id==='route-step')s.step=Number(e.value);else return;render(true);
});
work.addEventListener('click',ev=>{
 const el=ev.target.closest('button');if(el){
 if(el.id==='retry-calibration'){void loadReport(true);return;}if(el.id==='field-toggle')s.field=!s.field;else if(el.dataset.pick)s.target=el.dataset.pick;else if(el.id==='next')s.step=Math.min(s.step+1,aroute().sample_ids.length-1);else if(el.id==='prev')s.step=Math.max(0,s.step-1);else return;render(true,el.id);return;}
 const map=ev.target.closest('#mapplot');if(!map)return;
 const pt=map.createSVGPoint();pt.x=ev.clientX;pt.y=ev.clientY;const local=pt.matrixTransform(map.getScreenCTM().inverse());
 // Invert the ground-plane projection. Selections outside the study footprint do nothing.
 const px=local.x-24,py=local.y-278,inv=-.4582,ex=(-.43*px-.42*py)/inv,ny=(-.19*px+.88*py)/inv,b=sc.bounds;
 if(ex<b.min_x_m-3||ex>b.max_x_m+3||ny<b.min_y_m-3||ny>b.max_y_m+3)return;
 const pool=s.mode==='walks'?aroute().sample_ids.map(id=>pts.get(id)):grid;
 let best=null,dist=Infinity;for(const v of pool){const d=(v.x_m-ex)**2+(v.y_m-ny)**2;if(d<dist){best=v;dist=d;}}if(best)setPoint(best);
});
work.addEventListener('keydown',ev=>{if(ev.target.id!=='mapplot'||ev.ctrlKey||ev.metaKey||ev.altKey)return;const keys={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowDown:[0,-1],ArrowUp:[0,1]};if(!keys[ev.key])return;ev.preventDefault();
 if(s.mode==='walks'){s.step=Math.max(0,Math.min(aroute().sample_ids.length-1,s.step+(ev.key==='ArrowLeft'||ev.key==='ArrowDown'?-1:1)));return render(true,'mapplot');}
 const v=current(),[dx,dy]=keys[ev.key],k=sc.grid_spacing_m,tx=v.x_m+dx*k,ty=v.y_m+dy*k;
 const nearest=grid.reduce((a,z)=>Math.hypot(z.x_m-tx,z.y_m-ty)<Math.hypot(a.x_m-tx,a.y_m-ty)?z:a,grid[0]);setPoint(nearest);
});
if(location.hash==='#method')$('#method').open=true;
render();void loadReport();
}catch(err){
 work.setAttribute('aria-busy','false');
 const localFile=location.protocol==='file:';
 work.innerHTML='<div class="empty" role="alert"><h2>The district data didn’t load</h2><p>'+(localFile?'Serve the checkout over HTTP, or use the single-file edition with built-in data.':'Reload to try again. If it still doesn’t open, check the local or hosted atlas files.')+'</p><button type="button" id="retry-atlas" class="action">Reload atlas</button></div>';
 $('#retry-atlas').addEventListener('click',()=>location.reload());
 console.error('Signal Lens atlas:',err);
}
})();
