from app.evidence.service import Evidence, _tokens
from candidate import projection

def test_projection_integrity():
    item=Evidence("source","v1","p1","Straße","中文 café CAFÉ","https://example.invalid/a",1,"10.5555/example",None,"Synthetic","https://example.invalid/license")
    row=dict(item_id=item.id,chunk_id="chunk",source_key=item.source,edition=item.edition,locator=item.locator,title=item.title,passage=item.text,canonical_url=item.url,pdf_page=item.page,doi=item.doi,isbn=item.isbn,attribution=item.attribution,license_url=item.license_url)
    p=projection(row)
    assert p["freq"]["strasse"]==1 and p["freq"]["café"]==2 and p["freq"]["中文"]==1
    assert p["doclen"]==sum(p["freq"].values())
    assert projection(dict(row,passage="altered")) is None
    assert projection(dict(row,canonical_url="http://bad.example")) is None
    assert projection(dict(row,item_id="ev1_"+"a"*64)) is None
