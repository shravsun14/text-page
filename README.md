# Text Page

A small writing page with a dark navy and blue interface.

- **Signed out:** text is saved in the current browser with `localStorage` (key `textContent`) and is never sent to the server.
- **Signed in** (the **Sign in** button, top right, through Authentik): the note is saved privately to your account on the server, so it follows you across devices. It is not cached in the browser. On your first sign-in, if your account note is empty, the browser's note is copied into it.

The page can also download the current note as a `.txt` file.

## Run with Docker (homelab)

```bash
docker compose up -d --build
```

- `server.py` (Python standard library only) serves the page and a small API: `GET /api/me`, `GET`/`PUT /api/note`, and `GET /login`.
- Traefik sends only `/login`, `/api/*` and `/outpost.goauthentik.io/*` through the `authentik-auth@file` forward-auth middleware. The rest of the page is public. Client-sent `X-authentik-*` headers are stripped on the public routes.
- Account notes are stored in `./data/notes/<sha256 of the Authentik user id>.json`. `data/` is ignored by Git.
- Authentik needs a **Proxy provider → Forward auth (single application)** with the external host `https://text.<your-domain>`, added to the embedded outpost. Don't bind any group or user to it if every Authentik user should be able to sign in.

## Run without a server

Open `index.html` in a browser, or publish this folder on any static host. Only browser saving is available, and no Sign in button is shown. Tailwind utility styles are loaded from the Tailwind CDN, so the first load needs an internet connection.

The former image-to-text OCR page has been removed. `/plain-text/` remains as a redirect for links to the old writing page.

## Privacy

Clearing browser data, or using another browser or device, does not transfer a signed-out note. Don't put sensitive notes on a shared browser profile unless you are signed in. Signed-in notes are only readable by the account that wrote them (and by whoever administers the server).

## Credits

Coded by Shravan Sundar.
