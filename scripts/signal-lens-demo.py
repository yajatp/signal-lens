#!/usr/bin/env python3
"""Exercise the real local web atlas and optionally record its two guided tours.

Requirements: Python, Playwright with Chromium installed; recording also needs
ffmpeg (libass/libx264) and ffprobe. No network credentials or field data.
Run: python scripts/signal-lens-demo.py --out /tmp/signal-lens-demo
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import http.server
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
W, H = 1280, 850

class StaticFileHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextlib.contextmanager
def local_site():
    handler = functools.partial(StaticFileHandler, directory=str(ROOT / "web"))
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()


def assert_true(condition, message):
    if not condition:
        raise AssertionError(message)


def open_atlas(pg, url):
    pg.goto(url + "/#inspect", wait_until="networkidle")
    pg.get_by_test_id("landmark").wait_for(timeout=10000)


def mode(pg, name):
    pg.locator(f'button[data-mode="{name}"]').click()
    pg.wait_for_function("(key) => location.hash === '#' + key", arg=name)
    pg.get_by_test_id({"inspect":"landmark","compare":"point-a","walks":"route-picker","validate":"validation-results"}[name]).wait_for(timeout=8000)


def choices(select):
    return [(o.get_attribute("value"), o.inner_text()) for o in select.locator("option").all()]


def is_selected(select, value):
    assert_true(select.input_value() == value, f"Expected selection {value}.")


def capture_page(ctx, root_url, recording):
    pg = ctx.new_page()
    errors, requests = [], set()
    pg.on("pageerror", lambda exc: errors.append(str(exc)))
    pg.on("request", lambda req: requests.add(req.url))
    pg.on("response", lambda resp: errors.append(f"HTTP {resp.status}: {resp.url}") if resp.status >= 400 else None)
    # A real product run must not request external tiles, analytics, or location.
    # Abort such a request rather than leaking a demo viewer's environment.
    def local_only(route):
        origin = urlparse(route.request.url)
        if origin.hostname and origin.hostname != "127.0.0.1":
            errors.append(f"Off-origin dependency: {origin.hostname}")
            return route.abort()
        return route.continue_()
    ctx.route("**/*", local_only)
    if recording:
        # Add ONLY a cursor cue so selections remain visible in a silent clip.
        pg.add_init_script("""document.addEventListener('DOMContentLoaded',()=>{
          const p=document.createElement('div');p.setAttribute('aria-hidden','true');
          Object.assign(p.style,{position:'fixed',display:'none',pointerEvents:'none',
            opacity:'.85',width:'16px',height:'16px',margin:'-9px 0 0 -9px',
            border:'2px solid #ddf7e0',background:'#27594ccc',borderRadius:'50%',
            boxShadow:'0 0 0 1px #233c32',zIndex:'1000'});
          document.body.append(p);document.addEventListener('mousemove',e=>{
            p.style.display='block';p.style.left=e.clientX+'px';p.style.top=e.clientY+'px';
          },{passive:true});
          });""")
    open_atlas(pg, root_url)
    return pg, errors, requests


class Story:
    def __init__(self, pg, record):
        self.pg, self.record = pg, record
        self.start = time.monotonic()
        self.cues = []

    def cue(self, line, ms=2250):
        self.cues.append((time.monotonic() - self.start, line))
        if self.record:
            self.pg.wait_for_timeout(ms)


def ass_time(seconds):
    n = max(0, int(seconds * 100))
    return f"{n//360000}:{n//6000%60:02d}:{n//100%60:02d}.{n%100:02d}"


def encode(src, dest, story, clip, tmp_path):
    """Add a caption strip BELOW the real viewport; no product screens are replaced."""
    caps = [(0, story.cues[0][1])] + story.cues[1:]
    ass = Path(tmp_path) / "caption.ass"
    lines = [f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H+80}
WrapStyle: 2
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Label,DejaVu Sans,15,&H00ABD4C0,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,1,0,1,0,0,7,26,20,0,1
Style: Caption,DejaVu Sans,24,&H00F1F6F2,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,26,20,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text""",
    f"Dialogue: 0,0:00:00.00,0:59:59.00,Label,,0,0,{H+8},,SIGNAL LENS / {clip.upper()}     •     SYNTHETIC STUDY"]
    for i,(a,line) in enumerate(caps):
        b = caps[i+1][0] if i+1 < len(caps) else 3599
        lines.append(f"Dialogue: 1,{ass_time(a)},{ass_time(b)},Caption,,0,0,{H+33},,{line}")
    ass.write_text("\n".join(lines)+"\n")
    cmd = ["ffmpeg","-nostdin","-y","-loglevel","error","-i",str(src),
           "-vf",f"pad={W}:{H+80}:0:0:color=0x162b27,subtitles=caption.ass",
           "-an","-c:v","libx264","-crf","19","-preset","veryfast","-pix_fmt","yuv420p","-movflags","+faststart",str(dest)]
    subprocess.run(cmd,check=True,cwd=tmp_path)
    info = json.loads(subprocess.check_output(["ffprobe","-v","error","-show_entries",
        "format=duration,size:stream=codec_name,width,height,pix_fmt,nb_frames","-of","json",str(dest)]))
    s = info["streams"][0]
    assert_true(s["codec_name"] == "h264" and s["width"] == W and s["height"] == H+80, "Bad video format")
    assert_true(int(s["nb_frames"]) > 100 and float(info["format"]["duration"]) > 10, "Implausibly short recording")
    # Decode the whole stream and an evenly spaced contact sheet for review.
    subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(dest),"-f","null","-"],check=True)
    duration=float(info["format"]["duration"])
    subprocess.run(["ffmpeg","-nostdin","-y","-v","error","-i",str(dest),"-vf",
        f"fps=8/{duration:.4f},scale=426:-2,tile=4x2","-frames:v","1",str(dest.with_suffix(".jpg"))],check=True)
    return info


