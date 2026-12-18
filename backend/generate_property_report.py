"""Example ReportLab redesign using data from the supplied property comparison PDF.
Run: pip install reportlab; python generate_property_report.py
Replace PROPERTIES and the valuation inputs with validated MLS/analysis output in production.
"""
from pathlib import Path
from statistics import median
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from xml.sax.saxutils import escape

OUT = Path(__file__).with_name('redesigned_property_comparison.pdf')
PROPERTIES = [
    dict(address='1310 Lamarville Drive',short='1310 Lamarville',year=2012,living=2543,total=3564,beds=4,baths='3',list=1499900,sold=None,dom=109),
    dict(address='1363 Dakota Drive',short='1363 Dakota',year=2016,living=2500,total=3694,beds=4,baths='3',list=1500000,sold=1450000,dom=14),
    dict(address='1375 Dakota Drive',short='1375 Dakota',year=2014,living=2620,total=3726,beds=4,baths='3 + ½',list=1525000,sold=1460000,dom=9),
    dict(address='1163 N Prescott Drive',short='1163 N Prescott',year=2015,living=3453,total=4819,beds=5,baths='4',list=1750000,sold=1700000,dom=38),
    dict(address='1351 Telfair Drive',short='1351 Telfair',year=2014,living=3999,total=5775,beds=6,baths='5',list=1850000,sold=1840000,dom=0),
]
S=PROPERTIES[0]; comps=PROPERTIES[1:]; primary=comps[:2]
estimate=1450000; low=1400000; high=1500000
avg_rate=sum(p['sold']/p['living'] for p in primary)/len(primary)
baseline=avg_rate*S['living']; med_dom=median(p['dom'] for p in comps)
# Typography: portable fallback if Lato is not installed.
font_dir=Path('/usr/share/fonts/truetype/lato')
if (font_dir/'Lato-Regular.ttf').exists():
    for n,f in [('Body','Lato-Regular.ttf'),('Bold','Lato-Bold.ttf')]: pdfmetrics.registerFont(TTFont(n,str(font_dir/f)))
    REG,BOLD='Body','Bold'
else: REG,BOLD='Helvetica','Helvetica-Bold'
pdfmetrics.registerFontFamily(REG,normal=REG,bold=BOLD,italic=REG,boldItalic=BOLD)
W,H=letter; M=42; CW=W-2*M
C=canvas.Canvas(str(OUT),pagesize=letter)
C.setTitle('Comparative Market Analysis | 1310 Lamarville Drive')
C.setAuthor('Property Comparison Report')
INK='#18343B'; TEAL='#126D69'; DEEP='#104D4D'; MUTED='#52676F'; LINE='#D9E4E3'; PALE='#EAF4F1'; LIGHT='#F4F7F7'; WHITE='#FFFFFF'; AMBER='#A75D16'; SLATE='#879EA6'

def col(v): return colors.HexColor(v)
def rect(x,y,w,h,fill,stroke=None,r=0):
    C.setFillColor(col(fill)); C.setStrokeColor(col(stroke or fill)); C.setLineWidth(.65)
    if r: C.roundRect(x,H-y-h,w,h,r,stroke=bool(stroke),fill=1)
    else: C.rect(x,H-y-h,w,h,stroke=bool(stroke),fill=1)
def line(x,y,x2,y2,stroke=LINE,width=.7):
    C.setStrokeColor(col(stroke)); C.setLineWidth(width); C.line(x,H-y,x2,H-y2)
def text(x,y,s,size=11,font=REG,fill=INK,align='left'):
    C.setFont(font,size); C.setFillColor(col(fill))
    {'left':C.drawString,'right':C.drawRightString,'center':C.drawCentredString}[align](x,H-y-size,str(s))
def para(x,y,s,w,size=11,leading=None,fill=INK,font=REG):
    style=ParagraphStyle('p',fontName=font,fontSize=size,leading=leading or size*1.42,textColor=col(fill),spaceAfter=0)
    p=Paragraph(s,style); _,h=p.wrap(w,H); p.drawOn(C,x,H-y-h); return h

def money(x): return f'${x:,.0f}'
def rate(p,key): return p[key]/p['living']
def section(y,kicker,title,sub=None):
    text(M,y,kicker,9,BOLD,TEAL); text(M,y+17,title,25,BOLD,INK)
    if sub: para(M,y+50,sub,CW,10.7,14.5,MUTED)
