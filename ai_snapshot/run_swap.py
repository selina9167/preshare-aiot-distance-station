"""Frozen BlendFace / BlendSwap three-group crop inference with bundled detector."""
import argparse,json,sys,time
from pathlib import Path
import cv2,numpy as np,torch
from PIL import Image
from insightface import model_zoo
from insightface.utils.face_align import norm_crop
ROOT=Path(__file__).resolve().parent
# BlendFace's package is named model: isolate this script in a separate process.
sys.path.insert(0,str(ROOT/'vendor/blendface'))
sys.path.insert(0,str(ROOT/'vendor'))
from blendswap import BlendSwap
from face_align_ffhq import norm_crop as ffhq_crop

def sha(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);p.add_argument('--device',default='cuda:0');a=p.parse_args();run=a.run
    torch.set_num_threads(4);torch.manual_seed(1234);started=time.perf_counter()
    detector=model_zoo.get_model(str(ROOT/'weights/det_10g.onnx'),providers=['CPUExecutionProvider'])
    detector.prepare(ctx_id=-1,input_size=(640,640),det_thresh=.5)
    detections={}
    def detect(path):
        im=cv2.imread(str(path))
        if im is None:raise ValueError('Unreadable image: '+path.name)
        for padding in [0,64,128]:
            padded=cv2.copyMakeBorder(im,padding,padding,padding,padding,cv2.BORDER_CONSTANT,value=(127,127,127)) if padding else im
            boxes,points=detector.detect(padded,max_num=0)
            if len(boxes)>1:raise ValueError(path.name+': multiple faces')
            if len(boxes)==1:
                detections[path.name]={'padding':padding,'score':float(boxes[0,4])}
                return im,points[0]-padding
        raise ValueError(path.name+': no trustworthy face; not counted as protection success')
    original,kp=detect(run/'source.png');target,tkp=detect(run/'target.png')
    target_crop=ffhq_crop(target,tkp,image_size=256,mode='ffhq');cv2.imwrite(str(run/'target_crop.png'),target_crop)
    model=BlendSwap().eval().requires_grad_(False)
    model.load_state_dict(torch.load(ROOT/'weights/blendswap.pth',map_location='cpu'),strict=True);model.to(a.device)
    tensor=lambda x:torch.from_numpy(cv2.cvtColor(x,cv2.COLOR_BGR2RGB).transpose(2,0,1).copy()).float()[None].to(a.device)/255
    with torch.inference_mode():
        for name in ['source','makeup','protected']:
            im=cv2.imread(str(run/f'{name}.png'));src=norm_crop(im,kp,image_size=112)
            out=model(tensor(target_crop),tensor(src))
            if not torch.isfinite(out).all():raise ValueError('Non-finite swap output')
            Image.fromarray(np.clip(np.rint(out[0].permute(1,2,0).cpu().numpy()*255),0,255).astype('uint8')).save(run/f'{name}_swap.png')
    record={'model':'BlendFace / BlendSwap','trained':False,'weights_sha256':sha(ROOT/'weights/blendswap.pth'),'detector_sha256':sha(ROOT/'weights/det_10g.onnx'),'detections':detections,'target_alignment':'five-point FFHQ 256','source_alignment':'InsightFace norm_crop 112','elapsed_s':time.perf_counter()-started,'privacy_success':None}
    (run/'swap_record.json').write_text(json.dumps(record,indent=2))
