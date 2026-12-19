"""Dimensioned concept sheets. Dimensions nominal in mm; review before manufacture."""
from pathlib import Path
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Circle,Arc,Polygon
import cairosvg
from PIL import Image, ImageChops, ImageOps
ROOT=Path(__file__).resolve().parents[2];D=ROOT/'docs/revC';C=ROOT/'cad/revC'
for n in ['revC_isometric','revC_service']:
    cairosvg.svg2png(url=str(C/f'{n}.svg'),write_to=str(D/f'{n}.png'),background_color='white')
    path=D/f'{n}.png';im=Image.open(path).convert('RGB').rotate(180);bb=ImageChops.difference(im,Image.new('RGB',im.size,'white')).getbbox();im=ImageOps.expand(im.crop(bb),border=30,fill='white');im.save(path)
navy='#17364b';grey='#597488';teal='#157f83'
def dim(ax,a,b,offset,label,vertical=False):
    if vertical:
        ax.plot([a[0],offset],[a[1],a[1]],c=grey,lw=.65);ax.plot([b[0],offset],[b[1],b[1]],c=grey,lw=.65);ax.annotate('',(offset,b[1]),(offset,a[1]),arrowprops=dict(arrowstyle='<->',color=grey,lw=.8));ax.text(offset+7,(a[1]+b[1])/2,label,fontsize=8,rotation=90,va='center')
    else:
        ax.plot([a[0],a[0]],[a[1],offset],c=grey,lw=.65);ax.plot([b[0],b[0]],[b[1],offset],c=grey,lw=.65);ax.annotate('',(b[0],offset),(a[0],offset),arrowprops=dict(arrowstyle='<->',color=grey,lw=.8));ax.text((a[0]+b[0])/2,offset+6,label,fontsize=8,ha='center')
def box(ax,x,y,w,h,fc='none',ec=navy,lw=1):ax.add_patch(Rectangle((x,y),w,h,facecolor=fc,edgecolor=ec,lw=lw))
fig=plt.figure(figsize=(11.7,8.3));fig.patch.set_facecolor('white');fig.text(.05,.955,'RC-001  |  Assembly layout and interface control',fontsize=17,weight='bold',color=navy);fig.text(.05,.925,'Revision C  •  dimensions in mm  •  conceptual dimensions only  •  do not manufacture from this sheet',fontsize=9,color=grey)
ax=fig.add_axes([.055,.51,.89,.37]);ax.set_aspect('equal');ax.set_xlim(-500,500);ax.set_ylim(-55,415);ax.axis('off')
box(ax,-425,0,850,8,'#a4b5c0');box(ax,-400,150,800,100,'#c1ccd4');box(ax,-200,73,400,254,'#e4d6ba');box(ax,-200,150,400,100,'#c1ccd4');
for x,r,w in [(-300,50,160),(300,50,160),(-133,127,290),(133,127,290)]:
    box(ax,x-30,8,60,6,'#a4b5c0');box(ax,x-6,14,12,186-r,'#a4b5c0');
for x in [-314,-286]:box(ax,x-6,140,12,120,'none',teal)
for x in [-300,300]:box(ax,x-6,200,12,60,'none',teal)
for x in [-70,70]:box(ax,x-10,68,20,264,'none',teal)
ax.axhline(200,color=grey,lw=.65,ls='--');dim(ax,(-400,250),(400,250),375,'800 tube');dim(ax,(-200,327),(200,327),345,'400 insulated zone');dim(ax,(-300,14),(300,14),-22,'600 support centres');dim(ax,(-425,0),(425,0),-46,'850 base');dim(ax,(425,0),(400,200),465,'200 axis height',True);ax.text(-285,286,'datum collars',fontsize=8,ha='right',color=teal);ax.text(300,272,'sliding keeper',fontsize=8,ha='center',color=teal)
ax2=fig.add_axes([.055,.105,.52,.35]);ax2.set_aspect('equal');ax2.axis('off');ax2.set_xlim(-485,485);ax2.set_ylim(-230,230);box(ax2,-425,-160,850,320,'#f0f3f4');box(ax2,-400,-50,800,100,'#c1ccd4');box(ax2,-200,-127,400,254,'#e4d6ba');
for x,w in [(-300,160),(300,160),(-133,290),(133,290)]:
    box(ax2,x-30,-w/2,60,w,'none');
    for dx in [-21,21]:
        for y in [-w/2+12,w/2-12]:ax2.add_patch(Circle((x+dx,y),4.5,facecolor='white',edgecolor=navy,lw=.7))
