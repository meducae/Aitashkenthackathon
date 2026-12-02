# Web font provenance

## Onest (interface text and figures, since the 8 November 2026 redesign)

`onest-variable.woff2` is Onest 2.001, the variable weight (100–900) source `ofl/onest/Onest[wght].ttf` from
[google/fonts](https://github.com/google/fonts) (`main`, downloaded 8 Nov 2026, SHA-256 of the source starts
`966c5c29b4755da8`, of the WOFF2 `5762419e4e93d276`). It is a subset only: no outline, metric or name was changed,
every OpenType feature is kept (`tnum`, `case`, `ss01`, `ss02`, `locl`). Built by `web/scripts/build-fonts.py`.

Licence: SIL Open Font License 1.1 (`licenses/Onest-OFL.txt`), copyright 2021 The Onest Project Authors. The licence
declares no Reserved Font Name.

Why Onest: the coverage of each candidate was measured on its source file with fontTools on 8 Nov 2026.

| Family | Uzbek Latin ʻ ʼ (U+02BB, U+02BC) | Uzbek Cyrillic Ў Қ Ғ Ҳ | Russian | Tabular figures |
|---|---|---|---|---|
| Onest 2.001 | yes | yes | yes | `tnum` |
| Manrope 4.505 | missing | Қ Ғ Ҳ missing | yes | `tnum` |
| Golos Text | U+02BB missing | yes | yes | `tnum` |
| Inter 4 (the previous face) | yes | yes | yes | `tnum` |

Inter covers the scripts too. It was replaced on design grounds, not coverage: it is the default face of generated
interfaces and carries no relation to UZEX. The UZEX brandbook (2013) names Arial, with Corbel and Calibri as
alternatives; those are commercial faces that cannot be self-hosted, so Arial is used as the local fallback instead
(`'Onest Fallback'` in `fonts.css` is Arial with Onest's metrics).

## JetBrains Mono (hashes and identifiers only)

`jetbrains-mono-latin.woff2` and `jetbrains-mono-cyrillic.woff2` come from `ofl/jetbrainsmono/JetBrainsMono[wght].ttf`
2.211 (SHA-256 of the source starts `48715a42ec242c21`). `build-fonts.py` limits the weight axis to 400–700, points
U+02BB at the left quote and U+2009 / U+202F at the space (no outline is drawn), and subsets a latin and a cyrillic
file. Licence: SIL Open Font License 1.1 (`licenses/JetBrainsMono-OFL.txt`).

## Removed

Inter, Manrope, Unbounded and the Onest Uzbek Cyrillic patch file were deleted on 8 Nov 2026; nothing loads them.
