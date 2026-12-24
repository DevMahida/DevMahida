#!/usr/bin/env python3
"""Generate self-contained SVG images from DevMahida's public GitHub profile.
Requires Python 3.10+ and Pillow. No personal access token needed.
On a failed fetch or unexpected contribution layout, existing assets stay intact.
"""
from collections import Counter
from datetime import date, timedelta
from html import escape
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
import argparse, json, math, re
from PIL import Image

USER = "DevMahida"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets"
W = 900
BG, PANEL, BORDER, TEXT, MUTED, BLUE, CYAN = "#0d1117", "#101824", "#26374b", "#e6edf3", "#9cb0c6", "#58a6ff", "#38bdf8"
LEVELS = ["#192737", "#123d65", "#1767a3", "#208de0", "#7dd3fc"]
FONT = "ui-monospace, SFMono-Regular, Consolas, Liberation Mono, monospace"
PIX = {
 "D":["11110","10001","10001","10001","10001","10001","11110"],
 "E":["11111","10000","10000","11110","10000","10000","11111"],
 "V":["10001","10001","10001","10001","10001","01010","00100"],
 "M":["10001","11011","10101","10101","10001","10001","10001"],
 "A":["01110","10001","10001","11111","10001","10001","10001"],
 "H":["10001","10001","10001","11111","10001","10001","10001"],
 "I":["11111","00100","00100","00100","00100","00100","11111"],
}
def fetch(url):
    req = Request(url, headers={"User-Agent":"DevMahida-profile-readme/1.0", "Accept":"*/*"})
    with urlopen(req, timeout=35) as response:
        return response.read()

def fetch_repos(user):
    repos = []
    page = 1
    while True:
        batch = json.loads(fetch(f"https://api.github.com/users/{user}/repos?per_page=100&page={page}"))
        if not isinstance(batch, list):
            raise ValueError("Unexpected public repository listing response")
        repos.extend(batch)
        if len(batch) < 100:
            return repos
        page += 1

class CalendarParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.cells={}; self.tips={}; self.current=None; self.parts=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=="td" and "data-date" in a and "data-level" in a:
            self.cells[a["id"]]=(date.fromisoformat(a["data-date"]),int(a["data-level"]))
        elif tag=="tool-tip" and a.get("for"):
            self.current=a["for"];self.parts=[]
    def handle_data(self, data):
        if self.current: self.parts.append(data)
    def handle_endtag(self, tag):
        if tag=="tool-tip" and self.current:
            self.tips[self.current]="".join(self.parts).strip();self.current=None

def parse_calendar(raw):
    p=CalendarParser();p.feed(raw.decode("utf-8"))
    dates={}
    for key,(day,level) in p.cells.items():
        tip=p.tips.get(key,"")
        m=re.match(r"^(No|[\d,]+) contributions? on\b",tip,re.I)
        if not m: raise ValueError(f"Missing contribution count for {day}: {tip!r}")
        n=0 if m[1].lower()=="no" else int(m[1].replace(",",""))
        if not 0<=level<=4: raise ValueError("Unexpected level")
        dates[day]=(n,level)
    if len(dates)<365: raise ValueError(f"Only {len(dates)} days found; refusing to invent missing data")
    end=max(dates)
    if abs((date.today()-end).days)>3: raise ValueError("Calendar does not end near today")
    start=end-timedelta(days=364)
    daylist=[start+timedelta(days=i) for i in range(365)]
    if any(d not in dates for d in daylist): raise ValueError("Calendar has gaps")
    return [(d,*dates[d]) for d in daylist]

def t(x,y,s,size=15,fill=TEXT, weight=400, anchor="start", extra=""):
    return f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}" {extra}>{escape(str(s))}</text>'
