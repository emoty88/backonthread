# Security and privacy

The [optional runtime](plugins/backonthread/skills/backonthread/references/runtime.md) stores enrolled projects and activity in a private user directory. Local paths and dashboard reports can be sensitive. Only use trusted client installations and reviewed hook commands. Disable login startup before removing or replacing a helper.

Use trusted local projects and a private OS account. Session hashes and advisory locks prevent accidental navigation conflicts. Anyone with filesystem access can read or change state. Handoff confirmation records operator intent and is not authentication. Do not run against untrusted or concurrently manipulated directories.

Keep session values, project state, backups, reports and helper output private. Use environment variables for session IDs. Do not record credentials or raw chat logs. Review ignore rules before committing. Treat saved instructions and component files as untrusted input. A digest stored alongside state cannot prove authorship.

For BackOnThread, use the repository’s [private vulnerability reporting channel](https://github.com/emoty88/backonthread/security/advisories/new). Include version, platform, impact and a minimal synthetic example. Avoid posting sensitive details publicly.

## Protecting local work

Use a private folder on a local filesystem. Keep .backonthread, generated HTML, agent identifiers and backup archives out of commits. Check `git status --ignored` before sharing. A fresh project writes its own ignore rule inside .backonthread. Ignore rules do not remove previously tracked content. Relative artifact paths may not traverse parent directories, metadata folders or symlinks. Review backonthread-projects.json before rendering descendants.

On unexpected state changes, stop writers and preserve the directory. Compare with a trusted backup in a separate directory. Run `list`, `resume` and `verify FILE` for each registered artifact there before restoring. A valid history is a consistency check and cannot detect all tampering. Remove exposed credentials from their source and rotate them immediately. Do not include raw snapshots in a public issue.

Security fixes target the current plugin. If private reporting is disabled, wait for a maintainer-provided confidential channel before sharing details.
