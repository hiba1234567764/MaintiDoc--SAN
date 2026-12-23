import base64, hashlib, hmac, json, os, time
from dataclasses import dataclass, asdict

ROLES = {"reader", "technician"}
@dataclass(frozen=True)
class Actor:
    user: str
    role: str
    def __post_init__(self):
        if not self.user or self.role not in ROLES:
            raise PermissionError("Invalid identity")

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def _secret():
    key = os.environ.get("MD_SIGNING_KEY", "")
    if len(key) < 32:
        raise RuntimeError("Set MD_SIGNING_KEY (at least 32 characters).")
    return key.encode()

def _pack(payload):
    body = base64.urlsafe_b64encode(canonical(payload).encode()).decode()
    return body + "." + hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()

def _unpack(token, kind):
    try:
        body, sig = token.split(".", 1)
        expected = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig):
            raise ValueError()
        payload = json.loads(base64.urlsafe_b64decode(body))
        if payload["kind"] != kind or payload["exp"] < time.time():
            raise ValueError()
        return payload
    except (ValueError, KeyError, TypeError) as exc:
        raise PermissionError("Invalid or expired authorization") from exc

def identity_token(actor):
    return _pack({"kind": "identity", "actor": asdict(actor), "exp": time.time()+600})

def verify_identity(token):
    return Actor(**_unpack(token, "identity")["actor"])

def approval_token(actor, draft, confirmed):
    if actor.role != "technician" or confirmed is not True:
        raise PermissionError("Explicit technician approval required")
    return _pack({"kind": "approval", "actor": asdict(actor), "draft": digest(draft),
                  "exp": time.time()+120})

def verify_approval(actor, draft, token):
    payload = _unpack(token, "approval")
    if actor.role != "technician" or payload["actor"] != asdict(actor) or payload["draft"] != digest(draft):
        raise PermissionError("Approval does not match technician or draft")

def authenticate(username, password):
    creds = {"reader": os.environ.get("MD_READER_PASSWORD"), "technician": os.environ.get("MD_TECH_PASSWORD")}
    expected = creds.get(username)
    if not expected or not password or not hmac.compare_digest(password, expected):
        raise PermissionError("Invalid credentials")
    return Actor(username, username)

def may_read(actor, groups):
    return actor.role in groups
