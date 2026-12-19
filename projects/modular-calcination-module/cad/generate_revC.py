"""Independent cold-geometry DFMA concept. Not approved for manufacture or operation."""
from pathlib import Path
import json,itertools,math
import cadquery as cq
ROOT=Path(__file__).resolve().parents[1]; out=ROOT/'cad'/'revC'; out.mkdir(exist_ok=True)
P=json.loads((ROOT/'design.json').read_text()); z=200; R=50; r=125; shell=127
parts=[]
def add(n,s,mat,group,color):
    assert s.isValid() and s.Volume()>0,n
    parts.append((n,s,mat,group,color))
def box(x,y,Z,dx,dy,dz): return cq.Solid.makeBox(dx,dy,dz,cq.Vector(x-dx/2,y-dy/2,Z))
def cyl(rad,L,x=0,Z=z): return cq.Solid.makeCylinder(rad,L,cq.Vector(x-L/2,0,Z),cq.Vector(1,0,0))
def hole(s,x,y,Z,r,L): return s.cut(cq.Solid.makeCylinder(r,L,cq.Vector(x,y,Z),cq.Vector(0,0,1)))
def ring(inner,outer,L,x=0): return cyl(outer,L,x).cut(cyl(inner,L,x))
def half(s,upper): return s.intersect(box(0,0,z if upper else z-220,1000,500,220))
def gusset(x,y,side,height):
    # Welded triangular stiffener: from vertical plate edge to foot edge.
    a=x+side*6; b=x+side*23
    wire=cq.Wire.makePolygon([cq.Vector(a,y-3,14),cq.Vector(b,y-3,14),cq.Vector(a,y-3,14+height),cq.Vector(a,y-3,14)])
    return cq.Solid.extrudeLinear(wire,[],cq.Vector(0,6,0))
def cradle(x,rad,width,group):
    # bottom tangent at cold geometry, 1 mm extra radial radius.
    plate=box(x,0,14,12,width,z-14).cut(cyl(rad+1,14,x,z+1))
    foot=box(x,0,8,60,width,6)
    for dx in [-21,21]:
        for y in [-(width/2-12),width/2-12]: foot=hole(foot,x+dx,y,7,4.5,9)
    yloc=width/2-23
    gs=[gusset(x,y,side,48 if rad==50 else 30) for y in [-yloc,yloc] for side in [-1,1]]
    if rad==50:
        for y in [-64,64]: plate=hole(plate,x,y,185,2.5,16) # pilot only; thread unspecified until review
    add(group+'_plate',plate,'steel','supports','#71879b'); add(group+'_foot',foot,'steel','supports','#71879b')
    for i,g in enumerate(gs,1):add(group+f'_gusset_{i}',g,'steel','supports','#8499a8')
def cap(x):
    s=half(ring(52,60,12,x),True)
    for side in [-1,1]:
        s=s.fuse(box(x,side*64,z,12,16,8)) # touches ring at split plane; ears overlap ring 4 mm
        s=hole(s,x,side*64,z-1,3.3,10)
    return s
# For split bands, ears extend from below OD with a positive-volume union, gap at split plane 0.4 mm.
def split_band(x,inner,outer,L,ybolt,group,mat):
    for upper in [True,False]:
        s=half(ring(inner,outer,L,x),upper)
        # ears are 8mm thick, start 2mm inside band radius; clip to split plane, drill through.
        for side in [-1,1]:
            lo=outer-4; hi=ybolt+8
            s=s.fuse(box(x,side*(lo+hi)/2,z if upper else z-8,L,hi-lo,8))
            s=hole(s,x,side*ybolt,z-9,3.3,18)
        # remove 0.2 mm split face clearance, for clamp interface review (no preload claim)
        s=s.cut(box(x,0,z-.2,L+2,2*(ybolt+10),.4))
        add(group+('_top' if upper else '_bottom'),s,mat,'retention','#b2a292')
# base and tube
add('tube_800_OD100_ID90',ring(45,50,800),'FeCrAl candidate','thermal_core','#b5bfc9')
base=box(0,0,0,850,320,8)
for x,w in [(-300,160),(300,160),(-133,290),(133,290)]:
    for dx in [-21,21]:
        for y in [-(w/2-12),w/2-12]: base=hole(base,x+dx,y,-1,4.5,10)
