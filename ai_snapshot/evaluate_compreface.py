"""Evaluate a handover run; hidden API key prompt, never saved in reports."""
import argparse,getpass,json,os,sys,uuid
from pathlib import Path
from datetime import datetime,timezone
import requests
from compreface_client import sha256,verify_one,check_service_identity
ROOT=Path(__file__).resolve().parent

def evaluate(run,url,key=None,dry_run=False):
    run=Path(run).resolve();record=json.loads((run/'record.json').read_text())
    if record['status']!='complete':raise ValueError('Only completed runs may be evaluated')
    reference=run/'identity_reference.png'
    if not reference.is_file():raise ValueError('Missing independent same-person reference; supply --reference to run_image.py')
    for path in [reference]+([run/'target_crop.png'] if (run/'target_crop.png').exists() else []):
        if sha256(path)!=record['output_sha256'].get(path.name):raise ValueError('Reference/target hash mismatch: '+path.name)
    pairs=[]
    for name in ['source','removed','makeup','protected','source_swap','makeup_swap','protected_swap']:
        path=run/f'{name}.png'
        if path.exists():
            if record['output_sha256'].get(path.name)!=sha256(path):raise ValueError('Run output hash mismatch: '+path.name)
            pairs.append(('reference__'+name,reference,path))
    if sha256(reference)==sha256(run/'source.png'):raise ValueError('Reference must be a separate same-person photograph')
    for name in ['source_swap','makeup_swap','protected_swap']:
        if (run/f'{name}.png').exists():pairs.append(('target__'+name,run/'target_crop.png',run/f'{name}.png'))
    if dry_run:
        print('Input check passed:',', '.join(x[0] for x in pairs));return None
    session=requests.Session();session.trust_env=False
    check_service_identity(session,url,15)
    key=key or os.environ.get('COMPREFACE_API_KEY')
    if not key and sys.stdin.isatty():key=getpass.getpass('Face Verification API key (hidden): ')
    if not key:raise ValueError('Missing API key; run this command in a private interactive terminal')
    params={'limit':1,'det_prob_threshold':.8,'status':'true'};endpoint=url.rstrip('/')+'/api/v1/verification/verify'
    report={'created_at_utc':datetime.now(timezone.utc).isoformat(),'run_record_sha256':sha256(run/'record.json'),'endpoint':endpoint,'parameters':params,'pairs':{},'results':{},'verification_threshold':None,'privacy_success':None}
    for label,ref,image in pairs:
        report['pairs'][label]={'reference':ref.name,'candidate':image.name,'reference_sha256':sha256(ref),'candidate_sha256':sha256(image)}
        result=verify_one(session,endpoint,key,ref,image,params,30);report['results'][label]=result
        print(label,result['status'],result['similarity'],flush=True)
    out=run/f'compreface_{uuid.uuid4().hex[:8]}.json';out.write_text(json.dumps(report,ensure_ascii=False,indent=2));print('REPORT:',out)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);p.add_argument('--url',default=os.environ.get('COMPREFACE_URL','http://127.0.0.1:8000'));p.add_argument('--dry-run',action='store_true');a=p.parse_args()
    evaluate(a.run,a.url,dry_run=a.dry_run)
