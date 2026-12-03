"""The adapters of the deployment runner: the Azure CLI, the Fabric API, the Eventhouse and OneLake.

Every call to the outside goes through one of these four, which is where the tests and the offline rehearsal put
their stand-ins. Tokens come from the Azure CLI's sign-in, are handed to the redactor at once, are kept in memory
only, and are sent to the service they were asked for and nowhere else.

The request handling here (waiting on 429, asking a hung read again, keeping the address of a long-running
operation on the API's own host, asking for a fresh token on 401) is carried over from the deployment runner of
this lab's sister demo, where each of those was added after it happened on a real tenant.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

from .core import Blocked, Redactor, StepFailed, StillRunning

FABRIC_RESOURCE = "https://api.fabric.microsoft.com"
STORAGE_RESOURCE = "https://storage.azure.com"
POWERBI_RESOURCE = "https://analysis.windows.net/powerbi/api"
POWERBI_API = "https://api.powerbi.com"
ONELAKE = "https://onelake.dfs.fabric.microsoft.com"
JOB_DONE = {"Completed", "Failed", "Cancelled", "Deduped"}
UNREACHED, TRIES = "NotReached", 3


class CloudError(StepFailed):
    """Azure or Fabric refused, or could not be reached. The text is for the person and holds no secret."""

    def __init__(self, text: str, status: int | None = None, code: str = ""):
        super().__init__(text)
        self.status, self.code = status, code


def api_address(api: str, url: str) -> str:
    """The address to ask, on the Fabric API itself. An accepted request names where to ask for its result; Fabric has
    named a regional host there. The operation is the same and is documented on the API, so an address of one of the
    two documented forms is asked on the API. Any other address on another host is refused: the token goes nowhere else."""
    base, asked = urllib.parse.urlsplit(api.rstrip("/")), urllib.parse.urlsplit(url)
    if asked[:2] == base[:2]:
        return url
    known = re.fullmatch(re.escape(base.path) + r"(/operations/[^/]+(?:/result)?|/workspaces/[^/]+/items/[^/]+/jobs/instances/[^/]+)/?", asked.path)
    if not known:
        raise CloudError(f"The Fabric API pointed to another address ({asked.netloc}). Stopped.")
    return f"{api.rstrip('/')}{known[1]}"


def _parse(raw: bytes):
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {"message": raw[:300].decode("utf-8", "replace")}


def _said(status: int, payload) -> str:
    payload = payload if isinstance(payload, dict) else {}
    text = f"The Fabric API answered {status}" + (f": {payload['errorCode']}" if payload.get("errorCode") else "")
    if payload.get("message"):
        text += f". It said: {str(payload['message'])[:400]}"
    more = payload.get("moreDetails") or []
    if more and isinstance(more, list) and isinstance(more[0], dict) and more[0].get("message"):
        text += f" ({str(more[0]['message'])[:300]})"
    if payload.get("requestId"):
        text += f" (request {payload['requestId']})"
    return text


def header(headers: dict, name: str):
    return next((value for key, value in headers.items() if key.lower() == name.lower()), None)


class Az:
    """The Azure CLI, with the sign-in the operator made. The runner reads with it and asks it for tokens. It makes
    and changes no Azure resource."""

    def __init__(self, redact: Redactor, run=subprocess.run):
        self._redact, self._run = redact, run
        self.subscription = ""

    def _call(self, args: list, timeout: int):
        full = ["az", *args] + (["--subscription", self.subscription] if self.subscription and args[:1] == ["account"] and "get-access-token" in args else [])
        if os.name == "nt":              # on Windows the CLI is az.cmd, which a process can start by its full path only. Not tried: see docs/22
            full[0] = shutil.which("az") or "az"
        try:
            return self._run(full, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        except FileNotFoundError:
            raise Blocked("The Azure CLI (az) is not installed on this computer.", "Install it (https://aka.ms/azure-cli), run `az login`, then run this again.") from None
        except subprocess.TimeoutExpired:
            raise CloudError(f"az {' '.join(args[:3])} did not answer within {timeout} seconds.") from None

    def account(self) -> dict:
        result = self._call(["account", "show", "--output", "json"], 60)
        if result.returncode != 0:
            raise Blocked("The Azure CLI is not signed in.", "az login\nThen run this again.")
        return json.loads(result.stdout)

    def token(self, resource: str) -> str:
        result = self._call(["account", "get-access-token", "--resource", resource, "--query", "accessToken", "--output", "tsv"], 120)
        token = result.stdout.strip()
        if result.returncode != 0 or not token:
            tail = " | ".join(row for row in (result.stderr or "").strip().splitlines()[-4:] if row.strip())[:600]
            raise Blocked(self._redact(f"The Azure CLI gave no token for {resource}: {tail}"), f"az login --scope {resource}/.default\nThen run this again.")
        self._redact.learn(token)
        return token


class Fabric:
    """The Fabric REST API. Waits and repeats on 429, asks a read again when a connection hangs, and renews its token."""
    FRESH_SECONDS = 1200

    def __init__(self, az: Az, api: str, poll_seconds: float = 5.0, sleep=time.sleep, clock=time.monotonic, opener=urllib.request.urlopen):
        self.api = api.rstrip("/")
        address = urllib.parse.urlsplit(self.api)
        if address.scheme != "https":
            raise CloudError(f"FABRIC_API is {self.api}. A token is sent over https only.")
        self._az, self._poll, self._sleep, self._clock, self._open = az, poll_seconds, sleep, clock, opener
        self._token, self._issued = az.token(FABRIC_RESOURCE), clock()

    def _url(self, path: str) -> str:
        return api_address(self.api, path if path.startswith("http") else f"{self.api}/{path.lstrip('/')}")

    def call(self, method: str, path: str, body=None, raw: bytes | None = None):
        """One request. Returns (status, headers, parsed body or None). `raw` sends a file as it is, in place of a JSON body."""
        if self._clock() - self._issued > self.FRESH_SECONDS:
            self._token, self._issued = self._az.token(FABRIC_RESOURCE), self._clock()
        data = raw if raw is not None else None if body is None else json.dumps(body).encode("utf-8")
        lost, renewed = 0, False
        for attempt in range(4 + TRIES):
            request = urllib.request.Request(self._url(path), data=data, method=method)
            request.add_header("Authorization", f"Bearer {self._token}")
            if raw is not None:
                request.add_header("Content-Type", "application/octet-stream")
            elif data is not None:
                request.add_header("Content-Type", "application/json")
            elif method == "POST":
                request.add_header("Content-Length", "0")
            try:
                with self._open(request, timeout=20 if method == "GET" and lost < TRIES - 1 else 90) as response:
                    return response.status, dict(response.headers.items()), _parse(response.read())
            except urllib.error.HTTPError as error:
                payload = _parse(error.read())
                if error.code == 429 and attempt < 3 + lost:
                    self._sleep(min(float(error.headers.get("Retry-After") or 5), 60.0))
                    continue
                if error.code == 401 and not renewed:      # a request Fabric did not act on: made once more with a new token
                    self._token, self._issued, renewed = self._az.token(FABRIC_RESOURCE), self._clock(), True
                    continue
                raise CloudError(_said(error.code, payload), error.code, (payload or {}).get("errorCode", "") if isinstance(payload, dict) else "") from None
            except urllib.error.URLError as error:        # raised before the request was sent: Fabric has not acted on anything
                lost += 1
                if lost < TRIES:
                    self._sleep(2.0 * lost)
                    continue
                raise CloudError(f"Could not reach the Fabric API at {self.api}, in {lost} tries: {error.reason}", code=UNREACHED) from None
            except OSError as error:                       # raised while waiting for the answer: only a read is asked again
                lost += 1
                if method == "GET" and lost < TRIES:
                    self._sleep(2.0 * lost)
                    continue
                raise CloudError(f"The Fabric API did not answer a request it was sent ({method}): {error}", code=UNREACHED) from None
        raise CloudError("The Fabric API kept answering 429 (too many requests). Try again in a few minutes.")

    def get(self, path: str):
        return self.call("GET", path)[2]

    def listing(self, path: str) -> list:
        out, url = [], path
        while url:
            page = self.get(url) or {}
            out.extend(page.get("value", []))
            url = page.get("continuationUri")
        return out


def http(method: str, url: str, token: str, body=None, timeout: int = 90, sleep=time.sleep):
    """One request outside the Fabric API. Returns (status, raw body). The token goes over https only."""
    if urllib.parse.urlsplit(url).scheme != "https":
        raise CloudError(f"Refused to send a token to {url}: not https.")
    data = None if body is None else json.dumps(body).encode("utf-8")
    for attempt in range(1, TRIES + 1):
        request = urllib.request.Request(url, data=data, method=method)
        request.add_header("Authorization", f"Bearer {token}")
        if data is not None:
            request.add_header("Content-Type", "application/json; charset=utf-8")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()
        except (urllib.error.URLError, OSError) as error:
            if attempt == TRIES or (method != "GET" and not isinstance(error, urllib.error.URLError)):
                raise CloudError(f"Could not reach {urllib.parse.urlsplit(url).netloc}: {getattr(error, 'reason', error)}", code=UNREACHED) from None
        sleep(2.0 * attempt)


class OneLake:
    """Reads one small file from the Lakehouse over the OneLake API: the result that notebook 90 writes."""

    def __init__(self, az: Az, request=http):
        self._az, self._request = az, request

    def read(self, workspace_id: str, item_id: str, path: str) -> bytes | None:
        status, raw = self._request("GET", f"{ONELAKE}/{workspace_id}/{item_id}/{path.lstrip('/')}", self._az.token(STORAGE_RESOURCE), timeout=60)
        return raw if status == 200 else None


class PowerBI:
    """Two calls of the Power BI REST API, for one thing: a semantic model is refreshed once after it is created, and the
    refresh is waited for. The token for Power BI goes to this API and nowhere else."""

    def __init__(self, az: Az, api: str = POWERBI_API, request=http):
        self._az, self._api, self._request = az, api.rstrip("/"), request

    def _url(self, workspace_id: str, model_id: str) -> str:
        return f"{self._api}/v1.0/myorg/groups/{workspace_id}/datasets/{model_id}/refreshes"

    def refresh(self, workspace_id: str, model_id: str) -> None:
        status, raw = self._request("POST", self._url(workspace_id, model_id), self._az.token(POWERBI_RESOURCE), {"notifyOption": "NoNotification"})
        if status not in (200, 202):
            raise CloudError("Power BI did not take the refresh. " + _said(status, _parse(raw)), status)

    def latest(self, workspace_id: str, model_id: str) -> dict:
        """The newest entry of the model's refresh history, or nothing when it has never been refreshed."""
        status, raw = self._request("GET", self._url(workspace_id, model_id) + "?$top=1", self._az.token(POWERBI_RESOURCE))
        if status != 200:
            raise CloudError("Power BI did not give the refresh history. " + _said(status, _parse(raw)), status)
        return ((_parse(raw) or {}).get("value") or [{}])[0]


