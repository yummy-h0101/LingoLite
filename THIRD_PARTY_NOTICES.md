# Third-party notices

## WordNet 3.0

Copyright 2006 Princeton University. English definitions, synsets, examples,
index and exception data are from WordNet 3.0, obtained from the NLTK data
mirror of the original corpus. Full license: `lingolite/data/licenses/WordNet-LICENSE.txt`.

Source: https://wordnet.princeton.edu/
Archive: https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/wordnet.zip

Changes: conversion to indexed SQLite, underscore-to-space normalization,
extraction of definitions, quoted examples and synonyms. No generated definitions.
The WordNet license and disclaimer must accompany copies, including transformed data.

## Simple English Wiktionary learner supplement

Simple English Wiktionary contributors, CC BY-SA 4.0. The separate adapted
database `lingolite/data/simple_english.sqlite3` is distributed under the same
license. Original source: https://simple.wiktionary.org/ ; the history tab on each
entry lists its contributors. Per-entry source links are retained in the database
and exposed in the word/inline-definition tooltips.

Extracted by Wiktextract / Kaikki.org from the 2026-10-02 dump on 2026-11-02:
https://kaikki.org/simplewiktionary/rawdata.html . The pinned compressed original
and transformation script accompany the portable package in Source. Changes:
English-only plain glosses and unattributed examples, normalized SQLite lookup,
explicit inflection indexes, inflection-only page and affix filtering. LingoLite
also corrected selected learner glosses and replaced the first rule example. Full notice
and license: `lingolite/data/licenses/Simple-English-NOTICE.txt` and `CC-BY-SA-4.0.txt`.
This supplement does not contain licensed Oxford, Cambridge or Longman content.

## ECDICT direct English-to-Chinese index

Copyright (c) 2017 skywind3000 and contributors, under the upstream MIT license.
Source: https://github.com/skywind3000/ECDICT . Snapshot downloaded 2026-11-12;
the pinned compressed CSV and its checksum accompany the source distribution.
The MIT notice is retained at `lingolite/data/licenses/ECDICT-LICENSE.txt`.

Changes: normalize English lookup keys; index complete Chinese translation
fields in `bilingual.sqlite3`; optionally select lines by part of speech. This
is a direct bilingual reference, not a sense-aligned translation of a selected
English definition, and it is not an Oxford or Longman dictionary.

## CC-CEDICT

CC-CEDICT community contributors; published by MDBG. The database acknowledges
CEDICT, Copyright (C) 1997, 1998 Paul Andrew Denisowski.
Snapshot: 2026-11-10T08:36:22Z, 125,403 original entries.

Source: https://www.mdbg.net/chinese/dictionary?page=cc-cedict
License: Creative Commons Attribution-ShareAlike 4.0 International.
Full license: `lingolite/data/licenses/CC-BY-SA-4.0.txt`.
Original header: `lingolite/data/licenses/CC-CEDICT-HEADER.txt`.

Changes: build an inverted lookup of complete English glosses and explicit
semicolon-separated alternatives; lowercase/whitespace normalization, trim
terminal punctuation and leading "to "; retain original gloss and simplified
Chinese headword. The adapted Chinese database is distributed under CC BY-SA 4.0.
The compressed original and transformation script are included to make the
adapted database reproducible. License conditions remain in force on redistribution.

Chinese hints are separate from WordNet and are not aligned to its senses.

## PySide6 Essentials, Shiboken6, Qt

Runtime dependencies installed from the official Python package distributions.
Qt for Python is available under LGPLv3/GPLv3 and commercial licensing options.
The project uses Qt Core, GUI and Widgets from the Essentials package.
Official licensing: https://doc.qt.io/qtforpython-6/licenses.html
Qt open-source obligations: https://www.qt.io/licensing/open-source-lgpl-obligations

The source/wheel installation uses the dependency distributions. The Windows
portable bundle includes Qt shared libraries under `_internal/PySide6` and
`_internal/shiboken6`, with applicable licenses and the corresponding unmodified
QtBase, QtSvg and PySide6 source archives in the separately supplied
source-and-licenses archive at the same release location. The libraries remain
replaceable with compatible modified versions. LingoLite's application source
and build scripts are included under that archive's `Source` directory. Other runtime license notices
are collected from their distributions under `Licenses/distributions`.

## comtypes

Windows-only lightweight COM / UI Automation bridge, MIT licensed.
Source: https://github.com/enthought/comtypes
Installed distribution includes its license. No network service is used.

## Development dependencies

pytest (MIT), psutil (BSD-3-Clause), and their dependencies are used for tests and
measurements, not required by the application at runtime. Their upstream license
files remain in their installed distributions.

## Optional sentence translation: CTranslate2 / SentencePiece / Argos data

CTranslate2 is MIT licensed; SentencePiece is Apache-2.0 licensed. Their license
materials are included in the installed package distributions. No GPU is required.

The separate model directory contains the Argos English→Chinese 1.9 package from
https://argos-net.com/v1/translate-en_zh-1_9.argosmodel (index maintained by Argos
Open Technologies). Its README attributes the original OPUS model to **Jörg
Tiedemann and Santhosh Thottingal**, *OPUS-MT — Building open translation services
for the World*, EAMT 2020, and states its original model license is **CC BY 4.0**.

Keep `models/manifest.json`, `models/en-zh/README.md`, and `models/en-zh/CC-BY-4.0.txt`
with the distributed model. LingoLite imports its CTranslate2 / SentencePiece data
and excludes the Stanza / PyTorch tokenizer weights. Neither the model nor its
attribution is relicensed under LingoLite's MIT license. The model is distributed
separately from the core wheel. The archive SHA-256 is pinned in the manifest.

## Optional traditional syntax analysis

spaCy and the `en_core_web_sm` 3.8.0 pipeline are MIT licensed, developed by
Explosion. Model documentation: https://spacy.io/models/en#en_core_web_sm .
The model distribution contains its license and source acknowledgments, including
OntoNotes, ClearNLP conversion and WordNet. Preserve those materials with copies.
It is a POS / dependency analysis pipeline, not a generative LLM.

## Architectural reference

The compact-panel and native-material boundaries were informed by ftop's public
architecture: https://github.com/Nongfsq/ftop . No ftop Swift source is copied or
bundled, and Apple's macOS material is not redistributed. Windows uses its own
Desktop Acrylic backend plus LingoLite's painted glass edges and tint.

# WikDict multilingual dictionaries (0.4.0)

Wiktionary contributors / DBnary / WikDict (Karl Bartel), snapshot 2_2026-06.
[Source and downloads](https://www.wikdict.com/page/download), licensed
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
The indexed derivative retains native senses, direct bilingual translations,
pronunciation, grammar and explicit forms. It is distributed under CC BY-SA 4.0.
See `lingolite/data/licenses/WikDict-NOTICE.txt`, the full bundled license,
`lingolite/data/multilingual-manifest.json` and the reproducible build script.