def header(page,section_name):
    rect(0,0,W,7,TEAL)
    text(M,23,'PROPERTY COMPARISON  /  WINDSOR PARK',9,BOLD,TEAL)
    text(W-M,23,section_name.upper(),9,BOLD,MUTED,'right')
    line(M,43,W-M,43)
def footer(page):
    line(M,744,W-M,744)
    text(M,753,'Source: supplied property comparison report (MLS-derived; dates not provided).',8,REG,MUTED)
    text(W-M,753,f'{page:02d} / 04',9,BOLD,TEAL,'right')
    text(M,766,'Comparative market analysis  |  Not a formal appraisal',8,REG,MUTED)
    C.showPage()
def kpi(x,y,w,label,value,detail):
    rect(x,y,w,82,LIGHT,LINE,7); text(x+12,y+11,label,9,BOLD,MUTED); text(x+12,y+27,value,21,BOLD,INK); para(x+12,y+55,detail,w-24,8.6,10.5,MUTED)
def table(y,cols,rows,highlight=(),rowh=35,headerh=33):
    # cols are (label, width, alignment). Text labels may have two lines.
    rect(M,y,CW,headerh,DEEP)
    x=M
    for label,w,a in cols:
        for j,l in enumerate(label.split('\n')): text(x+8 if a=='left' else x+w-8,y+6+j*11,l,9,BOLD,WHITE,a)
        x+=w
    y+=headerh
    for i,row in enumerate(rows):
        bg=PALE if i in highlight else (WHITE if i%2==0 else LIGHT)
        rect(M,y,CW,rowh,bg); line(M,y+rowh,W-M,y+rowh)
        x=M
        for j,(v,(_,w,a)) in enumerate(zip(row,cols)):
            text(x+8 if a=='left' else x+w-8,y+(rowh-10)/2-1,v,10,BOLD if j==0 or i in highlight else REG,TEAL if i in highlight else INK,a)
            x+=w
        y+=rowh
    return y

# PAGE 1 — pricing overview
header(1,'Executive summary')
text(M,61,'COMPARATIVE MARKET ANALYSIS',10,BOLD,TEAL)
text(M,83,S['address'],31,BOLD)
text(M,124,'Windsor Park at Abacoa  |  Active listing',13,REG,MUTED)
text(M,151,'4 bedrooms  /  3 full baths  /  2,543 living sq ft  /  Private pool',11,BOLD)
rect(M,181,CW,134,DEEP,r=10)
text(M+18,196,'INDICATED MARKET VALUE',10,BOLD,'#B8E1DA')
text(M+18,218,money(estimate),39,BOLD,WHITE)
text(M+20,275,'Based on two closest closed comparables',10,REG,'#DBECE9')
line(375,202,375,295,'#518181')
text(392,209,'Current asking price',10,REG,'#DBECE9')
text(392,229,money(S['list']),24,BOLD,WHITE)
text(392,269,'$49,900 above estimate',10,BOLD,'#DBECE9')
text(M,338,'Indicated value range',13,BOLD)
text(W-M,339,'Asking price: $1,499,900',10,BOLD,AMBER,'right')
# Range drawing with endpoints and two marker labels.
a,b=M+16,W-M-16; yy=390
rect(a,yy,b-a,10,PALE,r=5)
line(a,yy+5,b,yy+5,'#92C8BE',3)
mid=a+(b-a)*(estimate-low)/(high-low); ask=a+(b-a)*(S['list']-low)/(high-low)
line(mid,yy-12,mid,yy+19,TEAL,1.5)
C.setFillColor(col(TEAL)); C.circle(mid,H-(yy+5),5,fill=1,stroke=0)
line(ask,yy-13,ask,yy+15,AMBER,1.5)
text(a,yy+24,'$1.40M',11,BOLD,MUTED); text(mid,yy+24,'$1.45M',11,BOLD,TEAL,'center'); text(b,yy+24,'$1.50M',11,BOLD,MUTED,'right')
text(mid,yy-27,'Estimate',9,BOLD,TEAL,'center')
text(W-M,yy+46,'Range carried forward from original report; not a statistical interval.',8.5,REG,MUTED,'right')
kw=(CW-20)/3
kpi(M,461,kw,'ASK VS ESTIMATE','+3.44%','Relative to indicated value')
kpi(M+kw+10,461,kw,'DAYS ON MARKET','109','Closed comp median: 11.5 days')
kpi(M+2*(kw+10),461,kw,'COMPARABLE SALES','4','2 closest matches')
text(M,566,'What the evidence suggests',16,BOLD)
para(M,592,'The two closest homes in size and layout sold for $1.45M and $1.46M. The current asking price is near the top of the indicated range and the active listing has been on the market longer than each selected closed sale.',CW,11,15.5)
rect(M,662,CW,62,PALE,r=6)
text(M+12,673,'PRICING DISCUSSION',9,BOLD,TEAL)
para(M+12,690,'Review the $1.45M indication with the agent after verifying sale dates, property condition and current competition.',CW-24,10,13.2)
footer(1)