# --------------------------------------------------------------------------- long-running work, journalled
def operation(ctx, key: str, start):
    """A Fabric call that may answer 202. Its address is kept in the checkpoint before the first wait, so that an apply
    that is interrupted, or gives up waiting, asks about the same operation next time and starts no second one.

    start() makes the request and returns (status, headers, body)."""
    step, fabric = ctx.current, ctx.fabric
    location = (ctx.state.pending(step).get(key) or {}).get("location")
    if not location:
        status, headers, payload = start()
        if status != 202:
            return payload
        location = header(headers, "Location")
        if not location:
            raise CloudError("Fabric accepted the request and did not say where to ask for the result.")
        location = api_address(fabric.api, location)
        ctx.state.set_pending(step, key, {"location": location})
    deadline = ctx.clock() + ctx.options.limits["operation"]
    while True:
        try:
            state = fabric.get(location) or {}
        except CloudError as error:
            if error.status == 404:              # Fabric has forgotten the operation: the step looks for the result itself
                ctx.state.clear_pending(step, key)
                return None
            raise
        if state.get("status") == "Succeeded":
            ctx.state.clear_pending(step, key)
            try:
                return fabric.get(location.rstrip("/") + "/result")
            except CloudError as error:
                if error.status in (400, 404):   # an operation without a result, such as an update
                    return None
                raise
        if state.get("status") in ("Failed", "Undefined"):
            ctx.state.clear_pending(step, key)
            error = state.get("error") or {}
            raise CloudError(f"Fabric says the operation failed: {error.get('errorCode', '')} {error.get('message', '')}".strip())
        if ctx.clock() >= deadline:
            raise StillRunning(f"'{key}' is still running in Fabric after {ctx.options.limits['operation']} seconds.")
        ctx.sleep(ctx.options.limits["poll"])


