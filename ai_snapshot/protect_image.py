"""Existing fixed candidate settings; optimizes a small grid, not model weights."""
import argparse,json,time,sys
from pathlib import Path
import numpy as np,torch
import torch.nn.functional as F
from PIL import Image
from tqdm import tqdm
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'vendor'))
import irse
from privacy_core import build_mask,embedding,bounded_delta
from pipeline import digest,write_json

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);p.add_argument('--device',default='cuda:0');a=p.parse_args()
    run=a.run;torch.set_num_threads(4);torch.manual_seed(1234)
    mask=build_mask(run/'source.png',run/'source_seg.png',include_cheeks=False,upper_eyes_only=True)
    Image.fromarray(np.rint(mask*255).astype('uint8')).save(run/'protection_mask.png')
    load=lambda path:torch.from_numpy(np.asarray(Image.open(path).convert('RGB'),np.float32).transpose(2,0,1).copy())[None].to(a.device)/255
    source=load(run/'source.png');base=load(run/'makeup.png');m=torch.from_numpy(mask)[None,None].to(a.device)
    net=irse.Backbone(50,.6,'ir_se').to(a.device)
    net.load_state_dict(torch.load(ROOT/'weights/irse50.pth',map_location=a.device));net.eval().requires_grad_(False)
    with torch.no_grad():anchor=embedding(net,source);before=float((anchor*embedding(net,base)).sum())
    grid=torch.nn.Parameter(torch.zeros((1,1,32,32),device=a.device));opt=torch.optim.Adam([grid],lr=.08);eps=8/255;start=time.perf_counter()
    for step in tqdm(range(25),desc='Upper-eye candidate'):
        opt.zero_grad();delta=bounded_delta(grid,eps,m,'neutral','both');candidate=(base+delta).clamp(0,1)
        similarity=F.cosine_similarity(anchor,embedding(net,candidate)).mean()
        smooth=(grid[:,:,1:]-grid[:,:,:-1]).square().mean()+(grid[:,:,:,1:]-grid[:,:,:,:-1]).square().mean()
        loss=similarity+.02*smooth+.01*(delta/eps).square().mean();loss.backward();opt.step()
    with torch.no_grad():
        candidate=(base+bounded_delta(grid,eps,m,'neutral','both')).clamp(0,1)
        pixels=np.rint(candidate[0].permute(1,2,0).cpu().numpy()*255).astype('uint8')
    Image.fromarray(pixels).save(run/'protected.png')
    with torch.no_grad():after=float((anchor*embedding(net,load(run/'protected.png'))).sum())
    difference=np.abs(pixels.astype('int16')-np.asarray(Image.open(run/'makeup.png')).astype('int16'));assert difference.max()<=8
    write_json(run/'protection_record.json',{'trained':False,'regions':'upper_eyes','max_delta':8,'steps':25,'seed':1234,'weights_sha256':digest(ROOT/'weights/irse50.pth'),'before':before,'after':after,'actual_max_delta':int(difference.max()),'elapsed_s':time.perf_counter()-start,'privacy_success':None})
