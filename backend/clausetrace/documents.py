"""Immutable evidence extraction. Parser output never carries executable HTML."""
import json
from pathlib import Path
import subprocess
import sys
import pymupdf
from bs4 import BeautifulSoup, Comment, NavigableString, Tag

MAX_BYTES = 20 * 1024 * 1024


def extract_document(data: bytes, filename: str) -> list[dict]:
    if not data or len(data) > MAX_BYTES:
        raise ValueError('Document must contain data and be at most 20 MB.')
    suffix = Path(filename).suffix.lower()
    blocks = []
    if suffix == '.pdf':
        try:
            with pymupdf.open(stream=data, filetype='pdf') as doc:
                if doc.needs_pass:
                    raise ValueError('Password-protected PDFs are not supported.')
                if len(doc) > 500:
                    raise ValueError('Maximum 500 pages per bundle.')
                for page in doc:
                    if not page.get_text().strip():
                        raise ValueError(f'Page {page.number + 1} has no text. OCR is required; scanned or blank pages need review.')
                    for block in page.get_text('blocks', sort=True):
                        text = block[4].strip()
                        if text:
                            blocks.append({'text':text,'page':page.number+1,'bbox':list(block[:4]),'locator':f'Page {page.number+1}'})
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError('PDF cannot be parsed.') from exc
    elif suffix in {'.html','.htm'}:
        soup = BeautifulSoup(data, 'html.parser')
        for tag in soup(['script','style','iframe','object','embed','noscript','svg','form']):
            tag.decompose()
        for head in soup.find_all('head'):
            head.decompose()
        block_tags={'h1','h2','h3','h4','h5','h6','p','li','td','th','div','section','article','main','header','footer','table','tr','ul','ol','blockquote','pre'}
        texts=[]
        pending=[]
        def flush():
            text=' '.join(''.join(pending).split())
            if text: texts.append(text)
            pending.clear()
        def walk(node):
            if isinstance(node,Comment): return
            if isinstance(node,NavigableString):
                pending.append(str(node)); return
            if not isinstance(node,Tag): return
            if node.name=='br':
                pending.append(' '); return
            boundary=node.name in block_tags
            if boundary: flush()
            for child in node.children: walk(child)
            if boundary: flush()
        walk(soup.body or soup)
        flush()
        for text in texts:
            if text:
                blocks.append({'text':text,'page':None,'bbox':None,'locator':f'Paragraph {len(blocks)+1}'})
    else:
        raise ValueError('Only text-based PDF and HTML files are supported.')
    if not blocks:
        raise ValueError('No readable text found.')
    if sum(len(b['text']) for b in blocks) > 2_000_000:
        raise ValueError('Extracted text exceeds the two-million-character limit.')
    return blocks


def parse_isolated(path: Path, filename: str) -> list[dict]:
    """Bound parser CPU/runtime separately from the API or worker."""
    try:
        result = subprocess.run([sys.executable,'-m','clausetrace.documents',str(path),filename],capture_output=True,text=True,timeout=30)
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Document parsing exceeded 30 seconds.') from exc
    if result.returncode:
        raise ValueError(result.stdout.strip() or 'Document parser failed.')
    return json.loads(result.stdout)


def validate_citations(citations: list[dict], blocks: list[dict]) -> bool:
    index = {b['id']:b['text'] for b in blocks}
    return bool(citations) and all(c.get('block_id') in index and bool(c.get('quote','').strip()) and c['quote'] in index[c['block_id']] for c in citations)


if __name__ == '__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (20,20))
    try:
        print(json.dumps(extract_document(Path(sys.argv[1]).read_bytes(),sys.argv[2])))
    except Exception as exc:
        print(str(exc)); sys.exit(1)