# PAGE 2 — comparable set
header(2,'Comparable properties')
section(61,'01 / PROPERTY MATCH','Which homes are most comparable?', 'The closest matches are prioritized by living area and layout; larger homes are shown as neighborhood context.')
text(M,146,'PRIMARY COMPARABLES',10,BOLD,TEAL)
for i,p in enumerate(primary):
    w=(CW-12)/2; x=M+i*(w+12); y=166
    rect(x,y,w,128,PALE,LINE,8)
    text(x+13,y+10,f'0{i+1}  /  CLOSEST MATCH',9,BOLD,TEAL)
    text(x+13,y+29,p['address'],16,BOLD)
    text(x+13,y+51,money(p['sold']),25,BOLD)
    text(x+w-13,y+60,f'${rate(p,"sold"):,.2f}/sq ft',10,BOLD,TEAL,'right')
    text(x+13,y+88,f'{p["living"]:,} sq ft  /  {p["beds"]} beds  /  {p["baths"]} baths',10,REG)
    diff=p['living']-S['living']; text(x+13,y+106,f'{abs(diff)} sq ft {"smaller" if diff<0 else "larger"} than subject',9,REG,MUTED)
text(M,314,'Property characteristics',15,BOLD)
cols=[('Property',174,'left'),('Built',49,'right'),('Living\nsq ft',75,'right'),('Total\nsq ft',75,'right'),('Beds',48,'right'),('Baths',55,'right'),('Status',52,'right')]
rows=[[p['address'],p['year'],f"{p['living']:,}",f"{p['total']:,}",p['beds'],p['baths'],'Active' if p is S else 'Closed'] for p in PROPERTIES]
table(342,cols,rows,highlight=(0,),rowh=30)
text(M,532,'Shared characteristics',14,BOLD)
para(M,554,'All five homes are in Windsor Park at Abacoa, with two stories, two garage spaces and a private pool. The subject was built in 2012; the comparables were built in 2014–2016.',CW,10.8,15)
text(M,611,'Context comparables',14,BOLD)
para(M,634,'<b>1163 N Prescott:</b> 910 sq ft larger, one additional bedroom.<br/><b>1351 Telfair:</b> 1,456 sq ft larger, two additional bedrooms; detached casita, summer kitchen and impact glass reported.',CW,10.5,15)
text(M,697,'Baths: 3 + ½ = three full bathrooms and one half bathroom (MLS 3.1).',9,REG,MUTED)
text(M,712,'Ranking is qualitative; sale recency and verified condition were not available.',9,REG,MUTED)
footer(2)

# PAGE 3 — market charts + transaction metrics
header(3,'Market analysis')
section(61,'02 / MARKET EVIDENCE','Pricing and market time','Asking and closed prices are distinguished throughout. All price-per-square-foot figures use living area.')
# Two panels with horizontal bar charts. Direct labels + scale, subject highlight.
chart_y=146; panelw=(CW-14)/2
for i,(title,desc,maxv,fn,fmt) in enumerate([
    ('Price per sq ft','Subject ask vs. comp sales',650,lambda p:rate(p,'list' if p is S else 'sold'),lambda v:f'${v:,.0f}'),
    ('Days on market','Active vs. closed listings',120,lambda p:p['dom'],lambda v:f'{v:g} d')]):
    x=M+i*(panelw+14); rect(x,chart_y,panelw,239,WHITE,LINE,7)
    text(x+12,chart_y+11,title,15,BOLD); text(x+12,chart_y+32,desc,9,REG,MUTED)
    for j,p in enumerate(PROPERTIES):
        y=chart_y+53+j*32; v=fn(p); bw=panelw-25
        text(x+12,y,p['short'],9,BOLD if p is S else REG,INK)
        text(x+panelw-12,y,fmt(v),9,BOLD,TEAL if p is S else MUTED,'right')
        rect(x+12,y+15,bw,6,LIGHT,r=3)
        if v: rect(x+12,y+15,bw*v/maxv,6,TEAL if p is S else SLATE,r=3)
    text(x+12,chart_y+217,'Teal = subject   /   Gray = closed comparables',8,REG,MUTED)
