# Blue Ghost's landing site

18.5623° N, 61.8103° E, in Mare Crisium. `terrain.py` turns these files into the ground the app draws,
in `ui/src/assets/blue_ghost_m1/`. The sources are 100 MB and are not kept here.

| Name | What | From |
|---|---|---|
| `dtm.tif` | Heights every 3 m, from stereo images | [NAC_DTM_CRISHORSE01](https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/CRISHORSE01/NAC_DTM_CRISHORSE01.TIF) |
| `post80.png` | The site after the landing, 1040 m wide | [M1495619099LR, 80 cm](https://lroc.im-ldi.com/ckeditor_assets/pictures/1492/content_M1495619099LR_mos.str01.1300p_full_80cm.png) |
| `post320.png` | The same, 4160 m wide | [M1495619099LR, 320 cm](https://lroc.im-ldi.com/ckeditor_assets/pictures/1491/content_M1495619099LR_mos.str01.320cm.1300p.png) |
| `wac.png` | 700 x 280 km round the site | [Map server](https://wms.im-ldi.com/?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap&SRS=EPSG:4326&STYLES=&LAYERS=luna_wac_global&BBOX=42.329242,13.945396,66.680565,23.179204&WIDTH=4000&HEIGHT=1600&FORMAT=image/png) |
| `wac_heights.tif` | Heights of the same, in km | The same server and box: layer `luna_wac_dtm_numeric`, 700 x 280, `image/tiff` |

Credit: NASA/GSFC/Arizona State University.

The real lander is painted out of the images, since the simulated one stands there. The images show
nothing smaller than about a metre: finer craters, bumps and stones are invented.
