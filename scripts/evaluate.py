#!/usr/bin/env python3
"""Reproducible synthetic candidate-retrieval regression; not legal accuracy."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from clausetrace.review import extractive_review

cases=json.loads((ROOT/'eval/cases.json').read_text())
results=[]
for case in cases:
    finding=next(f for f in extractive_review([{'id':case['id'],'text':case['text']}]) if f['category']==case['category'])
    actual=bool(finding['citations'])
    results.append({'id':case['id'],'expected_candidate':case['expect_evidence'],'actual_candidate':actual,'correct':actual==case['expect_evidence'],'support_assessed':finding['status']!='unassessed'})
report={'name':'Synthetic keyword evidence baseline','case_count':len(cases),'correct_candidate_presence':sum(r['correct'] for r in results),'support_classification':'Not assessed; no model or qualified legal evaluation performed.','known_limitations':['Keyword overlap can retrieve irrelevant evidence.','Alternative phrasing can be missed.','This tiny development fixture is not a held-out legal benchmark.'],'cases':results}
(ROOT/'eval/baseline-results.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