def _runs(instances: list) -> str:
    return "; ".join(f"{one.get('id')} ({one.get('status')}, started {one.get('startTimeUtc') or 'not yet'})" for one in instances) or "none"


def run_job(ctx, workspace_id: str, item_id: str, name: str, job_type: str, parameters: dict | None = None) -> dict:
    """Runs a notebook or a pipeline as a job and waits for it, within a limit. Returns the finished job.

    One run for one step, and only a run the runner knows to be its own:

    - Before the request leaves, the intent is written to the checkpoint. When Fabric answers, the run's ID replaces it.
    - A run whose ID is in the checkpoint is asked about, also after it has finished; no second run is started.
    - An intent without an ID means an earlier apply ended between the request and the answer. Whether Fabric took the
      request is then not known, and Fabric gives a request no key by which its run could be recognised. The job
      writes data, so the runner neither starts another run nor takes one it finds: a person says which run it was
      (--adopt-job) or that there was none (--resubmit).
    - A run in progress that the checkpoint knows nothing of is somebody's, not the runner's.
    """
    step, fabric = ctx.current, ctx.fabric
    base = f"workspaces/{workspace_id}/items/{item_id}/jobs/instances"
    pending = ctx.state.pending(step).get("job") or {}
    job, adopt, again = pending.get("id"), ctx.options.adopt.get(step), step in ctx.options.resubmit
    if not job and adopt:
        if not any(one.get("id") == adopt for one in fabric.listing(base)):
            raise Blocked(f"--adopt-job {step}={adopt}: Fabric has no run of {name} with that ID.", f"Runs it lists: {_runs(fabric.listing(base))}")
        job = adopt
        ctx.say(f"      taking run {job} of {name} for this step, as you said")
    elif not job and pending.get("intent") and not again:
        since = [one for one in fabric.listing(base) if (one.get("startTimeUtc") or "9") >= pending.get("at", "")[:19]]
        raise Blocked(f"An earlier apply set out to run {name} at {pending.get('at')} and ended before it learned whether Fabric took the request. "
                      f"Runs that Fabric lists since then: {_runs(since)}.",
                      f"If one of them is that run:   --adopt-job {step}=ID\nIf the request never arrived:  --resubmit {step}\n"
                      "Then run the same apply again, with that option added. The runner does neither by itself: the job writes data.")
    elif not job and not again:
        active = [one for one in fabric.listing(base) if one.get("status") in ("NotStarted", "InProgress")]
        if active:
            raise Blocked(f"A run of {name} is under way in Fabric that this deployment has no record of: {_runs(active)}.",
                          "If you started it in the browser, wait for it to end or cancel it (Monitor, the row In progress, Cancel), then run the same apply again.\n"
                          f"Only if an apply of yours started it and was cut off:   --adopt-job {step}={active[0].get('id')}")
    if not job:
        ctx.state.set_pending(step, "job", {"intent": "run", "item": name, "at": ctx.state.stamp()})
        body = {"executionData": {"parameters": parameters}} if parameters else None
        status, headers, _ = fabric.call("POST", f"{base}?jobType={job_type}", body)
        job = (header(headers, "Location") or "").rstrip("/").rsplit("/", 1)[-1]
        if status != 202 or not job:
            raise CloudError(f"Fabric answered {status} to the request to run {name}, without a job to ask about.")
    ctx.state.set_pending(step, "job", {"id": job, "item": name, "at": pending.get("at") or ctx.state.stamp()})
    deadline = ctx.clock() + ctx.options.limits["job"]
    while True:
        instance = fabric.get(f"{base}/{job}") or {}
        if instance.get("status") in JOB_DONE:
            break
        if ctx.clock() >= deadline:
            raise StillRunning(f"The run of {name} ({job}) is {instance.get('status', 'not answering')} after {ctx.options.limits['job']} seconds.")
        ctx.sleep(ctx.options.limits["poll"])
    if instance.get("status") != "Completed":
        ctx.state.clear_pending(step, "job")
        reason = instance.get("failureReason") or {}
        raise CloudError(ctx.redact(f"The run of {name} ended as {instance.get('status')}: {reason.get('errorCode', '')} {str(reason.get('message', ''))[:500]}".strip()))
    ctx.state.settle(step, "job", **{f"job:{name}": {"id": job, "status": "Completed", "started": instance.get("startTimeUtc"), "ended": instance.get("endTimeUtc")}})
    return instance
