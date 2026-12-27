# Software immissing is built with

immissing itself is under the [AGPL 3.0 or later](LICENSE). It includes other people's work, under their own licenses:

## The panel

Built with [`@immich/ui`](https://www.npmjs.com/package/@immich/ui) (MIT, © Immich), [Svelte and SvelteKit](https://svelte.dev) (MIT), [Tailwind CSS](https://tailwindcss.com) (MIT), [Material Design Icons](https://pictogrammers.com) (Apache 2.0) and the Google Sans font (SIL Open Font License 1.1). The panel serves the full list with the license texts at `/licenses.txt`, and the font's at `/google-sans-license.txt`.

No code or styles are taken from Immich's main repository.

## The server

Built with [FastAPI](https://fastapi.tiangolo.com) (MIT), [Uvicorn](https://www.uvicorn.org) (BSD), [HTTPX](https://www.python-httpx.org) (BSD) and [Apprise](https://github.com/caronc/apprise) (BSD), and what they need, all listed in [server/requirements.txt](server/requirements.txt). In the image, each package keeps its license text in its own folder under `/usr/local/lib/python3.13/site-packages`.

The image starts from the official [Python](https://hub.docker.com/_/python) image, which is based on Debian.
