"""Deploy a digest-pinned ScopePilot image to the existing single-writer ACA.

No environment values, customer data, or raw Azure responses are logged.
Run only from the serialized, owner-enabled production workflow.
"""
import json
import os
import re
import subprocess
import time
from urllib.request import urlopen

APP = "ca-scopepilot-api"
GROUP = "rg-scopepilot"
REPO = "scopepilotacr.azurecr.io/scopepilot-api"
API = "2025-07-01"
TARGET = ["--name", APP, "--resource-group", GROUP]
APP_ENV = ("POSTGRES_HOST", "POSTGRES_USER", "POSTGRES_DATABASE", "POSTGRES_MIGRATE_ON_STARTUP", "V2_SUPPORT_AGENTS", "APPROVALS_BACKEND", "RUN_CHECKPOINT_BACKEND", "RUN_STATE_BACKEND", "RECORDINGS_BLOB_ENABLED", "RECORDINGS_BLOB_ACCOUNT_URL", "RECORDINGS_RETENTION_DAYS", "OUTBOUND_SEND_ENABLED", "DOCUMENTS_BACKEND")
DIGEST = re.compile(re.escape(REPO) + r"@sha256:[0-9a-f]{64}\Z")
APP_QUERY = (
    "{id:id,status:properties.runningStatus,provisioning:properties.provisioningState,"
    "latest:properties.latestRevisionName,mode:properties.configuration.activeRevisionsMode,"
    "fqdn:properties.configuration.ingress.fqdn,identity:identity.type,"
    "principal:identity.principalId,min:properties.template.scale.minReplicas,"
    "max:properties.template.scale.maxReplicas,"
    "containers:properties.template.containers[].{name:name,image:image,"
    "mounts:volumeMounts[].{name:volumeName,path:mountPath,subPath:subPath},"
    "runs:env[?name=='RUNS_DIR'].value},"
    "volumes:properties.template.volumes[].{name:name,type:storageType,"
    "storage:storageName,options:mountOptions}}"
)
REV_QUERY = "[].{name:name,active:properties.active,replicas:properties.replicas,traffic:properties.trafficWeight,health:properties.healthState,provisioning:properties.provisioningState}"


class DeploymentError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise DeploymentError(message)


def az(*args, query=None, timeout=180):
    command = ["az", *args, "--only-show-errors"]
    command += ["--query", query, "-o", "json"] if query else ["-o", "none"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=True)
        return json.loads(result.stdout) if query else None
    except (subprocess.SubprocessError, ValueError):
        # Never surface raw CLI output: it can include runtime configuration.
        raise DeploymentError(f"Azure operation failed: {' '.join(args[:3])}") from None


def app():
    return az("containerapp", "show", *TARGET, query=APP_QUERY)


def revisions():
    result = az("containerapp", "revision", "list", *TARGET, "--all", query=REV_QUERY)
    require(bool(result), "No revision inventory returned")
    for row in result:
        require(type(row.get("active")) is bool and type(row.get("replicas")) is int,
                "Incomplete revision state")
    return result


def wait_for(check, description, seconds=180):
    deadline = time.monotonic() + seconds
    while True:
        if check():
            return
        if time.monotonic() >= deadline:
            raise DeploymentError(f"Timed out: {description}")
        time.sleep(5)


def invariant(state):
    containers = state["containers"]
    require(len(containers) == 1, "Expected one application container")
    require(state["min"] == 0 and state["max"] == 1, "Expected 0–1 replicas")
    require("SystemAssigned" in (state["identity"] or "") and state["principal"],
            "Expected the existing system-assigned identity")
    require(containers[0]["runs"] == ["/app/runs"], "Unexpected RUNS_DIR")
    require(any(m["name"] == "runs" and m["path"] == "/app/runs" and not m.get("subPath")
                for m in containers[0]["mounts"]),
            "Expected existing runs mount")
    require(any(v["name"] == "runs" and v["type"] == "AzureFile" and v["storage"]
                and "nobrl" in (v["options"] or "").split(",") for v in state["volumes"]),
            "Expected Azure Files runs volume with nobrl")
    require(state["mode"] == "Single", "Expected existing single-revision mode")
    require(state["fqdn"], "Expected an HTTPS ingress hostname")
    return {k: state[k] for k in ("id", "mode", "fqdn", "identity", "principal", "min", "max", "volumes")} | {
        "container": {k: containers[0][k] for k in ("name", "mounts", "runs")}
    }


def rest(state, action):
    az("rest", "--method", "post", "--url",
       f"https://management.azure.com{state['id']}/{action}?api-version={API}")


def stopped():
    return app()["status"] == "Stopped" and all(r["replicas"] == 0 for r in revisions())


