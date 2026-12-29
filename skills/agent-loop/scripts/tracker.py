"""Resolve the GitHub requirements and open blockers of a Direct plan."""
import json
import re
import subprocess


def require(condition, message):
    if not condition:
        raise ValueError(message)


def command(*args):
    proc = subprocess.run(args, text=True, capture_output=True, timeout=60)
    require(proc.returncode == 0, f"{args[0]} {args[1]} failed: {proc.stderr.strip()[:300]}")
    return proc.stdout.strip()


def fetch(repo, number):
    fields = "number,title,body,comments,parent,blockedBy,state,labels"
    issue = json.loads(command("gh", "issue", "view", str(number), "--repo", repo, "--json", fields))
    require(issue["number"] == number, "Issue identity mismatch")
    issue["comments"] = [{"body": c["body"]} for c in issue["comments"]]
    return issue


def blockers(repo, issue):
    edges = issue["blockedBy"]
    require(len(edges["nodes"]) == edges["totalCount"], "Incomplete dependency list")
    result = set()
    for edge in edges["nodes"]:
        if edge["state"] != "CLOSED":
            require(edge["url"] == f"https://github.com/{repo}/issues/{edge['number']}",
                    f"External blocker: {edge['url']}")
            result.add(edge["number"])
    for line in issue["body"].splitlines():
        if re.match(r"(?i)^\W*blocked by\s*:", line):
            refs = re.findall(r"#(\d+)", line)
            require(refs and "/" not in line, f"Resolve blocker manually: {line}")
            for ref in refs:
                if fetch(repo, int(ref))["state"] != "CLOSED":
                    result.add(int(ref))
    return sorted(result)


def revalidate(run, n):
    repo = run["request"]["repo"]
    for key in {str(n), *run["spec_keys"]}:
        require(fetch(repo, int(key)) == run["snapshots"][key],
                f"Source #{key} changed; compare and seek approval")
    require(blockers(repo, run["snapshots"][str(n)]) == run["dependencies"][str(n)],
            f"Blockers changed for #{n}")
