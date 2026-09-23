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

## Run it locally

`docker-compose.local.yml` and `nginx/local.conf` mirror the production
topology on one machine — same proxy, same identity seam, no TLS:

| URL | Serves |
| --- | --- |
| `http://localhost:8080` | the static KYBELE UI (this repo, bind-mounted) |
| `http://localhost:8081` | Open WebUI |

Both are `localhost`, which is same-site for free: cookies ignore the port, and
storage partitioning keys on the site rather than the origin. `app.js` points
`CHAT_EMBED_URL` at `http://localhost:8081/` automatically when the page is
served from localhost, so no edit is needed for local work.

1. **Start the model backend.** The default is the `kybele-middle` stack
   (`llama-server`, service name `llm`):

   ```bash
   docker compose -f ../kybele-middle/compose.mac.yaml up -d
   ```

   Open WebUI joins that project's Docker network and reaches it as
   `http://llm:8000/v1` — container to container, so it does not depend on the
   host loopback or on the published port. The network is declared `external`
   in `docker-compose.local.yml`, so **kybele-middle must be running first** or
   the stack will not start. Copy its `VLLM_API_KEY` into `OPENAI_API_KEY` in
   `deploy/.env`; `llama-server` rejects unauthenticated requests.

   To use host Ollama instead, set `ENABLE_OLLAMA_API=true` and
   `ENABLE_OPENAI_API=false` in `deploy/.env` and start it on all interfaces —
   a container cannot reach the host's loopback:

   ```bash
   OLLAMA_HOST=0.0.0.0:11434 ollama serve
   ```

   That exposes Ollama to your local network for as long as it runs; stop it or
   firewall port 11434 when you are done.

2. **Create `deploy/.env`** from `.env.example`. Generate the key with
   `openssl rand -hex 32`. Start in phase 1:

   ```ini
   ENABLE_SIGNUP=true
   TRUSTED_EMAIL_HEADER=
   TRUSTED_NAME_HEADER=
   ```

3. **Bring the stack up and claim the admin account.** The first account created
   becomes the admin, so do this before anything anonymous can reach it:

   ```bash
   docker compose -f deploy/docker-compose.local.yml --env-file deploy/.env up -d
   curl -X POST http://localhost:8081/api/v1/auths/signup \
     -H 'Content-Type: application/json' \
     -d '{"name":"KYBELE admin","email":"admin@kybele.local","password":"CHANGE_ME"}'
   ```

   First boot takes a minute or two: Open WebUI downloads its embedding model
   before it starts serving, and the proxy returns 502 until it does.

4. **Switch to anonymous mode** — in `deploy/.env`:

   ```ini
   ENABLE_SIGNUP=false
   TRUSTED_EMAIL_HEADER=X-User-Email
   TRUSTED_NAME_HEADER=X-User-Name
   ```

   then `docker compose -f deploy/docker-compose.local.yml --env-file deploy/.env up -d`.

5. **Open `http://localhost:8080`**, go to Chat assistant → Open WebUI. You
   should land in a chat with no login screen. A second browser profile gets a
   different `kyb_anon` cookie and therefore a different, empty chat list.

Stop the stack with
`docker compose -f deploy/docker-compose.local.yml down`; add `-v` to discard
the accounts and chat history as well.

### Changing settings that Open WebUI has already stored

Most configuration is *PersistentConfig*: Open WebUI writes it to its database
on first launch, and from then on the stored value wins and the environment
variable is **silently ignored**. Change a backend URL in `deploy/.env`, restart,
and nothing happens — the model list stays exactly as it was.

Both compose files therefore set `ENABLE_PERSISTENT_CONFIG=false`, which keeps
the environment authoritative and makes `deploy/.env` the single source of
truth. If you would rather manage settings through the admin UI, remove that
line — but then treat the env block as first-boot seed values only.

Plain environment variables such as `BYPASS_MODEL_ACCESS_CONTROL` and
`WEBUI_AUTH_TRUSTED_EMAIL_HEADER` are not affected; they are read on every boot.

### Reaching the admin account once trusted headers are on

Trusted-header mode replaces password login entirely — `/api/v1/auths/signin`
rejects any request that does not carry the header, so the admin password is
unusable while the mode is active. Admin access means presenting the admin's
address in the header, which only something inside the trust boundary may do:

```bash
docker exec kybele-open-webui curl -s -X POST http://localhost:8080/api/v1/auths/signin \
  -H 'Content-Type: application/json' -H 'X-User-Email: admin@kybele.local' \
  -d '{"email":"x","password":"x"}'
```

In production, do the equivalent over an SSH tunnel to the loopback port. This
is also the clearest demonstration of why that port must never be exposed: the
header is the whole of the authentication.

Related: do **not** set `ENABLE_PASSWORD_AUTH=false` to "harden" a
trusted-header deployment. The signin endpoint checks it first and returns 403
before it ever reads the header, which locks everyone out, guests included.

## First run in production, in this order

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

One more setting follows from this: `BYPASS_MODEL_ACCESS_CONTROL=true`. Models
discovered from the backend are admin-only until explicitly granted, and with
every visitor a guest there is nobody to grant them to — without it the chat
loads correctly but the model picker is empty and nothing can be sent. Turn it
off only once real users and tiered model access exist.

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