def select_label(pg, tid, text):
    s=pg.get_by_test_id(tid)
    s.locator("option").first.wait_for(state="attached")
    value=next((v for v,label in choices(s) if text.lower() in label.lower()),None)
    assert_true(value is not None,f"Missing {text!r} in {tid}: {choices(s)}")
    s.select_option(value)
    is_selected(s,value)


def step(pg, to_index):
    # Real keyboard events run the same handlers as a visitor using the range.
    r=pg.get_by_test_id("route-step")
    r.focus()
    r.press("Home")
    for _ in range(to_index):
        r.press("ArrowRight")
    assert_true(int(r.input_value()) == int(r.get_attribute("min") or 0)+to_index, "Route keyboard index drifted")


def align(pg, loc, block="start"):
    loc.evaluate("(el,block)=>el.scrollIntoView({block,behavior:'instant'});",block)


def numeric_in_text(pg, val):
    """Allow a UI to round to 0, 1, or 2 decimals; normalize typographic minus."""
    body=pg.locator("#workspace").inner_text().replace("−","-").replace("–","-")
    return any(re.search(rf"(?<![0-9.]){re.escape(f'{val:.{p}f}')}(?![0-9.])",body) for p in (0,1,2))


def landmark_lut(atlas):
    sid={r["id"]:r for r in atlas["samples"]}
    return {x["name"]:sid[x["sample_id"]] for x in atlas["scenario"]["landmarks"]}


def paths_tour(pg, story, atlas):
    pts=landmark_lut(atlas)
    clear,blocked=pts["Open plaza"],pts["Depot shadow"]
    select_label(pg,"landmark","Open plaza")
    assert_true(numeric_in_text(pg,clear["predicted_dbm"]),"Clear model/UI mismatch")
    story.cue("Start on the open plaza. The candidate mast has a clear path.",3300)
    select_label(pg,"landmark","Depot shadow")
    assert_true(numeric_in_text(pg,blocked["predicted_dbm"]),"Blocked model/UI mismatch")
    story.cue(f"Behind the depot, {blocked['obstruction_count']} roofs interrupt the modeled path.",3400)
    mode(pg,"compare")
    select_label(pg,"point-a","Open plaza"); select_label(pg,"point-b","Depot shadow")
    delta=blocked["predicted_dbm"]-clear["predicted_dbm"]
    assert_true(numeric_in_text(pg,delta),"Compare difference missing")
    story.cue(f"The same mast, but {abs(delta):.1f} dB less modeled power at the depot.",3800)
    # Let the explanatory ledger command the screen, separate from the map.
    ledger=pg.get_by_role("heading",name="What explains the difference?")
    align(pg,ledger.locator("..").locator("..").locator(".."),"center")
    story.cue(f"Roofs account for {blocked['obstruction_penalty_db']:.0f} dB. The longer path explains the rest.",3600)
    mode(pg,"walks")
    select_label(pg,"route-picker","Depot")
    depot=next(r for r in atlas["routes"] if "depot" in r["id"])
    samples={r["id"]:r for r in atlas["samples"]}
    i=next(i for i,k in enumerate(depot["sample_ids"]) if samples[k]["obstruction_count"]>0)
    step(pg,i-1)
    align(pg,pg.get_by_test_id("route-step"),"center")
    story.cue("Follow the depot walk one stop before the first obstructed link.",3250)
    pg.get_by_role("button",name=re.compile(r"Next stop",re.I)).click()
    assert_true(numeric_in_text(pg,samples[depot["sample_ids"][i]]["predicted_dbm"]),"Selected stop estimate does not match fixture")
    story.cue("One step forward: the first roof crosses the radio path.",3250)
    select_label(pg,"route-picker","Park")
    align(pg,pg.get_by_role("heading",name="Two ways across").locator("..").locator("..").locator(".."),"center")
    park=next(r for r in atlas["routes"] if "park" in r["id"])
    ds,ps=depot["summary"],park["summary"]
    story.cue(f"Below the {ds['threshold_dbm']:.0f} dBm study cutoff: {ds['weak_m']:.0f} m on Depot, {ps['weak_m']:.0f} m on the longer park route.",4200)
    assert_true(len(atlas["routes"])>=2,"Need two routes")
    return {"clear_dbm":clear["predicted_dbm"],"blocked_dbm":blocked["predicted_dbm"],
            "delta_db":round(delta,2),"first_obstructed_route_index":i}


