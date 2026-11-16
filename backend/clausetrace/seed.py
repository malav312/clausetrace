"""Curated reference scenario; never represented as model inference."""
from hashlib import sha256
from psycopg.types.json import Jsonb
from .db import ROOT,connect
from .documents import extract_document


def seed():
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(750991)")
        if conn.execute("SELECT 1 FROM bundles WHERE id='sample-northstar'").fetchone():
            return
        conn.execute("INSERT INTO bundles(id,title,description,sample) VALUES (%s,%s,%s,true)",('sample-northstar','Northstar × Meridian','Managed cloud services · Review as of July 15, 2026'))
        documents=[]
        for name,role,docid in [('service-agreement.html','agreement','sample-msa'),('amendment-01.html','amendment','sample-amendment')]:
            path=ROOT/'data/synthetic'/name
            raw=path.read_bytes()
            blocks=extract_document(raw,name)
            for i,b in enumerate(blocks): b['id']=f'{docid}:{i}'; b['document_id']=docid
            conn.execute('INSERT INTO documents(id,bundle_id,filename,role,status,sha256,storage_path,blocks) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',(docid,'sample-northstar',name,role,'ready',sha256(raw).hexdigest(),str(path),Jsonb(blocks)))
            documents.extend(blocks)
        def cite(contains):
            b=next(b for b in documents if contains in b['text'])
            return {'block_id':b['id'],'quote':b['text']}
        findings=[
            {'id':'f-notice','category':'Termination for convenience','title':'Customer can terminate with 30 days’ notice','summary':'The first amendment reduces the original 90-day period to 30 days, effective July 1, 2026. This right belongs to Customer only.','status':'supported','explanation':'Read the base clause and amendment together. The amendment changes the notice period, not the entitled party.','citations':[cite('Customer may terminate'),cite('Effective July 1, 2026, Section')]},
            {'id':'f-fee','category':'Termination fees','title':'“No early termination fee applies” is contradicted','summary':'The agreement requires a fee equal to two months of recurring service charges, plus accrued unpaid charges.','status':'contradicted','explanation':'The amendment expressly preserves Section 8.4. A shorter notice period does not remove the fee. This is a deliberately incorrect claim in the reference evaluation.','citations':[cite('Upon termination for convenience'),cite('All other terms of the Agreement')]},
            {'id':'f-cause','category':'Termination for cause','title':'Material breach carries a 30-day cure period','summary':'Either party can terminate for a material breach that remains uncured 30 days after written notice describing the breach is received.','status':'supported','explanation':'The cure period starts upon receipt of the breach notice. The documents do not establish whether a breach has actually occurred.','citations':[cite('Either party may terminate')]},
            {'id':'f-renewal','category':'Non-renewal','title':'60 days’ notice prevents automatic renewal','summary':'Either party may prevent the next one-year term by providing notice at least 60 days before the current term ends.','status':'supported','explanation':'Non-renewal and early termination are different rights. The amendment changes Section 8.1, not Section 8.3.','citations':[cite('automatically renews')]},
            {'id':'f-email','category':'Notice mechanics','title':'Email alone is not established as valid notice','summary':'No supplied passage establishes that email satisfies the contractual notice requirement. The agreement specifies registered mail and actual receipt.','status':'insufficient','explanation':'Do not treat the ability to send email as permission to serve contractual notice by email. Review any additional notice agreement before relying on email.','citations':[cite('All notices under this Agreement')]},
            {'id':'f-survival','category':'Survival','title':'Some obligations continue after termination','summary':'Accrued payment, confidentiality, and limitations of liability survive. Ending the agreement does not erase these obligations.','status':'supported','explanation':'The survival clause expressly names these obligations. Referenced Sections 9 and 10 are not included in this short synthetic fixture, so their substance needs further review.','citations':[cite('Accrued payment obligations')]}
        ]
        conn.execute('INSERT INTO reviews(id,bundle_id,mode,findings,metadata) VALUES (%s,%s,%s,%s,%s)',('sample-reference-v1','sample-northstar','reference',Jsonb(findings),Jsonb({'label':'Curated synthetic reference — not an AI run','review_date':'2026-07-15','missing_context':['Full text of Sections 9 and 10 is absent from this teaching fixture.']})))