add('base_drilled',base,'steel','base','#566b7b')
for x,group in [(-300,'reference'),(300,'slide')]:
    cradle(x,50,160,group);add(group+'_keeper',cap(x),'steel','retention','#9baeba')
for x,group in [(-133,'housing_A'),(133,'housing_B')]: cradle(x,127,290,group)
for x,group in [(-314,'datum_collar_L'),(-286,'datum_collar_R')]: split_band(x,50,60,12,66,group,'alloy TBD')
for i,upper in enumerate([True,False],1):
    add(f'insulation_half_{i}',half(ring(50,125,400),upper),'insulation','thermal_core','#d5bc91')
    add(f'shell_half_{i}',half(ring(125,127,400),upper),'steel candidate','thermal_core','#9da7b0')
for x,g in [(-70,'shell_band_A'),(70,'shell_band_B')]: split_band(x,127,132,20,139,g,'steel candidate')
asm=cq.Assembly(name='Independent_RevC_cold_concept')
for n,s,mat,group,color in parts: asm.add(s,name=n,color=cq.Color(color))
# Bounding-box rejection speeds up exact pairwise intersection checks.
def collisions(parts):
    hits=[]; checked=0
    for (n,a,*_),(m,b,*_) in itertools.combinations(parts,2):
        A=a.BoundingBox();B=b.BoundingBox()
        if min(A.xmax,B.xmax)-max(A.xmin,B.xmin)<=1e-7 or min(A.ymax,B.ymax)-max(A.ymin,B.ymin)<=1e-7 or min(A.zmax,B.zmax)-max(A.zmin,B.zmin)<=1e-7:continue
        checked+=1; v=a.intersect(b).Volume()
        if v>1e-3:hits.append([n,m,v])
    return hits,checked
hits,checked=collisions(parts); assert not hits,hits
for n,s,*_ in parts: assert len(s.Solids())==1,(n,len(s.Solids()))
asm.export(str(out/'calcination_revC.step'))
loaded=cq.importers.importStep(str(out/'calcination_revC.step')).val(); assert loaded.isValid(); assert len(loaded.Solids())==len(parts)
V=sum(s.Volume() for _,s,*_ in parts);assert abs(loaded.Volume()-V)/V<1e-6
comp=cq.Compound.makeCompound([s for _,s,*_ in parts]); cq.exporters.export(comp,str(out/'revC_isometric.svg'),opt={'width':1300,'height':760,'marginLeft':30,'marginTop':30,'showAxes':False,'projectionDir':(1,-1,.75),'showHidden':False})
# Separate exploded shell assembly view: translate top shell + insulation and band top halves upwards, keeper/collar upper pieces unchanged.
expl=[]
for n,s,*_ in parts:
    if n in ('shell_half_1','insulation_half_1'): s=s.translate(cq.Vector(0,0,90 if n.startswith('insulation') else 155))
    elif n.startswith('shell_band') and n.endswith('_top'): s=s.translate(cq.Vector(0,0,210))
    expl.append(s)
cq.exporters.export(cq.Compound.makeCompound(expl),str(out/'revC_service.svg'),opt={'width':1300,'height':800,'marginLeft':30,'marginTop':30,'showAxes':False,'projectionDir':(1,-1,.75),'showHidden':False})
# Mass compare old thick saddles against new plate weldments (only supports, not whole rig).
old=[]
for rad,w in [(50,130),(50,130),(127,280),(127,280)]:old.append(box(0,0,8,30,w,192).cut(cyl(rad,32)).Volume())
summary={'solid_count':len(parts),'valid_step':True,'positive_intersections':hits,'exact_pair_checks':checked,'bbox_mm':[loaded.BoundingBox().xlen,loaded.BoundingBox().ylen,loaded.BoundingBox().zlen],'old_support_mass_kg':sum(old)*7.85e-6,'new_support_mass_kg':sum(s.Volume()*7.85e-6 for _,s,_,g,_ in parts if g=='supports'),'parts':[{'name':n,'material':m,'group':g,'volume_mm3':s.Volume()} for n,s,m,g,c in parts],'limits':'Fastener holes only, bolts/nuts omitted. Weld beads, preload, hot contact, tolerance, wear, insulation radial compliance and plant interfaces unqualified. Service drawing is exploded for clarity; lifting and access plan not approved.'}
(out/'cad_check.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({k:v for k,v in summary.items() if k!='parts'},indent=2))
