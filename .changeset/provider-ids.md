---
"comicarr": patch
---

Adding, renaming or removing indexers no longer fails with "Failed to persist provider configuration" because of an indexer that you removed earlier. Comicarr also starts again when `config.ini` lists the same indexers in another order than its database.
