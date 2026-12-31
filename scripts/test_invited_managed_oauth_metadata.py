"""Offline CLI tests; fictional URLs/metadata only, no network."""
import copy,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from check_invited_managed_oauth_metadata import check,Invalid,PROFILE,CF_PATH
ROOT=Path(__file__).resolve().parent
EP="https://fixture.example.invalid/mcp";ROOTURL=EP.removesuffix("/mcp");ISS="https://fixture.cloudflareaccess.com";RM=ROOTURL+CF_PATH
CB="https://chatgpt.com/connector/oauth/fixture-callback"
def fixture():
    ch={"status":401,"www_authenticate":f'Bearer resource_metadata="{RM}"'}
    return dict(profile=PROFILE,fixture_only=True,endpoint=EP,resource_pin=ROOTURL,resource_metadata_url=RM,issuer=ISS,issuer_metadata_url=ISS+"/.well-known/oauth-authorization-server",resource_metadata={"resource":ROOTURL,"authorization_servers":[ISS]},issuer_metadata={"issuer":ISS,"authorization_endpoint":ISS+"/cdn-cgi/access/oauth/authorization","token_endpoint":ISS+"/cdn-cgi/access/oauth/token","registration_endpoint":ISS+"/cdn-cgi/access/oauth/registration","response_types_supported":["code"],"grant_types_supported":["authorization_code","refresh_token"],"code_challenge_methods_supported":["S256"],"token_endpoint_auth_methods_supported":["none","client_secret_basic"]},anonymous_get=copy.deepcopy(ch),anonymous_post=copy.deepcopy(ch),host="chatgpt",registration_mode="dcr",token_auth_method="none",callback_uri=CB,approved_redirect_uris=[CB],static_client_reviewed=False,account_entitlement_reviewed=False,host_specific_body_scope_requested=False)
class Tests(unittest.TestCase):
    def test_dcr_chatgpt(self):
        r=check(fixture());self.assertTrue(r["fixture_static_metadata_ready"]);self.assertTrue(r["root_resource_metadata"]);self.assertFalse(r["evidence_read_oauth_scope_advertised"]);self.assertFalse(r["actual_host_entitlement_verified"])
    def test_claude(self):
        x=fixture();cb="https://claude.ai/api/mcp/auth_callback";x.update(host="claude",callback_uri=cb,approved_redirect_uris=[cb]);self.assertTrue(check(x)["fixture_static_metadata_ready"])
    def test_canonical_path(self):
        x=fixture();x["resource_pin"]=EP;x["resource_metadata"]["resource"]=EP;self.assertFalse(check(x)["root_resource_metadata"])
    def test_stable_callback(self):
        x=fixture();cb="https://chatgpt.com/connector_platform_oauth_redirect";x.update(callback_uri=cb,approved_redirect_uris=[cb])
        with self.assertRaises(Invalid):check(x)
        x["issuer_metadata"]["authorization_response_iss_parameter_supported"]=True
        self.assertTrue(check(x)["rfc9207_advertised"]);self.assertFalse(check(x)["real_oauth_flow_verified"])
    def test_cimd_static(self):
        x=fixture();x["registration_mode"]="cimd"
        with self.assertRaises(Invalid):check(x)
        x["issuer_metadata"]["client_id_metadata_document_supported"]=True;self.assertTrue(check(x)["cimd_advertised"])
        x["registration_mode"]="provided"
        with self.assertRaises(Invalid):check(x)
        x["static_client_reviewed"]=True;self.assertTrue(check(x)["fixture_static_metadata_ready"])
    def test_negatives(self):
        cases=[("fixture_only",False),("host_specific_body_scope_requested",True),("callback_uri","https://chatgpt.com/connector/oauth/other"),("resource_pin","https://other.example.invalid"),("resource_metadata_url","https://other.example.invalid/metadata"),("token_auth_method","client_secret_basic")]
        for k,v in cases:
            with self.subTest(k=k):
                x=fixture();x[k]=v
                with self.assertRaises(Invalid):check(x)
        for k,v in [("issuer",ISS.removeprefix("https://")),("code_challenge_methods_supported",["plain"]),("registration_endpoint",None),("authorization_endpoint","https://other.example.invalid/auth"),("response_types_supported",["token"])]:
            with self.subTest(k=k):
                x=fixture();x["issuer_metadata"][k]=v
                with self.assertRaises(Invalid):check(x)
        for k,v in [("status",302),("www_authenticate",'Bearer resource_metadata="https://other.example.invalid/metadata"')]:
            with self.subTest(k=k):
                x=fixture();x["anonymous_post"][k]=v
                with self.assertRaises(Invalid):check(x)
    def test_cli_duplicate_and_success(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"record.json";p.write_text(json.dumps(fixture()))
            def cli():return subprocess.run([sys.executable,"-B",str(ROOT/"check_invited_managed_oauth_metadata.py"),"--fixture",str(p)],capture_output=True,text=True,timeout=10)
            o=cli();self.assertEqual(o.returncode,0);self.assertTrue(json.loads(o.stdout)["fixture_static_metadata_ready"])
            p.write_text(json.dumps(fixture()).replace('{"profile":','{"profile":"duplicate","profile":',1));o=cli();self.assertEqual(o.returncode,2)
if __name__=="__main__":unittest.main()
