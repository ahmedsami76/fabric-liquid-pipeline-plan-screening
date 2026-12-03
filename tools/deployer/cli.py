"""The command line of the deployment runner.

    python tools/deploy.py preflight                      look at this computer, the sign-in and the capacities; change nothing
    python tools/deploy.py plan --new --capacity NAME     start a deployment and show its plan
    python tools/deploy.py plan                           show the plan of the current deployment again
    python tools/deploy.py apply --approve DIGEST         run the plan that was shown
    python tools/deploy.py status                         what the checkpoint says, without asking the cloud
    python tools/deploy.py reset-preview                  what a teardown would remove; removes nothing

Options that widen a plan, each given to plan and to apply alike:

    --allow-preview ontology | data-agent | plan          one preview feature each; repeat the option for more
    --enable-thermal-illustration                         the optional thermal illustration, on a file of invented observations
    --up-to preflight | core | report | iq | thermal      stop after a phase
    --offline                                             rehearse against a stand-in workspace on this computer; reaches no network

Exit codes: 0 done, 1 a step failed, 2 refused, 3 a step waits for you, 4 something is still running, 130 interrupted.
Whatever the runner prints ends with the line to run next.

Internal working material. Being able to rehearse the lab on this computer is not an authorization to connect it to a
tenant: running this without --offline is a decision for whoever owns the tenant, and the runner does not make it.
There is no option for an Eventhouse, an eventstream or a source: the event templates of the package are not deployed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import fabric_spec as spec

from . import cloud, core, names, offline, package, steps
from .core import EXIT_BLOCKED, EXIT_FAILED, EXIT_INTERRUPTED, EXIT_OK, EXIT_REFUSED, EXIT_RUNNING, Refused

ROOT = Path(__file__).resolve().parents[2]
PREVIEWS = ("ontology", "data-agent", "plan")
ME = "python tools/deploy.py"


def parser() -> argparse.ArgumentParser:
    out = argparse.ArgumentParser(prog="deploy.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    out.add_argument("verb", choices=("preflight", "plan", "apply", "status", "reset-preview"))
    out.add_argument("--new", action="store_true", help="start a new deployment with a new suffix")
    out.add_argument("--deployment", metavar="SUFFIX", help="work on this deployment instead of the current one")
    out.add_argument("--capacity", metavar="NAME", help="the existing Fabric capacity for the workspace")
    out.add_argument("--approve", metavar="DIGEST", help="the plan to run, as plan printed it")
    out.add_argument("--allow-preview", action="append", default=[], choices=PREVIEWS, metavar="NAME")
    out.add_argument("--enable-thermal-illustration", action="store_true")
    out.add_argument("--confirm", action="append", default=[], metavar="STEP", help="you did this step by hand")
    out.add_argument("--up-to", choices=("preflight", "core", "report", "iq", "thermal"), default="")
    out.add_argument("--adopt-job", action="append", default=[], metavar="STEP=JOB")
    out.add_argument("--resubmit", action="append", default=[], metavar="STEP")
    out.add_argument("--offline", action="store_true")
    out.add_argument("--no-input", action="store_true", help="accepted for unattended use; the runner never asks a question anyway")
    out.add_argument("--save-profile", action="store_true", help="remember the capacity for the next new deployment")
    out.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    return out


def options_text(args) -> str:
    parts = [f"--allow-preview {name}" for name in sorted(set(args.allow_preview))]
    parts += ["--enable-thermal-illustration"] if args.enable_thermal_illustration else []
    parts += [f"--up-to {args.up_to}"] if args.up_to else []
    parts += ["--offline"] if args.offline else []
    parts += [f"--deployment {args.deployment}"] if args.deployment else []
    return (" " + " ".join(parts)) if parts else ""


def deployments(root: Path) -> Path:
    return root / ".deploy"


def start(args, root: Path, say) -> Path:
    """Starts a deployment: a new suffix, its folder and its settings."""
    base = deployments(root)
    profile = base / "profiles" / ("offline.json" if args.offline else "default.json")
    capacity = args.capacity or (json.loads(profile.read_text(encoding="utf-8")).get("capacity", "") if profile.exists() else "")
    if args.offline and not capacity:
        capacity = "offline-capacity"
    for _ in range(50):
        suffix = names.new_suffix()
        if not (base / suffix).exists():
            break
    values = names.generated(suffix)
    values.update(FABRIC_CAPACITY_NAME=capacity, OFFLINE_REHEARSAL="1" if args.offline else "0")
    names.write_env(base / suffix / "demo.env", values)
    (base / "current").write_text(suffix + "\n", encoding="utf-8")
    say(f"Started deployment {suffix}: {'a rehearsal on this computer' if args.offline else 'workspace ' + values['FABRIC_WORKSPACE_NAME']}. "
        f"Its settings and checkpoint are in .deploy/{suffix}/.")
    return base / suffix


def folder_of(args, root: Path) -> Path:
    base = deployments(root)
    suffix = args.deployment or ((base / "current").read_text(encoding="utf-8").strip() if (base / "current").exists() else "")
    if not suffix:
        raise Refused(f"There is no deployment yet. Start one:\n{ME} plan --new --capacity NAME" + (" --offline" if args.offline else ""))
    if not names.valid_suffix(suffix) or not (base / suffix / "demo.env").exists():
        raise Refused(f"There is no deployment {suffix} here (.deploy/{suffix}/demo.env is not there).")
    cfg = names.read_env(base / suffix / "demo.env")
    if cfg.get(names.REPOSITORY_KEY) != names.REPOSITORY:
        raise Refused(f"Deployment {suffix} was made with {cfg.get(names.REPOSITORY_KEY) or 'another repository'}, not with {names.REPOSITORY}. "
                      "This runner continues only what it started.")
    if (cfg.get("OFFLINE_REHEARSAL") == "1") != bool(args.offline):
        raise Refused(f"Deployment {suffix} is {'a rehearsal: add --offline' if cfg.get('OFFLINE_REHEARSAL') == '1' else 'not a rehearsal: leave --offline out'}. "
                      "A rehearsal never becomes a deployment, and a deployment is never rehearsed over.")
    return base / suffix


def context(args, folder: Path, root: Path) -> core.Context:
    redact, out = core.Redactor(), getattr(args, "out", None)
    cfg = names.read_env(folder / "demo.env")
    if args.capacity and args.capacity != cfg.get("FABRIC_CAPACITY_NAME"):
        cfg.update(FABRIC_CAPACITY_NAME=args.capacity, FABRIC_CAPACITY_ID="")
        names.write_env(folder / "demo.env", cfg)
    granted = {f"preview:{name}" for name in args.allow_preview} | ({"flag:enable-thermal-illustration"} if args.enable_thermal_illustration else set())
    adopt = {}
    for entry in args.adopt_job:
        step, _, job = entry.partition("=")
        if not job or step in names.PLACEHOLDERS or job in names.PLACEHOLDERS:
            raise Refused(f"--adopt-job takes STEP=JOB with a real step and a real job ID, not {entry!r}.")
        adopt[step] = job
    options = core.Options(granted=granted, confirm=set(args.confirm), offline=args.offline, no_input=args.no_input, up_to=args.up_to, adopt=adopt,
                           resubmit=set(args.resubmit))
    state = core.State(folder / "state.json", redact)
    if args.offline:
        world = offline.World(folder)
        ctx = core.Context(root, cfg, folder / "demo.env", state, options, redact, offline.OfflineAz(), None, offline.OfflineOneLake(world), out,
                           sleep=lambda seconds: None)
        ctx.fabric = offline.OfflineFabric(world, ctx.say)
        ctx.powerbi = offline.OfflinePowerBI(world)
        options.limits.update(poll=0)
    else:
        az = cloud.Az(redact)
        if cfg.get("AZURE_SUBSCRIPTION_ID"):
            az.subscription = cfg["AZURE_SUBSCRIPTION_ID"]
        ctx = core.Context(root, cfg, folder / "demo.env", state, options, redact, az, None, cloud.OneLake(az), out)
        ctx.fabric = _Lazy(lambda: cloud.Fabric(az, cfg.get("FABRIC_API") or names.DEFAULT_API))
        ctx.powerbi = cloud.PowerBI(az, cfg.get("POWERBI_API") or cloud.POWERBI_API)
    return ctx


class _Lazy:
    """The Fabric client, made at its first use: a plan that is refused before it needs the cloud asks for no token."""

    def __init__(self, make):
        self._make, self._made = make, None

    def __getattr__(self, name):
        if self._made is None:
            self._made = self._make()
        return getattr(self._made, name)


def checked_steps(ctx: core.Context, args) -> list:
    known = {step.id for step in steps.catalogue(ctx)}
    for name in list(args.confirm) + list(args.resubmit) + [entry.partition("=")[0] for entry in args.adopt_job]:
        if name in names.PLACEHOLDERS:
            raise Refused(f"{name} is a placeholder. Put the step's name in its place, as the plan prints it.")
        if name not in known:
            raise Refused(f"There is no step {name} in this plan. Steps: {', '.join(sorted(known))}")
    return steps.catalogue(ctx)


def header(ctx: core.Context, args) -> None:
    ctx.say(f"Liquid Pipeline Scenario Lab, deployment {ctx.cfg['DEPLOYMENT_SUFFIX']}" + ("  [OFFLINE REHEARSAL: a stand-in workspace on this computer; no network]" if args.offline else ""))
    ctx.say(f"Workspace: {ctx.cfg['FABRIC_WORKSPACE_NAME']}   Capacity: {ctx.cfg.get('FABRIC_CAPACITY_NAME') or 'not chosen'}")
    ctx.say("The runner creates and updates inside this one workspace. It deletes nothing, changes no tenant setting, makes no capacity, and stores no secret.")
    ctx.say("Internal working material. Synthetic data only. It connects no source and deploys no stream.")


def do_plan(args, root: Path, say) -> int:
    folder = start(args, root, say) if args.new else folder_of(args, root)
    ctx = context(args, folder, root)
    if args.save_profile and ctx.cfg.get("FABRIC_CAPACITY_NAME"):
        profile = deployments(root) / "profiles" / ("offline.json" if args.offline else "default.json")
        profile.parent.mkdir(parents=True, exist_ok=True)
        profile.write_text(json.dumps({"capacity": ctx.cfg["FABRIC_CAPACITY_NAME"]}) + "\n", encoding="utf-8")
    header(ctx, args)
    lines = core.make_plan(ctx, checked_steps(ctx, args))
    digest = core.save_plan(ctx, core.plan_record(ctx, lines))
    core.print_plan(ctx, lines, digest)
    waiting = sorted({need.partition(":")[2] for line in lines for need in line.missing if need.startswith("preview:")})
    if waiting or any("flag:enable-thermal-illustration" in line.missing for line in lines):
        ctx.say("Not in this plan unless you add them: " + ", ".join([f"--allow-preview {name}" for name in waiting]
                                                                  + (["--enable-thermal-illustration"] if not args.enable_thermal_illustration else [])) + ".")
    stopped = [line for line in lines if line.decision == "blocked" and line.step.phase == steps.PREFLIGHT]
    if stopped:
        ctx.say("\nFix what is BLOCKED above, then:")
        ctx.say(f"{ME} plan{options_text(args)}")
        return EXIT_BLOCKED
    if not any(line.decision in ("run", "drift", "later", "operator") for line in lines):
        ctx.say("\nNothing is left for the runner in this plan.")
        ctx.say(f"{ME} status{options_text(args)}")
        return EXIT_OK
    ctx.say("\nTo run exactly this plan:")
    ctx.say(f"{ME} apply --approve {digest}{options_text(args)}")
    return EXIT_OK


def do_apply(args, root: Path, say) -> int:
    folder = folder_of(args, root)
    if not args.approve or args.approve in names.PLACEHOLDERS:
        raise Refused(f"apply runs a plan that was shown and approved. Make the plan, read it, then:\n{ME} plan{options_text(args)}")
    ctx = context(args, folder, root)
    header(ctx, args)
    catalogue = checked_steps(ctx, args)
    record = core.plan_record(ctx, core.make_plan(ctx, catalogue))
    digest = core.plan_digest(record)
    if digest != args.approve:
        differences = core.plan_differences(ctx, args.approve, record)
        raise Refused(f"The plan is now {digest}, and you approved {args.approve}. What differs:\n  - " + "\n  - ".join(differences)
                      + f"\nNothing was changed. Look at the plan as it is now:\n{ME} plan{options_text(args)}")
    ctx.cache.clear()
    again = f"{ME} apply --approve {digest}{options_text(args)}"
    try:
        with core.Lock(folder / "apply.lock"):
            code = core.apply(ctx, catalogue)
    except KeyboardInterrupt:
        ctx.say("\nInterrupted. What was started in Fabric goes on there. The same apply asks about it before anything else:")
        ctx.say(again)
        return EXIT_INTERRUPTED
    if code == EXIT_OK:
        return finish(ctx, args, catalogue)
    waiting = next((step.id for step in catalogue if ctx.state.step(step.id).get("status") != "complete" and step.act is None and step.manual
                    and not step.optional and all(need in ctx.options.granted for need in step.needs)), "")
    ctx.say("")
    if code == EXIT_BLOCKED and waiting:
        ctx.say("When you have done it:")
        ctx.say(f"{again} --confirm {waiting}")
    elif code == EXIT_RUNNING:
        ctx.say("In a few minutes:")
        ctx.say(again)
    else:
        ctx.say("When that is dealt with, the same apply continues where it stopped:")
        ctx.say(again)
    return code


def finish(ctx: core.Context, args, catalogue: list) -> int:
    state = ctx.state
    gate = state.step("p1.gate")
    verified = gate.get("status") == "complete" and gate.get("verified")
    left = [step.id for step in catalogue if not step.optional and all(need in ctx.options.granted for need in step.needs)
            and state.step(step.id).get("status") != "complete"]
    found = steps.workspace(ctx)
    ctx.say("")
    if left:
        ctx.say("provisioned in part: not complete: " + ", ".join(left))
    elif verified:
        ctx.say("demo-ready: everything in this plan is in place, and notebook 90 verified the lab's tables against the expected measures.")
    else:
        ctx.say("provisioned: everything in this plan is in place. The core lab has not been verified by notebook 90 in this plan.")
    if args.offline:
        ctx.say("This was a REHEARSAL on this computer. Nothing exists in any tenant, and nothing about Fabric itself has been shown.")
    elif found:
        ctx.say(f"Workspace: https://app.fabric.microsoft.com/groups/{found['id']}")
    yours = [step for step in catalogue if step.optional and all(need in ctx.options.granted for need in step.needs)]
    for step in yours:
        ctx.say(f"Yours, when you want it: {step.title} ({step.id})")
    more = [f"--allow-preview {name}" for name in PREVIEWS if f"preview:{name}" not in ctx.options.granted]
    more += [] if "flag:enable-thermal-illustration" in ctx.options.granted else ["--enable-thermal-illustration"]
    if more and not args.up_to:
        ctx.say("Not installed, by your choice: " + ", ".join(more) + f". To add one: {ME} plan{options_text(args)} " + more[0])
    ctx.say(f"{ME} status{options_text(args)}")
    return EXIT_OK


def do_status(args, root: Path, say) -> int:
    folder = folder_of(args, root)
    cfg = names.read_env(folder / "demo.env")
    state = core.State(folder / "state.json")
    say(f"Deployment {cfg['DEPLOYMENT_SUFFIX']}" + ("  [OFFLINE REHEARSAL]" if cfg.get("OFFLINE_REHEARSAL") == "1" else "") + f": workspace {cfg['FABRIC_WORKSPACE_NAME']}, "
        f"capacity {cfg.get('FABRIC_CAPACITY_NAME') or 'not chosen'}. From the checkpoint; the cloud was not asked.")
    if not state.data["steps"]:
        say("Nothing has been applied yet.")
    for step_id, entry in sorted(state.data["steps"].items(), key=lambda pair: (pair[0].split(".")[0].replace("pre", "p0"), pair[1].get("at", ""), pair[0])):
        mark = {"complete": "done" if entry.get("verified") else "done, not verified from outside", "failed": "FAILED", "running": "was running",
                "blocked": "BLOCKED"}.get(entry.get("status"), entry.get("status"))
        say(f"  {step_id:<22} {mark:<32} {entry.get('at', '')}  {entry.get('detail', '')[:110]}")
    for step_id, pending in state.data["pending"].items():
        for key, value in pending.items():
            say(f"  under way: {step_id} {key} {json.dumps(value)[:120]}")
    say(f"{ME} plan{options_text(args)}")
    return EXIT_OK


def do_reset_preview(args, root: Path, say) -> int:
    folder = folder_of(args, root)
    ctx = context(args, folder, root)
    header(ctx, args)
    found = steps.workspace(ctx)
    if not found:
        ctx.say("\nThe workspace is not there. A teardown has nothing to remove in Fabric.")
    else:
        ours = {(kind, name) for _, kind, name, _, _ in spec.MANIFEST_ITEMS}
        companions = {kind for kind, _, _ in spec.COMPANIONS}
        rows = sorted(steps.items(ctx), key=lambda one: (one["type"], one["displayName"]))
        ctx.say(f"\nA teardown would remove the workspace {found['displayName']} ({found['id']}) and the {len(rows)} items in it:")
        strangers = 0
        for one in rows:
            if (one["type"], one["displayName"]) in ours:
                origin = "from the package's manifest"
            elif one["type"] in companions:
                origin = "made by Fabric beside one of the package's items"
            else:
                origin, strangers = "NOT from this package: somebody else put it here", strangers + 1
            ctx.say(f"  {one['type']:<16} {one['displayName']:<36} {origin}")
        if strangers:
            ctx.say(f"{strangers} items are not from this package. Removing the workspace removes them too: move them first if they matter.")
        ctx.say("\nThe runner removes nothing. To remove the workspace yourself: in the Fabric portal, the workspace, Workspace settings, Remove this workspace."
                + ("" if args.offline else f"\nOr:  az rest --method delete --resource https://api.fabric.microsoft.com --url {names.DEFAULT_API}/workspaces/{found['id']}"))
    ctx.say(f"On this computer, the deployment's settings and checkpoint are in .deploy/{ctx.cfg['DEPLOYMENT_SUFFIX']}/. Delete that folder yourself when the workspace is gone.")
    ctx.say("docs/21-reset-and-teardown.md")
    return EXIT_OK


def do_preflight(args, root: Path, say) -> int:
    found = package.problems(root)
    say("Preflight: this computer" + ("" if args.offline else ", the sign-in and the capacities") + ". Nothing is changed.")
    say(f"  package      {'BLOCKED' if found else 'done':<10} " + (f"{len(found)} problems; python tools/package_check.py lists them" if found
                                                                   else f"{package.count(root)} generated files match the build (package {package.digest(root)})"))
    code = EXIT_BLOCKED if found else EXIT_OK
    if not args.offline:
        redact = core.Redactor()
        az = cloud.Az(redact)
        try:
            account = az.account()
            say(f"  sign-in      done       {(account.get('user') or {}).get('name')}, tenant {account.get('tenantId')}")
            fabric = cloud.Fabric(az, names.DEFAULT_API)
            usable = [one for one in fabric.listing("capacities") if one.get("state") == "Active" and steps.CAN_HOLD.match(one.get("sku", ""))]
            say(f"  capacities   {'done' if usable else 'BLOCKED':<10} " + ("; ".join(f"{one.get('displayName')} ({one.get('sku')}, {one.get('region')})" for one in usable)
                                                                         or "none that you can use: ask a capacity administrator for the contributor role on one"))
            code = code or (EXIT_OK if usable else EXIT_BLOCKED)
        except core.Blocked as stop:
            say(redact(f"  sign-in      BLOCKED    {stop.detail}"))
            for row in stop.action.splitlines():
                say(f"               > {row}")
            code = EXIT_BLOCKED
        except core.StepFailed as failure:
            say(redact(f"  cloud        NOT CHECKED  {failure}"))
    say("")
    if code:
        say("Fix what is BLOCKED above, then:")
        say(f"{ME} preflight" + (" --offline" if args.offline else ""))
    else:
        say("To rehearse on this computer first:   " + f"{ME} plan --new --offline")
        say("To start a deployment:")
        say(f"{ME} plan --new --capacity NAME")
    return code


def main(argv=None, out=None) -> int:
    args = parser().parse_args(argv)
    args.out = out
    root = Path(args.root)
    redact = core.Redactor()

    def say(text: str = "") -> None:
        print(redact(text), file=out, flush=True)

    try:
        if args.verb == "preflight":
            return do_preflight(args, root, say)
        if args.verb == "plan":
            return do_plan(args, root, say)
        if args.verb == "apply":
            return do_apply(args, root, say)
        if args.verb == "status":
            return do_status(args, root, say)
        return do_reset_preview(args, root, say)
    except Refused as refusal:
        say(f"REFUSED: {refusal}")
        return EXIT_REFUSED
    except core.Blocked as stop:
        say(f"BLOCKED: {stop.detail}")
        for row in stop.action.splitlines():
            say(f"  > {row}")
        return EXIT_BLOCKED
    except core.StepFailed as failure:
        say(f"FAILED: {failure}")
        say(f"{ME} plan{options_text(args)}")
        return EXIT_FAILED
    except KeyboardInterrupt:
        say("\nInterrupted.")
        return EXIT_INTERRUPTED
    except BrokenPipeError:          # the reader of the output went away
        return EXIT_OK