dim(ax2,(425,-160),(425,160),455,'320',True);ax2.text(-420,186,'TOP VIEW  |  16 x Ø9 base holes',fontsize=8,color=teal)
ax3=fig.add_axes([.61,.105,.34,.35]);ax3.set_aspect('equal');ax3.axis('off');ax3.set_xlim(-180,180);ax3.set_ylim(-35,365);box(ax3,-160,0,320,8,'#a4b5c0');box(ax3,-80,8,160,6,'#a4b5c0');ax3.add_patch(Rectangle((-80,14),160,186,fc='#a4b5c0',ec=navy));ax3.add_patch(Circle((0,201),51,fc='white',ec=navy));ax3.add_patch(Circle((0,200),50,fc='#c1ccd4',ec=navy));ax3.add_patch(Circle((0,200),45,fc='white',ec=navy));ax3.add_patch(Arc((0,200),120,120,theta1=0,theta2=180,color=teal,lw=2));ax3.add_patch(Arc((0,200),104,104,theta1=0,theta2=180,color=teal,lw=1));ax3.text(0,287,'OD100 / ID90',ha='center',fontsize=8);ax3.text(0,310,'Keeper ID104 nominal',ha='center',fontsize=8,color=teal);ax3.text(0,335,'TUBE SUPPORT SECTION',ha='center',fontsize=9,weight='bold',color=navy);dim(ax3,(-80,8),(80,8),-20,'160 foot');
fig.text(.05,.045,'Datum: base underside/centreline/left tube support. Unqualified interfaces: hot clearance, clamp grip, fasteners, welds, insulation compliance and guard.',fontsize=8,color=grey);fig.savefig(D/'RC-001_layout.pdf');fig.savefig(D/'RC-001_layout.png',dpi=160);plt.close(fig)
fig=plt.figure(figsize=(11.7,8.3));fig.text(.05,.955,'RC-002  |  Common tube support and datum restraint',fontsize=17,weight='bold',color=navy);fig.text(.05,.925,'Revision C  •  nominal dimensions in mm  •  weldment/detail concept, not released',fontsize=9,color=grey)
ax=fig.add_axes([.06,.43,.45,.44]);ax.set_aspect('equal');ax.axis('off');ax.set_xlim(-110,110);ax.set_ylim(-30,245)
box(ax,-80,0,160,6,'#bdcbd4');box(ax,-80,6,160,186,'#bdcbd4');ax.add_patch(Circle((0,193),51,facecolor='white',edgecolor='none'));ax.add_patch(Arc((0,193),102,102,theta1=181.124,theta2=358.876,color=navy));ax.set_title('Front: 12 mm plate; nominal R51 cut',fontsize=10,color=navy);dim(ax,(-80,0),(80,0),-17,'160');dim(ax,(-80,6),(-80,192),-97,'186',True);ax.text(0,218,'R51 centre 1 mm above tube axis',ha='center',fontsize=8)
ax=fig.add_axes([.56,.43,.36,.44]);ax.set_aspect('equal');ax.axis('off');ax.set_xlim(-55,55);ax.set_ylim(-35,225);box(ax,-30,0,60,6,'#bdcbd4');box(ax,-6,6,12,186,'#bdcbd4');
for side in [-1,1]:ax.add_patch(Polygon([(side*6,6),(side*23,6),(side*6,54)],closed=True,fc='#e4d6ba',ec=navy))
dim(ax,(-30,0),(30,0),-18,'60');dim(ax,(-6,192),(6,192),208,'12');ax.text(0,65,'4 gussets\n6 thick, 17 x 48 legs',ha='center',fontsize=8);ax.set_title('Side: welded foot / gussets',fontsize=10,color=navy)
ax=fig.add_axes([.07,.12,.46,.26]);ax.set_aspect('equal');ax.axis('off');ax.set_xlim(-47,47);ax.set_ylim(-90,90);box(ax,-30,-80,60,160,'#bdcbd4');
for x in [-21,21]:
    for y in [-68,68]:ax.add_patch(Circle((x,y),4.5,fc='white',ec=navy))
ax.plot([-6,-6],[-80,80],ls='--',c=grey);ax.plot([6,6],[-80,80],ls='--',c=grey);ax.text(0,-20,'Ø9 x4\n42 x 136 pitch',ha='center',fontsize=8);ax.set_title('Foot hole pattern',fontsize=10,color=navy)
ax=fig.add_axes([.56,.12,.36,.26]);ax.set_xlim(-38,38);ax.set_ylim(-10,45);ax.set_aspect('equal');ax.axis('off');box(ax,-36,0,72,10,'#c1ccd4');box(ax,-20,10,12,15,'#e4d6ba');box(ax,8,10,12,15,'#e4d6ba');box(ax,-6,10,12,20,'#9eafbd');dim(ax,(-8,25),(-6,30),33,'2');dim(ax,(6,30),(8,25),33,'2');ax.text(0,-7,'Collars straddle datum plate; nominal axial gaps',ha='center',fontsize=8);ax.set_title('Fixed-side interface (schematic)',fontsize=10,color=navy,pad=9)
fig.text(.05,.045,'Proposed cold tolerances: plate profiles ±0.5 mm, base-hole location ±0.25 mm, datum gaps 2 ±0.5 mm. Final tolerance stack, weld specification and hot material suitability OPEN.',fontsize=8,color=grey);fig.savefig(D/'RC-002_support.pdf');fig.savefig(D/'RC-002_support.png',dpi=160);plt.close(fig)