def stop_all(state):
    rest(state, "stop")
    wait_for(stopped, "whole app stopped, zero replicas")
    for row in revisions():
        if row["active"]:
            az("containerapp", "revision", "deactivate", *TARGET, "--revision", row["name"])
    wait_for(lambda: stopped() and not any(r["active"] for r in revisions()),
             "all revisions inactive and stopped")


def only_target(name, *, is_stopped=False, ready=False):
    rows = revisions()
    active = [r for r in rows if r["active"]]
    if len(active) != 1 or active[0]["name"] != name or active[0]["traffic"] != 100:
        return False
    if active[0]["replicas"] not in (0, 1) or any(
            r["replicas"] != 0 or r["traffic"] != 0 for r in rows if r["name"] != name):
        return False
    if is_stopped and (active[0]["replicas"] != 0 or app()["status"] != "Stopped"):
        return False
    return not ready or (active[0]["health"] == "Healthy" and active[0]["provisioning"] == "Provisioned"
                         and active[0]["replicas"] == 1)


def install(image, suffix, baseline):
    require(stopped() and not any(r["active"] for r in revisions()), "Unsafe cutover: active revision or replica")
    # PostgreSQL settings travel with the image in the same revision, so the cutover stays a single revision change.
    env = [f"{key}={os.environ[key]}" for key in APP_ENV if os.environ.get(key)]
    az("containerapp", "update", *TARGET, "--image", image, "--revision-suffix", suffix,
       *(["--set-env-vars", *env] if env else []), timeout=300)
    target = f"{APP}--{suffix}"
    state = app()
    require(state["latest"] == target and state["status"] == "Stopped" and state["provisioning"] == "Succeeded", "Update did not preserve stopped state")
    require(invariant(state) == baseline and state["containers"][0]["image"] == image,
            "Runtime configuration or image changed unexpectedly")
    wait_for(lambda: only_target(target, is_stopped=True), "only replacement revision active while app stopped")
    return state, target


def healthy(state, target):
    try:
        with urlopen(f"https://{state['fqdn']}/health", timeout=15) as response:
            ok = response.status == 200 and json.load(response) == {"status": "ok"}
    except (OSError, ValueError):
        return False
    return ok and app()["status"] == "Running" and only_target(target, ready=True)


def deploy(image, suffix):
    require(DIGEST.fullmatch(image), "Release image must be pinned to an ACR digest")
    require(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?", suffix), "Invalid revision suffix")
    state = app()
    baseline = invariant(state)
    require(state["status"] == "Running" and state["provisioning"] == "Succeeded", "App must be running and stable")
    previous = state["containers"][0]["image"]
    require(DIGEST.fullmatch(previous), "Previous image must be digest-pinned for rollback")
    require(only_target(state["latest"]), "Unexpected initial traffic or revision state")
    if previous == image:
        print("Requested digest already deployed; no cutover needed.")
        return
    # Avoid interrupting an active replica. This is not a distributed application-level drain.
    wait_for(lambda: all(r["replicas"] == 0 for r in revisions()), "idle replicas", seconds=600)
    require(only_target(state["latest"]) and app()["containers"][0]["image"] == previous,
            "Production changed before cutover")
    print("Starting controlled stop-before-start cutover.", flush=True)
    try:
        stop_all(state)
        replacement, target = install(image, suffix, baseline)
    except DeploymentError:
        print("Cutover not verified. Attempting to stop the app; manual inspection required.", flush=True)
        try:
            rest(state, "stop")
            wait_for(stopped, "emergency stop")
        except DeploymentError:
            print("Emergency stop not verified. Inspect Azure immediately.", flush=True)
        raise
    try:
        rest(replacement, "start")
        wait_for(lambda: healthy(replacement, target), "new revision health", seconds=240)
    except DeploymentError:
        print("New revision failed startup verification; attempting controlled image rollback.", flush=True)
        try:
            stop_all(replacement)
            require(invariant(app()) == baseline, "Configuration changed; manual recovery required")
            restored, rollback_target = install(previous, suffix + "-rb", baseline)
            rest(restored, "start")
            wait_for(lambda: healthy(restored, rollback_target), "rollback revision health", seconds=240)
        except DeploymentError:
            print("Rollback not verified; attempting emergency stop.", flush=True)
            try:
                rest(state, "stop")
                wait_for(stopped, "emergency stop after rollback failure")
            except DeploymentError:
                print("Emergency stop not verified. Inspect Azure immediately.", flush=True)
            raise
        raise DeploymentError("New deployment failed; previous image restored") from None
    print(f"Deployment verified: {target}", flush=True)


if __name__ == "__main__":
    try:
        suffix = f"git-{os.environ['GITHUB_SHA'][:12]}-{os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}"
        deploy(os.environ["RELEASE_IMAGE"], suffix)
    except (DeploymentError, KeyError) as error:
        raise SystemExit(str(error)) from None
