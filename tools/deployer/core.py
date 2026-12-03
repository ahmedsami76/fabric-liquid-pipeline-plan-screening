"""The engine of the deployment runner: steps, what is known about them, a plan that can be approved, and apply.

A step looks before it acts. Its probe asks the outside what is there and answers one of:

    done         it is there
    todo         it is not there yet
    blocked      it cannot be made until a person does something, and what
    unverified   the runner could not look; that does not stop a deployment

A plan is the table of every step with what the runner would do. Its digest covers who, where, which options were
allowed and every file that changes what a step does; `apply --approve DIGEST` runs only the plan that was shown.
Apply runs the steps in order and stops at the first that needs a person, fails, or is still running. Run again,
it looks first and continues where it stopped.

What the engine never does: delete anything, change a tenant setting, create or resize a capacity, print or store
a token, a key or a connection string, or call a step complete because a command returned.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

EXIT_OK, EXIT_FAILED, EXIT_REFUSED, EXIT_BLOCKED, EXIT_RUNNING, EXIT_INTERRUPTED = 0, 1, 2, 3, 4, 130
WORDS = {"done": "done", "confirmed": "confirmed by you", "unchecked": "NOT CHECKED", "run": "will run", "operator": "YOUR STEP",
         "needs": "needs approval", "blocked": "BLOCKED", "drift": "DRIFT, will be redone", "optional": "optional, yours", "later": "after the steps above"}


class Refused(Exception):
    """The runner will not do what was asked, and why. Nothing was changed."""


class Blocked(Exception):
    """A person has to do something before this step can go on."""

    def __init__(self, detail: str, action: str = ""):
        super().__init__(detail)
        self.detail, self.action = detail, action


class StillRunning(Exception):
    """Something the step started is still under way in Fabric. Nothing is lost; run the same apply again later."""


class StepFailed(Exception):
    """The step failed. The text is for the person and holds no secret."""


# ------------------------------------------------------------------------------------------- redaction
class Redactor:
    """Takes tokens, keys and connection strings out of every line before it is shown or stored."""
    PATTERNS = (re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"),
                re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{20,}"),
                re.compile(r"(?i)((?:SharedAccessKey|AccountKey|SharedAccessSignature|sig|password|pwd|client_secret)\s*=\s*)[^;&\s\"']+"),
                re.compile(r"(?i)Endpoint=sb://[^\s\"']+"))

    def __init__(self):
        self._known: set = set()

    def learn(self, secret: str) -> None:
        if secret and len(secret) >= 8:
            self._known.add(secret)

    def __call__(self, text: str) -> str:
        text = str(text)
        for secret in sorted(self._known, key=len, reverse=True):
            text = text.replace(secret, "[redacted]")
        for number, pattern in enumerate(self.PATTERNS):
            text = pattern.sub(lambda match: (match.group(1) if number in (1, 2) else "") + "[redacted]", text)
        return text


# ----------------------------------------------------------------------------------------------- state
class State:
    """The checkpoint of one deployment: .deploy/<suffix>/state.json. Written whole, through a temporary file."""

    def __init__(self, path: Path, redact: Redactor | None = None):
        self.path, self._redact = Path(path), redact or Redactor()
        self.data = {"version": 1, "target": {}, "steps": {}, "pending": {}, "confirmed": {}, "choices": {}}
        if self.path.exists():
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))

    @staticmethod
    def stamp() -> str:
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = self._redact(json.dumps(self.data, indent=1, sort_keys=True))
        temporary = self.path.with_suffix(".json.part")
        temporary.write_text(text + "\n", encoding="utf-8")
        os.replace(temporary, self.path)

    def step(self, step_id: str) -> dict:
        return self.data["steps"].get(step_id, {})

    def mark(self, step_id: str, status: str, **more) -> None:
        entry = self.data["steps"].setdefault(step_id, {})
        entry.update(status=status, at=self.stamp(), **more)
        self.save()

    def pending(self, step_id: str) -> dict:
        return self.data["pending"].get(step_id, {})

    def set_pending(self, step_id: str, key: str, value: dict) -> None:
        self.data["pending"].setdefault(step_id, {})[key] = value
        self.save()

    def clear_pending(self, step_id: str, key: str) -> None:
        self.data["pending"].get(step_id, {}).pop(key, None)
        self.save()

    def settle(self, step_id: str, key: str, **evidence) -> None:
        """Takes something off the list of what is under way and writes down what came of it, in one write."""
        self.data["pending"].get(step_id, {}).pop(key, None)
        self.data["steps"].setdefault(step_id, {}).setdefault("evidence", {}).update(evidence)
        self.save()

    def confirm(self, step_id: str) -> None:
        self.data["confirmed"][step_id] = self.stamp()
        self.save()

    @property
    def target(self) -> dict:
        return self.data["target"]

    def set_target(self, **values) -> None:
        self.data["target"].update(values)
        self.save()


def process_runs(pid: int) -> bool:
    """Whether a process with this number exists on this computer. It only asks. On Windows os.kill would end the
    process instead of asking, so Windows is asked through its own call."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
        kernel.GetExitCodeProcess.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
        kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
        handle = kernel.OpenProcess(0x1000, 0, pid)                       # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259      # STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)                                                   # signal 0: nothing is sent, the process is only looked up
    except ProcessLookupError:
        return False
    except PermissionError:                                               # it exists, and belongs to somebody else
        return True
    except OSError:
        return False
    return True


