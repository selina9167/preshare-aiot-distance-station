"""Run one picture set. No weights are trained or overwritten."""
import argparse,os,shutil,subprocess,sys,time,uuid
from pathlib import Path
from PIL import Image
import torch
from pipeline import Pipeline,ROOT,digest,write_json

def process(app,source,style,bare,reference=None,target=None,protect=True,swap=False,output=None):
    run=Path(output).resolve() if output else ROOT/'outputs'/uuid.uuid4().hex
    run.mkdir(parents=True,exist_ok=False)
    start=time.perf_counter();record={'status':'running','trained':False,'steps':{},'inputs':{},'weights':{}}
    for name in ['ssatpp_00999.pth','face_parsing_79999.pth']:
        record['weights'][name]=digest(ROOT/'weights'/name)
    try:
        entries={}
        for role,path in [('source',source),('style',style),('bare',bare)]:
            path=Path(path);record['inputs'][role]={'name':path.name,'sha256':digest(path)}
            with Image.open(path) as im:entries[role]=app.prepare(im.convert('RGB'),role,run)
        with torch.inference_mode():
            app.model.test_pair(app.pair_data(entries['bare'],entries['source']))
            app.save_output(app.model.z_removal,run/'removed.png')
        removed=app.prepare_256(Image.open(run/'removed.png'),'removed',run)
        with torch.inference_mode():
            app.model.test_pair(app.pair_data(removed,entries['style']))
            app.save_output(app.model.z_transfer,run/'raw_transfer.png')
        python=os.environ.get('HANDOVER_COMPOSITOR_PYTHON',sys.executable)
        cmd=[python,str(ROOT/'reference_style_composite.py'),'--source',str(run/'source.png'),
             '--transfer',str(run/'raw_transfer.png'),'--reference',str(run/'style.png'),'--output',str(run/'makeup.png')]
        with (run/'composite.log').open('w') as log:subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=log,check=True)
        record['steps']['makeup']='SSAT++ removal -> reparse -> transfer -> source-geometry reference-lip composite'
        if protect:
            with (run/'protection.log').open('w') as log:
                subprocess.run([python,str(ROOT/'protect_image.py'),str(run),'--device',str(app.device)],cwd=ROOT,stdout=log,stderr=log,check=True)
            record['steps']['protection']='fixed upper-eye neutral 8/255, 25 steps; candidate only'
        if reference:
            with Image.open(reference) as im:im.convert('RGB').save(run/'identity_reference.png')
            record['inputs']['independent_reference']={'name':Path(reference).name,'sha256':digest(reference)}
        if swap:
            if not protect:raise ValueError('Three-group swap requires --protect')
            if not target:raise ValueError('Swap requires an explicit target photo')
            with Image.open(target) as im:im.convert('RGB').save(run/'target.png')
            record['inputs']['swap_target']={'name':Path(target).name,'sha256':digest(target)}
            swap_python=os.environ.get('HANDOVER_SWAP_PYTHON',sys.executable)
            with (run/'swap.log').open('w') as log:
                subprocess.run([swap_python,str(ROOT/'run_swap.py'),str(run),'--device',str(app.device)],cwd=ROOT,stdout=log,stderr=log,check=True)
            record['steps']['swap']='same frozen BlendSwap and target; original, makeup, protected sources'
        names=['source','removed','raw_transfer','makeup']+(['protected'] if protect else [])
        panels=[Image.open(run/f'{n}.png').convert('RGB') for n in names]
        board=Image.new('RGB',(256*len(panels),256),'white')
        for i,im in enumerate(panels):board.paste(im,(i*256,0))
        board.save(run/'comparison.png')
        record['comparison_order']=names
        record['output_sha256']={p.name:digest(p) for p in run.glob('*.png')}
        record['status']='complete'
    except Exception as e:record['status']='failed';record['error']=str(e);raise
    finally:
        record['elapsed_s']=round(time.perf_counter()-start,3)
        write_json(run/'record.json',record)
    print('RESULT:',run,flush=True)
    return run

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=ROOT/'samples/source.jpg')
    p.add_argument('--style',type=Path,default=ROOT/'samples/makeup_style.jpg')
    p.add_argument('--bare',type=Path,default=ROOT/'samples/default_bare.png')
    p.add_argument('--reference',type=Path)
    p.add_argument('--target',type=Path)
    p.add_argument('--protect',action='store_true')
    p.add_argument('--swap',action='store_true')
    p.add_argument('--gpu',type=int,default=0)
    p.add_argument('--output',type=Path)
    a=p.parse_args();app=Pipeline(a.gpu)
    process(app,a.source,a.style,a.bare,a.reference,a.target,a.protect,a.swap,a.output)
