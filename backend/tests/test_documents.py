import pytest
import pymupdf
from clausetrace.documents import extract_document, validate_citations


def test_html_excludes_active_content_and_preserves_evidence():
    blocks = extract_document(b'<h1>Service agreement</h1><script>steal()</script><p>Either party may decline renewal with 60 days notice.</p>', 'agreement.html')
    assert len(blocks) == 2
    assert blocks[1]['text'] == 'Either party may decline renewal with 60 days notice.'
    assert blocks[1]['locator'] == 'Paragraph 2'
    assert 'steal' not in str(blocks)


def test_pdf_retains_page_and_coordinates():
    doc = pymupdf.open()
    doc.new_page().insert_text((72,72), 'Termination requires thirty days notice.')
    blocks = extract_document(doc.tobytes(), 'agreement.pdf')
    assert blocks[0]['page'] == 1
    assert blocks[0]['bbox'][0] == 72
    assert 'thirty days' in blocks[0]['text']


def test_scanned_pdf_is_rejected_instead_of_empty_review():
    doc = pymupdf.open(); doc.new_page()
    with pytest.raises(ValueError, match='OCR'):
        extract_document(doc.tobytes(), 'scan.pdf')


@pytest.mark.parametrize('data,name', [(b'x','bad.exe'),(b'','empty.html'),(b'%PDF-broken','bad.pdf')])
def test_invalid_inputs_fail(data,name):
    with pytest.raises(ValueError):
        extract_document(data,name)


def test_citations_reject_wrong_document_and_false_quotes():
    blocks = [{'id':'doc-a:0','text':'Thirty days notice.'}]
    assert validate_citations([{'block_id':'doc-a:0','quote':'Thirty days notice.'}],blocks)
    assert not validate_citations([{'block_id':'doc-b:0','quote':'Thirty days notice.'}],blocks)
    assert not validate_citations([{'block_id':'doc-a:0','quote':'No fee applies.'}],blocks)
    assert not validate_citations([{'block_id':'doc-a:0','quote':''}],blocks)


def test_nested_html_retains_parent_text_and_document_order():
    data=b'<body>Opening term.<div>Customer may terminate without cause.<p>Notice must be in writing.</p>A two-month termination fee applies.</div>Closing term.</body>'
    blocks=extract_document(data,'mixed.html')
    assert [b['text'] for b in blocks]==['Opening term.','Customer may terminate without cause.','Notice must be in writing.','A two-month termination fee applies.','Closing term.']


def test_inline_formatting_is_preserved_without_duplicate_text():
    blocks=extract_document(b'<div><p>Customer <b>may terminate</b> upon notice.</p><p>Fees <span>still apply</span>.</p></div>','inline.html')
    assert [b['text'] for b in blocks]==['Customer may terminate upon notice.','Fees still apply.']
