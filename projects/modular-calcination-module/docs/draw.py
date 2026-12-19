from pathlib import Path
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle
root=Path(__file__).resolve().parents[1]
fig, (ax, bx)=plt.subplots(1,2,figsize=(11,4.4),gridspec_kw={'width_ratios':[2.4,1]})
ax.add_patch(Rectangle((-425,0),850,8,facecolor='#8693a1'))
for x in [-300,300]: ax.add_patch(Rectangle((x-15,8),30,142,facecolor='#8394a5'))
for x in [-400/3,400/3]: ax.add_patch(Rectangle((x-15,8),30,65,facecolor='#8394a5'))
ax.add_patch(Rectangle((-200,73),400,254,facecolor='#9ba4ad',edgecolor='#435364'))
ax.add_patch(Rectangle((-200,75),400,250,facecolor='#e3d1b8'))
ax.add_patch(Rectangle((-400,150),800,100,facecolor='#b9c5d0',edgecolor='#455566'))
ax.add_patch(Rectangle((-400,155),800,90,facecolor='white'))
ax.plot([-425,425],[200,200],ls='--',lw=.8,color='#54616e')
def dim(a,x1,x2,y,s):
 a.annotate('',(x1,y),(x2,y),arrowprops={'arrowstyle':'<->','lw':.8}); a.text((x1+x2)/2,y+7,s,ha='center',fontsize=9)
dim(ax,-400,400,355,'800 tube'); dim(ax,-200,200,385,'400 heated envelope'); dim(ax,-300,300,-25,'600 support span'); dim(ax,-425,425,-62,'850 base')
ax.text(-300,110,'Reference\nlocation',ha='center',va='center',fontsize=8,bbox={'facecolor':'white','alpha':.8,'edgecolor':'none'}); ax.text(300,110,'Sliding\nlocation',ha='center',va='center',fontsize=8,bbox={'facecolor':'white','alpha':.8,'edgecolor':'none'})
ax.set(xlim=(-480,480),ylim=(-90,415),aspect='equal',title='A  |  Axial section (schematic)'); ax.axis('off')
for r,c in [(127,'#9ba4ad'),(125,'#e3d1b8'),(50,'#b9c5d0'),(45,'white')]: bx.add_patch(Circle((0,0),r,facecolor=c,edgecolor='#586571',lw=.6))
bx.annotate('OD 254 shell',xy=(90,90),xytext=(0,153),ha='center',arrowprops={'arrowstyle':'-','lw':.8},fontsize=9)
bx.annotate('75 insulation',xy=(85,0),xytext=(15,-160),ha='center',arrowprops={'arrowstyle':'-','lw':.8},fontsize=9)
bx.text(0,0,'ID 90\nOD 100',ha='center',va='center',fontsize=9); bx.set(xlim=(-160,160),ylim=(-180,180),aspect='equal',title='B  |  Radial section'); bx.axis('off')
fig.suptitle('MODULAR HIGH-TEMPERATURE TUBE  |  CONCEPT LAYOUT, REV A',fontsize=13,fontweight='bold'); fig.text(.5,.02,'All dimensions in mm. Cold envelope only. Not a manufacturing drawing.',ha='center',fontsize=9); fig.tight_layout(rect=[0,.06,1,.91]); fig.savefig(root/'docs'/'concept_drawing.png',dpi=180); fig.savefig(root/'docs'/'concept_drawing.svg'); plt.close(fig)
