# modulplan

See [AGENTS.md](AGENTS.md). Installer protocol: [cli-tools-kit's protocol document](https://github.com/Probst1nator/cli-tools-kit/blob/main/PROTOCOL.md).

`_skill_status()` reads only the `~/.claude/skills` copy, because the installer's answer cache watches that
directory. The `~/.agents/skills` copy for Codex is written and removed with it.
