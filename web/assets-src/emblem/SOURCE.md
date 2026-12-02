# Emblem source

- **File:** `Emblem_of_Uzbekistan.svg` (State Emblem of the Republic of Uzbekistan)
- **Origin:** Wikimedia Commons, https://commons.wikimedia.org/wiki/File:Emblem_of_Uzbekistan.svg
- **Direct URL:** https://upload.wikimedia.org/wikipedia/commons/7/77/Emblem_of_Uzbekistan.svg
- **Commons licence field:** Public domain (`pd`). Official state symbols of Uzbekistan are not subject to copyright.
- **Commons revision timestamp:** 2026-11-21 19:14:16 UTC
- **Retrieved:** 2026-12-01
- **SHA-1:** `f5c45160dec2c90df865340cdb4efa8a41947a1c`
- **Format:** CorelDRAW 2019 export, viewBox `0 0 14279.34 14528.31`, 977 polygons and 3 paths.

The geometry is used unmodified. `scripts/build-emblem-assets.mjs` only rasterises it and
derives the relief maps (height + mask, normals) and the silhouette contour from it; cavity
shading is computed from the height map at runtime. `public/emblem/emblem-still-1024.webp`
(the no-WebGL fallback) is a render of the final frame, produced with
`scripts/build-emblem-still.mjs`. Nothing is redrawn or approximated.

Copyright status is separate from permission to use. Using the State Emblem is regulated by
the Law of the Republic of Uzbekistan "On the State Emblem". Confirm that this product may
display it before you deploy publicly.
