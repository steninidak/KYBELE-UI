# Deploying the embedded chat assistant

The Chat assistant tab has two sub-tabs. **KYBELE QA** is the built-in SIBiLS
assistant and needs nothing here. **Open WebUI** embeds a separately deployed
[Open WebUI](https://github.com/open-webui/open-webui) instance in an iframe.
Open WebUI is a full server application; it is not part of this repository and
is not bundled with the static site.

Files here: `docker-compose.yml`, `.env.example`, `nginx/kybele.conf`.

## Topology

| Host | Serves |
| --- | --- |
| `example.org` | the static KYBELE UI (this repository) |
| `chat.example.org` | Open WebUI, reverse-proxied to `127.0.0.1:3000` |

A **subdomain of the main site** is required, not an unrelated host and not a
subpath:

- Open WebUI does not serve reliably under a subpath such as `/chat/` —
  generated URLs drop the prefix. Do not try it.
- `example.org` and `chat.example.org` are cross-origin but *same-site*, so the
  Open WebUI session cookie is not treated as third-party inside the iframe.
  A genuinely cross-site host breaks the session in Safari and Chrome.

## First run, in this order

The order matters: **the first account Open WebUI creates becomes the admin.**
Bring the service up with trusted-header auth switched off, claim the admin
account yourself, then switch it on.

1. **Prepare the environment.**

   ```bash
   cp deploy/.env.example deploy/.env
   # set WEBUI_URL, and generate a key:  openssl rand -hex 32
   ```

2. **Start with header auth disabled** — comment out both
   `WEBUI_AUTH_TRUSTED_*` lines and set `ENABLE_SIGNUP: "true"` in
   `docker-compose.yml`, then:

   ```bash
   docker compose -f deploy/docker-compose.yml up -d
   ```

   Open `https://chat.example.org` directly and register. That account is the
   admin. Configure the model backend now, while you can still reach the
   settings as a normal logged-in user.

3. **Switch on the anonymous identity seam** — restore both
   `WEBUI_AUTH_TRUSTED_*` lines and set `ENABLE_SIGNUP: "false"`, then
   `docker compose -f deploy/docker-compose.yml up -d`.

4. **Install the proxy config**, adjusting hostnames and certificate paths:

   ```bash
   sudo cp deploy/nginx/kybele.conf /etc/nginx/sites-available/kybele.conf
   sudo ln -s /etc/nginx/sites-available/kybele.conf /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   ```

5. **Point the frontend at it.** In `app.js`, set:

   ```js
   const CHAT_EMBED_URL='https://chat.example.org/';
   ```

   While this is empty the sub-tab shows an "unconfigured" card instead of a
   blank frame. The iframe is only mounted the first time a visitor opens the
   sub-tab, so the service is not hit by every page view.

## How anonymous access works

`WEBUI_AUTH=False` is **not** used, and must not be. It is single-user mode:
every visitor shares one account and sees everyone else's conversations, and it
only applies to a database with no existing users.

Instead, nginx issues a random `kyb_anon` cookie per browser and derives an
address from it — `anon-<id>@anon.kybele.invalid` — which it sends as
`X-User-Email`. Open WebUI auto-creates one account per distinct address, so:

- no login screen for guests;
- each browser gets its own private chat history;
- nobody can read anybody else's conversations.

Two consequences to keep in mind:

- **The proxy is the entire security boundary.** Anything able to reach
  port 3000 directly can present any `X-User-Email` and become any user. Keep
  the container bound to `127.0.0.1` and never forward a client-supplied
  `X-User-*` header.
- **The user table grows by one row per browser.** Prune stale guests
  periodically — accounts matching `anon-%@anon.kybele.invalid` that have not
  been seen for, say, 90 days. Do this from the admin panel or against the
  database volume, with the service stopped.

## Stage 2: real users after login

When KYBELE gains its own login, delete the two `$anon_*` maps in
`nginx/kybele.conf` and set `X-User-Email` from the authenticated session
(`auth_request`, an OIDC id-token claim, or whatever the app exposes). The
container config and the frontend do not change — the header is the only seam.

Open WebUI keys accounts by email address, so a guest's earlier conversations do
**not** follow them into their real account. That is expected. If it matters,
tell users before they sign in.

## Verifying

```bash
curl -sI https://chat.example.org | grep -iE 'x-frame-options|content-security-policy|set-cookie'
```

Expect a `frame-ancestors` policy naming the KYBELE origin, a `kyb_anon`
cookie, and **no** `X-Frame-Options`. Then, in two different browser profiles:
each should land straight in a chat with no login screen, send a message,
survive a reload with its own history intact — and neither should see the
other's conversations.

If the frame stays blank, check the browser console for a framing refusal
(CSP/X-Frame-Options), and confirm the WebSocket upgrade headers are in place —
without them the chat loads but never streams a reply.
