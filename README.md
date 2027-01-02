# Quebec gas prices, every hour

The price of regular, premium and diesel at every gas station in Quebec, saved
once an hour and kept for a year.

A [GitHub Actions job](.github/workflows/collect.yml) reads the public feed of
[Régie Essence Québec](https://regieessencequebec.ca), adds the prices to
today's file in [`data/`](data), and publishes the folder with GitHub Pages.
There is no server and nothing to pay for.

GitHub skips many scheduled jobs, so a timer outside GitHub starts this one three
times an hour. An hour can still be missing now and then.

## Using the data

- `https://mousselmal-abdelaziz.github.io/quebec-gas-prices/index.json` lists the
  days and how many readings each one has.
- `https://mousselmal-abdelaziz.github.io/quebec-gas-prices/2026-12-28.json` has the
  prices of one day.

```json
{"day": "2026-12-28",
 "times": [1798491000, 1798494600],
 "stations": {
   "10 rue Guy, Montréal|H3J 1S6": {"regular": [[0, 1549], [1, 1519]]}
 }}
```

- Stations are identified by `address|postal code`. Days follow Quebec time.
- `times` are the moments the prices were read, in seconds since 1970.
- Prices are in tenths of a cent per litre: `1549` is 154.9¢.
- A price is only written when it changes, with its position in `times`. Above,
  regular was 154.9¢ at the first reading and 151.9¢ at the second. `null` means
  that the station stopped selling that fuel.

## Working on it

Python 3.9 or later, with nothing to install:

```
python3 -m unittest
python3 collect.py
```

## Source

Prices come from the [Régie de l'énergie du Québec](https://www.regie-energie.qc.ca),
which also publishes [daily 7 a.m. prices](https://www.donneesquebec.ca/recherche/dataset/reqc-prix)
under [CC BY 4.0](https://www.donneesquebec.ca/licence/#cc-by). They were
rearranged into hourly files here. This project isn't affiliated with the Régie,
and prices can be wrong or late: the price at the pump is the one that counts.

## License

The code is under the [MIT license](LICENSE). The prices come from the Régie de
l'énergie du Québec and aren't covered by it.
