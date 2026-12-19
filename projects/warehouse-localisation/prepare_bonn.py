"""Prepare a user-downloaded LILocBench ROS1 bag + official map for offline replay.
Optional dependency: rosbags. Real archive ingestion has not been run in the
restricted build environment; numerical helpers are covered by unit tests.
"""
from __future__ import annotations
import argparse, hashlib, json, urllib.request, zipfile
from collections import deque
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.ndimage import binary_erosion
from PIL import Image
import yaml
from localisation import ROOT, validate, save_npz, wrap

BASE='https://www.ipb.uni-bonn.de/html/projects/localization_benchmark/data/'
URLS={'map_office.zip':BASE+'map_office.zip','dynamics_0.bag':BASE+'bagfiles_no_cams/dynamics_0.bag','gt_poses.txt':BASE+'gt_poses_public/dynamics_0/gt_poses.txt'}

def fetch_data(directory):
    directory.mkdir(parents=True,exist_ok=True)
    for name,url in URLS.items():
        dest=directory/name
        if dest.exists(): continue
        tmp=dest.with_suffix(dest.suffix+'.part'); print('Downloading',url,flush=True)
        try:
            with urllib.request.urlopen(url,timeout=60) as src,tmp.open('wb') as dst:
                while (chunk:=src.read(1024*1024)): dst.write(chunk)
            tmp.replace(dest)
        except Exception:
            tmp.unlink(missing_ok=True);raise
    return directory

def load_map(path):
    with zipfile.ZipFile(path) as z:
        yamls=[n for n in z.namelist() if n.lower().endswith(('.yaml','.yml')) and not n.startswith('__MACOSX')]
        if len(yamls)!=1: raise ValueError(f'Expected one map YAML: {yamls}')
        meta=yaml.safe_load(z.read(yamls[0]));img=Path(yamls[0]).parent/Path(meta['image']).name
        with z.open(str(img)) as f: pixels=np.asarray(Image.open(f).convert('L'),dtype=float)
    return occupancy_points(pixels,meta)

def occupancy_points(pixels,meta):
    pixels=np.asarray(pixels,dtype=float); prob=pixels/255 if int(meta.get('negate',0)) else 1-pixels/255
    occupied=prob>float(meta.get('occupied_thresh',.65)); boundary=occupied&~binary_erosion(occupied)
    row,col=np.where(boundary); res=float(meta['resolution']); ox,oy,theta=map(float,meta['origin']);
    xy=np.c_[(col+.5)*res,(pixels.shape[0]-row-.5)*res]
    c,s=np.cos(theta),np.sin(theta); xy=xy@np.array([[c,s],[-s,c]])+[ox,oy]
    if len(xy)<30: raise ValueError('Too few occupied boundary points; inspect map thresholds')
    return xy

def T_matrix(xyz,q):
    T=np.eye(4);T[:3,:3]=Rotation.from_quat(q).as_matrix();T[:3,3]=xyz;return T

def find_transform(edges,src,dst):
    src,dst=src.strip('/'),dst.strip('/'); graph={}
    for parent,child,T in edges:
        parent,child=parent.strip('/'),child.strip('/')
        graph.setdefault(child,[]).append((parent,T));graph.setdefault(parent,[]).append((child,np.linalg.inv(T)))
    q=deque([(src,np.eye(4))]); seen={src}
    while q:
        a,T=q.popleft()
        if a==dst:return T
        for b,M in graph.get(a,[]):
            if b not in seen:seen.add(b);q.append((b,M@T))
    raise ValueError(f'No static transform {src} -> {dst}. Supply calibrated --laser-in-base x y yaw (metres/radians).')

def stamp_s(st):
    return float(st.sec)+float(st.nanosec)*1e-9

def quat(q): return [q.x,q.y,q.z,q.w]

def pose_xyyaw(p):
    return [p.position.x,p.position.y,float(Rotation.from_quat(quat(p.orientation)).as_euler('xyz')[2])]

def interpolate(poses,t):
    poses=np.asarray(poses,float); t=np.asarray(t,float)
    if not len(poses) or not np.all(np.diff(poses[:,0])>0):raise ValueError('Pose timestamps must be strictly increasing')
    if t.min()<poses[0,0] or t.max()>poses[-1,0]:raise ValueError('Pose interpolation would extrapolate')
    return np.c_[np.interp(t,poses[:,0],poses[:,1]),np.interp(t,poses[:,0],poses[:,2]),wrap(np.interp(t,poses[:,0],np.unwrap(poses[:,3])))]

def choose(conns,typ,explicit,preference):
    opts=[c for c in conns if c.msgtype.replace('/msg/','/')==typ]
    if explicit:
        opts=[c for c in opts if c.topic==explicit]
    else:
        favored=[c for c in opts if preference in c.topic.lower()]
        if len({c.topic for c in favored})==1:opts=favored
    if len({c.topic for c in opts})!=1:raise ValueError(f'Choose a {typ} topic explicitly: {[c.topic for c in opts]}')
    return opts