class Lock:
    """One apply at a time for a deployment."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def __enter__(self):
        if self.path.exists():
            try:
                pid = int(self.path.read_text(encoding="utf-8").split()[0])
            except (ValueError, IndexError, OSError):
                pid = 0                                                   # not a lock this runner wrote: it holds nothing
            if pid != os.getpid() and process_runs(pid):
                raise Refused(f"Another apply of this deployment is running (process {pid}). Wait for it, or stop it, then run again.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(f"{os.getpid()} {State.stamp()}\n", encoding="utf-8")
        return self

    def __exit__(self, *_):
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass


# ----------------------------------------------------------------------------------------------- steps
@dataclass
class Probe:
    state: str
    detail: str = ""
    action: str = ""
    evidence: dict = field(default_factory=dict)


def done(detail: str = "", **evidence) -> Probe:
    return Probe("done", detail, evidence=evidence)


def todo(detail: str = "") -> Probe:
    return Probe("todo", detail)


def blocked(detail: str, action: str = "") -> Probe:
    return Probe("blocked", detail, action)


def unverified(detail: str) -> Probe:
    return Probe("unverified", detail)


def after(step_id: str) -> Probe:
    return Probe("todo", f"after {step_id}")


@dataclass
class Step:
    id: str
    phase: str
    title: str
    probe: object                       # ctx -> Probe
    act: object = None                  # ctx -> None; None for a step that a person does, or that is only looked at
    manual: str = ""                    # what the person does, for a step without act
    needs: tuple = ()                   # approvals and opt-ins the step waits for, such as "preview:ontology"
    optional: bool = False              # yours, when you want it; never stops an apply
    writes: str = ""                    # what the step creates or changes, in words
    witness: str = ""                   # the later step that proves this one, when nothing can be looked at from outside


@dataclass
class Options:
    granted: set = field(default_factory=set)
    confirm: set = field(default_factory=set)
    offline: bool = False
    no_input: bool = False
    up_to: str = ""
    adopt: dict = field(default_factory=dict)
    resubmit: set = field(default_factory=set)
    limits: dict = field(default_factory=lambda: {"operation": 900, "job": 3600, "poll": 10, "sql_endpoint": 600, "environment": 2400, "refresh": 900})


@dataclass
class Line:
    step: Step
    probe: Probe
    decision: str
    missing: list = field(default_factory=list)


class Context:
    """Everything a step may use. The tests and the offline rehearsal put stand-ins in place of the adapters."""

    def __init__(self, root: Path, cfg: dict, env_file: Path, state: State, options: Options, redact: Redactor, az, fabric, onelake,
                 out=None, clock=time.monotonic, sleep=time.sleep):
        self.root, self.cfg, self.env_file, self.state, self.options, self.redact = Path(root), cfg, Path(env_file), state, options, redact
        self.az, self.fabric, self.onelake = az, fabric, onelake
        self.powerbi = None                 # set by the command line: Power BI for the one refresh, or its stand-in
        self.out, self.clock, self.sleep = out, clock, sleep
        self.cache: dict = {}
        self.current = ""

    def say(self, text: str = "") -> None:
        print(self.redact(text), file=self.out, flush=True)

    def remember(self, key: str, make):
        if key not in self.cache:
            self.cache[key] = make()
        return self.cache[key]

    def set_cfg(self, **values) -> None:
        """Writes settings the runner has learned (an ID it looked up) into the deployment's settings file."""
        from .names import read_env, write_env
        self.cfg.update(values)
        stored = read_env(self.env_file) if self.env_file.exists() else {}
        stored.update(values)
        write_env(self.env_file, stored)