def evidence_tour(pg, story, rep):
    select_label(pg,"landmark","Unsurveyed")
    app_text=pg.locator("#workspace").inner_text().lower()
    assert_true(any(w in app_text for w in ("unknown","missing","unavailable","not modeled","not modelled","withheld")),"No unknown-data explanation")
    story.cue("What if the map has no evidence? An unsurveyed corner gets no power estimate.",3500)
    mode(pg,"validate")
    pane=pg.get_by_test_id("validation-results")
    pane.wait_for()
    story.cue(f"Check the method on {rep['accepted_rows']} constructed reference pairs across {rep['walk_count']} synthetic walks.",3750)
    assert_true(numeric_in_text(pg,rep["raw"]["mae_db"]) and numeric_in_text(pg,rep["corrected"]["mae_db"]),"Displayed MAEs disagree with the fixture")
    story.cue("Hold out a whole walk, fit the offset on the others, then test the held-out walk.",3700)
    rows=pg.locator("tr").filter(has_text=re.compile(r"ridge",re.I))
    if rows.count():
        align(pg,rows.first,"center")
    story.cue(f"Average absolute error falls from {rep['raw']['mae_db']:.2f} to {rep['corrected']['mae_db']:.2f} dB across those held-out points.",3550)
    ridge=next(r for r in rep["walks"] if r["walk_id"]=="ridge")
    assert_true(ridge["corrected"]["mae_db"]>ridge["raw"]["mae_db"],"Ridge counterexample no longer true")
    if rows.count():
        rows.first.locator("td").last.hover()
    story.cue(f"Ridge is the exception: its error rises from {ridge['raw']['mae_db']:.2f} to {ridge['corrected']['mae_db']:.2f} dB.",3650)
    method=pg.locator("#method")
    align(pg,method,"center")
    if not method.evaluate("n=>n.open"):
        method.locator("summary").click()
    align(pg,method,"center")
    story.cue("A method check, not carrier accuracy. Throughput is not a signal-power reading.",3600)
    return {"accepted":rep["accepted_rows"],"excluded":rep["excluded_rows"],"walk_count":rep["walk_count"],
            "raw_mae_db":rep["raw"]["mae_db"],"corrected_mae_db":rep["corrected"]["mae_db"],
            "ridge_mae_worsened":True}


