# Agent rules

Working rules for AI agents in this repository, matching the estate review
standard. The owner may override any rule explicitly in a given session.

## Changes and review

- No direct pushes to `main`. Every change goes through a branch and a pull
  request.
- Never merge your own PRs. A non-author review applies; the owner or an
  independent lane merges.
- Record a review verdict (PASS or findings) on the PR against the exact head
  before merging.
- No remote branch deletions without owner approval.
- No AI attribution in commits, comments, or documentation. Commits are
  authored as the owner.

## Credentials and access

- API keys resolve only through `swarm_auth.get_credential` (P18). Never read
  raw environment variables for credentials, and never print credential
  values.
- Do not browse credential stores, token files, OAuth caches, or auth configs
  to self-provision a new channel. If you need a credential or access path,
  ask CoS and it will be provisioned.

## Coordination

- Never write into another lane's folders, `.claude/` directories, or
  inter-lane message channels.
- Coordinate through Linear (route asks with `→ CoS:`) or Slack
  (#crateroom-comms). Channels carry signals; governed stores settle truth.