def explain_need(need: str) -> str:
    kind, _, name = need.partition(":")
    if kind == "preview":
        return f"your opt-in to a preview feature:   --allow-preview {name}"
    if kind == "flag":
        return f"the option:   --{name}"
    return need


def look(ctx: Context, step: Step) -> Probe:
    ctx.current = step.id
    try:
        probe = step.probe(ctx)
    except Blocked as stop:
        probe = Probe("blocked", stop.detail, stop.action)
    except StepFailed as failure:
        probe = unverified(f"could not look: {failure}")
    ctx.current = ""
    return probe


def decide(ctx: Context, step: Step, probe: Probe) -> Line:
    saved = ctx.state.step(step.id)
    missing = [need for need in step.needs if need not in ctx.options.granted]
    if probe.state == "done":
        return Line(step, probe, "done")
    if probe.state == "unverified":
        return Line(step, probe, "unchecked")
    if missing:
        return Line(step, probe, "needs", missing)
    if step.optional:
        return Line(step, probe, "optional")
    if probe.state == "blocked":
        return Line(step, probe, "blocked")
    if step.act is None:
        if step.id in ctx.state.data["confirmed"] or step.id in ctx.options.confirm:
            return Line(step, probe, "confirmed")
        return Line(step, probe, "operator" if step.manual else "later")
    if saved.get("status") == "complete" and not probe.detail.startswith("after "):
        return Line(step, probe, "drift")
    return Line(step, probe, "run")


def make_plan(ctx: Context, steps: list) -> list:
    return [decide(ctx, step, look(ctx, step)) for step in steps]


def file_digest(paths: list) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path.name).encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def plan_record(ctx: Context, lines: list) -> dict:
    """What an approval covers, written out. Whether a step is done already is not part of it, so the same approval
    resumes an interrupted apply, and neither is what you confirm as done, which is your own statement at apply time.
    Drift is part of it, and so is everything a person could change between plan and apply: a setting, a file of the
    package, the runner itself, the sign-in, an option."""
    target = ctx.state.target
    return {"format": 1, "deployment": ctx.cfg.get("DEPLOYMENT_SUFFIX"), "offline": ctx.options.offline, "operator": target.get("user", ""),
            "tenant_id": target.get("tenant_id", ""), "capacity": ctx.cfg.get("FABRIC_CAPACITY_ID") or ctx.cfg.get("FABRIC_CAPACITY_NAME", ""),
            "workspace": ctx.cfg.get("FABRIC_WORKSPACE_NAME"), "api": ctx.cfg.get("FABRIC_API"),
            "approvals_and_opt_ins": sorted(ctx.options.granted), "up_to": ctx.options.up_to,
            "steps": [line.step.id for line in lines], "drift": sorted(line.step.id for line in lines if line.decision == "drift"),
            "package": file_digest([ctx.root / "fabric" / "manifest.json", ctx.root / "config" / "lab.json"]),
            "runner": file_digest(sorted((ctx.root / "tools" / "deployer").glob("*.py")) + [ctx.root / "tools" / "fabric_spec.py"])}


