from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from pypdf import PdfWriter
from textwrap import wrap
ROOT=Path(__file__).resolve().parents[1]; D=ROOT/'docs'; R=ROOT/'results'
W,H=A4; c=canvas.Canvas(str(D/'revB_supplement.pdf'),pagesize=A4)
navy='#162d43'; teal='#147d82'; grey='#516274'
def header(n,title,subtitle):
 c.setFillColor(HexColor(navy));c.rect(0,H-108,W,108,fill=1,stroke=0);c.setFillColor(HexColor('#ffffff'));c.setFont('Helvetica',9);c.drawString(39,H-28,'INDEPENDENT ENGINEERING PORTFOLIO  /  REV B  /  12 DEC 2026');c.setFont('Helvetica-Bold',23);c.drawString(39,H-60,title);c.setFont('Helvetica',11);c.drawString(39,H-81,subtitle)
 c.setFillColor(HexColor(grey));c.setFont('Helvetica',8);c.drawString(39,27,'COMPUTATIONAL CONCEPT ONLY  /  NOT FOR CONSTRUCTION');c.drawRightString(W-39,27,f'REV B SUPPLEMENT  |  {n}/3')
def para(t,y,cols=99,sz=10.5):
 c.setFillColor(HexColor(navy));c.setFont('Helvetica',sz)
 for line in wrap(t,cols): c.drawString(39,y,line);y-=14
 return y-8
def sub(t,y):
 c.setFillColor(HexColor(teal));c.setFont('Helvetica-Bold',13);c.drawString(39,y,t);return y-20
def table(rows,y,widths):
 x=39
 for i,row in enumerate(rows):
  c.setFillColor(HexColor(navy if i==0 else '#edf3f5' if i%2 else '#ffffff'));c.rect(x,y-22,sum(widths),22,fill=1,stroke=0);c.setFillColor(HexColor('#ffffff' if i==0 else navy));c.setFont('Helvetica-Bold' if i==0 else 'Helvetica',9.5);xx=x+7
  for cell,w in zip(row,widths): c.drawString(xx,y-14,str(cell));xx+=w
  y-=22
 return y-15
def img(p,x,y,w,h):c.drawImage(str(p),x,y,width=w,height=h,preserveAspectRatio=True,anchor='c')
header(1,'Thermal model verification','Local radial FE: no additional Fusion cloud solve')
y=H-131;y=para('The Rev A shell-free comparison is reproduced using a linear radial finite-element model with nonlinear outer convection and radiation. The model uses constant effective conductivity (0.12 W/m K), a 900 C bore, 20 C ambient, h = 8 W/m2 K and emissivity 0.8. Ends are adiabatic.',y)
y=sub('Mesh refinement and analytical benchmark',y-4);y=table([['Radial elements','Element size (mm)','Outer temperature (C)','Heat loss (W)'],['8','9.375','80.5691','270.072'],['15','5.000','80.5211','269.831'],['30','2.500','80.5067','269.758'],['60','1.250','80.5031','269.740'],['120','0.625','80.5022','269.736'],['Analytical','--','80.5019','269.734']],y,[121,121,155,120]);y=para('The 60-to-120 element change is 0.00090 K; the final error against the closed-form radial solution is 0.00030 K. Energy balance residual is below 1e-6 W. This verifies the specified idealisation, not the full Fusion model.',y)
y=sub('Cooling mechanism isolation',y-4);y=table([['Condition','Outer temperature (C)','Heat loss (W)'],['Convection + radiation','80.50','269.74'],['Convection only','121.90','256.11'],['Radiation only','125.56','254.90'],['Fusion minimum (user run)','125.12','Not available']],y,[205,175,137]);img(R/'local_thermal_profiles.png',44,50,505,205);c.showPage()
header(2,'Mechanical verification','Euler-Bernoulli beam elements; ideal supports and gravity loading')
y=H-132;y=para('A reduced-order beam study checks the original analytical gravity-bending calculation and extends it to the 800 mm tube with 100 mm end overhangs. Model: uniform 140 GPa modulus at 900 C, distributed tube weight and 2 kg payload, 600 mm support span, free support rotations.',y);y=sub('Final 64-element results',y-4);y=table([['Metric','Equivalent span','Full tube'],['Peak bending stress (MPa)','0.228216','0.152144'],['Peak nodal deflection (mm)','0.00122259','0.000794681'],['Left reaction (N)','51.3673','51.3673'],['Right reaction (N)','51.3673','51.3673']],y,[237,140,140]);y=para('The equivalent span matches the closed-form beam result. The full-tube case shows a smaller bending response under its different distributed loading assumption. Both cases are stable over 8, 16, 32 and 64 elements; force balance residual is below 1e-6 N.',y);img(R/'local_beam_deflection.png',44,y-220,505,215);y-=235;y=sub('Engineering implications and limits',y);y=para('The original free-growth calculation gives 5.93 mm nominal and 10.28 mm uniform-hot sensitivity against a conceptual 15 mm allowance. Expansion restraint, sliding contact, local stresses and creep are not resolved by this beam model. The results are screening values, not an allowable stress or safety factor.',y);c.showPage()
header(3,'Evidence and closeout','User-run Fusion results and scope decision')
y=H-131;img(D/'evidence/fusion_thermal.jpg',39,y-257,517,257);y-=271;y=para('User screenshot: initial Fusion thermal study solved; minimum 398.266 K (125.12 C), maximum 1173.15 K (900 C). The reduced-order combined-cooling FE predicts 353.652 K, a difference of 44.61 K. Radiation-only is within 0.45 K of the Fusion minimum; the cause is not established.',y);y=sub('Completion record',y-2);y=table([['Deliverable','Status'],['CAD import / ten-body interference check','User evidence: passed'],['Original analytical results','Mechanical / flow reproduced by user'],['Local radial and beam FE','20 automated checks passed overall'],['Fusion correlation','Open; no further cloud solves'],['Physical validation / production design','Not undertaken']],y,[285,232]);y=para('The independent computational portfolio scope is complete. The applicant should review the assistant-generated local code and outputs before claiming personal contributions. Original Rev A report is retained as a dated baseline. This package does not establish physical safety, manufacturing readiness or Rivan employment.',y);c.save()
w=PdfWriter();w.append(str(D/'technical_report.pdf'));w.append(str(D/'revB_supplement.pdf'));w.write(str(D/'technical_report_revB.pdf'))
