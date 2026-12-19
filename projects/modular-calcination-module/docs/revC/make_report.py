from pathlib import Path
import json,math
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.platypus import Paragraph,Table,TableStyle
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.utils import ImageReader
ROOT=Path(__file__).resolve().parents[2];D=ROOT/'docs/revC';R=ROOT/'results/revC';B=ROOT/'results';S=json.loads((R/'summary.json').read_text());C=json.loads((ROOT/'cad/revC/cad_check.json').read_text());W,H=A4; M=38; CW=W-2*M
N='#183449';T='#147c80';G='#4d6676';PALE='#eaf1f4';BLACK='#192a35'
styles={k:ParagraphStyle(k,fontName='Helvetica-Bold' if k in ('h','em') else 'Helvetica',fontSize=sz,leading=ld,textColor=HexColor(col),spaceAfter=0) for k,sz,ld,col in [('p',10,13.5,BLACK),('s',8.6,11.5,G),('h',12,15,T),('em',10,13,N),('cell',9,11,BLACK),('th',9,11,'#ffffff')]}
def para(c,t,y,k='p',x=M,w=CW):
 p=Paragraph(t,styles[k]);_,h=p.wrap(w,1000);p.drawOn(c,x,y-h);return y-h-8
def table(c,rows,widths,y):
 data=[[Paragraph(str(v),styles['th' if i==0 else 'cell']) for v in row] for i,row in enumerate(rows)];t=Table(data,colWidths=widths,hAlign='LEFT');t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),HexColor(N)),('ROWBACKGROUNDS',(0,1),(-1,-1),[HexColor(PALE),HexColor('#ffffff')]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]));_,h=t.wrap(CW,1000);t.drawOn(c,M,y-h);return y-h-12
def header(c,num,total,title,sub,kind='TECHNICAL ADDENDUM'):
 c.setFillColor(HexColor(N));c.rect(0,H-104,W,104,fill=1,stroke=0);c.setFillColor(HexColor('#ffffff'));c.setFont('Helvetica',8.5);c.drawString(M,H-24,f'INDEPENDENT ENGINEERING PORTFOLIO  /  REV C  /  {kind}');c.setFont('Helvetica-Bold',22);c.drawString(M,H-55,title);c.setFont('Helvetica',10);c.drawString(M,H-78,sub);c.setFillColor(HexColor(G));c.setFont('Helvetica',8);c.drawString(M,24,'COMPUTATIONAL DESIGN STUDY  /  NOT FOR CONSTRUCTION  /  2026');c.drawRightString(W-M,24,f'{num} / {total}');return H-122
def img(c,p,y,h,w=CW,x=M):
 c.drawImage(str(p),x,y-h,width=w,height=h,preserveAspectRatio=True,anchor='c');return y-h-8
def finish(c,y):
 if y<43: raise RuntimeError(f'page content overflows: {y}')
 c.showPage()
def metrics(c,items,y):
 ww=(CW-12*(len(items)-1))/len(items)
 for i,(v,l) in enumerate(items):
  x=M+i*(ww+12);c.setFillColor(HexColor(PALE));c.roundRect(x,y-64,ww,64,5,fill=1,stroke=0);c.setFillColor(HexColor(N));c.setFont('Helvetica-Bold',21);c.drawString(x+10,y-27,v);p=Paragraph(l,styles['s']);p.wrap(ww-20,100);p.drawOn(c,x+10,y-50)
 return y-77