def plan_digest(record: dict) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:12]


def save_plan(ctx: Context, record: dict) -> str:
    digest = plan_digest(record)
    folder = ctx.env_file.parent / "plans"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{digest}.json").write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return digest


def plan_differences(ctx: Context, approved: str, record: dict) -> list:
    """What differs between the plan that was approved and the plan as it would be now, in words."""
    saved = ctx.env_file.parent / "plans" / f"{approved}.json"
    if not saved.exists():
        return [f"no plan {approved} was made for this deployment"]
    old = json.loads(saved.read_text(encoding="utf-8"))
    names = {"operator": "the signed-in user", "tenant_id": "the tenant", "capacity": "the capacity", "approvals_and_opt_ins": "the options allowed",
             "package": "a file of the package (fabric/ or config/lab.json)", "runner": "the runner's own code", "drift": "what has changed outside the runner",
             "steps": "the list of steps", "up_to": "--up-to", "workspace": "the workspace name",
             "offline": "offline rehearsal or not", "api": "the Fabric API address", "deployment": "the deployment"}
    return [f"{names.get(key, key)}: was {old.get(key)!r}, is {record.get(key)!r}" for key in sorted(set(old) | set(record)) if old.get(key) != record.get(key)]


def manual_text(ctx: Context, step: Step, probe: Probe) -> str:
    text = probe.action or step.manual
    if step.act is None and step.manual and not step.optional:
        text += f"\nWhen it is done:   --confirm {step.id}"
    return text


def print_plan(ctx: Context, lines: list, digest: str = "") -> None:
    """The table of steps. With a digest it is a plan that can be approved."""
    phase = None
    pad = max(len(line.step.id) for line in lines) + 2
    for line in lines:
        if line.step.phase != phase:
            phase = line.step.phase
            ctx.say(f"\n{phase}")
        ctx.say(f"  {line.step.id:<{pad}} {WORDS[line.decision]:<22} {line.step.title}")
        gap = f"  {'':<{pad}} {'':<22}   "
        if line.probe.detail and line.decision in ("done", "confirmed", "unchecked", "blocked", "drift") and not line.probe.detail.startswith("after "):
            ctx.say(gap + line.probe.detail)
        if line.decision == "run" and line.probe.detail and not line.probe.detail.startswith("after "):
            ctx.say(gap + "now: " + line.probe.detail)
        if line.decision in ("run", "drift") and line.step.writes:
            ctx.say(gap + "changes: " + line.step.writes)
        for need in line.missing if line.decision == "needs" else []:
            ctx.say(gap + "needs " + explain_need(need))
        if line.decision in ("operator", "blocked", "optional"):
            for row in manual_text(ctx, line.step, line.probe).splitlines():
                ctx.say(gap + "> " + row)
    counts = {word: sum(1 for line in lines if line.decision == word) for word in WORDS}
    ctx.say(f"\n{counts['done']} done, {counts['confirmed']} confirmed by you, {counts['unchecked']} not checked, "
            f"{counts['run'] + counts['drift'] + counts['later']} for the runner, {counts['operator']} for you, "
            f"{counts['needs']} waiting for an approval, {counts['blocked']} blocked, {counts['optional']} optional.")
    if counts["unchecked"]:
        ctx.say("NOT CHECKED: the runner could not read it. It does not stop the deployment; the step that depends on it says so if it fails.")
    if digest:
        ctx.say(f"Plan {digest}")


def _stop(ctx: Context, step: Step, probe: Probe) -> int:
    ctx.say(f"\nBLOCKED  {step.id}: {step.title}")
    if probe.detail:
        ctx.say(f"  {probe.detail}")
    for row in manual_text(ctx, step, probe).splitlines():
        ctx.say(f"  > {row}")
    return EXIT_BLOCKED


