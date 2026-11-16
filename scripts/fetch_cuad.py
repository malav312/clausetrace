#!/usr/bin/env python3
"""Download the official CUAD annotation release; never execute archive contents."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import zipfile
from datetime import datetime, timezone
import httpx

SOURCE='https://raw.githubusercontent.com/The-Atticus-Project/cuad/main/data.zip'
ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--limit',type=int,default=25)
    args=parser.parse_args()
    if not 1<=args.limit<=510: parser.error('--limit must be between 1 and 510')
    directory=ROOT/'data/external/cuad'
    directory.mkdir(parents=True,exist_ok=True)
    archive=directory/'data.zip'
    if not archive.exists():
        with httpx.stream('GET',SOURCE,follow_redirects=True,timeout=60) as response:
            response.raise_for_status()
            payload=bytearray()
            for chunk in response.iter_bytes():
                payload.extend(chunk)
                if len(payload)>100_000_000: raise ValueError('Release exceeds the 100 MB download limit.')
        archive.write_bytes(payload)
    raw=archive.read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name=next((n for n in z.namelist() if n.endswith('CUADv1.json')),None)
        if not name: raise ValueError('CUADv1.json not found in release; inspect source changes.')
        if z.getinfo(name).file_size>150_000_000: raise ValueError('Annotation file exceeds size limit.')
        dataset=json.loads(z.read(name))
    contracts=dataset['data']
    # Candidate selection only; filenames are not a reliable contract taxonomy.
    candidates=[c for c in contracts if any(word in c['title'].lower() for word in ['service','hosting','outsourcing'])][:args.limit]
    (directory/'service-candidates.json').write_text(json.dumps(candidates,indent=2))
    inventory=[{'title':c['title'],'characters':sum(len(p['context']) for p in c['paragraphs']),'questions':sum(len(p['qas']) for p in c['paragraphs'])} for c in candidates]
    manifest={'source_url':SOURCE,'source_page':'https://huggingface.co/datasets/theatticusproject/cuad','publisher':'The Atticus Project','license_declared':'CC BY 4.0; retain attribution and review underlying source terms before redistribution','download_verified_at':datetime.now(timezone.utc).isoformat(),'archive_sha256':hashlib.sha256(raw).hexdigest(),'archive_bytes':len(raw),'release_contract_count':len(contracts),'candidate_count':len(candidates),'selection':'Filename contains service, hosting, or outsourcing; manual suitability review required.','candidates':inventory,'limitations':['This archive provides annotations/text; original PDFs need separate acquisition for page-coordinate verification.','CUAD extraction annotations are not termination claim-verification labels.','Public benchmark contamination cannot be ruled out.']}
    (directory/'manifest.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps(manifest,indent=2))

if __name__=='__main__': main()
