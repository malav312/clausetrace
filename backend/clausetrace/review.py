"""Transparent keyword evidence baseline. No legal inference or support verdicts."""
import re

CATEGORIES = {
    'Termination for convenience':r'convenience|without cause',
    'Termination for cause':r'breach|for cause',
    'Cure period':r'\bcure\b|remedy',
    'Non-renewal':r'renew|then.current term',
    'Termination fees':r'termination fee|unpaid|accrued|charges',
    'Survival':r'survive|survival',
    'Notice mechanics':r'notice|registered mail|receipt',
    'Amendment effects':r'amend|replace|supersede',
}


def extractive_review(blocks: list[dict]) -> list[dict]:
    findings=[]
    for i,(category,pattern) in enumerate(CATEGORIES.items()):
        matches=[b for b in blocks if re.search(pattern,b['text'],re.I) and len(b['text'])>45]
        findings.append({'id':f'baseline-{i}','category':category,'title':f'{category}: {"candidate evidence" if matches else "no keyword match"}',
            'summary': 'Review these source passages; no legal conclusion has been generated.' if matches else 'No matching passage was located by this keyword baseline. This does not establish that the right or obligation is absent.',
            'status':'unassessed','explanation':'Extractive baseline only. Matching words do not prove support. Read the complete clause, cross-references, and amendments.',
            'citations':[{'block_id':b['id'],'quote':b['text']} for b in matches[:8]]})
    return findings
