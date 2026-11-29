# highlight.js 11.12.0 (vendored)

The ES-module files of `@highlightjs/cdn-assets` 11.12.0, copied unchanged. Used by `../../highlight.js`
for syntax colour in the browser's diff (#291; research: `docs/research/syntax-highlighting.md`).

- **Licence:** BSD-3-Clause (`LICENSE`, copied from the package).
- **Source:** `npm pack @highlightjs/cdn-assets@11.12.0`, integrity
  `sha512-KvOKXODaiFmId9xaq3xc5xCL66wVLUuOngDbO9B/kewbFTqdGbn2nJxNhN3H5R1cgDTVj6R8vH0zgiNDEGjpDw==`.
  Files: `es/core.min.js` and `es/languages/<name>.min.js`.
- **Size:** 65,730 bytes for the 12 files (core 20,501 + 11 grammars), about 20.8 KB gzipped together.
  A page loads `core.min.js` and then only the grammars of the files it shows.
- **To update:** download the new tarball, replace these files, run `python3 -m unittest
  tests.test_browser_highlight` (it checks the hashes below, so update them here too).

sha256 of each file:

```
67a339aa68880a40c9803def9c8cebb2225dec76230382db86e349370dee70e9  core.min.js
7db1758fe6f04cd410760c29879812a3774edc54edcc91323511a24efc0b9e61  languages/bash.min.js
2f4264d9a07a4f5446e51e2d93b0c0e031b4fd910e8e44984cd17f996a990b99  languages/css.min.js
05658f281f7f12233cd891e879c8b9ebfd5998f5dc3f1e80632889ce61178534  languages/go.min.js
c3dbd515a79e2c00ff4535aa5ad2fe539fb2587d047f9ab826107d0784da7bb6  languages/javascript.min.js
8f2343ffbcc4fdea4b336a4241d54d223d52f99b67729d2d6d3556bbf66908ae  languages/json.min.js
60cdaa848a47cdd70a1de706a8b38be5c410880ae65dcc71b989fbdbd782363c  languages/lua.min.js
73cb474b4687421a0949ded1ba8314ec74c26058688dc7f6154084240352cc79  languages/markdown.min.js
fd5d479dcc9d07b957cf07b1df76d3d8fb6ee6f6d1437238d9530a9be724c046  languages/python.min.js
0e10ce9a81d42f8d43a54007ca7e31fe22ad801b2a2e1693d31736aa79fa5404  languages/typescript.min.js
2e8c8ba1e7a200cd83dfbf9c746b8e00f7d7bad966dbfd83eca142cf2caa4dd7  languages/xml.min.js
7010955f1f87aef1de085483d79d42817544aaf03c4f57a6fd4eb838f2cdf609  languages/yaml.min.js
```