def box(x,y,w,h,fill=PANEL,stroke=BORDER,r=10,extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" {extra}/>'
def square(x,y,s,c,delay=0,tip=None):
    attr=f'class="light" style="animation-delay:{delay:.2f}s"'
    base=f'<rect x="{x}" y="{y}" width="{s}" height="{s}" rx="2" fill="{c}" {attr}'
    return base+'/>' if tip is None else base+'><title>'+escape(tip)+'</title></rect>'
def frame(height,title,description,parts):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" viewBox="0 0 {W} {height}" role="img" aria-labelledby="title desc">
<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>
<style>
.light {{animation: illuminate 7.5s ease-in-out infinite both;}}
.rise {{animation: reveal 7.5s ease-in-out infinite both;}}
@keyframes illuminate {{
  0%,100% {{opacity:.24;}}
  17%,59% {{opacity:1;}}
  83% {{opacity:.24;}}
}}
@keyframes reveal {{
  0%,100% {{opacity:.45;}}
  20%,72% {{opacity:1;}}
  92% {{opacity:.45;}}
}}
@media (prefers-reduced-motion: reduce) {{.light,.rise {{animation:none;opacity:1;}}}}
</style>
{box(1,1,W-2,height-2,BG,BORDER,16)}
{"".join(parts)}
</svg>'''
def header(k,title,sub):
    return [t(28,32,k,12,CYAN,700),t(28,65,title,25,TEXT,700),t(28,86,sub,12,MUTED)]
def pixel_text(s,x,y,cell):
    parts=[]; i=0
    for ch in s:
        if ch==" ": x+=4*cell;continue
        for row,line in enumerate(PIX[ch]):
            for col,bit in enumerate(line):
                if bit=="1":
                    color=CYAN if (row+col)%5==0 else BLUE
                    parts.append(square(x+col*cell,y+row*cell,cell-2,color,min(i*.007,1.3)))
                    i+=1
        x+=6*cell
    return parts
def hero(profile, avatar, year):
    a=[t(28,34,"DEV / PORTFOLIO",13,CYAN,700),t(872,34,f"GITHUB  /  {year}",12,MUTED,400,"end")]
    # Use contribution-cell geometry for the name, not a raster text image.
    a+=pixel_text("DEV MAHIDA",29,70,10)
    a+=[t(29,172,"FRONTEND DEVELOPER",23,TEXT,700),t(29,201,"React.js  ·  JavaScript  ·  Responsive UI",16,MUTED),t(29,228,"Final-year B.E. Computer Engineering  /  Surat, IN",13,MUTED),
        box(29,250,365,28,"#112b40","#285474",7),t(42,269,"●  OPEN TO ON-SITE DEV OPPORTUNITIES",13,CYAN,700)]
    # Public GitHub avatar sampled into a tile mosaic. The current avatar is an identicon.
    im=Image.open(BytesIO(avatar)).convert("RGB").resize((20,20),Image.Resampling.NEAREST)
    a += [box(658,50,211,211,"#101824",BORDER,9)]
    for row in range(20):
        for col in range(20):
            rgb=im.getpixel((col,row))
            # Map pale identicon background to navy, preserve its pattern.
            if min(rgb)>208: color="#192737"
            elif max(rgb)-min(rgb)>45 and rgb[1]>rgb[0]+20: color=BLUE if (row+col)%5 else CYAN
            else: color="#%02x%02x%02x"%rgb
            a.append(square(674+col*9,66+row*9,8,color,((row+col)%20)*.035))
    a+=[t(763,282,"@"+profile["login"],12,MUTED,700,"middle")]
    return frame(304,"Dev Mahida | Frontend developer","Animated contribution-square name and mosaic of Dev's public GitHub avatar.",a)

SKILLS=[
 ("01  FRONTEND", [("HTML5","H5","#f97316"),("CSS3","CSS","#38bdf8"),("JavaScript","JS","#f7df1e"),("React.js","RE","#61dafb"),("Next.js","NX","#dbeafe"),("Redux","RX","#a78bfa"),("Tailwind","TW","#38bdf8"),("Bootstrap","BS","#a78bfa"),("Material UI","MUI","#60a5fa")]),
 ("02  BACKEND / LEARNING",[("Node.js","ND","#86efac"),("Express","EX","#cbd5e1"),("MongoDB","MG","#4ade80"),("Mongoose","MS","#fb7185"),("REST APIs","API","#38bdf8")]),
 ("03  CORE & TOOLS",[("C","C","#60a5fa"),("C++","C++","#60a5fa"),("Git","GIT","#fb923c"),("GitHub","GH","#e2e8f0"),("Postman","PM","#fb923c"),("Vite","VT","#c084fc")])]
ICON_NAMES={"HTML5":"html5","CSS3":"css","JavaScript":"javascript","React.js":"react","Next.js":"nextdotjs","Redux":"redux","Tailwind":"tailwindcss","Bootstrap":"bootstrap","Material UI":"mui","Node.js":"nodedotjs","Express":"express","MongoDB":"mongodb","Mongoose":"mongoose","C":"c","C++":"cplusplus","Git":"git","GitHub":"github","Postman":"postman","Vite":"vite"}
def skills():
    paths=json.loads((ROOT/"scripts/icons.json").read_text(encoding="utf-8"))
    a=header("02 / TOOLKIT","Technologies","Frontend first  ·  backend in progress  ·  core programming")
    y=108
    for label,items in SKILLS:
        a.append(t(29,y+12,label,12,CYAN,700))
        for i,(name,mark,color) in enumerate(items):
            col=i%9; row=i//9; x=29+col*94; cy=y+26+row*74
            a.append(box(x,cy,88,68,PANEL,BORDER,8,extra=f'class="rise" style="animation-delay:{i*.07:.2f}s"'))
            a.append(box(x+25,cy+7,38,31,"#16283b","none",5))
            icon=paths.get(ICON_NAMES.get(name,""))
            if icon:
                a.append(f'<g transform="translate({x+32} {cy+10})" class="rise" style="animation-delay:{i*.07:.2f}s"><path d="{escape(icon,quote=True)}" fill="{color}"/></g>')
            else:
                a.append(t(x+44,cy+28,mark,13,color,700,"middle"))
            a.append(t(x+44,cy+53,name,10,TEXT,400,"middle"))
        rows=max(1,math.ceil(len(items)/9))
        y+=33+rows*74
    return frame(y+9,"Developer toolkit","Frontend, backend learning, core programming and developer tools.",a)

def project_cards():
    a=header("04 / SELECTED WORK","Projects in focus","Practical UI work, state management and backend learning")
    data=[
      ("01", "PeerInSync", "Student-alumni network", "Responsive UI and event workflows", "REACT  /  MATERIAL UI", "#38bdf8"),
      ("02", "Clinova", "Clinic appointment system", "Patient + doctor booking flows", "REDUX TOOLKIT  /  AXIOS", "#a78bfa"),
      ("03", "Book CRUD API", "Backend learning project", "REST endpoints for book records", "NODE  /  EXPRESS  /  MONGODB", "#4ade80"),
      ("04", "Portfolio", "Personal developer website", "Responsive project showcase", "HTML  /  CSS  /  JAVASCRIPT", "#fb923c")]
    for i,(num,name,line1,line2,stack,c) in enumerate(data):
        x=29+(i%2)*429;y=106+(i//2)*126
        a.append(box(x,y,413,115,PANEL,BORDER,10,extra=f'class="rise" style="animation-delay:{i*.13:.2f}s"'))
        a += [square(x+14,y+15,10,c,i*.09),t(x+34,y+25,num,12,MUTED,700),t(x+398,y+25,"PROJECT",10,MUTED,400,"end"),
              t(x+14,y+53,name,21,TEXT,700),t(x+14,y+74,line1,12,MUTED),t(x+14,y+91,line2,12,MUTED),t(x+14,y+107,stack,10,c,700)]
    return frame(361,"Selected projects","PeerInSync, Clinova, Book CRUD API and personal portfolio.",a)

def metrics(days):
    total=sum(n for _,n,_ in days); active=sum(n>0 for _,n,_ in days)
    best=run=0
    for _,n,_ in days:
        run=run+1 if n else 0; best=max(best,run)
    return total,active,best

def analytics(profile,days):
    total,active,best=metrics(days)
    a=header("05 / CONTRIBUTIONS","A year of building","GitHub contribution calendar  ·  rolling 365 days")
    cards=[(f"{total:,}","Contributions"),(str(active),"Active days"),(f"{best} days","Longest streak"),(str(profile["public_repos"]),"Public repositories")]
    for i,(num,label) in enumerate(cards):
        x=29+212*i;a+=[box(x,105,199,70),t(x+15,135,num,22,BLUE,700),t(x+15,157,label,12,MUTED)]
    first,last=days[0][0],days[-1][0]
    base=first-timedelta(days=(first.weekday()+1)%7)
    gx,gy,spacing=70,218,14
    for j,(d,n,level) in enumerate(days):
        offset=(d-base).days; week=offset//7; row=offset%7
        if d.day==1 and week<52:
            a.append(t(gx+week*spacing,208,d.strftime("%b"),10,MUTED))
        a.append(square(gx+week*spacing,gy+row*spacing,11,LEVELS[level],week*.018,f"{d.isoformat()}: {n} contribution{'s' if n!=1 else ''}"))
    for row,lbl in [(1,"Mon"),(3,"Wed"),(5,"Fri")]:a.append(t(59,gy+row*spacing+9,lbl,10,MUTED,400,"end"))
    a+=[t(29,338,f"{first.isoformat()} — {last.isoformat()}",11,MUTED),t(677,338,"Less",11,MUTED)]
    for i,c in enumerate(LEVELS):a.append(square(714+i*15,327,11,c,i*.06))
    a+=[t(794,338,"More",11,MUTED),t(29,363,"Contributions include activity beyond commits. Click the image for GitHub’s interactive history.",11,MUTED)]
    return frame(383,"365-day GitHub contribution calendar",f"{total} contributions, {active} active days, longest streak {best} days and {profile['public_repos']} public repos.",a)

def monthly(days):
    recent=days[-31:]; total=sum(n for _,n,_ in recent); maxn=max(n for _,n,_ in recent)
    a=header("06 / RECENT ACTIVITY","Last 31 days",f"{total:,} contributions  ·  daily contribution counts")
    bx,by,step,bh=58,218,26,112
    gridmax=max(maxn,1)
    for val in sorted({0,gridmax//2,gridmax}):
        frac=val/gridmax; yy=by-bh*frac;a.append(f'<line x1="48" y1="{yy:g}" x2="872" y2="{yy:g}" stroke="{BORDER}" stroke-dasharray="4 5"/>')
        a.append(t(40,yy+4,str(val),10,MUTED,400,"end"))
    for i,(d,n,level) in enumerate(recent):
        x=bx+i*step; h=max(3,bh*n/gridmax)
        a.append(f'<rect x="{x}" y="{by-h:.1f}" width="17" height="{h:.1f}" rx="3" fill="{BLUE if n else LEVELS[0]}" class="light" style="animation-delay:{i*.025:.2f}s"><title>{d.isoformat()}: {n} contribution{"s" if n!=1 else ""}</title></rect>')
        if i%5==0 or i==30:a.append(t(x+8,239,d.strftime("%d %b"),9,MUTED,400,"middle"))
    a+=[t(29,268,"Daily bars reflect the public GitHub contribution calendar, not only commits.",11,MUTED)]
    return frame(287,"Recent 31-day GitHub activity",f"{total} contributions from {recent[0][0]} through {recent[-1][0]}.",a)

def repo_stats(repos):
    counts=Counter(r["language"] for r in repos if not r.get("fork") and r.get("language"))
    a=header("07 / LANGUAGES","Repository languages","Primary language per non-fork public repository  ·  not code volume or proficiency")
    total=sum(counts.values())
    if total==0:
        a.append(t(29,125,"No primary repository languages found.",12,MUTED))
        return frame(202,"Public repository primary languages","Counts are based on GitHub's repository language field.",a)
    colors={"JavaScript":"#f7df1e","HTML":"#f97316","Python":"#60a5fa","C++":"#a78bfa","C":"#94a3b8","CSS":"#38bdf8","TypeScript":"#3178c6"}
    x=29
    for i,(name,n) in enumerate(counts.most_common()):
        width=842*n/total
        a.append(f'<rect x="{x:.2f}" y="107" width="{width:.2f}" height="20" fill="{colors.get(name,BLUE)}" class="rise" style="animation-delay:{i*.1:.2f}s"/>');x+=width
        col=i%3;row=i//3;xx=29+col*281;yy=153+row*27
        a += [square(xx,yy-10,11,colors.get(name,BLUE)),t(xx+19,yy,name,13,TEXT,700),t(xx+253,yy,f"{n} repo{'s' if n!=1 else ''}",12,MUTED,400,"end")]
    return frame(max(202,171+27*math.ceil(len(counts)/3)),"Public repository primary languages","Counts are based on GitHub's repository language field.",a)

def main():
    p=argparse.ArgumentParser();p.add_argument("--snapshot-dir",type=Path,help="Use previously downloaded public profile, avatar, calendar and repo data for repeatable rendering");args=p.parse_args()
    urls={"profile.json":f"https://api.github.com/users/{USER}","calendar.html":f"https://github.com/users/{USER}/contributions"}
    raw={name:(args.snapshot_dir/name).read_bytes() if args.snapshot_dir else fetch(url) for name,url in urls.items()}
    profile=json.loads(raw["profile.json"])
    repos=json.loads((args.snapshot_dir/"repos.json").read_bytes()) if args.snapshot_dir else fetch_repos(USER)
    if profile["login"].lower()!=USER.lower() or not isinstance(repos,list):raise ValueError("Unexpected public profile response")
    if len(repos)!=profile["public_repos"]:raise ValueError("Repository listing incomplete; unexpected repository count")
    days=parse_calendar(raw["calendar.html"])
    avatar=(args.snapshot_dir/"avatar.png").read_bytes() if args.snapshot_dir else fetch(profile["avatar_url"]+"&s=128")
    outputs={"hero.svg":hero(profile,avatar,days[-1][0].year),"skills.svg":skills(),"projects.svg":project_cards(),"activity.svg":analytics(profile,days),"monthly.svg":monthly(days),"languages.svg":repo_stats(repos)}
    OUT.mkdir(exist_ok=True)
    # All SVGs have been constructed successfully before replacing existing assets.
    for name,content in outputs.items():
        (OUT/name).write_text(content,encoding="utf-8",newline="\n")
    print("Generated",len(outputs),"SVGs. Calendar:",days[0][0],days[-1][0],"metrics:",metrics(days))
if __name__=="__main__":main()
