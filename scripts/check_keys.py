"""Checks that the private alert key belongs to the public key on the site. Prints no key."""
import base64, json, os, sys
from cryptography.hazmat.primitives import serialization as S
from py_vapid import Vapid
here = os.path.dirname(os.path.abspath(__file__)); want = json.load(open(os.path.join(here, "..", "site", "data", "accounts.json")))["push"]
try: v = Vapid.from_string(os.environ["VAPID_PRIVATE_KEY"].strip())
except Exception: sys.exit("VAPID_PRIVATE_KEY is not a private alert key. Check that the right value was pasted.")
got = base64.urlsafe_b64encode(v.public_key.public_bytes(S.Encoding.X962, S.PublicFormat.UncompressedPoint)).rstrip(b"=").decode()
sys.exit("The private and public alert keys do not belong together. Make a new pair and save both.") if got != want else print("The two alert keys match.")
if not os.environ["SUPABASE_SECRET_KEY"].strip().startswith(("sb_secret_", "eyJ")): sys.exit("SUPABASE_SECRET_KEY does not look like a secret key.")
