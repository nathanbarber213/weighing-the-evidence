# Margin texts for the Echoes of the Ancient Near East page

`dashboards/ane-literature/margin-texts.js` holds the decorative text in the page's left margin (toggle: Hebrew, Akkadian, Sumerian, Ugaritic, Egyptian). It was built once, by hand, from:

| Script | Text | Source |
|---|---|---|
| Hebrew | Genesis 1–20, vowels kept, cantillation removed | Open Scriptures Hebrew Bible (Westminster Leningrad Codex), github.com/openscriptures/morphhb |
| Akkadian | Enuma Elish, Tablet I | Transliteration from Wikisource (CC BY-SA) in `enuma_elish_I.txt`, turned into signs with `cuneify.py` |
| Sumerian | The Flood Story (Eridu Genesis), Sumerian King List | ETCSL transliterations (github.com/oracc/etcslatf), signs via `cuneify.py` |
| Ugaritic | Baal Cycle, KTU 1.1–1.6 | Copenhagen Ugaritic Corpus (github.com/DT-UCPH/cuc, CC BY-NC 4.0) |
| Egyptian | Great Hymn to the Aten; Instruction of Amenemope | JSesh text library (github.com/rosmord/MDC-texts, CC BY; typed by Julio Fontan and others), converted with `hiero.py` using JSesh's MdC-to-Unicode table |

`cuneify.py` uses the sign list from github.com/Naeo/CuneiPy (based on ORACC's). The cuneiform is machine-generated from transliteration: logograms and signs the list doesn't know are skipped, and sign variants aren't distinguished, so treat it as decoration, not as an edition.
