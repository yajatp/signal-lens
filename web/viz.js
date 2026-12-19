/* Local east/north survey sheet. This diagram is an oblique projection, not a navigation map. */
const Survey = (() => {
  const esc = t => String(t ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const f=(n,p=1)=>Number.isFinite(n)?n.toFixed(p).replace('-','−'):'—';
  const p=(x,y,z=0)=>[24+.88*x+.42*y,278+.19*x-.43*y-.68*z];
  const xy=([x,y])=>x.toFixed(1)+','+y.toFixed(1);
  const points=ar=>ar.map(xy).join(' ');
  const area=(arr,a='')=>'<polygon points="'+points(arr)+'" '+a+'/>';
  const line=(arr,a='')=>'<polyline points="'+points(arr)+'" fill="none" '+a+'/>';
  const txt=(x,y,t,a='')=>'<text x="'+x+'" y="'+y+'" '+a+'>'+esc(t)+'</text>';
  function color(v){
    if(!Number.isFinite(v)) return 'url(#absent)';
    const stops=[[68,89,121],[79,120,117],[144,164,116],[219,203,112]],s=Math.min(2.999,Math.max(0,(v+120)/70*3)),i=Math.floor(s);
    return 'rgb('+stops[i].map((a,j)=>Math.round(a+(stops[i+1][j]-a)*(s-i))).join(',')+')';
  }
  function district(atlas,chosen,opts){
    const s=atlas.scenario,b=s.bounds,{min_x_m:x0,max_x_m:x1,min_y_m:y0,max_y_m:y1}=b, bounds=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]].map(([x,y])=>p(x,y)), hull=points(bounds);
    let svg='<defs><pattern id="absent" patternUnits="userSpaceOnUse" width="6" height="6"><path d="M-1 5L5 -1M1 7L7 1" stroke="#dce2c8" stroke-width="1.2"/></pattern><clipPath id="district"><polygon points="'+hull+'"/></clipPath></defs>';
    svg+=area(bounds.map(([x,y])=>[x,y+6]),'fill="#102c28" stroke="#719180"')+area(bounds,'fill="#254a40" stroke="#839f83" stroke-width="1.2"');
    svg+='<g clip-path="url(#district)">';
    if(opts.field){
      const k=s.grid_spacing_m/2;
      for(const v of atlas.samples.filter(v=>v.kind==='grid')){
        const {x_m:x,y_m:y}=v;
        svg+=area([[x-k,y-k],[x+k,y-k],[x+k,y+k],[x-k,y+k]].map(q=>p(...q)),'fill="'+color(v.predicted_dbm)+'" opacity=".78"');
      }
    }
    for(let x=x0;x<=x1;x+=s.grid_spacing_m)svg+=line([p(x,y0),p(x,y1)],'stroke="#bdcfb3" opacity=".19" stroke-width=".8"');
    for(let y=y0;y<=y1;y+=s.grid_spacing_m)svg+=line([p(x0,y),p(x1,y)],'stroke="#bdcfb3" opacity=".19" stroke-width=".8"');
    // Contours mark fractions of the known synthetic Gaussian ridge relief (not measured altitudes).
    if(s.ridge){const r=s.ridge;for(const q of [.12,.23,.38,.57,.77,.92]){const k=Math.sqrt(-Math.log(q));svg+=line(Array.from({length:81},(_,i)=>p(r.cx_m+r.x_scale_m*k*Math.cos(i*Math.PI/40),r.cy_m+r.y_scale_m*k*Math.sin(i*Math.PI/40))),'stroke="#d5ddaf" stroke-width="1.1" opacity=".53"');}}
    if(s.missing_terrain_bounds){const m=s.missing_terrain_bounds;svg+=area([[m.min_x_m,m.min_y_m],[m.max_x_m,m.min_y_m],[m.max_x_m,m.max_y_m],[m.min_x_m,m.max_y_m]].map(q=>p(...q)),'fill="url(#absent)" stroke="#c4d3b5"');}
    for(const route of atlas.routes){const active=opts.route===route.id;svg+=line(route.points.map(q=>p(...q)),'stroke="'+(active?'#f4e6ad':'#c2cbb0')+'" opacity="'+(active?'1':'.36')+'" stroke-width="'+(active?'4':'1.5')+'" stroke-linejoin="round" '+(active?'':'stroke-dasharray="5 5"'));}
    svg+='</g>';
    const ids=new Set(chosen.flatMap(q=>q.v.obstruction_ids||[]));
    const buildings=[...s.buildings].sort((a,b)=>p(...a.footprint[0])[1]-p(...b.footprint[0])[1]);
    for(const box of buildings){
      const blocked=ids.has(box.id), lo=box.footprint.map(q=>p(...q)),hi=box.footprint.map(q=>p(...q,box.height_m));
      for(let i=0;i<lo.length;i++){const j=(i+1)%lo.length;svg+=area([lo[i],lo[j],hi[j],hi[i]],'fill="'+(blocked?'#9c6242':'#435e52')+'" stroke="#233f36" stroke-width="1"');}
      svg+=area(hi,'fill="'+(blocked?'#e9a470':'#b7c2a5')+'" stroke="'+(blocked?'#ffce96':'#e0e4c7')+'" stroke-width="1.15"');
      const mid=hi.map((pt,i)=>[pt[0]*.85+hi[(i+2)%hi.length][0]*.15,pt[1]*.85+hi[(i+2)%hi.length][1]*.15]);svg+=area(mid,'fill="none" stroke="#566c5a" stroke-width=".8"');
    }
    for(const t of s.towers){
      const [x,y]=p(t.x_m,t.y_m),[a,h]=p(t.x_m,t.y_m,t.height_m);svg+=line([[x-7,y],[a,h],[x+7,y],[x-7,y],[x+3,y-10],[x-3,y-10],[x+7,y]],'stroke="#f4f0c5" stroke-width="1.7"');
      svg+='<circle cx="'+a+'" cy="'+h+'" r="3" fill="#f4f0c5"/>';svg+=txt(a-12,h-9,t.id,'text-anchor="end" fill="#f4f0c5" font-weight="700"');
    }
    for(const {v,label,c} of chosen){
      const [x,y]=p(v.x_m,v.y_m); const t=s.towers.find(z=>z.id===v.tower_id);
      if(t && Number.isFinite(v.predicted_dbm))svg+=line([p(t.x_m,t.y_m,t.height_m),[x,y]],'stroke="'+c+'" stroke-width="2" stroke-dasharray="6 4"');
      svg+='<circle class="picked" cx="'+x+'" cy="'+y+'" r="10" fill="#203f33" stroke="'+c+'" stroke-width="3"/>'+txt(x,y+4,label,'text-anchor="middle" fill="'+c+'" font-size="11" font-weight="bold"');
    }
    const scaleOrigin=[55,371];svg+=line([scaleOrigin,[scaleOrigin[0]+88,scaleOrigin[1]+19]],'stroke="#b7cfb9" stroke-width="2"');
    svg+=txt(53,401,'100 m · east','fill="#bdd5c3" font-size="12"')+txt(30,36,'FIG. 01  /  MERIDIAN','fill="#c8d7ad" font-size="13" letter-spacing="2"')+txt(30,55,'OBLIQUE FIELD SHEET','fill="#a9c1ad" font-size="10" letter-spacing="1.7"');
    return '<svg class="plot" id="mapplot" tabindex="0" role="img" aria-label="Meridian district signal map. Use arrow keys to move selection, or use the location controls." viewBox="0 0 920 430" xmlns="http://www.w3.org/2000/svg" font-family="ui-monospace,monospace" font-size="13">'+svg+'</svg>';
  }
  function profile(v) {
    const a=v.profile||[];if(!Number.isFinite(v.predicted_dbm)||a.length<2)return '<div class="notice">No usable link profile at this point. Missing data is not a clear path.</div>';
    const max=Math.max(8,...a.flatMap(q=>[q.ray_m,q.roof_m,q.ground_m]).filter(Number.isFinite)), floor=Math.min(...a.map(q=>q.ground_m).filter(Number.isFinite),0);
    const W=650,H=164,L=35,R=633,T=12,B=131,far=a.at(-1).distance_m||1, X=q=>L+(R-L)*(q.distance_m/far),Y=n=>B-(B-T)*(n-floor)/(max+2-floor);
    const pl=a.filter(q=>Number.isFinite(q.ground_m)).map(q=>[X(q),Y(q.ground_m)]),ray=a.filter(q=>Number.isFinite(q.ray_m)).map(q=>[X(q),Y(q.ray_m)]);
    let out='';
    for(let i=0;i<=3;i++){const z=floor+(max-floor)*i/3,y=Y(z);out+=line([[L,y],[R,y]],'stroke="#dadccd" stroke-dasharray="3 5"')+txt(L-5,y+3,f(z,0),'text-anchor="end" fill="#53665a"');}
    out+=area([[L,B],...pl,[R,B]],'fill="#b9c9ac"')+line(pl,'stroke="#567558" stroke-width="1.8"');
    a.forEach((q,i)=>{if(!Number.isFinite(q.roof_m)||!Number.isFinite(q.ground_m))return;const left=i?(X(a[i-1])+X(q))/2:X(q),right=i===a.length-1?X(q):(X(a[i+1])+X(q))/2;out+='<rect x="'+left+'" y="'+Y(q.roof_m)+'" width="'+(right-left)+'" height="'+Math.max(0,Y(q.ground_m)-Y(q.roof_m))+'" fill="#c88855"/>';});
    out+=line(ray,'stroke="#235d48" stroke-width="2.5" stroke-dasharray="6 3"');
    for(const [x,y] of [ray[0],ray.at(-1)].filter(Boolean))out+='<circle cx="'+x+'" cy="'+y+'" r="4" fill="#275644"/>';
    out+=txt(L,152,'Receiver  /  0 m','fill="#45594c"')+txt(R,152,'Transmitter  /  '+f(far,0)+' m','text-anchor="end" fill="#45594c"');
    return '<svg role="img" aria-label="Path profile, receiver to transmitter, with terrain, roof heights and line of sight." class="profile" viewBox="0 0 '+W+' '+H+'" font-family="monospace" font-size="12">'+out+'</svg>';
  }
  function routeChart(route,ids,step) {
    const samples=route.sample_ids.map(i=>ids.get(i)),values=samples.map(z=>z.predicted_dbm).filter(Number.isFinite);if(!values.length)return '<p>No modeled samples.</p>';
    const lo=Math.floor((Math.min(...values,route.summary.threshold_dbm)-3)/10)*10,hi=Math.ceil((Math.max(...values,route.summary.threshold_dbm)+3)/10)*10,L=37,R=625,T=12,B=103;
    const X=i=>L+i*(R-L)/Math.max(1,samples.length-1),Y=v=>T+(hi-v)*(B-T)/(hi-lo);let out='';
    for(let z=lo;z<=hi;z+=20)out+=line([[L,Y(z)],[R,Y(z)]],'stroke="#d2d7c8" stroke-dasharray="3 4"')+txt(2,Y(z)+4,f(z,0),'fill="#586456"');
    out+=line([[L,Y(route.summary.threshold_dbm)],[R,Y(route.summary.threshold_dbm)]],'stroke="#b57045" stroke-width="1.6" stroke-dasharray="7 4"');
    let path='';for(let i=0;i<samples.length;i++){let z=samples[i].predicted_dbm;if(Number.isFinite(z))path+=(i>0&&Number.isFinite(samples[i-1].predicted_dbm)?'L':'M')+xy([X(i),Y(z)]);}
    out+='<path d="'+path+'" fill="none" stroke="#285d45" stroke-width="3"/>'+line([[X(step),T],[X(step),B]],'stroke="#263e34" stroke-width="1.5"');
    if(Number.isFinite(samples[step].predicted_dbm))out+='<circle cx="'+X(step)+'" cy="'+Y(samples[step].predicted_dbm)+'" r="5" fill="#cde49a" stroke="#285d45" stroke-width="2"/>';
    out+=txt(L,127,'First interval','fill="#52675a"')+txt(R,127,'Last interval','text-anchor="end" fill="#52675a"');
    return '<svg class="chart" viewBox="0 0 650 136" role="img" aria-label="Modeled received power for successive stops. Dashed line marks the illustrative threshold." font-family="monospace" font-size="12">'+out+'</svg>';
  }
  return {district,profile,routeChart,p,esc,f};
})();
