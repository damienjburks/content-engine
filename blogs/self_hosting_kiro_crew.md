---
title: "Self-Hosting Kiro Crew with Docker Compose"
subtitle: "Build a persistent AI crew in your homelab with Docker Compose, Linux namespace sandboxing, and SSH remote access."
slug: self-hosting-kiro-crew
tags: aws, devops, docker, ai
cover: https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/reinvent-2026-kiro-crew-workshop.jpg
canonicalUrl: https://devsecblueprint.com/walkthroughs/self-hosting-kiro-crew
saveAsDraft: false
enableToc: true
---

*By Damien Burks | The DevSec Blueprint | December 18, 2026*

*Originally published on [The DevSec Blueprint](https://devsecblueprint.com/walkthroughs/self-hosting-kiro-crew).*

The idea for this walkthrough came from my time at AWS re:Invent 2026. I attended a workshop called **Build your own crew: hands-on with Kiro Crew (DVT409-R1)**, led by Megan Sattler and Ryan Tan from AWS.

![Title slide for the Build your own crew workshop, session DVT409-R1, at AWS re:Invent 2026](https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/reinvent-2026-kiro-crew-workshop.jpg)

*Build your own crew workshop at AWS re:Invent 2026.*

We got hands-on with building our own squads of agents and bots and explored how memory, scheduled tasks, workflows, and agent pipelines can help us manage work across multiple sessions.

![Workshop slide illustrating the progression from a single agent session through memory, workflows, and agent pipelines to bot mode](https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/reinvent-2026-kiro-crew-agent-stages.jpg)

*The workshop explored how to scale from individual sessions to coordinated agents and bots.*

The workshop was well worth my time. What stood out to me most was being able to teach an agent something and have it remember that information in a future session. I could see how that would help with the kind of work I do every day, so I left the session thinking, why not build my own crew at home?

I already had a use case in mind for The DevSec Blueprint. I wanted our technical content reviews to keep running with my Mac closed. An agent could periodically check our walkthroughs for outdated commands, research changes in cloud services and security tooling, and hand me a list of proposed updates.

My first Kiro Crew deployment ran on a Raspberry Pi Kubernetes cluster. It worked, but resources were tight, so I moved the workload to a dedicated x86-64 Linux server in my homelab. Docker Compose was enough to run the gateway and persist its state.

The container started, but three things still had to work before I could use it from my Mac. The agent needed a functioning Linux sandbox, the desktop client needed non-interactive SSH access, and its remote setup needed a way to find the CLI inside Docker.

## What we’re building

Kiro Crew Desktop connects from macOS over SSH. Docker publishes the gateway on the Linux host’s loopback interface at `127.0.0.1:5476`. A named volume stores the Crew home directory across container replacements.

![Architecture showing Kiro Crew Desktop reaching a loopback-only Docker-hosted gateway over SSH, with persistent storage on the Linux host](https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/01-architecture.png)

I initially tested the setup with Kiro Crew 0.14.0 on December 13, 2026, and captured follow-up screenshots on December 18 after upgrading to v0.15.0. The installation example uses the original release and its matching security profile. Commands and the desktop interface may change between releases. Throughout this walkthrough, `your-user` and `your-server` are placeholders for your Linux username and server hostname or private IP address. The terminal screenshots use `$crew_server` for that SSH target. See the [v0.14.0 release notes](https://github.com/kirodotdev/KiroCrew/releases/tag/v0.14.0).

## Prerequisites

Before getting started, you will need:

- A Linux server with Docker Engine 28.0 or later and Docker Compose v2 or later installed.
- SSH access to the server and permission to execute Docker commands.
- Kiro Crew Desktop installed on your Mac.
- A Kiro account to authenticate the agent runtime.
- AppArmor and `apparmor_parser` if your host requires the namespace fix described later.

Docker access is highly privileged on a conventional Docker installation, so grant it only to trusted administrators. Docker Engine versions before 28.0 can expose loopback-published ports to other hosts on the same network segment. Use a supported, patched Engine release. See [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/).

Verify your installation on the Linux server with these commands.

```bash
docker version
docker compose version
uname -m
```

## Step 1: Deploy Kiro Crew with Docker Compose

One thing I appreciate about this approach is that we do not need to install Kiro Crew or Kiro CLI natively on the server. The official container image provides the gateway and agent runtime.

On your Linux server, create a directory for the deployment:

```bash
mkdir -p ~/kirocrew
cd ~/kirocrew
```

Download the official Kiro Crew seccomp profile. This profile permits the namespace operations needed by Kiro Crew's inner sandbox while retaining the other Docker seccomp restrictions.

```bash
curl -fsSL \
  https://raw.githubusercontent.com/kirodotdev/KiroCrew/v0.14.0/docker/seccomp/kirocrew-seccomp.json \
  -o kirocrew-seccomp.json
```

The download uses the same release tag as the container image. Review the profile and keep it alongside your Compose configuration. When deploying a newer supported Kiro Crew version, update both the image tag and the profile from that release.

Create a file named `docker-compose.yml`:

```yaml
services:
  kirocrew:
    image: ghcr.io/kirodotdev/kirocrew:0.14.0
    container_name: kirocrew
    restart: unless-stopped

    ports:
      - "127.0.0.1:5476:5476"

    environment:
      KIROCREW_BIND: "0.0.0.0"
      KIROCREW_PORT: "5476"

    security_opt:
      - seccomp:./kirocrew-seccomp.json

    volumes:
      - kirocrew-data:/home/kirocrew

    stop_grace_period: 30s

volumes:
  kirocrew-data:
    driver: local
```

The pinned image makes the deployment reproducible. Kiro Crew binds to all interfaces within the container so Docker can forward traffic, and the published host port is restricted to loopback. The named volume persists the Crew home directory, including credentials, workspaces, memories, and schedules.

Start the container and inspect its logs:

```bash
docker compose config
docker compose pull
docker compose up -d
docker compose ps
docker compose logs -f kirocrew
```

Press Ctrl+C to exit the log stream without stopping the container.

The example pins v0.14.0. This follow-up screenshot shows my healthy deployment after upgrading to v0.15.0 using the `latest` tag. The published gateway port is still bound to the server’s loopback interface.

![Docker Compose showing the healthy Kiro Crew container and loopback-only gateway port](https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/02-docker-deployment.png)

## Step 2: Resolve Linux sandboxing issues

This was the first significant issue I encountered. Kiro Crew started successfully, but when I attempted to use an agent, it displayed a message indicating that the sandbox was unavailable.

![Original Kiro Crew sandbox unavailable error showing unshare(CLONE_NEWNS) failed with EPERM](https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/03-sandbox-unavailable.png)

The underlying error was:

```text
Sandbox
  backend: none — unshare(CLONE_NEWNS) failed with errno 1 (EPERM)
```

The gateway was up. Agent execution failed because Kiro Crew could not establish the namespace isolation it uses to hide credentials from agent subprocesses.

On my host, creating a user namespace was permitted, but creating the subsequent mount namespace was denied. Even using `apparmor:unconfined` together with the custom seccomp profile did not resolve the issue.

To diagnose a similar problem, run:

```bash
docker compose exec kirocrew kirocrew doctor
docker inspect kirocrew --format '{{json .HostConfig.SecurityOpt}}'
```

You can also check the host's AppArmor namespace restriction and recent kernel denials:

```bash
sysctl kernel.apparmor_restrict_unprivileged_userns
sudo journalctl -k --since '15 minutes ago' \
  | grep -Ei 'apparmor|DENIED|userns|sys_admin'
```

The sysctl may not exist on every Linux distribution. If your sandbox already works, you do not need to make the following AppArmor changes.

### Creating a dedicated AppArmor profile

The Kiro Crew UI suggested running `kirocrew service install`, which configures a profile for a native installation. Because I was using Docker Compose, I did not need to install a second service. Instead, I created the named profile directly on the Linux host.

Run the following commands on the Linux host. If a profile with the same name already exists, review it before replacing it. The profile syntax requires an AppArmor release that supports the `userns` rule and the 4.0 ABI.

```bash
sudo tee /etc/apparmor.d/kirocrew-userns > /dev/null <<'PROFILE'
abi <abi/4.0>,
include <tunables/global>

profile kirocrew-userns flags=(unconfined) {
    userns,
}
PROFILE

sudo apparmor_parser -r /etc/apparmor.d/kirocrew-userns
sudo aa-status | grep kirocrew
```

Next, update the `security_opt` section of your Docker Compose file:

```yaml
security_opt:
  - apparmor:kirocrew-userns
  - seccomp:./kirocrew-seccomp.json
```

Recreate the container and verify the applied profile and sandbox:

```bash
docker compose up -d --force-recreate
docker exec kirocrew cat /proc/self/attr/current
docker compose exec kirocrew kirocrew doctor
```

You can also check the sandbox backend directly:

```bash
docker compose exec kirocrew python3 -c \
  'from kiro_crew.sandbox import detect_backend; print(detect_backend())'
```

The desired output is `namespace`. Creating and attaching this named profile resolved the sandbox problem during my initial troubleshooting. If the probe still fails, review the kernel denials and the container runtime’s AppArmor configuration before allowing workload execution.

You can run the Python portion of that command directly in the remote Crew’s built-in terminal, which opens inside the container.

![Remote container terminal showing namespace as the detected sandbox backend](https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/05-sandbox-healthy.png)

**AppArmor trade-off.** The named profile uses `flags=(unconfined)` and grants user namespace creation for this container. Attaching it replaces Docker’s default AppArmor confinement for the container while leaving the host-wide namespace setting in place. This setup relies on Docker isolation, the custom seccomp profile, the non-root runtime, and a verified inner sandbox. The custom profile permits namespace-related syscalls that Docker’s default profile may block. These exceptions reduce outer-container restrictions and should be limited to a trusted workload. See [Ubuntu’s AppArmor namespace guidance](https://documentation.ubuntu.com/security/security-features/privilege-restriction/apparmor/) and the [Kiro Crew Docker guide](https://github.com/kirodotdev/KiroCrew/blob/v0.14.0/docs/guides/docker.md).

**December 18 follow-up.** The profile file was still present on the server with additional signal and ptrace rules, but the running container reported `unconfined`, and `kernel.apparmor_restrict_unprivileged_userns` was set to `0`. The screenshot documents this later configuration. The later configuration disables the host-wide namespace restriction. For this walkthrough, use the dedicated profile with the host restriction enabled. The live namespace verification above confirms the inner sandbox on the later configuration.

![SSH terminal showing the retained AppArmor profile and the current container and host-wide namespace settings](https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/04-apparmor-profile.png)

## Step 3: Authenticate the agent runtime

Now that the gateway and sandbox are ready, authenticate the Kiro runtime inside the container:

```bash
docker compose exec kirocrew kiro-cli login
docker compose exec kirocrew kiro-cli whoami
```

Follow the prompts for your Kiro account. If the headless server cannot open a browser, use `docker compose exec kirocrew kiro-cli login --use-device-flow` and complete authentication on your Mac. I used my GitHub-backed account. The runtime credentials are persisted in the Docker volume, so recreating the container does not normally require signing in again.

The runtime login is separate from dashboard authentication and GitHub repository access. Signing in using GitHub does not automatically grant your agents access to your repositories.

If the dashboard requests authentication after establishing the remote connection in Step 6, generate a sign-in link with the command below.

```bash
docker compose exec kirocrew kirocrew token --ttl 2h
```

Use the generated link promptly through your remote connection. Treat it as a credential, and do not include it in screenshots or logs you share publicly.

After connecting in Step 6, you can confirm the account status under **Account & Settings → Agent Harness**.

![Agent Harness settings showing Kiro Agent installed and signed in with GitHub](https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/06-kiro-authentication.png)

## Step 4: Configure SSH authentication from macOS

The next objective was connecting Kiro Crew Desktop on my Mac to the remote gateway. Initially, I encountered the following error:

```text
Permission denied (publickey,password)
```

The issue was straightforward: my Mac did not have an SSH key available for the remote host. Kiro Crew needs non-interactive SSH authentication for this connection workflow.

Run the following commands **on your Mac**. Verify the server’s SSH host fingerprint through a trusted channel before accepting it on the first connection. The example uses a dedicated key. If you already have a suitable identity, skip key generation and substitute its path in the commands and SSH config.

```bash
# Generate a key and protect it with a passphrase.
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_kirocrew

# Install the public key on the server.
ssh-copy-id -i ~/.ssh/id_ed25519_kirocrew.pub your-user@your-server

# Load the key into the SSH agent and macOS Keychain.
ssh-add --apple-use-keychain ~/.ssh/id_ed25519_kirocrew

# Confirm the key is loaded.
ssh-add -l
```

Add the following entry to `~/.ssh/config`, using the same hostname you’ll enter in Kiro Crew Desktop. If the host already has an entry, add the identity settings there.

```sshconfig
Host your-server
    User your-user
    IdentityFile ~/.ssh/id_ed25519_kirocrew
    IdentitiesOnly yes
```

```bash
ssh -o BatchMode=yes your-user@your-server echo ok
```

The last command should return `ok` without asking for a password or passphrase. If the identity is no longer loaded after a reboot, repeat the `ssh-add` command as needed.

![Non-interactive SSH authentication returning ok from the remote server](https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/07-ssh-authentication.png)

## Step 5: Make the containerized CLI discoverable

Once SSH authentication was working, I encountered another error:

```text
kirocrew binary not found (exit 127)
```

This happened because the remote connection workflow looked for Kiro Crew at `~/.local/bin/kirocrew` on the Linux host. However, my installation was entirely containerized. The actual binary was located at `/usr/local/bin/kirocrew` inside the Docker container.

Instead of installing another copy of Kiro Crew on the host, I created a small shell wrapper that forwards commands into the existing container.

On the Linux server, sign in as the SSH user. Check whether `~/.local/bin/kirocrew` already exists before writing the wrapper, since the command below replaces that file.

```bash
mkdir -p ~/.local/bin

cat > ~/.local/bin/kirocrew <<'WRAPPER'
#!/bin/sh
exec docker exec -i kirocrew kirocrew "$@"
WRAPPER

chmod +x ~/.local/bin/kirocrew
~/.local/bin/kirocrew --version
```

For my pinned image, the output was:

```text
kirocrew 0.14.0
```

The wrapper preserves command arguments and standard input without allocating a TTY, making it suitable for non-interactive remote commands. It depends on the container being named `kirocrew`, running, and accessible to the SSH user through Docker.

From the Mac, you can verify that the wrapper is reachable remotely:

```bash
ssh -o BatchMode=yes your-user@your-server \
  '~/.local/bin/kirocrew --version'
```

On December 18, the same wrapper returned `kirocrew 0.15.0` after the upgrade.

![SSH command invoking the remote wrapper and returning Kiro Crew version 0.15.0](https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/08-cli-wrapper.png)

This was the missing piece in my remote setup. There was no need to use the native host installer or manage a second Kiro Crew installation.

## Step 6: Connect Kiro Crew Desktop to the remote server

Open Kiro Crew on your Mac. Open the Crew switcher, select **Add remote crew**, then choose **Connect a machine you have** if prompted.

Use the following configuration:

| Setting | Value |
| --- | --- |
| Name | A descriptive name, such as `kirocrew-homelab` |
| Connection method | SSH tunnel |
| SSH host / alias | `your-user@your-server` or your SSH configuration alias |
| Remote port | `5476` |
| Token TTL | Default or your preferred session duration |
| Remote kirocrew path (optional) | Leave blank for automatic discovery, or enter the absolute path to the wrapper |

![Add remote crew dialog with example SSH settings and gateway port 5476](https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/09-remote-crew-configuration.png)

Connect and complete any required gateway authentication. If you have multiple remote Crews, confirm that you are connected to the intended server before creating Bots or scheduling jobs. In my case, the Kubernetes and Docker deployments were separate instances.

Once connected, open **Account & Settings → Overview** on the remote Crew to confirm its health and uptime.

![Connected remote Crew overview showing all systems running, uptime, and scheduled jobs](https://raw.githubusercontent.com/damienjburks/content-engine/main/blogs/assets/self_hosting_kiro_crew/10-remote-crew-connected.png)

For troubleshooting, you can establish a manual SSH tunnel from your Mac:

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:5476:127.0.0.1:5476 your-user@your-server
```

Then access `http://localhost:5476` using the normal gateway authentication flow. If a local Crew already occupies port 5476, use the desktop application’s tunnel manager. For a manual tunnel on a different local port, allow that port using `KIROCREW_ALLOWED_LOOPBACK_PORTS` in the remote gateway’s environment and recreate the container. See the [remote connectivity guide](https://github.com/kirodotdev/KiroCrew/blob/v0.14.0/docs/guides/remote-and-mobile.md#ssh-tunnel-laptop).

## Verify agent execution

With the remote Crew selected, start a chat and ask the agent to summarize the purpose of this deployment in one sentence without using tools. A response confirms that the remote gateway can start an agent and reach its backend. If the dashboard opens but the chat fails, run `docker compose exec kirocrew kirocrew doctor` on the server and check the sandbox and runtime login before troubleshooting the SSH tunnel.

## Operating the deployment

Docker Compose manages the gateway lifecycle, so you do not need `kirocrew service install` in the container. The following commands are useful for routine administration:

```bash
# Check container health and agent diagnostics.
docker compose ps
docker compose exec kirocrew kirocrew doctor

# Restart the gateway.
docker compose restart kirocrew

# Follow the logs.
docker compose logs -f kirocrew
```

Keep a backup of your Compose file, security profiles, and persistent data. Take consistent volume backups while the gateway is stopped or through an appropriate snapshot mechanism, and protect them because they contain credentials. Avoid `docker compose down -v` unless you intend to delete the persistent agent state. When upgrading, review the new image version and revalidate the sandbox and remote connection.

These maintenance recommendations are supplementary guidance; I have not separately tested every backup or upgrade scenario in this walkthrough.

## What’s next for DSB Operations

The first agent I had in mind was **Omari**, a Content Operations Engineer for The DevSec Blueprint. Omari’s role is to inventory our educational material, flag outdated or insecure guidance, and propose fixes for review. Since deploying the Crew, I’ve begun using it for content operations, including reviewing proposed content changes. Human review remains part of the publishing process.

This walkthrough is a free resource from [The DevSec Blueprint](https://devsecblueprint.com).

## Additional resources

- [Kiro Crew Docker deployment guide (v0.14.0)](https://github.com/kirodotdev/KiroCrew/blob/v0.14.0/docs/guides/docker.md)
- [Kiro Crew Docker Compose example (v0.14.0)](https://github.com/kirodotdev/KiroCrew/blob/v0.14.0/docker/compose.yaml)
- [Kiro Crew seccomp profile (v0.14.0)](https://github.com/kirodotdev/KiroCrew/blob/v0.14.0/docker/seccomp/kirocrew-seccomp.json)
- [Kiro Crew remote connectivity guide (v0.14.0)](https://github.com/kirodotdev/KiroCrew/blob/v0.14.0/docs/guides/remote-and-mobile.md)
- [Kiro Crew releases](https://github.com/kirodotdev/KiroCrew/releases)
- [Kiro CLI command reference](https://kiro.dev/docs/cli/reference/cli-commands/)
- [Ubuntu AppArmor documentation](https://documentation.ubuntu.com/security/security-features/privilege-restriction/apparmor/)
- [Docker port publishing and mapping](https://docs.docker.com/engine/network/port-publishing/)