def smoke(pg,atlas,rep):
    out={}
    out["paths"]=paths_tour(pg,Story(pg,False),atlas)
    mode(pg,"inspect")
    out["validation"]=evidence_tour(pg,Story(pg,False),rep)
    mode(pg,"compare")
    select_label(pg,"point-a","Open plaza");select_label(pg,"point-b","Open plaza")
    kpi=pg.locator("#workspace .kpi")
    if kpi.count():
        assert_true(re.search(r"(?<![\d.])0(?:\.0+)?\s*dB\b",kpi.first.inner_text()) is not None,"A→A did not show zero delta")
    else:
        assert_true(numeric_in_text(pg,0.0),"A→A zero missing")
    mode(pg,"inspect")
    select_label(pg,"landmark","Open plaza")
    before=pg.get_by_test_id("landmark").input_value()
    pg.locator("#mapplot").focus()
    pg.keyboard.press("ArrowRight")
    assert_true(pg.get_by_test_id("landmark").input_value()!=before,"Map keyboard did not change point")
    # Touch-sized controls remain functional and no page overflows horizontally.
    for key in ("inspect","compare","walks","validate"):
        mode(pg,key)
        assert_true(pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"),f"Page overflows viewport in {key}")
    return out


def main():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("--out",type=Path,required=True,help="Output folder (outside the source tree recommended)")
    args.add_argument("--browser",help="Chromium executable (default: Playwright-installed Chromium)")
    args.add_argument("--offline-html", type=Path, help="Also verify a packaged HTML with all network access off")
    args.add_argument("--check-only",action="store_true",help="Run checks without recording")
    args.add_argument("--system-ffmpeg",action="store_true",help="Use with --browser to record with system ffmpeg instead of Playwright's ffmpeg")
    arg=args.parse_args()
    dest=arg.out.resolve()
    dest.mkdir(parents=True,exist_ok=True)
    atlas=json.loads((ROOT/"web/data/atlas.json").read_text()); rep=json.loads((ROOT/"web/data/calibration.json").read_text())
    report={}
    with tempfile.TemporaryDirectory(prefix="sl-demo-") as tmp,local_site() as url:
        if arg.system_ffmpeg:
            assert_true(arg.browser and shutil.which("ffmpeg"),"--system-ffmpeg requires --browser and ffmpeg")
            # Read the Playwright package manifest, not any user's browser cache.
            import playwright
            manifest=Path(playwright.__file__).parent/"driver/package/browsers.json"
            revision=next(b["revision"] for b in json.loads(manifest.read_text())["browsers"] if b["name"]=="ffmpeg")
            ff=Path(tmp)/f"ffmpeg-{revision}"/"ffmpeg-linux"
            ff.parent.mkdir();ff.symlink_to(shutil.which("ffmpeg"))
            os.environ["PLAYWRIGHT_BROWSERS_PATH"]=tmp
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=arg.browser,headless=True)
            report["browser"]=f"Chromium {b.version}"
            for width,height in [(W,H),(390,844),(320,680)]:
                ctx=b.new_context(viewport={"width":width,"height":height},has_touch=width<600,reduced_motion="reduce")
                pg,errs,reqs=capture_page(ctx,url,False)
                results=smoke(pg,atlas,rep)
                if width==390:
                    # Dispatch a real touch in the district and confirm the point changes.
                    mode(pg,"inspect")
                    select_label(pg,"landmark","Open plaza")
                    pg.locator("#mapplot").scroll_into_view_if_needed()
                    coord=pg.locator("#mapplot").evaluate("""svg=>{let p=svg.createSVGPoint();p.x=24+.88*360+.42*280;p.y=278+.19*360-.43*280;
                      let q=p.matrixTransform(svg.getScreenCTM());return [q.x,q.y]}""")
                    pg.touchscreen.tap(*coord)
                    assert_true(pg.get_by_test_id("landmark").input_value()!="g-160-200","Touch map tap didn't move point")
                    pg.screenshot(path=str(dest/"mobile-390.png"))
                assert_true(not errs,errs)
                report[f"{width}x{height}"]={"fixture":results,"page_errors":errs,"fetched_files":sorted(urlparse(x).path for x in reqs)}
                ctx.close()
            if arg.offline_html:
                ctx=b.new_context(offline=True)
                pg=ctx.new_page()
                errors,net=[],[]
                pg.on("pageerror",lambda error:errors.append(str(error)))
                pg.on("request",lambda req:net.append(req.url) if urlparse(req.url).scheme in ("http","https") else None)
                pg.goto(arg.offline_html.resolve().as_uri())
                pg.get_by_test_id("landmark").wait_for()
                for key in ("compare","walks","validate","inspect"):
                    mode(pg,key)
                assert_true(not net and not errors,(net,errors))
                report["offline_file"]={"tabs":4,"network_requests":0,"page_errors":[]}
                ctx.close()
            if not arg.check_only:
                for slug,fn,src,label in (("01-reading-the-route",paths_tour,atlas,"01   READING THE ROUTE"),
                                          ("02-testing-the-estimate",evidence_tour,rep,"02   TESTING THE ESTIMATE")):
                    ctx=b.new_context(viewport={"width":W,"height":H},record_video_dir=tmp,record_video_size={"width":W,"height":H},reduced_motion="reduce")
                    started=time.monotonic()
                    pg,errs,_=capture_page(ctx,url,True); story=Story(pg,True); story.start=started
                    fn(pg,story,src); assert_true(not errs,errs)
                    ctx.close()
                    report[slug]=encode(pg.video.path(),dest/(slug+".mp4"),story,label,tmp)
            b.close()
    (dest/"browser-qa.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
