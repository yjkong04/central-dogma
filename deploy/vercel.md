# The free live site

The viewer and the API on Vercel's free Hobby plan, over the 18 demo papers, with answers from
Google Gemini's free tier. It costs nothing, and it can't: neither account has a card behind it.
PDF upload isn't included, because the PDF reader needs the [AWS stack](README.md).

## Set it up once

1. Create a key in [Google AI Studio](https://aistudio.google.com/apikey), in a project **without
   billing**. With billing on, Google charges for use instead of refusing it.
2. In Vercel, [import the repository](https://vercel.com/new) and keep the settings it suggests, with
   the root directory at the top of the repository.
3. Add one environment variable before deploying: `CENTRALDOGMA_GEMINI_API_KEY`, with the key.
4. Deploy. Building takes a few minutes: it downloads the search model and the papers, then embeds them.

After that, every merge to `main` updates the site. Other branches aren't deployed (`git` in `vercel.json`).

## Limits

- **Countries:** Google [doesn't allow](https://ai.google.dev/gemini-api/terms) the free tier for people in
  the EEA, the UK or Switzerland. `api/vercel.py` refuses questions from there. The page itself still opens.
- **Privacy:** Google may read what people ask and use it to improve its products. The page says so.
- **Quota:** a question takes 1 to 4 Gemini calls. Over the quota, the site asks people to come back later.
  Your quota is shown in [AI Studio](https://aistudio.google.com/rate-limit).
- **Size:** the function must stay under 225 MB, so it uses an 8-bit copy of the search model.

## How it fits together

`vercel.json` builds two services: `frontend/` as static files, and `api/vercel.py` for `/api/*`.
`pyproject.toml` tells Vercel which packages the API needs. `scripts/build_free_demo.py` writes the model
and the papers to `api/data/`, which isn't committed because several papers' licences don't allow changed copies.

To try it locally:

```bash
pip install -r requirements.txt -r requirements-vercel.txt
python -m scripts.build_free_demo
CENTRALDOGMA_GEMINI_API_KEY=... uvicorn api.vercel:app   # then ask http://localhost:8000/api/ask
```