def prepare(directory,out,scan_topic=None,odom_topic=None,laser_in_base=None,list_topics=False,stride=3,max_frames=0):
    from rosbags.highlevel import AnyReader
    bag=directory/'dynamics_0.bag';gtfile=directory/'gt_poses.txt';mapfile=directory/'map_office.zip'
    scans=[];odom=[];edges=[];base_frames=set();scan_frames=set()
    with AnyReader([bag]) as reader:
        if list_topics:
            for c in reader.connections:print(c.topic,c.msgtype,c.msgcount)
            return
        sc=choose(reader.connections,'sensor_msgs/LaserScan',scan_topic,'front');oc=choose(reader.connections,'nav_msgs/Odometry',odom_topic,'dingo_velocity_controller')
        tf=[c for c in reader.connections if c.topic=='/tf_static']; nscan=0
        for c,ns,raw in reader.messages(connections=sc+oc+tf):
            msg=reader.deserialize(raw,c.msgtype)
            if c.topic==sc[0].topic:
                nscan+=1
                if (nscan-1)%stride:continue
                if max_frames and len(scans)>=max_frames:continue
                ranges=np.asarray(msg.ranges,float); angles=msg.angle_min+np.arange(len(ranges))*msg.angle_increment
                good=np.isfinite(ranges)&(ranges>=max(.08,msg.range_min))&(ranges<min(12.,msg.range_max))
                pts=np.c_[ranges[good]*np.cos(angles[good]),ranges[good]*np.sin(angles[good]),np.zeros(good.sum())]
                # Deterministic ray decimation for large scans; not an independent sample count.
                pts=pts[::max(1,int(np.ceil(len(pts)/250)))]; scans.append((ns*1e-9,stamp_s(msg.header.stamp),pts));scan_frames.add(msg.header.frame_id)
            elif c.topic==oc[0].topic:
                odom.append([stamp_s(msg.header.stamp),*pose_xyyaw(msg.pose.pose)]);base_frames.add(msg.child_frame_id or 'base_link')
            else:
                for tr in msg.transforms:
                    x=tr.transform.translation;edges.append((tr.header.frame_id,tr.child_frame_id,T_matrix([x.x,x.y,x.z],quat(tr.transform.rotation))))
    if len(scan_frames)!=1 or len(base_frames)!=1:raise ValueError(f'Unexpected frame IDs: scan={scan_frames}, odom child={base_frames}')
    scan_frame=next(iter(scan_frames));base_frame=next(iter(base_frames))
    if laser_in_base is None:T=find_transform(edges,scan_frame,base_frame)
    else:
        x,y,a=laser_in_base;T=T_matrix([x,y,0],Rotation.from_euler('z',a).as_quat())
    if base_frame.strip('/')!='base_link':raise ValueError('Public GT is base_link; verify odometry child frame and supply correct transform before comparing')
    rawgt=np.loadtxt(gtfile,comments='#');yaw=Rotation.from_quat(rawgt[:,4:8]).as_euler('xyz')[:,2];gt=np.c_[rawgt[:,:3],yaw]
    def unique_time(arr):
        arr=np.asarray(arr,float);arr=arr[np.argsort(arr[:,0])];return arr[np.r_[True,np.diff(arr[:,0])>0]]
    odom=unique_time(odom);gt=unique_time(gt);lo=max(odom[0,0],gt[0,0]);hi=min(odom[-1,0],gt[-1,0]); filtered=[];last=-np.inf
    for recv,stamp,pts in scans:
        if recv<=last or not lo<=recv<=hi:continue
        filtered.append((recv,stamp,(pts@T[:3,:3].T+T[:3,3])[:,:2]));last=recv
    if len(filtered)<2:raise ValueError('Insufficient overlapping scan, odometry and GT times; inspect clock domains')
    times=np.array([x[0] for x in filtered]);headers=np.array([x[1] for x in filtered]);n=len(times)
    ref=interpolate(gt,times);od=interpolate(odom,times);m=max(len(x[2]) for x in filtered);scan_xy=np.full((n,m,2),np.nan)
    for i,x in enumerate(filtered):scan_xy[i,:len(x[2])]=x[2]
    d=dict(map_xy=load_map(mapfile),scan_xy=scan_xy,t=times-times[0],stamp=headers-times[0],odom=od,reference=ref,event=np.full(n,'unlabelled'),source=np.array('LILocBench_dynamics_0_recorded'),initial=ref[0].copy());validate(d);out.parent.mkdir(exist_ok=True,parents=True);save_npz(out,d)
    meta=dict(source='LILocBench dynamics_0',scan_topic=sc[0].topic,odom_topic=oc[0].topic,base_frame=base_frame,scan_frame=scan_frame,frames=n,stride=stride,laser_to_base=T.tolist(),initial_pose_from_first_reference=True,reference_after_initialisation_used_only_for_scoring=True,age_percentiles_s=np.quantile(times-headers,[0,.5,.95,1]).tolist(),input_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (mapfile,bag,gtfile)},note='Offline interpolation to bag receipt time uses bracketing odometry samples; not a causal live implementation. If header and receipt clocks differ, verify before interpreting stale alerts.')
    out.with_suffix('.json').write_text(json.dumps(meta,indent=2));print(json.dumps(meta,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--directory',type=Path,default=ROOT/'private_data'/'bonn');p.add_argument('--download',action='store_true');p.add_argument('--list-topics',action='store_true');p.add_argument('--scan-topic');p.add_argument('--odom-topic');p.add_argument('--laser-in-base',type=float,nargs=3);p.add_argument('--stride',type=int,default=3);p.add_argument('--max-frames',type=int,default=0);p.add_argument('--output',type=Path,default=ROOT/'private_data'/'bonn_replay.npz');a=p.parse_args()
    if a.download:fetch_data(a.directory)
    prepare(a.directory,a.output,a.scan_topic,a.odom_topic,a.laser_in_base,a.list_topics,a.stride,a.max_frames)