text(M,406,'Transaction comparison',15,BOLD)
cols=[('Property',132,'left'),('List price',84,'right'),('Sold price',84,'right'),('List\n$/sq ft',62,'right'),('Sold\n$/sq ft',62,'right'),('Sold /\nlist',64,'right'),('DOM',40,'right')]
rows=[[p['short'],money(p['list']),money(p['sold']) if p['sold'] else '—',f'${rate(p,"list"):,.2f}',f'${rate(p,"sold"):,.2f}' if p['sold'] else '—',f'{p["sold"]/p["list"]:.1%}' if p['sold'] else '—',p['dom']] for p in PROPERTIES]
table(432,cols,rows,highlight=(0,),rowh=29)
text(M,621,'Market observations',14,BOLD)
para(M,644,'<b>109 vs. 11.5 days:</b> the subject has been listed longer than all four closed comparables. <b>All four sold below list price:</b> sale-to-list ratios span 95.7%–99.5%. This is a small selected sample, not a neighborhood-wide market statistic.',CW,10.7,15)
text(M,711,'DOM = days on market. Active DOM is elapsed time, not final time to sale.',9,REG,MUTED)
footer(3)

# PAGE 4 — valuation method
header(4,'Valuation rationale')
section(61,'03 / VALUE CONCLUSION','How the estimate was derived','The original analysis uses the two closest closed sales as its primary pricing benchmarks.')
rect(M,144,CW,87,DEEP,r=8)
text(M+15,156,'BASELINE  /  TWO CLOSEST COMPARABLES',9,BOLD,'#B8E1DA')
text(M+15,177,f'${avg_rate:,.2f}  ×  {S["living"]:,} sq ft  =  {money(baseline)}',23,BOLD,WHITE)
text(M+15,207,'Mean closed price per living sq ft × subject living area (rounded for display)',9,REG,'#DBECE9')
text(M,249,'From baseline to indicated value',14,BOLD)
para(M,272,'The supplied report reconciles qualitative differences to an indicated value of <b>$1,450,000</b> ($570.19/sq ft). The approximately $4,000 difference from the baseline is not an independently quantified adjustment.',CW,10.7,15)
text(M,331,'Factors considered',14,BOLD)
for i,(title,items,bg) in enumerate([
    ('Potential upward support',['Dedicated office with French doors','2022 kitchen appliances and quartz counters','Google Smart Home integration','Heated saltwater pool'],PALE),
    ('Potential downward pressure',['Older construction (2012)','No corner lot or screened pool enclosure compared with 1363 Dakota','One fewer half bath and no full impact window/door package compared with 1375 Dakota'],LIGHT)]):
    x=M+i*((CW-12)/2+12); w=(CW-12)/2; y=354
    rect(x,y,w,174,bg,LINE,7); text(x+12,y+12,title,12,BOLD,TEAL if i==0 else INK)
    py=y+38
    for item in items:
        C.setFillColor(col(TEAL if i==0 else MUTED)); C.circle(x+16,H-(py+6),2,stroke=0,fill=1)
        h=para(x+24,py,escape(item),w-36,10.4,14)
        py+=h+7
text(M,551,'Recommended discussion range',14,BOLD)
text(M,576,'$1,400,000 – $1,500,000',24,BOLD,TEAL)
para(M,610,'The indicated value of $1.45M is a starting point for an agent-led pricing discussion, not a guaranteed sale price.',CW,10.5,14)
line(M,648,W-M,648)
text(M,660,'Limitations & agent verification',10,BOLD)
para(M,679,'Closing dates, MLS identifiers, concessions, photos and verified condition were not included in the supplied report. Individual feature adjustments and the value range were not statistically derived. Verify underlying listings, sale recency and current market conditions before relying on this estimate.',CW,9.5,12.8,MUTED)
footer(4)
C.save()
print(OUT)