# Detailed addendum
c=canvas.Canvas(str(D/'Revision_C_report.pdf'),pagesize=A4);c.setTitle('Modular calcination module | Revision C engineering addendum');c.setAuthor('Independent engineering portfolio | Sri Charan Kumba')
y=header(c,1,6,'From concept to DFMA','Sri Charan Kumba  |  Revision C design review')
y=para(c,'<b>Design intent.</b> Completed computational design study covering support architecture, manufacturing trade-offs, process energy balances and reproducible virtual diagnostics for high-temperature DAC hardware. Independent portfolio; not an employer or production design.',y)
y=metrics(c,[('40','valid cold STEP solids'),('44.4%','less support-only net steel'),('32/32','automated checks passed')],y)
y=img(c,D/'revC_isometric.png',y,235);y=para(c,'Figure 1. Rev C cold CAD export, upright isometric projection. The tube and shell have independent supports; split clamps and keepers are shown, fasteners are not.',y,'s')
y=para(c,'Design decisions',y,'h');y=table(c,[['Retain','Rev C change'],['800 mm tube; 400 mm hot zone; 75 mm insulation','Replace thick saddles with 12 mm plates, 6 mm feet and 6 mm gussets.'],['600 mm tube support span','Two datum collars on one side, removable keeper on the opposite side.'],['Split shell and insulation','Add removable split bands; provide a conceptual service access route.']],[CW*.38,CW*.62],y)
y=para(c,'Scope: digital concept development, engineering calculations and verification. Detailed physical qualification is covered in the release-gate assessment on page 6.',y,'s');finish(c,y)
y=header(c,2,6,'Mechanical interfaces','Cold assembly checks and provisional expansion allowances')
y=img(c,D/'RC-001_layout.png',y,255);y=para(c,'RC-001 overview; full-size drawing and RC-002 support detail are separate files. Nominal dimensions, not released tolerances.',y,'s')
y=table(c,[['Expansion screening','900 C uniform hot','1000 C sensitivity'],['Full 800 mm free growth','10.28 mm','11.76 mm'],['20 mm budget minus 4 mm reserve','5.72 mm remaining','4.24 mm remaining'],['Keeper top clearance before tolerance','0.72 mm','0.53 mm']],[CW*.49,CW*.255,CW*.255],y)
y=para(c,'The left collars straddle a 12 mm datum plate with two nominal 2 mm gaps. The right saddle supports gravity and allows axial sliding; the keeper does not intentionally clamp. Nominal ID104 keeper clearance is small under uniform-hot growth; the 20 mm packaging budget is not a qualified stroke.',y)
y=para(c,'<b>Release blocker:</b> the insulation bore equals the cold tube OD. Compliance or revised clearance is required. Hot collision, clamp grip, local contact, creep, welds, fastener engagement, thermal bridges, guarding and end interfaces remain unresolved. Cold intersection checks do not close these items.',y,'em');finish(c,y)
y=header(c,3,6,'Manufacturing trade-off','Support-only should-cost | illustrative GBP assumptions')
y=img(c,D/'revC_service.png',y,195);y=para(c,'Figure 2. Exploded top shell/insulation and split bands. Service sequence is proposed, not a verified extraction or lifting path.',y,'s')
y=table(c,[['Batch size','Thick cradle / set','Fabricated / set','Reduction'],['1','£543.87','£524.22','3.6%'],['100','£324.71','£179.82','44.6%'],['1000','£322.72','£176.69','45.2%']],[CW*.19,CW*.28,CW*.28,CW*.25],y)
y=para(c,'Compare only four load-support locations (23.29 vs 12.95 kg net steel); common thermal/retention hardware excluded. The fabricated alternative has more piece parts and welds, so fewer kilograms does not mean simpler assembly. Shared profile families and jigged welding reduce repeated machining.',y)
y=para(c,'Assumptions: £3.50/kg stock, £55/h shop, £35/h assembly, 15% overhead. Thick route yield 65%, setup 3.5 h, processing 2.5 h/set. Fabricated route yield 85%, setup 5.5 h, cut 0.65 h + weld 0.85 h/set; both assembly 0.5 h/set. All indicative, not vendor evidence. No volume learning assumed; actual estimates require drawings, weld review and quotations.',y,'s');finish(c,y)
y=header(c,4,6,'Process heat balance','Independent CaCO3 decomposition scenario, not process design')
y=para(c,'Reaction: CaCO3 → CaO + CO2. Model uses standard reaction heat 178 kJ/mol, constant feed heat capacity 1 kJ/(kg K), 20 to 900 C temperature rise, fixed 98% purity and 90% conversion. Conversion is an input, not predicted from temperature or residence time.',y)
y=table(c,[['At 1 kg/h illustrative feed','Result'],['CO2 / CaO / residual feed','0.388 / 0.494 / 0.118 kg/h'],['Reaction / feed sensible heat','435.7 / 244.4 W'],['Radial loss (75 mm)','270.0 W'],['Limited model energy sum','950.1 W (2.45 kWh/kg CO2)'],['25 mm comparator','1217.8 W (3.14 kWh/kg CO2)'],['Hypothetical 50% sensible recovery','827.9 W (2.13 kWh/kg CO2)']],[CW*.51,CW*.49],y)
y=img(c,R/'process_energy.png',y,205);y=para(c,'The 49.8% radial-loss reduction becomes only 22.0% of this limited energy sum. This is not a plant-efficiency or heater-sizing estimate: no reaction kinetics/equilibrium, solids transport, axial/bridge losses, transient heat capacity, electrical efficiency, real gas composition or heat exchanger model.',y);finish(c,y)
y=header(c,5,6,'Virtual reliability study','Synthetic signals, diagnostic advisories and test evidence')
y=para(c,'Six virtual conditions, 30 deterministic seeds per condition. A first-order illustrative response and Gaussian measurement noise create shell probes A/B and travel signals. Five consecutive flagged samples trigger a diagnostic advisory; there is no control output. Thresholds and references are specified assumptions.',y)
y=img(c,R/'virtual_signals.png',y,268)
rows=[['Scenario','Passes','Median delay']]+[[v['scenario'].replace('_',' '),f"{v['passes']}/{v['trials']}", '—' if v['median_latency_s'] is None else f"{v['median_latency_s']:.0f} s"] for v in S['virtual_campaign']];y=table(c,rows,[CW*.48,CW*.26,CW*.26],y)
y=para(c,'All 180 defined trials passed; only 30 nominal simulations underpin the zero false-alarm result. Both wall faults share one alarm; this does not identify root cause. Real sensor calibration, combined faults, reference uncertainty, lifetime testing and independent safety controls remain open.',y,'s');finish(c,y)
y=header(c,6,6,'Verification and release gates','Digital verification and physical qualification plan')
y=table(c,[['Verification item','Result / scope'],['Rev A geometry & Fusion evidence','10 bodies; interference passed in Fusion; user-reported dimensions correct.'],['Rev B thermal FE','80.5022 C local shell-free FE; 0.00030 K from exact reference.'],['Original Fusion minimum','125.116 C; local radiation-only 125.561 C. Cause unresolved.'],['Rev B beam FE','Gravity-only stress 0.228 MPa equivalent span; not hot-contact stress.'],['Rev C STEP and numerical tests','40 valid solids, zero positive-volume cold intersections; 32 tests passed.'],['Rev C physical qualification','Not performed. See DFMA_and_validation.md for all open gates.']],[CW*.38,CW*.62],y)
y=para(c,'<b>Physical qualification plan:</b> evaluate tube/insulation compliance, keeper hot clearance, clamp slip, saddle load path and welding; inspect actual material data and quotes. Then compare approved instrumentation against measured temperatures, travel and forces in a qualified facility. No additional Fusion cloud solve was used for Rev C.',y)
y=para(c,'References and provenance',y,'h');y=para(c,'1. Rivan Industries, Mechanical Engineer (Calcination), public advert (checked 12 Dec 2026). https://rivan.com/careers/mechanical-engineer-calcination<br/>2. Kanthal APM tube material datasheet (see Rev A/B). https://www.kanthal.com/products/datasheets/material-datasheets/tube/kanthal-apm/<br/>3. <i>A low-carbon approach for lime production using self-propagating high temperature synthesis-driven limestone calcination</i>, Renewable and Sustainable Energy Reviews (2024), https://www.sciencedirect.com/science/article/pii/S1364032124009183 (reaction heat). All other rates, tolerances, scenarios and boundary conditions explicitly illustrative.',y,'s')
y=para(c,'Contribution record: Sri Charan Kumba performed the original Fusion inspection, dimensional and interference checks, thermal solve and analytical-model reproduction. ChatGPT produced the later CAD, local solver code, numerical results and documentation. See the dated Rev A/B report for baseline evidence. Physical manufacture and certification are outside the study scope.',y,'s');finish(c,y);c.save()
# concise hiring case study
c=canvas.Canvas(str(D/'Case_Study.pdf'),pagesize=A4);c.setTitle('Calcination module | Engineering portfolio case study');c.setAuthor('Sri Charan Kumba')
y=header(c,1,2,'Modular calcination module','Sri Charan Kumba  |  Mechanical design & development','CASE STUDY')
y=para(c,'<b>Challenge.</b> Reduce radial heat loss and explore scalable mechanical construction for a conceptual high-temperature tube module. Independent digital study inspired by the demands of DAC hardware development.',y)
y=metrics(c,[('49.8%','predicted radial-loss reduction'),('44.4%','support-only steel reduction'),('40','valid cold CAD solids')],y)
y=img(c,D/'revC_isometric.png',y,230);y=para(c,'Rev C CAD: fixed-side collars, sliding-side keeper, plate/gusset cradles and separately retained clamshell housing. Cold geometry verification: no positive-volume intersections.',y,'s')
y=para(c,'Engineering decisions',y,'h');y=para(c,'<b>01.</b> Increase insulation from 25 to 75 mm: radial loss falls from 538 to 270 W in the specified model. <b>02.</b> Separate tube and housing supports to avoid intentional axial restraint. Conservative full-tube expansion at 900 C is 10.28 mm. <b>03.</b> Replace thick cradles with two common profile families and fabricated plate supports.',y)
y=para(c,'Illustrative support-set should-cost: £325 to £180 at 100 units (44.6% lower under assumed material, processing and setup rates). Excludes shared hardware; not a supplier quotation or total cost. Increased weld and inspection effort is a trade-off.',y,'em');finish(c,y)
y=header(c,2,2,'Engineering judgement','Numerical verification and engineering trade-offs','CASE STUDY')
y=img(c,ROOT/'docs/evidence/fusion_thermal.jpg',y,218);y=para(c,'Fusion thermal study (run by Sri Charan Kumba): minimum 125.12 C. Local combined-cooling model predicts 80.50 C; radiation-only 125.56 C. The comparison isolates a plausible cooling-boundary explanation; its cause is not yet established.',y,'s')
y=metrics(c,[('32/32','numerical tests passed'),('180/180','synthetic trials met criteria'),('22.0%','limited process energy reduction')],y)
y=para(c,'<b>Process awareness.</b> At an illustrative 1 kg/h feed, 98% purity and 90% conversion: 0.388 kg/h CO2; 950 W modelled reaction, sensible heat and radial loss. This is not a throughput or plant performance prediction.',y)
y=para(c,'<b>Verification.</b> Radial FE mesh refinement matches the analytical shell-free model; beam FE checks gravity loading. Synthetic dual-probe and travel diagnostics flag distinct injected faults. They are not measured reliability evidence.',y)
y=para(c,'<b>Physical qualification plan.</b> Review hot keeper clearance and insulation compliance, clamp/preload and weld strength; quote fabricated supports; design safe instrumentation and qualify against physical tests. The scope is computational; physical qualification is a separate development stage.',y)
y=para(c,'Contribution record: Sri Charan Kumba performed the original Fusion checks, solve and analytical reproduction; ChatGPT produced the subsequent CAD, solver code, numerical results and reporting. Full methods and provenance are recorded in the technical report.',y,'s');finish(c,y);c.save()
