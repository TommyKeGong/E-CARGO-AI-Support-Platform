"""No unstable catalog snapshot is accepted by Windows retry."""
from unittest.mock import patch
from app.evidence import public_bibliography as m

def main():
    with patch.object(m.os,"name","nt"),patch.object(m,"_read_file_once",side_effect=[m._TransientCatalogTimestamp(),m._TransientCatalogTimestamp(),b"stable"]) as r,patch("time.sleep"):
        assert m._read_file("fixture")==b"stable" and r.call_count==3
    with patch.object(m.os,"name","nt"),patch.object(m,"_read_file_once",side_effect=m._TransientCatalogTimestamp()) as r,patch("time.sleep"):
        try:m._read_file("fixture")
        except ValueError:pass
        else:raise AssertionError("Unstable read accepted")
        assert r.call_count==3
    with patch.object(m.os,"name","nt"),patch.object(m,"_read_file_once",side_effect=ValueError("Other metadata change")) as r:
        try:m._read_file("fixture")
        except ValueError:pass
        else:raise AssertionError("Other mismatch accepted")
        assert r.call_count==1
    with patch.object(m.os,"name","posix"),patch.object(m,"_read_file_once",side_effect=m._TransientCatalogTimestamp()) as r:
        try:m._read_file("fixture")
        except ValueError:pass
        else:raise AssertionError("POSIX mismatch accepted")
        assert r.call_count==1
    print("4 bounded retry controls passed")
if __name__=="__main__":main()
