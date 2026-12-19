"""Generate conceptual layout bodies in mm, not fabrication-ready components."""
import json,itertools
from pathlib import Path
import cadquery as cq
ROOT=Path(__file__).resolve().parents[1]; P=json.loads((ROOT/'design.json').read_text()); out=ROOT/'cad'
D=P['tube_od_mm']; d=P['tube_id_mm']; L=P['tube_length_mm']; H=P['hot_length_mm']; z=P['tube_axis_height_mm']; R=D/2; Ri=R+P['selected_insulation_mm']; Ro=Ri+P['shell_thickness_mm']; b=P['base_thickness_mm']; span=P['support_span_mm']
def cyl(r,l,x=0): return cq.Solid.makeCylinder(r,l,cq.Vector(x-l/2,0,z),cq.Vector(1,0,0))
def ring(r1,r2,l): return cyl(r2,l).cut(cyl(r1,l))
def block(x,y,z0,dx,dy,dz): return cq.Solid.makeBox(dx,dy,dz,cq.Vector(x-dx/2,y-dy/2,z0))
def saddle(x,r,w,depth):
    return block(x,0,b,w,depth,z-b).cut(cyl(r,w+2,x))
def halves(shape):
    return [shape.intersect(block(0,0,z,2*L,4*Ro,2*Ro)), shape.intersect(block(0,0,z-2*Ro,2*L,4*Ro,2*Ro))]
parts=[('01_tube',ring(d/2,R,L),'#b1bac4'),('02_base',block(0,0,0,P['base_length_mm'],P['base_width_mm'],b),'#758291'),('03_axial_reference_saddle',saddle(-span/2,R,30,130),'#778899'),('04_axial_sliding_saddle',saddle(span/2,R,30,130),'#778899')]
for i,x in enumerate([-H/3,H/3],1): parts.append((f'05_housing_saddle_{i}',saddle(x,Ro,30,280),'#778899'))
for i,shape in enumerate(halves(ring(R,Ri,H)),1): parts.append((f'06_insulation_half_{i}',shape,'#d6c1a3'))
for i,shape in enumerate(halves(ring(Ri,Ro,H)),1): parts.append((f'07_shell_half_{i}',shape,'#999fa9'))
asm=cq.Assembly(name='Concept_calcination_layout'); solids=[]
for name,shape,color in parts:
    assert shape.isValid() and shape.Volume()>0,name
    solids.append(shape); asm.add(shape,name=name,color=cq.Color(color)); cq.exporters.export(shape,str(out/f'{name}.step'))
collisions=[]
for (n,a,_),(m,c,_) in itertools.combinations(parts,2):
    overlap=a.intersect(c).Volume()
    if overlap>1e-3: collisions.append((n,m,overlap))
assert not collisions,collisions
asm.export(str(out/'calcination_layout.step'))
compound=cq.Compound.makeCompound(solids)
cq.exporters.export(compound,str(out/'calcination_layout.svg'),opt={'width':1000,'height':650,'marginLeft':20,'marginTop':20,'showAxes':False,'projectionDir':(1,-1,.65),'showHidden':False})
loaded=cq.importers.importStep(str(out/'calcination_layout.step')).val(); count=len(loaded.Solids())
assert count==len(parts),(count,len(parts)); assert loaded.isValid()
volume=sum(s.Volume() for s in solids); assert abs(loaded.Volume()-volume)/volume<1e-6
summary={'solids':count,'valid':loaded.isValid(),'pairwise_positive_volume_intersections':collisions,'total_volume_mm3':volume,'bbox_mm':[loaded.BoundingBox().xlen,loaded.BoundingBox().ylen,loaded.BoundingBox().zlen], 'parts':[{'name':n,'volume_mm3':s.Volume()} for n,s,_ in parts], 'limitations':'Cold geometry only; not a designed restraint, sliding mechanism, heater, seal, guard, fasteners or structural support qualification.'}
(out/'cad_check.json').write_text(json.dumps(summary,indent=2)+'\n'); print(json.dumps(summary,indent=2))
