# Team access: LAN and Tailscale

*Moved from the README.*

The app runs on the host machine (usually Fabian's). Teammates open it in their browser.
Nothing is installed on their side.

**How it works.** Only the frontend dev server (port **5173**) listens on all network
interfaces. The browser calls the API with a relative path (`/api/...`), and the dev
server proxies it to the backend inside Docker. So the app works under any host name or
IP. The API (8000), Postgres (5432), Prometheus (9090) and Grafana (3000) stay bound to `127.0.0.1` and are not reachable
from other machines. The backend accepts browser origins only from localhost, the LAN
subnet and Tailscale (`HENA_CORS_NETWORKS`, default includes `100.64.0.0/10`), and
rejects state-changing requests from any other `Origin`.

## On the host (once)

1. In `.env`, set your LAN subnet in `HENA_CORS_NETWORKS`, e.g.
   `127.0.0.0/8,::1/128,192.168.1.0/24,100.64.0.0/10`. Run `ipconfig`: an address
   `192.168.1.11` with mask `255.255.255.0` means `192.168.1.0/24`.
2. Open the firewall for 5173 on **private networks and Tailscale only** (never public).
   Run in an **Administrator** PowerShell:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\windows\firewall-5173.ps1
   # If your home/office network shows as "Public", mark it Private at the same time:
   powershell -ExecutionPolicy Bypass -File scripts\windows\firewall-5173.ps1 -MakePrivate Ethernet
   ```
   Re-run it after installing Tailscale; the Tailscale rule needs the Tailscale adapter.
   `-Remove` deletes the rules.
3. `docker compose up --build -d`
4. Find your addresses: `ipconfig` (LAN, e.g. `192.168.1.11`) and `tailscale ip -4`
   (e.g. `100.101.102.103`).

## Teammates connect

| Where they are | Open |
|---|---|
| Same Wi-Fi / LAN | `http://<host LAN IP>:5173`, e.g. `http://192.168.1.11:5173` |
| Anywhere, via Tailscale | `http://<host Tailscale IP>:5173`, e.g. `http://100.101.102.103:5173` |

For Tailscale: install it, sign in, and accept the invitation to the host's tailnet (or
have the host share the machine with you). `tailscale status` should list the host.

Log in with the account the admin created for you under **Përdoruesit**.

**Using a MagicDNS name** (e.g. `http://hena-pc.tail1234.ts.net:5173`) instead of the IP:
add it to `.env` on the host and restart (`docker compose up -d`):
```
HENA_ALLOWED_HOSTS=hena-pc.tail1234.ts.net     # dev server accepts this Host header
HENA_CORS_HOSTS=localhost,.tail1234.ts.net      # API accepts this Origin
```
The dev server answers only to IPs, `localhost` and listed names (DNS-rebinding protection).

**Troubleshooting.** Page doesn't load from another machine: check the network is
*Private* (`Get-NetConnectionProfile`), the firewall rules exist
(`Get-NetFirewallRule -Group "Hena dev server"`), and `docker compose ps` shows
`0.0.0.0:5173->5173`. "Blocked request. This host is not allowed": add the name to
`HENA_ALLOWED_HOSTS`. "Kërkesë e pavlefshme" on login: the browser's network is not in
`HENA_CORS_NETWORKS`.

This is a development setup over plain HTTP, meant for the team's private networks.
Don't publish port 5173 to the internet, and don't use Tailscale Funnel for it.
