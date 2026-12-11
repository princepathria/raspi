"""Resolve and inspect Docker Hub ARM64 images without pulling layers."""

import concurrent.futures
import json
import subprocess
import sys
from urllib.parse import urlencode

REPOS = dict(
    hermes="nousresearch/hermes-agent",
    jellyfin="jellyfin/jellyfin",
    chaptarr="chaptarr/chaptarr",
    **{
        n: "linuxserver/" + n
        for n in ("qbittorrent", "prowlarr", "radarr", "sonarr", "lidarr")
    },
)
ACCEPT = ", ".join(
    "application/vnd." + t
    for t in (
        "oci.image.index.v1+json",
        "oci.image.manifest.v1+json",
        "docker.distribution.manifest.list.v2+json",
        "docker.distribution.manifest.v2+json",
    )
)


def get(url, token=None):
    # Keep short-lived registry credentials out of command arguments.
    opts = 'header = "Accept: ' + ACCEPT + '"\n'
    if token:
        opts += 'header = "Authorization: Bearer ' + token + '"\n'
    return json.loads(
        subprocess.check_output(
            ["curl", "-fsSL", "--retry", "2", "--max-time", "40", "-K", "-", url],
            input=opts.encode(),
        )
    )


def resolve(name):
    repo = REPOS[name]
    token = get(
        "https://auth.docker.io/token?"
        + urlencode(
            dict(service="registry.docker.io", scope="repository:" + repo + ":pull")
        )
    )["token"]
    base = "https://registry-1.docker.io/v2/" + repo + "/"
    index = get(
        base + "manifests/" + ("stable" if name == "hermes" else "latest"), token
    )
    digest = next(
        m["digest"]
        for m in index["manifests"]
        if m.get("platform", {}).get("architecture") == "arm64"
        and m["platform"]["os"] == "linux"
    )
    manifest = get(base + "manifests/" + digest, token)
    config = get(base + "blobs/" + manifest["config"]["digest"], token)
    assert config["architecture"] == "arm64"
    print(
        name,
        config["config"].get("Labels", {}).get("org.opencontainers.image.version"),
        sum(m["size"] for m in manifest["layers"]) // 1048576,
        "MiB compressed",
        file=sys.stderr,
    )
    return name.upper() + "_IMAGE=" + repo + "@" + digest


if __name__ == "__main__":
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for line in pool.map(resolve, sys.argv[1:] or REPOS):
            print(line, flush=True)
