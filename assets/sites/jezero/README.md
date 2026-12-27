# Where Perseverance landed

18.444627° N, 77.450886° E, in Jezero crater: where the descent stage let the rover go, from the flight's
reconstructed track (`docs/perseverance.md`). `ground.py` cuts the maps below into the ground the app draws, in
`ui/src/assets/perseverance/`. It reads only the parts it needs from the U.S. Geological Survey's store and keeps
nothing here.

The maps are those made for the landing's own Terrain Relative Navigation.

| Square | Image | Heights |
|---|---|---|
| `mid`, 27.6 km | [Context Camera, 6 m](https://doi.org/10.5066/P9GV1ND3) | From the same images, 20 m |
| `near`, 960 m | [HiRISE, 25 cm](https://doi.org/10.5066/P9QJDP48) | [HiRISE, 1 m](https://doi.org/10.5066/P9REJ9JN) |
| `close`, 64 m | The same | The same |

Credit: Fergason, Galuszka, Hare, Mayer and Redding, U.S. Geological Survey, Astrogeology Science Center. HiRISE
images: NASA/JPL-Caltech/University of Arizona. Context Camera images: NASA/JPL-Caltech/MSSS. The image mosaic is
CC0 1.0 and the heights carry no limits on use. These terms were read as search engines quote the survey's own pages,
which turn away automated readers.

**Changed:** within 60 m of the rover the measured heights are eased into the flat slope that the simulation lands
on (1.2° down towards 40° from north). The 1 m heights show 0.5° there, over 12 m.

**Invented:** the colours, since both images are grey: two tones judged from the rover's first pictures. Also
everything finer than the images show (25 cm): ripples, grit and stones.

**The sun** is 39.5° up, 257.4° round from north. This is worked out for 20:43:49 UTC on 18 February 2021 from NAIF's
`de438s.bsp`, `pck00010.tpc` and `naif0012.tls`. The shadows in the images are their own, from other days.