def _wait_for(ctx: Context, step: Step, tries: int = 6) -> Probe:
    """Looks until the step's result is there, a few times: Fabric's catalog can be seconds behind a creation."""
    probe = look(ctx, step)
    for _ in range(tries):
        if probe.state != "todo":
            break
        ctx.sleep(ctx.options.limits["poll"])
        ctx.cache.clear()
        probe = look(ctx, step)
    return probe


def apply(ctx: Context, steps: list) -> int:
    """Runs the steps in order and stops at the first that needs a person, fails, or is still running."""
    for step in steps:
        probe = look(ctx, step)
        saved = ctx.state.step(step.id)
        if probe.state in ("done", "unverified"):
            if saved.get("status") != "complete":
                ctx.state.mark(step.id, "complete", detail=probe.detail, evidence={**saved.get("evidence", {}), **probe.evidence}, verified=probe.state == "done")
            ctx.say(f"{'done    ' if probe.state == 'done' else 'unchecked'} {step.id}" + (f": {probe.detail}" if probe.detail else ""))
            continue
        missing = [need for need in step.needs if need not in ctx.options.granted]
        if missing:
            ctx.say(f"skipped  {step.id}: waits for " + "; ".join(explain_need(need) for need in missing))
            continue
        if step.optional:
            ctx.say(f"optional {step.id}: {step.title} (yours, when you want it)")
            continue
        if probe.state == "blocked":
            return _stop(ctx, step, probe)
        if step.act is None:
            if step.id in ctx.state.data["confirmed"] or step.id in ctx.options.confirm:
                if step.id not in ctx.state.data["confirmed"]:
                    ctx.state.confirm(step.id)
                ctx.state.mark(step.id, "complete", detail="confirmed by you", verified=False)
                ctx.say(f"confirmed {step.id}: by you")
                continue
            return _stop(ctx, step, Probe("blocked", probe.detail or "This step is yours."))
        ctx.say(f"\nrunning  {step.id}: {step.title}")
        ctx.current = step.id
        ctx.state.mark(step.id, "running", attempts=saved.get("attempts", 0) + 1)
        try:
            step.act(ctx)
        except Blocked as stop:
            ctx.state.mark(step.id, "blocked", detail=stop.detail)
            return _stop(ctx, step, Probe("blocked", stop.detail, stop.action))
        except StillRunning as wait:
            ctx.say(f"waiting  {step.id}: {wait}")
            ctx.say("  Nothing is lost. Run the same apply again later: it asks about what is under way before anything else.")
            return EXIT_RUNNING
        except StepFailed as failure:
            ctx.state.mark(step.id, "failed", detail=str(failure))
            ctx.say(f"FAILED   {step.id}: {failure}")
            return EXIT_FAILED
        finally:
            ctx.current = ""
        ctx.cache.clear()
        probe = _wait_for(ctx, step)
        if probe.state == "blocked":
            return _stop(ctx, step, probe)
        if probe.state == "todo" and step.witness:
            ctx.state.mark(step.id, "complete", detail=f"ran to the end; proven by {step.witness}", verified=False)
            ctx.say(f"done     {step.id}: ran to the end. Nothing to look at from outside; {step.witness} proves it")
            continue
        if probe.state not in ("done", "unverified"):
            ctx.state.mark(step.id, "failed", detail=f"ran without an error, and the result is not there: {probe.detail}")
            ctx.say(f"FAILED   {step.id}: the step ran without an error, and its result is not there. {probe.detail}")
            return EXIT_FAILED
        ctx.state.mark(step.id, "complete", detail=probe.detail, evidence={**ctx.state.step(step.id).get("evidence", {}), **probe.evidence},
                       verified=probe.state == "done")
        ctx.say(f"done     {step.id}" + (f": {probe.detail}" if probe.detail else ""))
    return EXIT_OK
