#!/usr/bin/env python3
"""n8n-upgrade: back up, upgrade and roll back a self-hosted n8n that runs as a plain Docker container.

Standard library only (needs the docker CLI). Every command prints JSON lines. Secrets are never printed.
Default is a dry run: nothing changes until you pass --apply.

Commands:
  plan     <container> --to <image:tag>        read only: what would happen
  backup   <container> --dir <backup-root> [--apply]
           workflow + credential export, volume tarball with sha256, container settings
  upgrade  <container> --to <image:tag> --dir <backup-root> [--apply] [--env KEY=VAL ...]
           backup, then recreate the container on the new image with the same volume, ports and env
  rollback <container> --backup <backup-folder> [--apply]
           restore the volume from the tarball and start the old container on the old image

Containers managed by Docker Compose are detected and refused for 'upgrade' and 'rollback'
(edit the image tag in the compose file instead); 'backup' works for them too.
Only SQLite (the default database) is covered. With DB_TYPE=postgresdb dump the database yourself.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request

sys.dont_write_bytecode = True
DATA_DIR = "/home/node/.n8n"


def out(**kw):
    print(json.dumps(kw, ensure_ascii=False), flush=True)


def die(code, msg, **kw):
    out(ok=False, error=code, message=msg, **kw)
    sys.exit(2)


def run(cmd, check=True, quiet=False):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if check and r.returncode != 0:
        die("docker_failed", "%s failed: %s" % (" ".join(cmd[:3]), r.stderr.strip()[:400]))
    return r


def inspect(name):
    r = run(["docker", "inspect", name], check=False)
    if r.returncode != 0:
        die("no_such_container", "Container %s not found." % name)
    return json.loads(r.stdout)[0]


def data_mount(info):
    for m in info.get("Mounts", []):
        if m.get("Destination") == DATA_DIR:
            return m
    die("no_data_mount", "Nothing is mounted at %s. Data inside the container would be lost, so this tool stops here." % DATA_DIR)


def is_compose(info):
    return "com.docker.compose.project" in (info["Config"].get("Labels") or {})


def uses_postgres(info):
    return any(e.startswith("DB_TYPE=postgres") for e in info["Config"].get("Env") or [])


def image_env(image):
    r = run(["docker", "image", "inspect", image], check=False)
    if r.returncode != 0:
        return set()
    return set(json.loads(r.stdout)[0]["Config"].get("Env") or [])


def mount_source(m):
    return m.get("Name") if m.get("Type") == "volume" else m.get("Source")


def host_port(info):
    for _, binds in (info["NetworkSettings"].get("Ports") or {}).items():
        if binds:
            return binds[0]["HostIp"] or "127.0.0.1", binds[0]["HostPort"]
    return None, None


def wait_healthy(info_name, timeout=150):
    info = inspect(info_name)
    ip, port = host_port(info)
    if not port:
        return None
    url = "http://%s:%s/healthz" % ("127.0.0.1" if ip in ("0.0.0.0", "", None) else ip, port)
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                if r.status == 200:
                    return url
        except Exception:
            pass
        time.sleep(2)
    return False


def wait_log(name, marker, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        r = run(["docker", "logs", name], check=False)
        if marker in r.stdout + r.stderr:
            return True
        time.sleep(2)
    return False


def log_problems(name):
    r = run(["docker", "logs", name], check=False)
    keys = ("cannot run", "Unrecognized node type", "cannot load", "Error:", "failed to")
    seen = []
    for line in (r.stdout + r.stderr).splitlines():
        if any(k in line for k in keys) and line.strip()[:200] not in seen:
            seen.append(line.strip()[:200])
    return seen[:10]


def logged_version(name):
    r = run(["docker", "logs", name], check=False)
    for line in (r.stdout + r.stderr).splitlines()[::-1]:
        if line.startswith("Version:"):
            return line.split(":", 1)[1].strip()
    return None


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def do_backup(name, root, apply_):
    info = inspect(name)
    m = data_mount(info)
    image = info["Config"]["Image"]
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = os.path.join(os.path.abspath(root), "n8n-backup-%s-%s" % (name, stamp))
    steps = [
        "export workflows (hot, via n8n CLI inside the container)",
        "export credentials, encrypted with the instance key (not decrypted)",
        "stop the container so the SQLite file is consistent",
        "tar the data volume to a .tar.gz and write its sha256",
        "save container settings (image id, env, ports) to container.json, mode 600",
        "start the container again",
    ]
    if uses_postgres(info):
        out(warning="postgres", message="DB_TYPE is postgres: the volume holds no database. Dump it yourself (pg_dump) before upgrading.")
    if not apply_:
        out(ok=True, dry_run=True, backup_folder=folder, image=image, data_source=mount_source(m), steps=steps)
        return None
    os.makedirs(folder, mode=0o700)
    os.chmod(folder, 0o700)
    # 1+2 hot exports
    tmp = "/tmp/n8nops-export"
    run(["docker", "exec", name, "sh", "-c", "rm -rf %s && mkdir -p %s/workflows %s/credentials" % (tmp, tmp, tmp)])
    r1 = run(["docker", "exec", name, "n8n", "export:workflow", "--backup", "--output=%s/workflows/" % tmp], check=False)
    r2 = run(["docker", "exec", name, "n8n", "export:credentials", "--backup", "--output=%s/credentials/" % tmp], check=False)
    run(["docker", "cp", "%s:%s/." % (name, tmp), os.path.join(folder, "export")])
    run(["docker", "exec", name, "rm", "-rf", tmp], check=False)
    n_wf = len([f for f in os.listdir(os.path.join(folder, "export", "workflows"))]) if os.path.isdir(os.path.join(folder, "export", "workflows")) else 0
    n_cr = len([f for f in os.listdir(os.path.join(folder, "export", "credentials"))]) if os.path.isdir(os.path.join(folder, "export", "credentials")) else 0
    cred_note = None
    if r2.returncode != 0:
        cred_note = "no credentials in this instance" if "No credentials found" in (r2.stdout + r2.stderr) else "credential export failed: " + (r2.stderr or r2.stdout).strip()[:200]
    out(step="exported", workflow_files=n_wf, credential_files=n_cr, workflow_export_exit=r1.returncode, credential_note=cred_note)
    if r1.returncode != 0:
        die("export_failed", "Workflow export failed, nothing was stopped: %s" % (r1.stderr or r1.stdout).strip()[:300])
    # 3 stop, 4 tar
    was_running = info["State"]["Running"]
    if was_running:
        run(["docker", "stop", name])
    tar = "volume.tar.gz"
    run(["docker", "run", "--rm", "--user", "root", "--entrypoint", "tar", "-v", "%s:/data:ro" % mount_source(m), "-v", "%s:/backup" % folder, info["Image"], "czf", "/backup/" + tar, "-C", "/data", "."])
    digest = sha256(os.path.join(folder, tar))
    with open(os.path.join(folder, tar + ".sha256"), "w") as f:
        f.write("%s  %s\n" % (digest, tar))
    # 5 settings
    manifest = {"container": name, "image": image, "image_id": info["Image"], "created": stamp, "data_source": mount_source(m), "data_type": m.get("Type"), "tar": tar, "sha256": digest, "was_running": was_running}
    with open(os.path.join(folder, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
    cj = os.path.join(folder, "container.json")
    with open(cj, "w") as f:
        json.dump(info, f, indent=2)
    os.chmod(cj, 0o600)
    # image id kept alive under a tag, so the old image survives a later prune and a pull of the same tag
    run(["docker", "tag", info["Image"], "n8nops-rollback:%s" % stamp])
    # 6 start again
    if was_running:
        run(["docker", "start", name])
    out(ok=True, step="backup_done", folder=folder, tar_bytes=os.path.getsize(os.path.join(folder, tar)), sha256=digest, rollback_image="n8nops-rollback:%s" % stamp,
        note="container.json and the export hold secrets (encryption key in env or the volume). Keep the folder private (mode 700).")
    return folder


def create_cmd(info, new_image, extra_env, name):
    cfg, hc = info["Config"], info["HostConfig"]
    base_env = image_env(info["Config"]["Image"]) | image_env(new_image)
    env = [e for e in (cfg.get("Env") or []) if e not in base_env]
    env_keys = {e.split("=", 1)[0] for e in extra_env}
    env = [e for e in env if e.split("=", 1)[0] not in env_keys] + list(extra_env)
    cmd = ["docker", "create", "--name", name]
    for e in env:
        cmd += ["-e", e]
    for cport, binds in (hc.get("PortBindings") or {}).items():
        for b in binds or []:
            cmd += ["-p", "%s:%s:%s" % (b.get("HostIp") or "0.0.0.0", b.get("HostPort"), cport.split("/")[0])]
    for m in info.get("Mounts", []):
        cmd += ["-v", "%s:%s%s" % (mount_source(m), m["Destination"], "" if m.get("RW", True) else ":ro")]
    rp = (hc.get("RestartPolicy") or {}).get("Name")
    if rp and rp != "no":
        cmd += ["--restart", rp]
    net = hc.get("NetworkMode")
    if net and net not in ("default", "bridge"):
        cmd += ["--network", net]
    if cfg.get("User"):
        cmd += ["--user", cfg["User"]]
    return cmd + [new_image]


def cmd_plan(a):
    info = inspect(a.container)
    m = data_mount(info)
    out(ok=True, container=a.container, running=info["State"]["Running"], image=info["Config"]["Image"], data_source=mount_source(m),
        version_in_log=logged_version(a.container), compose=is_compose(info), postgres=uses_postgres(info), target=a.to,
        will_do=["backup (workflows, credentials, volume tar + sha256)", "pull %s" % a.to, "rename old container to <name>-before-<stamp> (kept stopped)", "create new container with same volume, ports, env, restart policy", "wait for /healthz"],
        note="Run the readiness check first. Run with --apply to execute.")


def cmd_backup(a):
    do_backup(a.container, a.dir, a.apply)


def cmd_upgrade(a):
    info = inspect(a.container)
    if is_compose(info):
        die("compose", "This container is managed by Docker Compose. Run 'backup' here, then change the image tag in the compose file and run 'docker compose up -d --no-deps <service>'.")
    if uses_postgres(info):
        die("postgres", "DB_TYPE is postgres. Dump the database first, then upgrade by hand. This tool covers SQLite only.")
    if not a.apply:
        do_backup(a.container, a.dir, False)
        out(ok=True, dry_run=True, would_pull=a.to, would_recreate=a.container, extra_env=[e.split("=", 1)[0] for e in a.env])
        return
    folder = do_backup(a.container, a.dir, True)
    pull = run(["docker", "pull", a.to], check=False)
    if pull.returncode != 0:
        die("pull_failed", "Pull of %s failed, the old container is untouched and running: %s" % (a.to, pull.stderr.strip()[:300]), backup=folder)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    old_name = "%s-before-%s" % (a.container, stamp)
    run(["docker", "stop", a.container], check=False)
    run(["docker", "rename", a.container, old_name])
    run(["docker", "update", "--restart", "no", old_name], check=False)
    cmd = create_cmd(info, a.to, a.env, a.container)
    r = run(cmd, check=False)
    if r.returncode != 0:
        run(["docker", "rename", old_name, a.container])
        run(["docker", "start", a.container], check=False)
        die("create_failed", "New container could not be created, old one restarted: %s" % r.stderr.strip()[:300], backup=folder)
    run(["docker", "start", a.container])
    healthy = wait_healthy(a.container)
    wait_log(a.container, "Editor is now accessible")
    time.sleep(3)
    out(ok=bool(healthy) or healthy is None, step="upgraded", new_image=a.to, healthy=healthy, version_in_log=logged_version(a.container),
        log_problems=log_problems(a.container), old_container=old_name, backup=folder,
        rollback="n8n_upgrade.py rollback %s --backup %s --apply" % (a.container, folder))
    if healthy is False:
        out(warning="not_healthy", message="No /healthz answer within 150 s. Read the logs, then roll back if it does not recover.")


def cmd_rollback(a):
    man = json.load(open(os.path.join(a.backup, "manifest.json")))
    tar = os.path.join(a.backup, man["tar"])
    want = open(tar + ".sha256").read().split()[0]
    if sha256(tar) != want:
        die("checksum", "Tarball does not match its sha256. Not restoring.")
    cur = inspect(a.container)
    if is_compose(cur):
        die("compose", "Compose-managed container: stop it, restore the tarball into the volume by hand, set the old image tag in the compose file, start it.")
    m = data_mount(cur)
    old = None
    for c in run(["docker", "ps", "-a", "--format", "{{.Names}}"]).stdout.split():
        if c.startswith(a.container + "-before-"):
            old = c
    rb_image = None
    for line in run(["docker", "images", "--format", "{{.Repository}}:{{.Tag}} {{.ID}}", "n8nops-rollback"]).stdout.splitlines():
        tag, iid = line.split()
        if man["image_id"].replace("sha256:", "").startswith(iid):
            rb_image = tag
    plan = ["stop and remove %s (new image %s)" % (a.container, cur["Config"]["Image"]), "empty the data volume, extract %s" % man["tar"],
            "start the old container %s on image %s" % (old, man["image"]) if old else "recreate the container on image %s (old container not found)" % (rb_image or man["image"])]
    if not a.apply:
        out(ok=True, dry_run=True, steps=plan, sha256_ok=True)
        return
    run(["docker", "stop", a.container], check=False)
    run(["docker", "run", "--rm", "--user", "root", "--entrypoint", "sh", "-v", "%s:/data" % mount_source(m), "-v", "%s:/backup:ro" % os.path.abspath(a.backup), cur["Image"],
         "-c", "find /data -mindepth 1 -delete && tar xzf /backup/%s -C /data" % man["tar"]])
    if old:
        run(["docker", "rm", a.container])
        run(["docker", "rename", old, a.container])
        run(["docker", "update", "--restart", (json.loads(open(os.path.join(a.backup, "container.json")).read())["HostConfig"]["RestartPolicy"]["Name"] or "no"), a.container], check=False)
    else:
        saved = json.load(open(os.path.join(a.backup, "container.json")))
        run(["docker", "rm", a.container])
        run(create_cmd(saved, rb_image or man["image"], [], a.container))
    run(["docker", "start", a.container])
    healthy = wait_healthy(a.container)
    wait_log(a.container, "Editor is now accessible")
    out(ok=bool(healthy) or healthy is None, step="rolled_back", healthy=healthy, version_in_log=logged_version(a.container), image=inspect(a.container)["Config"]["Image"], log_problems=log_problems(a.container))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("plan")
    s.add_argument("container")
    s.add_argument("--to", required=True)
    s.set_defaults(fn=cmd_plan)
    s = sub.add_parser("backup")
    s.add_argument("container")
    s.add_argument("--dir", required=True)
    s.add_argument("--apply", action="store_true")
    s.set_defaults(fn=cmd_backup)
    s = sub.add_parser("upgrade")
    s.add_argument("container")
    s.add_argument("--to", required=True)
    s.add_argument("--dir", required=True)
    s.add_argument("--env", action="append", default=[], help="extra KEY=VALUE for the new container, repeatable")
    s.add_argument("--apply", action="store_true")
    s.set_defaults(fn=cmd_upgrade)
    s = sub.add_parser("rollback")
    s.add_argument("container")
    s.add_argument("--backup", required=True)
    s.add_argument("--apply", action="store_true")
    s.set_defaults(fn=cmd_rollback)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
